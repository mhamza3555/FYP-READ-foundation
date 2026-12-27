
from fastapi import FastAPI, HTTPException, Query, Depends
from services.auth_service import ALLOWED_ORIGINS, require_user
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from services.ajk_excel import router as excel_router
from services.ajk import router as ajk_router, load_read_foundation
from fastapi.middleware.gzip import GZipMiddleware
from services.auth_service import router as auth_router
from database.database import engine

from services.trainer_matches import router as matches_router
from services.dashboard import router as dashboard_router
from services.learning_gain import router as learning_gain_router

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
        "participant feedback, trainer profiles and recommendations."
    ),
    version="1.3.0",
)
app.add_middleware(GZipMiddleware, minimum_size=4096, compresslevel=2)
app.include_router(ajk_router)
app.include_router(excel_router)
app.include_router(learning_gain_router)
app.include_router(matches_router)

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
# READ FOUNDATION LEARNING ANALYTICS
# DATA SOURCE: AJK SIMULATION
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
# DATA SOURCE: AJK SIMULATION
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
# TRAINER PROFILES API
# DATA SOURCE: AJK SIMULATION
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
# ADMINISTRATOR USER MANAGEMENT
# =========================================================

from services.user_management import router as user_management_router

app.include_router(user_management_router)
