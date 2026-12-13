import re

from fastapi import (
    APIRouter,
    Body,
    Depends,
    HTTPException,
    Response,
)

from sqlalchemy import (
    select,
    insert,
    update,
    delete,
    text,
)

from sqlalchemy.exc import IntegrityError

from database.database import engine

from database.auth_models import (
    users,
    auth_sessions,
)

from services.auth_service import (
    require_admin,
    admin_writer,
    check_admin_session,
    require_trusted_origin,
    hash_password,
)


router = APIRouter(
    prefix="/api/admin/users",
    tags=["User Management"],
)


PUBLIC_COLUMNS = (
    users.c.user_id,
    users.c.username,
    users.c.role,
    users.c.is_active,
    users.c.created_at,
)


def validate_username(value):

    if not isinstance(value, str):
        raise HTTPException(
            status_code=400,
            detail="Username is required.",
        )

    username = value.strip().lower()

    if not re.fullmatch(
        r"[a-z0-9_.-]{3,100}",
        username,
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                "Username must contain 3 to 100 "
                "letters, numbers, dots, hyphens "
                "or underscores."
            ),
        )

    return username


def validate_password(value):

    if not isinstance(value, str):
        raise HTTPException(
            status_code=400,
            detail="Password is required.",
        )

    if not 12 <= len(value) <= 128:
        raise HTTPException(
            status_code=400,
            detail=(
                "Password must contain "
                "12 to 128 characters."
            ),
        )

    return value


def validate_role(value):

    if value not in ("admin", "viewer"):
        raise HTTPException(
            status_code=400,
            detail="Role must be admin or viewer.",
        )

    return value


def get_target_user(conn, user_id):

    row = conn.execute(
        select(*PUBLIC_COLUMNS).where(
            users.c.user_id == user_id
        )
    ).mappings().first()

    if row is None:
        raise HTTPException(
            status_code=404,
            detail="User not found.",
        )

    return dict(row)


def lock_user_management(conn, actor):

    conn.execute(
        text(
            "SELECT pg_advisory_xact_lock(731241)"
        )
    )

    check_admin_session(conn, actor)


def revoke_sessions(conn, user_id):

    conn.execute(
        delete(auth_sessions).where(
            auth_sessions.c.user_id == user_id
        )
    )


# =========================================================
# LIST REGISTERED USERS
# =========================================================

@router.get("")
def list_users(
    response: Response,
    actor: dict = Depends(require_admin),
):

    response.headers["Cache-Control"] = "no-store"

    with engine.connect() as conn:

        rows = conn.execute(
            select(*PUBLIC_COLUMNS).order_by(
                users.c.username
            )
        ).mappings().all()

    accounts = [dict(row) for row in rows]

    return {
        "total_users": len(accounts),
        "active_users": sum(
            account["is_active"]
            for account in accounts
        ),
        "administrators": sum(
            account["role"] == "admin"
            for account in accounts
        ),
        "viewers": sum(
            account["role"] == "viewer"
            for account in accounts
        ),
        "users": accounts,
    }


# =========================================================
# CREATE USER
# =========================================================

@router.post(
    "",
    status_code=201,
    dependencies=[Depends(require_trusted_origin)],
)
def create_user(
    payload: dict = Body(...),
    actor: dict = Depends(admin_writer),
):

    username = validate_username(
        payload.get("username")
    )

    password = validate_password(
        payload.get("password")
    )

    role = validate_role(
        payload.get("role", "viewer")
    )

    password_hash = hash_password(password)

    try:

        with engine.begin() as conn:

            lock_user_management(conn, actor)

            existing = conn.execute(
                select(users.c.user_id).where(
                    users.c.username == username
                )
            ).scalar_one_or_none()

            if existing is not None:
                raise HTTPException(
                    status_code=409,
                    detail="Username already exists.",
                )

            user_id = conn.execute(
                insert(users)
                .values(
                    username=username,
                    password_hash=password_hash,
                    role=role,
                    is_active=True,
                )
                .returning(users.c.user_id)
            ).scalar_one()

            account = get_target_user(
                conn,
                user_id,
            )

    except IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="Unable to create a duplicate account.",
        )

    return {
        "message": "User created successfully.",
        "user": account,
    }


# =========================================================
# UPDATE ROLE OR ACCOUNT STATUS
# =========================================================

@router.patch(
    "/{user_id}",
    dependencies=[Depends(require_trusted_origin)],
)
def update_user(
    user_id: int,
    payload: dict = Body(...),
    actor: dict = Depends(admin_writer),
):

    changes = {}

    if "role" in payload:

        changes["role"] = validate_role(
            payload["role"]
        )

    if "is_active" in payload:

        if not isinstance(
            payload["is_active"],
            bool,
        ):
            raise HTTPException(
                status_code=400,
                detail="Invalid account status.",
            )

        changes["is_active"] = payload["is_active"]

    if not changes:
        raise HTTPException(
            status_code=400,
            detail="No changes were supplied.",
        )

    with engine.begin() as conn:

        lock_user_management(conn, actor)

        target = get_target_user(
            conn,
            user_id,
        )

        if target["username"] == actor["username"]:

            raise HTTPException(
                status_code=400,
                detail=(
                    "You cannot change your own "
                    "role or account status."
                ),
            )

        conn.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(**changes)
        )

        # Existing sessions are invalidated when
        # permissions or account status changes.

        revoke_sessions(conn, user_id)

        account = get_target_user(
            conn,
            user_id,
        )

    return {
        "message": "User account updated successfully.",
        "user": account,
    }


# =========================================================
# ADMINISTRATOR PASSWORD RESET
# =========================================================

@router.post(
    "/{user_id}/reset-password",
    dependencies=[Depends(require_trusted_origin)],
)
def reset_password(
    user_id: int,
    payload: dict = Body(...),
    actor: dict = Depends(admin_writer),
):

    password = validate_password(
        payload.get("password")
    )

    password_hash = hash_password(password)

    with engine.begin() as conn:

        lock_user_management(conn, actor)

        target = get_target_user(
            conn,
            user_id,
        )

        if target["username"] == actor["username"]:

            raise HTTPException(
                status_code=400,
                detail=(
                    "Use a separate password change "
                    "workflow for your own account."
                ),
            )

        conn.execute(
            update(users)
            .where(users.c.user_id == user_id)
            .values(
                password_hash=password_hash
            )
        )

        revoke_sessions(conn, user_id)

    return {
        "message": (
            "Password reset successfully. "
            "Existing sessions have been revoked."
        )
    }