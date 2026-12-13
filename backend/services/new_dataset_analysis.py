
import pandas as pd

from fastapi import HTTPException
from sqlalchemy import select

from database.database import engine

from services.neon_analytics import (
    load_staged_feedback,
    load_neon_trainer_names,
)

from services.trainer_repository import (
    trainer_profiles_query,
    serialize,
    trainer_summary,
    list_trainers,
    get_trainer,
)


# =========================================================
# TRAINER DATA — NEON POSTGRESQL
# =========================================================

def load_trainers() -> pd.DataFrame:

    profiles = trainer_profiles_query()

    with engine.connect() as conn:
        rows = conn.execute(
            select(profiles)
        ).mappings().all()

    return pd.DataFrame.from_records(
        [serialize(row) for row in rows],
        columns=list(profiles.c.keys()),
    )


# =========================================================
# PARTICIPANT FEEDBACK — NEON POSTGRESQL STAGING
# =========================================================

def load_feedback() -> pd.DataFrame:

    df = load_staged_feedback().copy()

    df["Rating_Out_of_5"] = pd.to_numeric(
        df["Rating_Out_of_5"],
        errors="coerce"
    )

    df["Training_Date"] = pd.to_datetime(
        df["Training_Date"],
        format="%Y-%m-%d",
        errors="coerce"
    )

    for column in [
        "Feedback_ID",
        "Participant_ID",
        "Session_ID",
        "Trainer_Name",
        "Subject",
        "Region",
        "District",
        "Delivery_Mode",
        "Participant_Feedback",
        "Language",
        "Sentiment_Label",
    ]:
        df[column] = (
            df[column]
            .astype("string")
            .str.strip()
        )

    return df


# =========================================================
# SERIALIZATION HELPER
# =========================================================

def _records(df: pd.DataFrame) -> list[dict]:

    clean = df.astype(object).where(
        pd.notna(df),
        None
    )

    return clean.to_dict(orient="records")


# =========================================================
# PARTICIPANT FEEDBACK SUMMARY
# =========================================================

def participant_feedback_summary() -> dict:

    df = load_feedback()

    ratings = df["Rating_Out_of_5"].dropna()

    ratings = ratings[
        (ratings >= 1) & (ratings <= 5)
    ]

    sentiment = (
        df["Sentiment_Label"]
        .fillna("Unknown")
        .astype(str)
        .str.strip()
        .str.title()
    )

    sentiment_counts = sentiment.value_counts()

    return {
        "total_feedback_records": int(len(df)),

        "unique_participants": int(
            df["Participant_ID"].nunique()
        ),

        "unique_sessions": int(
            df["Session_ID"].nunique()
        ),

        "unique_trainer_names": int(
            df["Trainer_Name"].nunique()
        ),

        "average_rating_out_of_5": (
            round(float(ratings.mean()), 2)
            if len(ratings)
            else None
        ),

        "valid_rating_count": int(len(ratings)),

        "sentiment_counts": {
            str(label): int(count)
            for label, count in sentiment_counts.items()
        },

        "sentiment_percentages": {
            str(label): round(
                float(count / len(df) * 100), 2
            )
            for label, count in sentiment_counts.items()
        } if len(df) else {},

        "data_note": (
            "Sentiment labels are taken from the supplied dataset. "
            "Participant and session counts refer to source identifiers; "
            "trainer and session relationships are not verified."
        ),
    }


# =========================================================
# FEEDBACK BREAKDOWN
# =========================================================

def feedback_breakdown(
    group_by: str = "District"
) -> dict:

    allowed = {
        "District",
        "Subject",
        "Region",
        "Delivery_Mode",
        "Language",
        "Sentiment_Label",
    }

    if group_by not in allowed:

        raise HTTPException(
            status_code=400,
            detail={
                "allowed_values": sorted(allowed)
            },
        )

    df = load_feedback()

    grouped = (
        df.groupby(group_by, dropna=False)
        .agg(
            feedback_count=(
                "Feedback_ID",
                "count"
            ),

            average_rating=(
                "Rating_Out_of_5",
                "mean"
            ),

            unique_participants=(
                "Participant_ID",
                "nunique"
            ),
        )
        .reset_index()
    )

    grouped["average_rating"] = (
        grouped["average_rating"].round(2)
    )

    grouped[group_by] = (
        grouped[group_by]
        .astype(object)
        .where(
            pd.notna(grouped[group_by]),
            "Unknown"
        )
    )

    grouped = grouped.sort_values(
        "feedback_count",
        ascending=False
    )

    return {
        "group_by": group_by,
        "total_groups": int(len(grouped)),
        "results": _records(grouped),
    }


# =========================================================
# TRAINER IDENTITY AUDIT
# =========================================================

def trainer_name_audit() -> dict:

    trainers = load_neon_trainer_names()

    feedback = load_feedback()

    def normalize(series: pd.Series) -> set[str]:

        return set(
            series
            .dropna()
            .astype(str)
            .str.strip()
            .str.casefold()
        )

    master_names = normalize(
        trainers["Trainer_Name"]
    )

    feedback_names = normalize(
        feedback["Trainer_Name"]
    )

    matched = sorted(
        master_names & feedback_names
    )

    return {
        "comparison_method": (
            "Exact match after trimming spaces "
            "and ignoring case"
        ),

        "matched_unique_names": len(matched),

        "master_only_unique_names": len(
            master_names - feedback_names
        ),

        "feedback_only_unique_names": len(
            feedback_names - master_names
        ),

        "matched_names": matched,

        "warning": (
            "Do not assign feedback to trainer profiles "
            "without verifying trainer identity."
        ),
    }
