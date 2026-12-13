"""Batch-scoped Excel register for administrator-confirmed training links."""

from datetime import date
from io import BytesIO

from fastapi import HTTPException
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from pydantic import ValidationError
from sqlalchemy import select

from database import models as m
from link_read_sessions import ParticipantLink, VerifiedMapping, VerifiedSession, link_read_sessions


LINK_COLUMNS = [
    "Batch_ID", "Source_Record_ID", "Participant_ID", "Session_ID",
    "Session_Region", "Session_District", "Session_Subject", "Trainer_IDs",
    "Start_Date", "End_Date",
]
CONTEXT = ["Source_District", "Source_Subject", "Source_Session", "Source_Date",
           "Source_Trainer"]
FAMILIES = {"participant_feedback", "read_foundation"}


def add_sheet(book, title, columns, rows):
    sheet = book.create_sheet(title)
    sheet.freeze_panes = "C2"
    sheet.append(columns)
    for index, name in enumerate(columns, 1):
        sheet.column_dimensions[get_column_letter(index)].width = max(len(name) + 5, 23)
        cell = sheet.cell(1, index)
        color = "116A59" if name in LINK_COLUMNS[2:] else "193858"
        cell.fill = PatternFill("solid", fgColor=color)
        cell.font = Font(color="FFFFFF", bold=True)
    for index, row in enumerate(rows, start=2):
        sheet.append([str(value) if value is not None else "" for value in row])
        # Force source text to stay literal even when Excel would see a formula.
        for column in range(1, len(columns) + 1):
            cell = sheet.cell(index, column)
            cell.data_type = "s"
            cell.number_format = "@"
    sheet.auto_filter.ref = sheet.dimensions


def lookup_family(conn, batch_id):
    b = m.import_batches.c
    family = conn.scalar(select(b.dataset_family).where(
        b.batch_id == batch_id, b.status.in_(["validated", "imported"])
    ))
    if family not in FAMILIES:
        raise HTTPException(404, "Select a validated READ or participant feedback batch.")
    return family


def register_template(conn, batch_id):
    family = lookup_family(conn, batch_id)
    s = m.staged_records.c
    records = conn.execute(
        select(s.source_record_id, s.payload)
        .where(s.batch_id == batch_id, s.status == "unlinked")
        .order_by(s.source_row_number)
    ).all()
    if not records:
        raise HTTPException(409, "This batch has no unlinked records.")
    rows = []
    for key, data in records:
        participant = data["Participant_ID"] if family == "participant_feedback" else ""
        rows.append([
            batch_id, key, participant, "", "", "", "", "", "", "",
            data["District"], data["Subject"], data.get("Session_ID"),
            data.get("Training_Date"), data.get("Trainer_Name"),
        ])
    workbook = Workbook()
    workbook.remove(workbook.active)
    add_sheet(workbook, "Assignments", LINK_COLUMNS + CONTEXT, rows)
    t = m.trainers.c
    trainers = conn.execute(select(t.trainer_id, t.trainer_name).order_by(t.trainer_id))
    add_sheet(workbook, "Trainers", ["Trainer_ID", "Trainer_Name"], trainers)
    guide = workbook.create_sheet("Instructions")
    guide.column_dimensions["A"].width = 120
    for line in (
        "Use the official attendance register. Keep the first two columns and all headers intact.",
        "Fill the green columns for confirmed records. Leave unconfirmed rows untouched.",
        "Start_Date and End_Date are optional. Enter confirmed dates as YYYY-MM-DD or use Excel date cells.",
        "Use stable, non-personal participant IDs. Preserve the participant IDs supplied with feedback.",
        "Use the same official session ID, region, district, topic and trainer list for every row of a session.",
        "Separate co-trainer IDs with commas. See the Trainers sheet for IDs.",
        "Source columns are for reference. A participant’s subject or district may differ from the training.",
        "Save the workbook as .xlsx and select Confirmed session links in Dataset Management.",
    ):
        guide.append([line])
    stream = BytesIO()
    workbook.save(stream)
    return stream.getvalue()


def parse_register(rows, numbers):
    batch_ids = {row["Batch_ID"] for row in rows}
    if len(batch_ids) != 1:
        raise HTTPException(422, "Use a single batch per workbook.")
    batch = batch_ids.pop()
    if not batch.isdecimal() or len(batch) > 10 or not 0 < int(batch) <= 2147483647:
        raise HTTPException(422, "Check the Batch_ID column.")

    sessions = {}
    links = []
    for row, number in zip(rows, numbers):
        # Feedback rows already carry a participant ID. It alone is not confirmation.
        if not any(row[field] for field in LINK_COLUMNS[3:]):
            continue
        try:
            trainer_ids = [value.strip() for value in row["Trainer_IDs"].split(",")]
            if len(trainer_ids) != len(set(trainer_ids)):
                raise HTTPException(422, f"Repeated trainer ID on Excel row {number}.")
            session = VerifiedSession(
                session_id=row["Session_ID"], region=row["Session_Region"],
                district=row["Session_District"], subject=row["Session_Subject"],
                trainer_ids=sorted(trainer_ids),
                start_date=date.fromisoformat(row["Start_Date"]) if row["Start_Date"] else None,
                end_date=date.fromisoformat(row["End_Date"]) if row["End_Date"] else None,
            )
            link = ParticipantLink(
                source_record_id=row["Source_Record_ID"],
                participant_id=row["Participant_ID"], session_id=session.session_id,
            )
        except ValidationError:
            raise HTTPException(422, f"Check participant, session, location, subject and trainer fields on Excel row {number}.") from None
        except ValueError:
            raise HTTPException(422, f"Use YYYY-MM-DD for dates on Excel row {number}.") from None
        if sessions.setdefault(session.session_id, session) != session:
            raise HTTPException(422, f"Conflicting session details on Excel row {number}.")
        links.append(link)
    if not links:
        raise HTTPException(422, "Enter at least one confirmed session assignment.")
    return int(batch), VerifiedMapping(sessions=list(sessions.values()), links=links)


def process_register(conn, rows, numbers, apply):
    batch_id, mapping = parse_register(rows, numbers)
    family = lookup_family(conn, batch_id)
    try:
        pending = link_read_sessions(conn, batch_id, mapping, apply=apply, family=family)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    count = len(mapping.links)
    return {
        "batch_id": batch_id,
        "dataset_family": family,
        "total_records": count,
        "valid_records": count,
        "invalid_records": 0,
        "unlinked_records": 0 if apply else pending,
        "errors": 0,
        "warnings": 0,
        "ready_for_import": pending > 0 and not apply,
        "applied": apply,
        "new_links": pending,
        "already_linked": count - pending,
        "message": (
            f"Linked {pending} records. {count - pending} already linked."
            if apply else f"{pending} new links ready. {count - pending} already linked."
        ),
    }
