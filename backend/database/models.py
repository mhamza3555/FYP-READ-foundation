
from sqlalchemy import (
    Table,
    Column,
    Integer,
    String,
    Text,
    Date,
    DateTime,
    Numeric,
    JSON,
    ForeignKey,
    ForeignKeyConstraint,
    UniqueConstraint,
    CheckConstraint,
    func,
)

from sqlalchemy.dialects.postgresql import JSONB
from .database import Base


metadata = Base.metadata
json_type = JSON().with_variant(JSONB(), "postgresql")


# =========================================================
# HELPER FUNCTIONS
# =========================================================

def id_column(name):
    return Column(name, Integer, primary_key=True)


def batch_column():
    return Column(
        "source_batch_id",
        Integer,
        ForeignKey("import_batches.batch_id")
    )


# =========================================================
# 1. IMPORT BATCHES
# =========================================================

import_batches = Table(
    "import_batches",
    metadata,

    id_column("batch_id"),
    Column("source_filename", String(255), nullable=False),
    Column("dataset_family", String(100), nullable=False),
    Column("file_sha256", String(64), nullable=False),

    Column(
        "imported_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    ),

    Column(
        "status",
        String(20),
        nullable=False,
        server_default="staged"
    ),

    UniqueConstraint("dataset_family", "file_sha256"),

    CheckConstraint(
        "status IN ('staged','validated','imported','rejected')",
        name="ck_batch_status"
    )
)


# =========================================================
# 2. REGIONS
# =========================================================

regions = Table(
    "regions",
    metadata,

    id_column("region_id"),

    Column(
        "region_name",
        String(120),
        nullable=False,
        unique=True
    )
)


# =========================================================
# 3. DISTRICTS
# =========================================================

districts = Table(
    "districts",
    metadata,

    id_column("district_id"),

    Column(
        "region_id",
        Integer,
        ForeignKey("regions.region_id"),
        nullable=False
    ),

    Column("district_name", String(120), nullable=False),

    UniqueConstraint("region_id", "district_name")
)


# =========================================================
# 4. SUBJECTS
# =========================================================

subjects = Table(
    "subjects",
    metadata,

    id_column("subject_id"),

    Column(
        "subject_name",
        String(160),
        nullable=False,
        unique=True
    )
)


# =========================================================
# 5. TRAINERS
# =========================================================

trainers = Table(
    "trainers",
    metadata,

    Column("trainer_id", String(80), primary_key=True),
    Column("trainer_name", String(200), nullable=False),

    Column(
        "primary_subject_id",
        Integer,
        ForeignKey("subjects.subject_id")
    ),

    Column(
        "secondary_subject_id",
        Integer,
        ForeignKey("subjects.subject_id")
    ),

    Column(
        "district_id",
        Integer,
        ForeignKey("districts.district_id")
    ),

    Column("highest_qualification", String(200)),
    Column("years_experience", Numeric(6, 2)),

    batch_column(),

    CheckConstraint(
        "years_experience >= 0",
        name="ck_trainer_experience"
    )
)


# =========================================================
# 6. PARTICIPANTS
# =========================================================

participants = Table(
    "participants",
    metadata,

    Column("participant_id", String(80), primary_key=True),
    Column("participant_name", String(200)),

    Column(
        "district_id",
        Integer,
        ForeignKey("districts.district_id")
    ),

    Column("identity_token", String(128), unique=True),

    batch_column()
)


# =========================================================
# 7. TRAINING SESSIONS
# =========================================================

sessions = Table(
    "sessions",
    metadata,

    Column("session_id", String(80), primary_key=True),

    Column(
        "subject_id",
        Integer,
        ForeignKey("subjects.subject_id"),
        nullable=False
    ),

    Column(
        "district_id",
        Integer,
        ForeignKey("districts.district_id"),
        nullable=False
    ),

    Column("start_date", Date),
    Column("end_date", Date),

    batch_column(),

    CheckConstraint(
        "end_date >= start_date",
        name="ck_session_dates"
    )
)


# =========================================================
# 8. SESSION TRAINERS
# =========================================================

session_trainers = Table(
    "session_trainers",
    metadata,

    Column(
        "session_id",
        String(80),
        ForeignKey("sessions.session_id"),
        primary_key=True
    ),

    Column(
        "trainer_id",
        String(80),
        ForeignKey("trainers.trainer_id"),
        primary_key=True
    ),

    Column("role", String(80))
)


# =========================================================
# 9. ENROLLMENTS
# =========================================================

enrollments = Table(
    "enrollments",
    metadata,

    id_column("enrollment_id"),

    Column(
        "session_id",
        String(80),
        ForeignKey("sessions.session_id"),
        nullable=False
    ),

    Column(
        "participant_id",
        String(80),
        ForeignKey("participants.participant_id"),
        nullable=False
    ),

    UniqueConstraint("session_id", "participant_id"),
    UniqueConstraint("enrollment_id", "session_id")
)


# =========================================================
# 10. ATTENDANCE
# =========================================================

attendance = Table(
    "attendance",
    metadata,

    Column(
        "enrollment_id",
        Integer,
        ForeignKey("enrollments.enrollment_id"),
        primary_key=True
    ),

    Column(
        "day_number",
        Integer,
        primary_key=True
    ),

    Column("status", String(12), nullable=False),

    CheckConstraint(
        "day_number >= 1",
        name="ck_attendance_day"
    ),

    CheckConstraint(
        "status IN ('Present','Late','Absent','Leave')",
        name="ck_attendance_status"
    )
)


# =========================================================
# 11. ASSESSMENTS
# =========================================================

assessments = Table(
    "assessments",
    metadata,

    Column(
        "enrollment_id",
        Integer,
        ForeignKey("enrollments.enrollment_id"),
        primary_key=True
    ),

    Column("pre_score", Numeric(10, 2)),
    Column("post_score", Numeric(10, 2)),
    Column("max_score", Numeric(10, 2), nullable=False),

    batch_column(),

    CheckConstraint(
        "max_score > 0",
        name="ck_assessment_max"
    ),

    CheckConstraint(
        "pre_score >= 0 AND pre_score <= max_score",
        name="ck_assessment_pre"
    ),

    CheckConstraint(
        "post_score >= 0 AND post_score <= max_score",
        name="ck_assessment_post"
    )
)


# =========================================================
# 12. TRAINER OBSERVATIONS
# =========================================================

trainer_observations = Table(
    "trainer_observations",
    metadata,

    Column("observation_id", String(80), primary_key=True),
    Column("session_id", String(80), nullable=False),
    Column("trainer_id", String(80), nullable=False),

    Column("observed_on", Date),
    Column("criterion_scores", json_type),
    Column("overall_score", Numeric(10, 2)),
    Column("max_score", Numeric(10, 2)),

    batch_column(),

    ForeignKeyConstraint(
        ["session_id", "trainer_id"],
        [
            "session_trainers.session_id",
            "session_trainers.trainer_id"
        ]
    ),

    CheckConstraint(
        "max_score > 0",
        name="ck_observation_max"
    ),

    CheckConstraint(
        "overall_score IS NULL OR "
        "(max_score IS NOT NULL AND "
        "overall_score >= 0 AND overall_score <= max_score)",
        name="ck_observation_score"
    )
)


# =========================================================
# 13. PARTICIPANT FEEDBACK
# =========================================================

feedback = Table(
    "feedback",
    metadata,

    Column("feedback_id", String(80), primary_key=True),
    Column("enrollment_id", Integer, nullable=False),
    Column("session_id", String(80), nullable=False),
    Column("trainer_id", String(80)),

    Column("feedback_text", Text),
    Column("rating", Numeric(3, 2)),
    Column("language", String(80)),
    Column("source_sentiment_label", String(40)),
    Column("submitted_date", Date),

    batch_column(),

    ForeignKeyConstraint(
        ["enrollment_id", "session_id"],
        [
            "enrollments.enrollment_id",
            "enrollments.session_id"
        ]
    ),

    ForeignKeyConstraint(
        ["session_id", "trainer_id"],
        [
            "session_trainers.session_id",
            "session_trainers.trainer_id"
        ]
    ),

    CheckConstraint(
        "rating BETWEEN 1 AND 5",
        name="ck_feedback_rating"
    )
)


# =========================================================
# 14. FEEDBACK QUESTION RESPONSES
# =========================================================

feedback_question_responses = Table(
    "feedback_question_responses",
    metadata,

    Column(
        "feedback_id",
        String(80),
        ForeignKey("feedback.feedback_id"),
        primary_key=True
    ),

    Column(
        "question_code",
        String(100),
        primary_key=True
    ),

    Column("rating", Integer, nullable=False),

    CheckConstraint(
        "rating BETWEEN 1 AND 5",
        name="ck_question_rating"
    )
)


# =========================================================
# 15. TRAINER HISTORICAL METRICS
# =========================================================

trainer_historical_metrics = Table(
    "trainer_historical_metrics",
    metadata,

    id_column("metric_id"),

    Column(
        "trainer_id",
        String(80),
        ForeignKey("trainers.trainer_id"),
        nullable=False
    ),

    Column("sessions_delivered", Integer),
    Column("average_learning_gain_pp", Numeric(6, 2)),
    Column("average_attendance_pct", Numeric(5, 2)),
    Column("average_feedback_rating", Numeric(3, 2)),

    Column(
        "source_batch_id",
        Integer,
        ForeignKey("import_batches.batch_id"),
        nullable=False
    ),

    UniqueConstraint("trainer_id", "source_batch_id"),

    CheckConstraint(
        "sessions_delivered >= 0",
        name="ck_metric_sessions"
    ),

    CheckConstraint(
        "average_attendance_pct BETWEEN 0 AND 100",
        name="ck_metric_attendance"
    ),

    CheckConstraint(
        "average_feedback_rating BETWEEN 1 AND 5",
        name="ck_metric_rating"
    )
)


# =========================================================
# 16. STAGED RECORDS
# =========================================================

staged_records = Table(
    "staged_records",
    metadata,

    id_column("staged_id"),

    Column(
        "batch_id",
        Integer,
        ForeignKey("import_batches.batch_id"),
        nullable=False
    ),

    Column("source_row_number", Integer, nullable=False),
    Column("source_record_id", String(120)),
    Column("payload", json_type, nullable=False),

    Column(
        "status",
        String(20),
        nullable=False,
        server_default="pending"
    ),

    UniqueConstraint("batch_id", "source_row_number"),

    CheckConstraint(
        "source_row_number >= 1",
        name="ck_staging_row"
    ),

    CheckConstraint(
        "status IN "
        "('pending','valid','invalid','unlinked','imported')",
        name="ck_staging_status"
    )
)


# =========================================================
# 17. IMPORT VALIDATION ISSUES
# =========================================================

import_issues = Table(
    "import_issues",
    metadata,

    id_column("issue_id"),

    Column(
        "staged_id",
        Integer,
        ForeignKey("staged_records.staged_id"),
        nullable=False
    ),

    Column("field_name", String(160)),
    Column("issue_type", String(100), nullable=False),
    Column("issue_details", Text),
    Column("severity", String(10), nullable=False),

    CheckConstraint(
        "severity IN ('error','warning','info')",
        name="ck_issue_severity"
    )
)


audit_events = Table(
    "dataset_import_audit",
    metadata,

    Column(
        "event_id",
        Integer,
        primary_key=True,
    ),

    Column(
        "username",
        String(100),
        nullable=False,
    ),

    Column(
        "dataset_family",
        String(100),
        nullable=False,
    ),

    Column("action", String(20), nullable=False),
    Column("outcome", String(30), nullable=False),
    Column("status_code", Integer, nullable=False),

    Column(
        "batch_id",
        Integer,
        ForeignKey("import_batches.batch_id"),
        nullable=True,
    ),

    Column("total_records", Integer),
    Column("valid_records", Integer),
    Column("invalid_records", Integer),
    Column("unlinked_records", Integer),
    Column("errors", Integer),
    Column("warnings", Integer),

    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        index=True,
    ),
)
