"""
JWT + password utilities for PostMortem.

get_current_user is a FastAPI dependency that resolves the acting user from:
  1. Authorization: Bearer <token>  — JWT path (real login)
  2. X-User-Id header               — dev/demo fallback (user switcher)
Raises 401 if neither is present or valid.
"""

import os
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
import psycopg2.extras
from fastapi import Header, HTTPException, Request

from backend.database.postgres import get_db

JWT_SECRET = os.getenv("JWT_SECRET", "postmortem-dev-secret-change-in-prod")
JWT_ALGORITHM = "HS256"
JWT_EXPIRY_HOURS = 24

# ---------------------------------------------------------------------------
# Password helpers
# ---------------------------------------------------------------------------

def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode(), bcrypt.gensalt()).decode()


def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode(), hashed.encode())


# ---------------------------------------------------------------------------
# JWT helpers
# ---------------------------------------------------------------------------

def create_access_token(user_id: int, email: str, role: str) -> str:
    payload = {
        "sub": user_id,
        "email": email,
        "role": role,
        "exp": datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRY_HOURS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token has expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


# ---------------------------------------------------------------------------
# FastAPI dependency
# ---------------------------------------------------------------------------

_USER_QUERY = (
    "SELECT u.*, d.department_id AS dept_id FROM users u "
    "LEFT JOIN departments d ON d.manager_id = u.user_id "
    "WHERE u.user_id = %s AND u.is_active = TRUE"
)


def get_current_user(
    request: Request,
    x_user_id: str | None = Header(default=None),
) -> dict:
    """
    FastAPI dependency. Tries JWT Bearer first, falls back to X-User-Id.
    Raises 401 if neither resolves to a valid active user.
    """
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:]
        payload = decode_token(token)
        uid = payload["sub"]
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(_USER_QUERY, (uid,))
                row = cur.fetchone()
        if row is None:
            raise HTTPException(status_code=401, detail="User not found")
        return dict(row)

    if x_user_id:
        try:
            uid = int(x_user_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="X-User-Id must be an integer")
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(_USER_QUERY, (uid,))
                row = cur.fetchone()
        if row is None:
            raise HTTPException(status_code=401, detail="Acting user not found")
        return dict(row)

    raise HTTPException(status_code=401, detail="Authentication required")
