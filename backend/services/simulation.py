"""Read-only reporting over the imported synthetic package."""
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from database.database import engine
from services.auth_service import require_user

router = APIRouter(prefix="/api/simulation", dependencies=[Depends(require_user)])


@router.get("/overview")
def overview(response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    try:
        with engine.connect() as conn:
            # The workshop importer uses a different layout in the same schema.
            if not conn.scalar(text("SELECT to_regclass('simulation.trainer_metrics')")):
                raise HTTPException(503, "Training demo package is not installed.")

            def rows(sql):
                return [dict(row) for row in conn.execute(text(sql)).mappings()]

            trainers = rows("""
                SELECT t.trainer_id AS id, t.trainer_name AS name,
                       t.years_experience AS years, t.certification_level AS certification,
                       t.specializations, t.employment_status AS employment,
                       m.performance_band AS band, m.avg_session_rating AS rating,
                       m.avg_learning_gain_pp AS gain, m.avg_attendance_rate_pct AS attendance,
                       (SELECT json_agg(json_build_object('name',subject_area,
                            'role',subject_role,'level',proficiency_level)
                            ORDER BY subject_role,subject_area)
                        FROM simulation.trainer_subjects x WHERE x.trainer_id=t.trainer_id) AS subjects
                FROM simulation.trainers t
                LEFT JOIN simulation.trainer_metrics m USING (trainer_id)
                ORDER BY t.trainer_name,t.trainer_id
            """)
            # Aggregate each source before joining so feedback cannot multiply attendance.
            sessions = rows("""
                WITH scores AS (
                    SELECT session_id, count(*) AS assessments,
                           sum(pre_test_score::numeric) AS pre,
                           sum(post_test_score::numeric) AS post
                    FROM simulation.assessments GROUP BY session_id
                ), roll AS (
                    SELECT session_id, count(*) AS registrations,
                           count(*) FILTER (WHERE attendance_status='Present') AS present
                    FROM simulation.attendance GROUP BY session_id
                ), comments AS (
                    SELECT session_id, count(*) AS feedback,
                           sum(feedback_rating::numeric) AS stars,
                           count(*) FILTER (WHERE sentiment_label='Positive') AS positive,
                           count(*) FILTER (WHERE sentiment_label='Negative') AS negative
                    FROM simulation.feedback GROUP BY session_id
                )
                SELECT session_id AS id, session_date AS date, trainer_id AS trainer,
                       topic, region, delivery_mode AS mode, session_status AS status,
                       duration_hours AS hours, education_level AS level,
                       assessments, pre, post, registrations, present,
                       feedback, stars, positive, negative
                FROM simulation.sessions
                LEFT JOIN scores USING (session_id)
                LEFT JOIN roll USING (session_id)
                LEFT JOIN comments USING (session_id)
                ORDER BY session_date DESC,session_id
            """)
            rankings = rows("""
                SELECT requested_topic AS topic, trainer_id AS trainer, rank::int AS rank,
                       recommendation_score AS score, explanation
                FROM simulation.recommendations ORDER BY requested_topic,rank::int
            """)
            participants = conn.scalar(text("SELECT count(*) FROM simulation.participants"))
            return dict(trainers=trainers, sessions=sessions, rankings=rankings,
                        participants=participants)
    except ProgrammingError as exc:
        if getattr(exc.orig, "sqlstate", None) in {"42P01", "3F000"}:
            raise HTTPException(503, "Simulation dataset unavailable.") from exc
        raise


@router.get("/sessions/{session_id}")
def session_records(session_id: str, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    with engine.connect() as conn:
        if not conn.scalar(text("SELECT to_regclass('simulation.participation')")):
            raise HTTPException(503, "Training demo package is not installed.")
        result = conn.execute(text("""
            SELECT p.participant_id AS id, p.subject_area AS subject,
                   a.attendance_status AS status, s.pre_test_score AS pre,
                   s.post_test_score AS post, f.feedback_rating AS rating,
                   f.sentiment_label AS sentiment, f.feedback_text AS comment
            FROM simulation.participation e
            JOIN simulation.participants p USING (participant_id)
            LEFT JOIN simulation.attendance a USING (session_id,participant_id)
            LEFT JOIN simulation.assessments s USING (session_id,participant_id)
            LEFT JOIN simulation.feedback f USING (session_id,participant_id)
            WHERE e.session_id=:sid ORDER BY p.participant_id
        """), {"sid": session_id})
        return [dict(row) for row in result.mappings()]
