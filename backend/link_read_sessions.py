"""Link staged READ Foundation records using a reviewed cohort mapping.

The JSON mapping has "sessions" and "links" arrays. Each session has an
official session_id, region, district, subject and trainer_ids list. Each link
has a source_record_id (the staged District:Sr # key), participant_id and
session_id. Use stable, non-personal IDs supplied by the data owner.
"""

import argparse
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import bindparam, select, text, tuple_, update

from database import models as m
from database.database import engine
from import_data import ATTENDANCE_COLUMNS, QUESTION_COLUMNS, MAX, POST, PRE, insert_unique


RecordID = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Location = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Subject = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
SourceID = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class MappingEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class VerifiedSession(MappingEntry):
    session_id: RecordID
    region: Location
    district: Location
    subject: Subject
    trainer_ids: list[RecordID] = Field(min_length=1)
    start_date: date | None = None
    end_date: date | None = None


class ParticipantLink(MappingEntry):
    source_record_id: SourceID
    participant_id: RecordID
    session_id: RecordID


class VerifiedMapping(MappingEntry):
    sessions: list[VerifiedSession] = Field(min_length=1)
    links: list[ParticipantLink] = Field(min_length=1)


def check_mapping(mapping, family="read_foundation"):
    sessions = {session.session_id: session for session in mapping.sessions}
    if len(sessions) != len(mapping.sessions):
        raise ValueError("Each session ID must appear once in sessions.")

    if set(sessions) != {link.session_id for link in mapping.links}:
        raise ValueError("Provide session details for exactly the session IDs used in links.")

    if len({link.source_record_id for link in mapping.links}) != len(mapping.links):
        raise ValueError("Each source record may appear only once in a batch mapping.")

    targets = {(link.session_id, link.participant_id) for link in mapping.links}
    if family == "read_foundation" and len(targets) != len(mapping.links):
        raise ValueError("Multiple source records target the same enrollment.")

    for session in sessions.values():
        if len(session.trainer_ids) != len(set(session.trainer_ids)):
            raise ValueError("Specify each trainer only once per session.")
        if session.start_date and session.end_date and session.end_date < session.start_date:
            raise ValueError("A session cannot end before its start date.")
    return sessions


def lookup_enrollments(conn, keys):
    e = m.enrollments.c
    return {
        (session_id, participant_id): enrollment_id
        for session_id, participant_id, enrollment_id in conn.execute(
            select(e.session_id, e.participant_id, e.enrollment_id)
            .where(tuple_(e.session_id, e.participant_id).in_(keys))
        )
    }


def resolve_links(conn, batch_id, mapping, family):
    staged = m.staged_records
    batches = m.import_batches
    batch = conn.execute(
        select(batches.c.batch_id).where(
            batches.c.batch_id == batch_id,
            batches.c.dataset_family == family,
            batches.c.status.in_(("validated", "imported")),
        )
    ).scalar_one_or_none()
    if batch is None:
        raise ValueError("Batch ID must identify a validated or imported batch of the selected type.")

    source_ids = {link.source_record_id for link in mapping.links}
    rows = conn.execute(
        select(staged.c.staged_id, staged.c.source_record_id, staged.c.status, staged.c.payload)
        .where(staged.c.batch_id == batch_id, staged.c.source_record_id.in_(source_ids))
    ).all()
    counts = Counter(row.source_record_id for row in rows)
    by_source = {row.source_record_id: row for row in rows}
    pending = []
    for link in mapping.links:
        source_id = link.source_record_id
        if counts[source_id] != 1:
            raise ValueError(f"Expected one staged row for source record {source_id!r}.")

        row = by_source[source_id]
        if family == "participant_feedback" and row.payload["Participant_ID"] != link.participant_id:
            raise ValueError(f"Participant ID differs from the feedback source for {source_id!r}.")
        verified_link = {"participant_id": link.participant_id, "session_id": link.session_id}
        if row.status == "imported" and row.payload.get("verified_link") == verified_link:
            continue
        if row.status not in {"unlinked", "valid"} or "verified_link" in row.payload:
            raise ValueError(f"Source record {source_id!r} is invalid or already linked differently.")

        pending.append((link, row, verified_link))

    keys = [(link.session_id, link.participant_id) for link, _, _ in pending]
    if keys and family == "read_foundation":
        existing = lookup_enrollments(conn, keys)
        if existing and conn.scalar(
            select(m.assessments.c.enrollment_id)
            .where(m.assessments.c.enrollment_id.in_(list(existing.values())))
            .limit(1)
        ) is not None:
            raise ValueError("An assessment already exists for this participant and session.")

    return pending


def resolve_sessions(conn, sessions):
    trainer_ids = {trainer for session in sessions.values() for trainer in session.trainer_ids}
    known_trainers = set(conn.execute(
        select(m.trainers.c.trainer_id).where(m.trainers.c.trainer_id.in_(trainer_ids))
    ).scalars())
    if trainer_ids - known_trainers:
        raise ValueError("Every mapped trainer ID must exist in the trainer master.")

    sessions_table = m.sessions
    current = {
        row.session_id: row
        for row in conn.execute(
            select(sessions_table.c.session_id, sessions_table.c.start_date,
                   sessions_table.c.end_date, m.regions.c.region_name,
                   m.districts.c.district_name, m.subjects.c.subject_name)
            .select_from(sessions_table.join(m.districts).join(m.regions).join(m.subjects))
            .where(sessions_table.c.session_id.in_(sessions))
        )
    }

    assigned = {key: set() for key in current}
    if current:
        trainers = m.session_trainers.c
        for key, trainer_id in conn.execute(
            select(trainers.session_id, trainers.trainer_id)
            .where(trainers.session_id.in_(list(current)))
        ):
            assigned[key].add(trainer_id)

    for session_id, row in current.items():
        metadata = (row.region_name, row.district_name, row.subject_name)
        session = sessions[session_id]
        if assigned[session_id] and assigned[session_id] != set(session.trainer_ids):
            raise ValueError(f"Trainer assignment conflicts with session {session_id!r}.")
        if ((session.start_date and session.start_date != row.start_date)
                or (session.end_date and session.end_date != row.end_date)):
            raise ValueError(f"Check the confirmed dates for existing session {session_id!r}.")
        if metadata != (session.region, session.district, session.subject):
            raise ValueError(f"Session {session_id!r} already has different location or subject details.")

    return [session for session_id, session in sessions.items() if session_id not in current]


def insert_sessions(conn, sessions, batch_id):
    if not sessions:
        return

    region_names = sorted({session.region for session in sessions})
    insert_unique(conn, m.regions, [{"region_name": name} for name in region_names])
    regions = dict(conn.execute(
        select(m.regions.c.region_name, m.regions.c.region_id)
        .where(m.regions.c.region_name.in_(region_names))
    ).all())

    district_keys = sorted({(regions[session.region], session.district) for session in sessions})
    insert_unique(conn, m.districts, [
        {"region_id": region, "district_name": district} for region, district in district_keys
    ])
    districts = {
        (region, district): district_id
        for region, district, district_id in conn.execute(
            select(m.districts.c.region_id, m.districts.c.district_name, m.districts.c.district_id)
            .where(tuple_(m.districts.c.region_id, m.districts.c.district_name).in_(district_keys))
        )
    }

    subject_names = sorted({session.subject for session in sessions})
    insert_unique(conn, m.subjects, [{"subject_name": name} for name in subject_names])
    subjects = dict(conn.execute(
        select(m.subjects.c.subject_name, m.subjects.c.subject_id)
        .where(m.subjects.c.subject_name.in_(subject_names))
    ).all())

    conn.execute(m.sessions.insert(), [
        {
            "session_id": session.session_id,
            "start_date": session.start_date,
            "end_date": session.end_date,
            "district_id": districts[(regions[session.region], session.district)],
            "subject_id": subjects[session.subject],
            "source_batch_id": batch_id,
        }
        for session in sessions
    ])


def save_links(conn, pending, batch_id, family, sessions):
    if not pending:
        return

    insert_unique(conn, m.participants, [
        {"participant_id": participant_id, "source_batch_id": batch_id}
        for participant_id in sorted({link.participant_id for link, _, _ in pending})
    ])
    keys = sorted({(link.session_id, link.participant_id) for link, _, _ in pending})
    insert_unique(conn, m.enrollments, [
        {"session_id": session, "participant_id": participant}
        for session, participant in keys
    ])
    enrollment_ids = lookup_enrollments(conn, keys)
    assessments = []
    attendance = []
    staged_rows = []
    feedback_rows = []
    responses = []
    for link, row, verified_link in pending:
        payload = row.payload
        enrollment_id = enrollment_ids[link.session_id, link.participant_id]
        trainers = sessions[link.session_id].trainer_ids
        trainer = trainers[0] if len(trainers) == 1 else None
        read = family == "read_foundation"
        feedback_id = f"{family}:{row.staged_id}"
        feedback_rows.append({
            "feedback_id": feedback_id,
            "enrollment_id": enrollment_id,
            "session_id": link.session_id,
            "trainer_id": trainer,
            "feedback_text": payload.get("Comment") if read else payload["Participant_Feedback"],
            "rating": None if read else payload["Rating_Out_of_5"],
            "language": None if read else payload.get("Language") or None,
            "source_sentiment_label": None if read else payload.get("Sentiment_Label") or None,
            "source_batch_id": batch_id,
        })
        if read:
            assessments.append({
                "enrollment_id": enrollment_id,
                "pre_score": payload[PRE],
                "post_score": payload[POST],
                "max_score": payload[MAX],
                "source_batch_id": batch_id,
            })
            attendance.extend(
                {"enrollment_id": enrollment_id, "day_number": day, "status": payload[column]}
                for day, column in enumerate(ATTENDANCE_COLUMNS, start=1)
            )
            responses.extend(
                {"feedback_id": feedback_id, "question_code": key, "rating": payload[key]}
                for key in QUESTION_COLUMNS
            )
        staged_rows.append({
            "target_staged_id": row.staged_id,
            "linked_payload": {**payload, "verified_link": verified_link},
        })

    conn.execute(m.feedback.insert(), feedback_rows)
    if assessments:
        conn.execute(m.assessments.insert(), assessments)
        conn.execute(m.attendance.insert(), attendance)
        conn.execute(m.feedback_question_responses.insert(), responses)

    staged = m.staged_records
    conn.execute(
        update(staged)
        .where(staged.c.staged_id == bindparam("target_staged_id"))
        .values(status="imported", payload=bindparam("linked_payload")),
        staged_rows,
    )
    remaining = select(staged.c.staged_id).where(
        staged.c.batch_id == batch_id, staged.c.status != "imported"
    )
    conn.execute(
        update(m.import_batches)
        .where(m.import_batches.c.batch_id == batch_id, ~remaining.exists())
        .values(status="imported")
    )


def link_read_sessions(conn, batch_id, mapping, *, apply=False, family="read_foundation"):
    if family not in {"read_foundation", "participant_feedback"}:
        raise ValueError("Unsupported session source.")
    sessions = check_mapping(mapping, family)
    if apply and conn.dialect.name == "postgresql":
        # Use the same transaction lock as the dataset upload service.
        conn.execute(text("SELECT pg_advisory_xact_lock(731240)"))

    pending = resolve_links(conn, batch_id, mapping, family)
    new_sessions = resolve_sessions(conn, sessions)
    if apply:
        insert_sessions(conn, new_sessions, batch_id)
        insert_unique(conn, m.session_trainers, [
            {"session_id": session_id, "trainer_id": trainer}
            for session_id, session in sessions.items()
            for trainer in sorted(set(session.trainer_ids))
        ])
        save_links(conn, pending, batch_id, family, sessions)

    return len(pending)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--batch-id", type=int, required=True, help="Existing READ Foundation import batch ID.")
    parser.add_argument("--mapping", type=Path, required=True, help="Reviewed JSON mapping file.")
    parser.add_argument("--apply", action="store_true", help="Write verified links. Default is read-only.")
    args = parser.parse_args()

    try:
        mapping = VerifiedMapping.model_validate_json(args.mapping.read_bytes())
        with engine.begin() as conn:
            pending = link_read_sessions(conn, args.batch_id, mapping, apply=args.apply)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")

    already_linked = len(mapping.links) - pending
    if args.apply:
        print(f"Linked {pending} staged records. Already linked: {already_linked}.")
    else:
        print(f"Ready to link {pending} staged records. Already linked: {already_linked}. No records changed.")


if __name__ == "__main__":
    main()
