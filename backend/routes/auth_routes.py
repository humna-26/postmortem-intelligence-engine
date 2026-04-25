"""
Authentication endpoints: register, login, me.
All DB access uses raw psycopg2 — no ORM.
"""

import psycopg2.extras
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from backend.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from backend.database.postgres import get_db

router = APIRouter()


# ---------------------------------------------------------------------------
# Request bodies
# ---------------------------------------------------------------------------

class RegisterRequest(BaseModel):
    name: str
    email: str
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_FULL_USER_QUERY = (
    "SELECT u.*, d.department_id AS dept_id FROM users u "
    "LEFT JOIN departments d ON d.manager_id = u.user_id "
    "WHERE u.user_id = %s"
)


def _user_response(row: dict) -> dict:
    return {
        "id":            row["user_id"],
        "name":          row["full_name"],
        "email":         row["email"],
        "role":          row["role"],
        "team_id":       row.get("team_id"),
        "department_id": row.get("dept_id"),
        "is_active":     row["is_active"],
    }


# ---------------------------------------------------------------------------
# POST /api/auth/register
# ---------------------------------------------------------------------------

@router.post("/register", status_code=201)
def register(body: RegisterRequest):
    if len(body.password) < 6:
        raise HTTPException(status_code=422, detail="Password must be at least 6 characters")

    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT user_id FROM users WHERE email = %s", (body.email,))
            if cur.fetchone():
                raise HTTPException(status_code=409, detail="Email already registered")

            pw_hash = hash_password(body.password)
            cur.execute(
                """
                INSERT INTO users (email, full_name, role, team_id, is_active, password_hash)
                VALUES (%s, %s, 'engineer', NULL, TRUE, %s)
                RETURNING user_id
                """,
                (body.email, body.name, pw_hash),
            )
            new_id = cur.fetchone()["user_id"]

        # Fetch full row (including dept join) after commit
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(_FULL_USER_QUERY, (new_id,))
            row = dict(cur.fetchone())

    token = create_access_token(row["user_id"], row["email"], row["role"])
    return {"token": token, "user": _user_response(row)}


# ---------------------------------------------------------------------------
# POST /api/auth/login
# ---------------------------------------------------------------------------

@router.post("/login")
def login(body: LoginRequest):
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT u.*, d.department_id AS dept_id FROM users u "
                "LEFT JOIN departments d ON d.manager_id = u.user_id "
                "WHERE u.email = %s",
                (body.email,),
            )
            row = cur.fetchone()

    # Intentionally vague: don't reveal whether email or password is wrong
    if row is None or not row.get("password_hash"):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    if not verify_password(body.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    if not row["is_active"]:
        raise HTTPException(status_code=403, detail="Account is deactivated")

    user = dict(row)
    token = create_access_token(user["user_id"], user["email"], user["role"])
    return {"token": token, "user": _user_response(user)}


# ---------------------------------------------------------------------------
# GET /api/auth/me  — requires valid JWT or X-User-Id
# ---------------------------------------------------------------------------

@router.get("/me")
def me(actor: dict = Depends(get_current_user)):
    # Re-fetch from DB so the response always reflects current DB state
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(_FULL_USER_QUERY, (actor["user_id"],))
            row = cur.fetchone()

    if row is None:
        raise HTTPException(status_code=404, detail="User not found")

    return _user_response(dict(row))
