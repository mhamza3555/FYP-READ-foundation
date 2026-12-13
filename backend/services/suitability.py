"""Screen validated rows for modeling separately from safe database storage."""

from collections import Counter
from itertools import groupby
from math import isfinite

from sqlalchemy import select

from database import models as m
from import_data import MAX, POST, PRE


# Initial screening rules. A passing screen still needs model-specific evaluation.
MIN_ROWS = 30
MIN_CLASS_SHARE = 0.10
MIN_FEATURES = 2
FEATURES = {
    "trainer_master": ("Years_of_Experience", "Primary_Specialization", "District",
                       "Training_Sessions_Delivered"),
    "read_foundation": (PRE, "District", "Subject", "Day 1 Attendance",
                        "Day 2 Attendance", "Day 3 Attendance"),
    "participant_feedback": ("Participant_Feedback", "Subject", "District", "Delivery_Mode"),
}
TARGETS = {
    "trainer_master": "Average_Feedback_Rating_Out_of_5",
    "read_foundation": "Learning gain (post minus pre)",
    "participant_feedback": "Sentiment_Label",
}
SENTIMENT = {"positive": "Positive", "negative": "Negative", "neutral": "Neutral",
             "neutral/mixed": "Neutral"}


def outcome(family, row):
    if family == "participant_feedback":
        return SENTIMENT.get(str(row.get("Sentiment_Label", "")).strip().casefold())
    try:
        if family == "read_foundation":
            pre, post, maximum = (float(row[key]) for key in (PRE, POST, MAX))
            if maximum > 0 and 0 <= pre <= maximum and 0 <= post <= maximum:
                return round(post - pre, 6)
        else:
            score = float(row[TARGETS[family]])
            if isfinite(score) and 1 <= score <= 5:
                return score
    except (ValueError, KeyError, TypeError):
        pass
    return None


def screen(family, records):
    reasons = []
    features = FEATURES[family]
    values = {key: set() for key in features}
    targets = Counter()
    missing = Counter()
    invalid = unlinked = complete = 0
    for record in records:
        if record["status"] in {"invalid", "pending"}:
            invalid += 1
            continue
        if family != "trainer_master" and (
            record["status"] != "imported" or not record["payload"].get("verified_link")
        ):
            unlinked += 1
        row = record["payload"]
        target = outcome(family, row)
        absent = [key for key in features if row.get(key) is None or not str(row[key]).strip()]
        if target is None:
            absent.append(TARGETS[family])
        if absent:
            missing.update(absent)
            continue
        complete += 1
        targets[target] += 1
        for key in features:
            values[key].add(str(row[key]).strip().casefold())

    varying = [key for key in features if len(values[key]) > 1]
    if invalid:
        reasons.append(f"Correct {invalid} invalid or pending rows.")
    if missing:
        reasons.append("Resolve missing or unsupported values in " + ", ".join(missing) + ".")
    if complete < MIN_ROWS:
        reasons.append(f"At least {MIN_ROWS} complete rows are required for this screen.")
    if len(varying) < MIN_FEATURES:
        reasons.append(f"At least {MIN_FEATURES} input features must vary.")
    if len(targets) < 2:
        reasons.append("The target needs at least two different values.")
    classes = {}
    if family == "participant_feedback":
        classes = {name: targets[name] for name in sorted(set(SENTIMENT.values()))}
        if complete and min(classes.values()) / complete < MIN_CLASS_SHARE:
            reasons.append("Each sentiment class needs at least 10% of complete rows.")
    if unlinked:
        reasons.append(f"Confirm {unlinked} session links before trainer-level modeling.")
    return {
        "ready_for_training": not reasons,
        "target": TARGETS[family],
        "complete_rows": complete,
        "total_rows": len(records),
        "unlinked": unlinked,
        "invalid": invalid,
        "features": list(features),
        "varying_features": varying,
        "target_values": len(targets),
        "class_counts": classes,
        "missing": dict(missing),
        "reasons": reasons,
    }


def prepare_training_batch(conn, batch_id):
    """Return only screened features and outcomes for downstream model code."""
    b, s = m.import_batches, m.staged_records
    family = conn.scalar(select(b.c.dataset_family).where(
        b.c.batch_id == batch_id, b.c.status.in_(["validated", "imported"])
    ))
    if family not in FEATURES:
        raise ValueError("Select an existing validated dataset batch.")
    records = conn.execute(
        select(s.c.status, s.c.payload)
        .where(s.c.batch_id == batch_id)
        .order_by(s.c.source_row_number)
    ).mappings().all()
    report = screen(family, records)
    if not report["ready_for_training"]:
        raise ValueError(" ".join(report["reasons"]))
    return [
        {
            **{key: row["payload"][key] for key in FEATURES[family]},
            TARGETS[family]: outcome(family, row["payload"]),
        }
        for row in records
    ]


def batch_reports(conn):
    b, s = m.import_batches, m.staged_records
    query = (
        select(b.c.batch_id, b.c.dataset_family, b.c.source_filename, s.c.status, s.c.payload)
        .join(s, s.c.batch_id == b.c.batch_id)
        .where(b.c.status.in_(["validated", "imported"]), b.c.dataset_family.in_(list(FEATURES)))
        .order_by(b.c.batch_id.desc(), s.c.source_row_number)
    )
    reports = []
    for batch_id, group in groupby(conn.execute(query).mappings(), key=lambda row: row["batch_id"]):
        rows = list(group)
        family = rows[0]["dataset_family"]
        reports.append({
            "batch_id": batch_id,
            "family": family,
            "filename": rows[0]["source_filename"],
            **screen(family, rows),
        })
    return reports
