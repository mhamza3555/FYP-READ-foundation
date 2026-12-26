
import pandas as pd

from fastapi import HTTPException
from sqlalchemy import select

from database.database import engine
from database import models as m


# =========================================================
# LOAD VALIDATED DATA FROM NEON
# =========================================================

def load_staged_dataset(family):

    b = m.import_batches
    s = m.staged_records

    with engine.connect() as conn:

        batch_ids = conn.execute(
            select(b.c.batch_id)
            .where(
                b.c.dataset_family == family,
                b.c.status.in_([
                    "validated",
                    "imported",
                ]),
            )
            .order_by(b.c.batch_id)
        ).scalars().all()

        if not batch_ids:

            raise HTTPException(
                status_code=503,
                detail=f"No validated batch for {family}.",
            )

        # Retain the original CSV baseline in aggregate reports. New Excel
        # records enter reports only after identity review, even on a fresh DB.
        eligible = s.c.status.in_(["valid", "unlinked", "imported"])
        # Unverified workbook uploads can include converted simulation records.
        # Keep them out of operational feedback reports until identity review.
        if family == "participant_feedback":
            eligible = eligible & (
                (s.c.status == "imported") |
                (s.c.batch_id.in_(select(b.c.batch_id).where(
                    b.c.batch_id == batch_ids[0],
                    b.c.source_filename == "Participant_Training_Feedback_Dataset.csv",
                )))
            )
        if family == "read_foundation":
            eligible = eligible & (
                (s.c.status == "imported") |
                (s.c.batch_id.in_(select(b.c.batch_id).where(
                    b.c.batch_id == batch_ids[0],
                    b.c.source_filename == "read_foundation_master.csv",
                )))
            )

        rows = conn.execute(
            select(
                s.c.batch_id,
                s.c.source_record_id,
                s.c.payload,
            )
            .where(
                s.c.batch_id.in_(batch_ids),
                eligible,
            )
            .order_by(
                s.c.batch_id,
                s.c.source_row_number,
            )
        ).all()

    if not rows:

        raise HTTPException(
            status_code=503,
            detail=f"No usable records for {family}.",
        )

    payloads = []
    seen = set()

    for batch_id, source_id, payload in rows:
        if family == "read_foundation":
            payload = {**payload, "_batch": batch_id, "_reference": f"#{batch_id} · {source_id}"}

        if family == "participant_feedback":

            key = (
                str(source_id).strip().casefold()
                if source_id else ""
            )

            if not key or key in seen:

                raise HTTPException(
                    status_code=409,
                    detail=(
                        "Missing or duplicate feedback ID. "
                        "Import review required."
                    ),
                )

            seen.add(key)

        payloads.append(payload)

    return pd.DataFrame.from_records(payloads)


# =========================================================
# READ FOUNDATION ANALYTICS
# =========================================================

def load_read_foundation():

    df = load_staged_dataset("read_foundation")

    numeric_columns = [
        "Pre Assessment Score (Obtained Marks)",
        "Post Assessment Score (Obtained Marks)",
        "Max Possible Score (Total Marks)",
    ]

    for column in numeric_columns:

        df[column] = pd.to_numeric(
            df[column],
            errors="raise",
        )

    return df


# =========================================================
# PARTICIPANT FEEDBACK
# =========================================================

def load_staged_feedback():

    df = load_staged_dataset(
        "participant_feedback"
    )

    df["Training_Date"] = df["normalized_date"]

    return df


# =========================================================
# TRAINER IDENTITY AUDIT
# =========================================================

def load_neon_trainer_names():

    with engine.connect() as conn:

        names = conn.execute(
            select(m.trainers.c.trainer_name)
        ).scalars().all()

    return pd.DataFrame({
        "Trainer_Name": names
    })
