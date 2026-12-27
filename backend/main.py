
from fastapi import FastAPI, HTTPException, Query, Depends
from services.auth_service import ALLOWED_ORIGINS, require_user
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from services.upload_service import router as upload_router
from services.bulk_import import router as simulation_router
from services.simulation import router as reporting_router
from services.auth_service import router as auth_router
from database.database import engine

from services.neon_analytics import load_read_foundation
from services.dashboard import router as dashboard_router
from services.learning_gain import router as learning_gain_router

from services.aggregation import (
    load_dataset,
    calculate_learning_gain,
    learning_gain_summary,
    teaching_method_summary,
    school_setting_summary,
    feedback_summary as read_foundation_feedback_summary,
)

from services.employee_analysis import (
    load_employee_dataset,
    employee_summary,
    department_performance,
    training_performance,
    training_satisfaction,
)

from services.hr_analysis import (
    load_hr_dataset,
    hr_summary,
    department_attrition,
)

from services.sentiment_analysis import analyze_feedback_comments
from services.feedback_themes import analyze_feedback_themes

from services.new_dataset_analysis import (
    participant_feedback_summary,
    feedback_breakdown,
    trainer_name_audit,
)

from services.trainer_repository import (
    trainer_summary,
    list_trainers,
    get_trainer,
)


# =========================================================
# FASTAPI APPLICATION
# =========================================================

app = FastAPI(
    title="AI Training Analytics System Backend",
    description=(
        "Backend API for READ Foundation training analytics, "
        "participant feedback, trainer profiles, employee analytics, "
        "and HR analytics."
    ),
    version="1.3.0",
)
app.include_router(upload_router)
app.include_router(simulation_router)
app.include_router(reporting_router)
app.include_router(learning_gain_router)
app.include_router(dashboard_router)
app.include_router(auth_router)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # Validation diagnostics can contain the submitted password or entire body.
    if request.url.path.startswith(("/api/auth/", "/api/admin/users")):
        return JSONResponse(
            status_code=422,
            content={"detail": "Invalid account request. Check the submitted fields."},
        )
    return await request_validation_exception_handler(request, exc)


# =========================================================
# CORS CONFIGURATION
# =========================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(ALLOWED_ORIGINS),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Content-Type"],
)


# =========================================================
# DATASET PATHS
# =========================================================

# Separate educational dataset retained for testing.
TEST_DATASET_PATH = "data/test_scores.csv"

# READ Foundation data is now retrieved from Neon PostgreSQL.


# =========================================================
# ROOT ENDPOINT
# =========================================================

@app.get("/")
def root():
    return {
        "message": "AI Training Analytics System Backend is running"
    }


# =========================================================
# DATABASE HEALTH CHECK
# =========================================================

@app.get("/health")
def health_check():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return {
            "status": "healthy",
            "database": "connected",
        }

    except Exception:
        return {
            "status": "unhealthy",
            "database": "disconnected",
            "error": "Database connection failed.",
        }


# =========================================================
# TRAINING / STUDENT ANALYTICS
# SEPARATE EDUCATIONAL DATASET
# =========================================================

def optional_csv(loader, *args, allow_empty=False):
    """Keep absent supplemental files separate from READ and simulation results."""
    try:
        return loader(*args)
    except FileNotFoundError as exc:
        if allow_empty:
            return None
        raise HTTPException(503, "Optional CSV dataset is not installed.") from exc


@app.get("/api/analytics/learning-gain", dependencies=[Depends(require_user)])
def get_learning_gain():
    df = optional_csv(load_dataset, TEST_DATASET_PATH)
    df = calculate_learning_gain(df)
    return learning_gain_summary(df)


@app.get("/api/analytics/teaching-methods", dependencies=[Depends(require_user)])
def get_teaching_methods():
    df = optional_csv(load_dataset, TEST_DATASET_PATH, allow_empty=True)
    if df is None:
        return []
    df = calculate_learning_gain(df)
    summary = teaching_method_summary(df)
    return summary.to_dict(orient="records")


@app.get("/api/analytics/school-settings", dependencies=[Depends(require_user)])
def get_school_settings():
    df = optional_csv(load_dataset, TEST_DATASET_PATH, allow_empty=True)
    if df is None:
        return []
    df = calculate_learning_gain(df)
    summary = school_setting_summary(df)
    return summary.to_dict(orient="records")


# =========================================================
# READ FOUNDATION LEARNING ANALYTICS
# DATA SOURCE: NEON POSTGRESQL
# =========================================================

@app.get("/api/read-foundation/learning-gain", dependencies=[Depends(require_user)])
def get_read_foundation_learning_gain():

    df = load_read_foundation()

    pretest_column = "Pre Assessment Score (Obtained Marks)"
    posttest_column = "Post Assessment Score (Obtained Marks)"

    df["learning_gain"] = (
        df[posttest_column] - df[pretest_column]
    )

    return {
        "total_participants": int(len(df)),

        "average_pretest": round(
            float(df[pretest_column].mean()), 2
        ),

        "average_posttest": round(
            float(df[posttest_column].mean()), 2
        ),

        "average_learning_gain": round(
            float(df["learning_gain"].mean()), 2
        ),

        "highest_learning_gain": round(
            float(df["learning_gain"].max()), 2
        ),

        "lowest_learning_gain": round(
            float(df["learning_gain"].min()), 2
        ),

        "participants_improved": int(
            (df["learning_gain"] > 0).sum()
        ),

        "participants_unchanged": int(
            (df["learning_gain"] == 0).sum()
        ),

        "participants_decreased": int(
            (df["learning_gain"] < 0).sum()
        ),
    }


# =========================================================
# READ FOUNDATION DISTRICT ANALYTICS
# DATA SOURCE: NEON POSTGRESQL
# =========================================================

@app.get("/api/read-foundation/districts", dependencies=[Depends(require_user)])
def get_read_foundation_districts():

    df = load_read_foundation()

    pretest_column = "Pre Assessment Score (Obtained Marks)"
    posttest_column = "Post Assessment Score (Obtained Marks)"

    df["learning_gain"] = (
        df[posttest_column] - df[pretest_column]
    )

    summary = (
        df.groupby("District")
        .agg(
            participant_count=("District", "size"),
            average_pretest=(pretest_column, "mean"),
            average_posttest=(posttest_column, "mean"),
            average_learning_gain=("learning_gain", "mean"),
        )
        .round(2)
        .reset_index()
    )

    summary.columns = [
        "district",
        "participant_count",
        "average_pretest",
        "average_posttest",
        "average_learning_gain",
    ]

    return summary.to_dict(orient="records")


# =========================================================
# READ FOUNDATION ATTENDANCE ANALYTICS
# DATA SOURCE: NEON POSTGRESQL
# =========================================================

@app.get("/api/read-foundation/attendance", dependencies=[Depends(require_user)])
def get_read_foundation_attendance():

    df = load_read_foundation()

    attendance_columns = [
        "Day 1 Attendance",
        "Day 2 Attendance",
        "Day 3 Attendance",
    ]

    attendance = df[attendance_columns].apply(
        lambda column: (
            column.astype("string").str.strip().str.lower()
        )
    )

    total_entries = int(attendance.size)

    present = int(
        (attendance == "present").sum().sum()
    )

    late = int(
        (attendance == "late").sum().sum()
    )

    absent = int(
        (attendance == "absent").sum().sum()
    )

    leave = int(
        (attendance == "leave").sum().sum()
    )

    present_only_rate = (
        round(present / total_entries * 100, 2)
        if total_entries else 0
    )

    present_or_late_rate = (
        round((present + late) / total_entries * 100, 2)
        if total_entries else 0
    )

    return {
        "participants": int(len(df)),
        "training_days": len(attendance_columns),
        "total_attendance_entries": total_entries,
        "present": present,
        "late": late,
        "absent": absent,
        "leave": leave,
        "present_only_rate_percent": present_only_rate,
        "present_or_late_rate_percent": present_or_late_rate,
    }


# =========================================================
# READ FOUNDATION FEEDBACK RATINGS
# DATA SOURCE: NEON POSTGRESQL
# =========================================================

@app.get("/api/read-foundation/feedback", dependencies=[Depends(require_user)])
def get_read_foundation_feedback():

    df = load_read_foundation()

    return read_foundation_feedback_summary(df)


# =========================================================
# READ FOUNDATION SENTIMENT ANALYSIS
# DATA SOURCE: NEON POSTGRESQL
# =========================================================

@app.get("/api/read-foundation/feedback/sentiment", dependencies=[Depends(require_user)])
def get_read_foundation_feedback_sentiment():

    df = load_read_foundation()

    comment_column = "Comment"

    if comment_column not in df.columns:

        return {
            "method": "VADER sentiment analysis",
            "error": "The dataset does not contain a Comment column.",
            "total_comments_analyzed": 0,
            "positive_count": 0,
            "neutral_count": 0,
            "negative_count": 0,
            "positive_percentage": 0.0,
            "neutral_percentage": 0.0,
            "negative_percentage": 0.0,
            "comments": [],
        }

    return analyze_feedback_comments(
        df[comment_column].tolist()
    )


# =========================================================
# READ FOUNDATION FEEDBACK THEME ANALYSIS
# DATA SOURCE: NEON POSTGRESQL
# =========================================================

@app.get("/api/read-foundation/feedback/themes", dependencies=[Depends(require_user)])
def get_read_foundation_feedback_themes():

    df = load_read_foundation()

    comment_column = "Comment"

    if comment_column not in df.columns:

        return {
            "method": "Keyword-based theme extraction",
            "error": "The dataset does not contain a Comment column.",
            "total_comments_analyzed": 0,
            "comments_with_themes": 0,
            "comments_without_themes": 0,
            "theme_count": 0,
            "theme_summaries": [],
            "comments": [],
        }

    return analyze_feedback_themes(
        df[comment_column].tolist()
    )


# =========================================================
# TRAINER PROFILES API
# DATA SOURCE: NEON POSTGRESQL
# =========================================================

@app.get("/api/trainers/summary", dependencies=[Depends(require_user)])
def get_trainers_summary():

    return trainer_summary()


@app.get("/api/trainers", dependencies=[Depends(require_user)])
def get_trainers(
    search: str | None = Query(default=None),
    region: str | None = Query(default=None),
    district: str | None = Query(default=None),
    specialization: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):

    return list_trainers(
        search=search,
        region=region,
        district=district,
        specialization=specialization,
        limit=limit,
        offset=offset,
    )


@app.get("/api/trainers/{trainer_id}", dependencies=[Depends(require_user)])
def get_trainer_details(trainer_id: str):

    trainer = get_trainer(trainer_id)

    if trainer is None:

        raise HTTPException(
            status_code=404,
            detail="Trainer ID not found.",
        )

    return trainer


# =========================================================
# PARTICIPANT FEEDBACK API
# =========================================================

@app.get("/api/participant-feedback/summary", dependencies=[Depends(require_user)])
def get_participant_feedback_summary():

    return participant_feedback_summary()


@app.get("/api/participant-feedback/breakdown", dependencies=[Depends(require_user)])
def get_participant_feedback_breakdown(
    group_by: str = Query(default="District"),
):

    return feedback_breakdown(group_by=group_by)


@app.get("/api/participant-feedback/trainer-name-audit", dependencies=[Depends(require_user)])
def get_trainer_name_audit():

    return trainer_name_audit()


# =========================================================
# EMPLOYEE ANALYTICS
# SEPARATE HR DATASET
# =========================================================

@app.get("/api/employee/summary", dependencies=[Depends(require_user)])
def get_employee_summary():

    df = optional_csv(load_employee_dataset)

    return employee_summary(df)


@app.get("/api/employee/departments", dependencies=[Depends(require_user)])
def get_department_performance():

    df = optional_csv(load_employee_dataset)

    summary = department_performance(df)

    return summary.to_dict(orient="records")


@app.get("/api/employee/training-performance", dependencies=[Depends(require_user)])
def get_training_performance():

    df = optional_csv(load_employee_dataset)

    summary = training_performance(df)

    return summary.to_dict(orient="records")


@app.get("/api/employee/training-satisfaction", dependencies=[Depends(require_user)])
def get_training_satisfaction():

    df = optional_csv(load_employee_dataset)

    summary = training_satisfaction(df)

    return summary.to_dict(orient="records")


# =========================================================
# HR / ATTRITION ANALYTICS
# SEPARATE HR DATASET
# =========================================================

@app.get("/api/hr/summary", dependencies=[Depends(require_user)])
def get_hr_summary():

    df = optional_csv(load_hr_dataset)

    return hr_summary(df)


@app.get("/api/hr/department-attrition", dependencies=[Depends(require_user)])
def get_department_attrition():

    df = optional_csv(load_hr_dataset)

    summary = department_attrition(df)

    return summary.to_dict(orient="records")


# =========================================================
# SYNTHETIC SENTIMENT TEST
# =========================================================

@app.get("/api/read-foundation/feedback/sentiment/test", dependencies=[Depends(require_user)])
def test_feedback_sentiment():

    test_comments = [
        (
            "The teaching methods were terrible and "
            "the examples were confusing."
        ),
        (
            "The rushed pace was frustrating and "
            "the training duration was too short."
        ),
        (
            "The teaching materials were poor and "
            "the resources were useless."
        ),
        (
            "The training content was irrelevant "
            "and disappointing."
        ),
        (
            "The trainer explained clearly and "
            "the activities were excellent."
        ),
        (
            "The session covered teaching methods "
            "and classroom resources."
        ),
        (
            "The examples were helpful, but "
            "the rushed pace was frustrating."
        ),
    ]

    results = analyze_feedback_comments(test_comments)

    return {
        "data_source": "Synthetic test comments only",
        **results,
    }


# =========================================================
# ADMINISTRATOR USER MANAGEMENT
# =========================================================

from services.user_management import router as user_management_router

app.include_router(user_management_router)
