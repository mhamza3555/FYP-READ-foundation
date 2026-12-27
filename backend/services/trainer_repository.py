
from decimal import Decimal

from sqlalchemy import select, func, or_, and_

from database.database import engine
from database import models as m


# =========================================================
# TRAINER PROFILE QUERY
# =========================================================

from services.ajk import profiles_query as trainer_profiles_query
from services.display_ids import display_ids

# SERIALIZATION
# =========================================================

def serialize(row):

    return {
        key: float(value)
        if isinstance(value, Decimal)
        else value
        for key, value in row.items()
    }


# =========================================================
# TRAINER SUMMARY
# =========================================================

def trainer_summary():

    p = trainer_profiles_query()

    query = select(
        func.count().label("total_records"),

        func.count(
            func.distinct(p.c.Trainer_ID)
        ).label("unique_trainer_ids"),

        func.count(
            func.distinct(p.c.Region)
        ).label("regions"),

        func.count(
            func.distinct(p.c.District)
        ).label("districts"),

        func.avg(
            p.c.Years_of_Experience
        ).label("average_experience_years"),

        func.avg(
            p.c.Training_Sessions_Delivered
        ).label("average_sessions_delivered"),

        func.avg(
            p.c.Average_Pre_Post_Gain_Percentage_Points
        ).label("average_learning_gain"),

        func.avg(
            p.c.Average_Attendance_Rate_Percent
        ).label("average_attendance_rate"),

        func.avg(
            p.c.Average_Feedback_Rating_Out_of_5
        ).label("average_feedback_rating"),

    ).select_from(p)

    with engine.connect() as conn:
        result = serialize(
            conn.execute(query).mappings().one()
        )

    for key in result:

        if key.startswith("average_") and result[key] is not None:
            result[key] = round(float(result[key]), 2)

    result["duplicate_trainer_ids"] = (
        result["total_records"]
        - result["unique_trainer_ids"]
    )

    result["data_note"] = (
        "Historical metrics from the supplied trainer dataset; "
        "not independently verified."
    )

    return result


# =========================================================
# LIST AND FILTER TRAINERS
# =========================================================

def list_trainers(
    search=None,
    region=None,
    district=None,
    specialization=None,
    limit=100,
    offset=0
):

    p = trainer_profiles_query()
    conditions = []

    if search and search.strip():

        term = search.strip().lower()

        columns = [
            p.c.Trainer_ID,
            p.c.Trainer_Name,
            p.c.Primary_Specialization,
            p.c.Secondary_Specialization,
            p.c.Highest_Qualification,
            p.c.Region,
            p.c.District,
        ]

        conditions.append(
            or_(
                *(
                    func.lower(col).contains(
                        term, autoescape=True
                    )
                    for col in columns
                )
            )
        )

    if region and region.strip():

        conditions.append(
            func.lower(p.c.Region)
            == region.strip().lower()
        )

    if district and district.strip():

        conditions.append(
            func.lower(p.c.District)
            == district.strip().lower()
        )

    if specialization and specialization.strip():

        term = specialization.strip().lower()

        conditions.append(
            or_(
                func.lower(
                    p.c.Primary_Specialization
                ).contains(term, autoescape=True),

                func.lower(
                    p.c.Secondary_Specialization
                ).contains(term, autoescape=True)
            )
        )

    query = (
        select(p)
        .where(*conditions)
        .order_by(
            p.c.Trainer_Name,
            p.c.Trainer_ID
        )
        .limit(limit)
        .offset(offset)
    )

    with engine.connect() as conn:

        total = conn.execute(
            select(func.count())
            .select_from(p)
            .where(*conditions)
        ).scalar_one()

        records = [
            serialize(row)
            for row in conn.execute(query).mappings()
        ]

    codes = display_ids()["TR"]
    for record in records:
        record["display_id"] = codes[record["Trainer_ID"]]
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "trainers": records
    }


# =========================================================
# INDIVIDUAL TRAINER PROFILE
# =========================================================

def get_trainer(trainer_id):
    codes = display_ids()["TR"]
    trainer_id = next((k for k, v in codes.items() if v == trainer_id.strip().upper()), trainer_id)

    p = trainer_profiles_query()

    query = (
        select(p)
        .where(
            func.lower(p.c.Trainer_ID)
            == trainer_id.strip().lower()
        )
        .limit(2)
    )

    with engine.connect() as conn:

        rows = conn.execute(query).mappings().all()

    if len(rows) > 1:

        from fastapi import HTTPException

        raise HTTPException(
            status_code=409,
            detail="Duplicate trainer IDs detected."
        )

    if not rows:
        return None
    record = serialize(rows[0])
    record["display_id"] = codes[record["Trainer_ID"]]
    return record
