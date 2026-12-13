import os
import secrets
import hashlib
import time

from collections import OrderedDict, deque
from threading import Lock
from datetime import datetime, timedelta, timezone

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    Response,
)

from fastapi.security import APIKeyCookie

from pydantic import BaseModel, Field

from pwdlib import PasswordHash

from sqlalchemy import (
    select,
    insert,
    delete,
)

from database.database import engine

from database.auth_models import (
    users,
    auth_sessions,
)


# =========================================================
# AUTHENTICATION CONFIGURATION
# =========================================================

router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"],
)

password_hasher = PasswordHash.recommended()

DUMMY_PASSWORD_HASH = password_hasher.hash(
    secrets.token_urlsafe(32)
)

COOKIE_NAME = "read_session"

SESSION_HOURS = 8

SESSION_SECONDS = SESSION_HOURS * 60 * 60

COOKIE_SECURE = (
    os.getenv("AUTH_COOKIE_SECURE", "false")
    .strip()
    .lower() == "true"
)

ALLOWED_ORIGINS = {
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "AUTH_ALLOWED_ORIGINS",
        (
            "http://localhost:5173,"
            "http://127.0.0.1:5173,"
            "http://localhost:8000,"
            "http://127.0.0.1:8000"
        ),
    ).split(",")
    if origin.strip()
}

session_cookie = APIKeyCookie(
    name=COOKIE_NAME,
    auto_error=False,
)


# =========================================================
# DEVELOPMENT LOGIN RATE LIMITING
# =========================================================

LOGIN_LIMIT = 10
LOGIN_WINDOW_SECONDS = 60
MAX_TRACKED_CLIENTS = 2000

login_attempts = OrderedDict()
attempt_lock = Lock()


def check_login_rate(request: Request):

    client_ip = (
        request.client.host
        if request.client
        else "unknown"
    )

    now = time.monotonic()

    with attempt_lock:

        if client_ip not in login_attempts:

            if len(login_attempts) >= MAX_TRACKED_CLIENTS:
                login_attempts.popitem(last=False)

            login_attempts[client_ip] = deque()

        attempts = login_attempts[client_ip]

        login_attempts.move_to_end(client_ip)

        while (
            attempts
            and now - attempts[0] >= LOGIN_WINDOW_SECONDS
        ):
            attempts.popleft()

        if len(attempts) >= LOGIN_LIMIT:

            raise HTTPException(
                status_code=429,
                detail=(
                    "Too many login attempts. "
                    "Try again in one minute."
                ),
            )

        attempts.append(now)


# =========================================================
# LOGIN REQUEST SCHEMA
# =========================================================

class LoginRequest(BaseModel):

    username: str = Field(
        min_length=1,
        max_length=100,
    )

    password: str = Field(
        min_length=1,
        max_length=128,
    )


# =========================================================
# PASSWORD FUNCTIONS
# =========================================================

def hash_password(password: str):

    return password_hasher.hash(password)


def verify_password(
    password: str,
    stored_hash: str,
):

    try:

        return password_hasher.verify(
            password,
            stored_hash,
        )

    except Exception:

        return False


# =========================================================
# SESSION HELPERS
# =========================================================

def utc_now():

    return datetime.now(timezone.utc)


def hash_token(token: str):

    return hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()


def public_user(user):

    return {
        "user_id": user["user_id"],
        "username": user["username"],
        "role": user["role"],
        "is_active": user["is_active"],
    }


# =========================================================
# TRUSTED REQUEST ORIGIN CHECK
# =========================================================

def require_trusted_origin(request: Request):

    origin = request.headers.get("origin")

    if (
        not origin
        or origin.rstrip("/") not in ALLOWED_ORIGINS
    ):

        raise HTTPException(
            status_code=403,
            detail="Untrusted request origin.",
        )


# =========================================================
# AUTHENTICATED USER DEPENDENCY
# =========================================================

def require_user(
    token: str | None = Depends(session_cookie),
):

    if not token or len(token) != 43:

        raise HTTPException(
            status_code=401,
            detail="Authentication required.",
        )

    token_hash = hash_token(token)

    query = (
        select(
            users.c.user_id,
            users.c.username,
            users.c.role,
            users.c.is_active,
        )
        .select_from(
            auth_sessions.join(
                users,
                auth_sessions.c.user_id
                == users.c.user_id,
            )
        )
        .where(
            auth_sessions.c.token_hash == token_hash,
            auth_sessions.c.expires_at > utc_now(),
            users.c.is_active.is_(True),
        )
    )

    with engine.connect() as conn:

        user = conn.execute(
            query
        ).mappings().first()

    if user is None:

        raise HTTPException(
            status_code=401,
            detail="Session expired or invalid.",
        )

    return public_user(user)


# =========================================================
# ADMINISTRATOR PERMISSION DEPENDENCY
# =========================================================

def require_admin(
    user: dict = Depends(require_user),
):

    if user["role"] != "admin":

        raise HTTPException(
            status_code=403,
            detail="Administrator access required.",
        )

    return user


# =========================================================
# ADMINISTRATIVE WRITES
# =========================================================

def admin_writer(
    user: dict = Depends(require_admin),
    token: str = Depends(session_cookie),
):
    # Only write handlers need the session reference. Keep it out of public_user.
    return {**user, "token_hash": hash_token(token)}


def check_admin_session(conn, actor):
    # Recheck after waiting for the write lock and hold the session through
    # commit. Account changes and logout revoke sessions by deleting them.
    session_id = conn.execute(
        select(auth_sessions.c.session_id)
        .join(users)
        .where(
            auth_sessions.c.token_hash == actor["token_hash"],
            auth_sessions.c.user_id == actor["user_id"],
            auth_sessions.c.expires_at > utc_now(),
            users.c.role == "admin",
            users.c.is_active.is_(True),
        )
        .with_for_update(of=auth_sessions, read=True)
    ).scalar_one_or_none()
    if session_id is None:
        raise HTTPException(status_code=401, detail="Session expired or invalid.")


# =========================================================
# LOGIN ENDPOINT
# =========================================================

@router.post("/login")
def login(
    credentials: LoginRequest,
    request: Request,
    response: Response,
):

    require_trusted_origin(request)

    check_login_rate(request)

    username = credentials.username.strip().lower()

    query = select(users).where(
        users.c.username == username
    )

    with engine.connect() as conn:

        user = conn.execute(
            query
        ).mappings().first()

    stored_hash = (
        user["password_hash"]
        if user is not None
        else DUMMY_PASSWORD_HASH
    )

    password_valid = verify_password(
        credentials.password,
        stored_hash,
    )

    if (
        user is None
        or not password_valid
        or not user["is_active"]
    ):

        raise HTTPException(
            status_code=401,
            detail="Invalid username or password.",
        )

    token = secrets.token_urlsafe(32)

    token_hash = hash_token(token)

    expires_at = utc_now() + timedelta(
        hours=SESSION_HOURS
    )

    previous_token = request.cookies.get(
        COOKIE_NAME
    )

    with engine.begin() as conn:

        # Password verification runs outside the transaction. Recheck the
        # account under a row lock so a concurrent reset cannot leave a new
        # session authorized by the old password.
        user = conn.execute(
            select(users)
            .where(
                users.c.user_id == user["user_id"],
                users.c.password_hash == stored_hash,
                users.c.is_active.is_(True),
            )
            .with_for_update()
        ).mappings().first()

        if user is None:
            raise HTTPException(
                status_code=401,
                detail="Invalid username or password.",
            )

        # Remove expired sessions.
        conn.execute(
            delete(auth_sessions).where(
                auth_sessions.c.expires_at <= utc_now()
            )
        )

        # Replace the previous browser session.
        if previous_token and len(previous_token) == 43:

            conn.execute(
                delete(auth_sessions).where(
                    auth_sessions.c.token_hash
                    == hash_token(previous_token)
                )
            )

        # Store only the hash of the new session token.
        conn.execute(
            insert(auth_sessions).values(
                user_id=user["user_id"],
                token_hash=token_hash,
                expires_at=expires_at,
            )
        )

    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="strict",
        max_age=SESSION_SECONDS,
        path="/",
    )

    response.headers["Cache-Control"] = "no-store"

    return {
        "message": "Login successful.",
        "user": public_user(user),
    }


# =========================================================
# GET CURRENT LOGGED-IN USER
# =========================================================

@router.get("/me")
def get_current_user(
    response: Response,
    user: dict = Depends(require_user),
):

    response.headers["Cache-Control"] = "no-store"

    return user


# =========================================================
# CHECK ADMINISTRATOR ACCESS
# =========================================================

@router.get("/admin-check")
def admin_check(
    response: Response,
    user: dict = Depends(require_admin),
):

    response.headers["Cache-Control"] = "no-store"

    return {
        "message": "Administrator access granted.",
        "user": user,
    }


# =========================================================
# LOGOUT ENDPOINT
# =========================================================

@router.post("/logout")
def logout(
    request: Request,
    response: Response,
):

    require_trusted_origin(request)

    token = request.cookies.get(COOKIE_NAME)

    if token and len(token) == 43:

        with engine.begin() as conn:

            conn.execute(
                delete(auth_sessions).where(
                    auth_sessions.c.token_hash
                    == hash_token(token)
                )
            )

    response.delete_cookie(
        key=COOKIE_NAME,
        path="/",
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="strict",
    )

    response.headers["Cache-Control"] = "no-store"

    return {
        "message": "Logout successful."
    }