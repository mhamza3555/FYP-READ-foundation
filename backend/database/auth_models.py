from sqlalchemy import (
    Table,
    Column,
    Integer,
    String,
    Boolean,
    DateTime,
    ForeignKey,
    CheckConstraint,
    func,
    true,
)

from .database import Base


metadata = Base.metadata


# =========================================================
# 18. APPLICATION USERS
# =========================================================

users = Table(
    "users",
    metadata,

    Column(
        "user_id",
        Integer,
        primary_key=True,
    ),

    Column(
        "username",
        String(100),
        nullable=False,
        unique=True,
    ),

    Column(
        "password_hash",
        String(512),
        nullable=False,
    ),

    Column(
        "role",
        String(20),
        nullable=False,
        server_default="viewer",
    ),

    Column(
        "is_active",
        Boolean,
        nullable=False,
        server_default=true(),
    ),

    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),

    CheckConstraint(
        "role IN ('admin', 'viewer')",
        name="ck_user_role",
    ),
)


# =========================================================
# 19. AUTHENTICATION SESSIONS
# =========================================================

auth_sessions = Table(
    "auth_sessions",
    metadata,

    Column(
        "session_id",
        Integer,
        primary_key=True,
    ),

    Column(
        "user_id",
        Integer,
        ForeignKey(
            "users.user_id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    ),

    Column(
        "token_hash",
        String(64),
        nullable=False,
        unique=True,
    ),

    Column(
        "expires_at",
        DateTime(timezone=True),
        nullable=False,
        index=True,
    ),

    Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    ),
)