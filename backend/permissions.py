"""
Access-control helpers for the PostMortem API.

The app uses a simulated "acting user" model: every request that requires
permission checks must include an X-User-Id header.  The header value is set
by the React frontend's user-switcher (no JWT — intentional for demo).
"""

from fastapi import Header, HTTPException
import psycopg2.extras

from backend.database.postgres import get_db

# ---------------------------------------------------------------------------
# Role hierarchy  (higher number = more access)
# ---------------------------------------------------------------------------

ROLE_HIERARCHY: dict[str, int] = {
    "engineer":        1,
    "senior_engineer": 2,
    "lead":            3,
    "manager":         4,
    "admin":           5,
}

VALID_ROLES = set(ROLE_HIERARCHY.keys())


def role_level(role: str) -> int:
    return ROLE_HIERARCHY.get(role, 0)


# ---------------------------------------------------------------------------
# Acting-user resolver
# ---------------------------------------------------------------------------

def get_acting_user(x_user_id: str | None = Header(default=None)) -> dict:
    """
    FastAPI dependency.  Reads X-User-Id header, fetches the user row, and
    returns it.  Raises 401 if header is missing or user not found.
    """
    if not x_user_id:
        raise HTTPException(status_code=401, detail="X-User-Id header is required")
    try:
        uid = int(x_user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="X-User-Id must be an integer")

    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT u.*, d.department_id AS dept_id FROM users u "
                "LEFT JOIN departments d ON d.manager_id = u.user_id "
                "WHERE u.user_id = %s",
                (uid,),
            )
            row = cur.fetchone()

    if row is None:
        raise HTTPException(status_code=401, detail="Acting user not found")
    if not row["is_active"]:
        raise HTTPException(status_code=403, detail="Acting user account is deactivated")
    return dict(row)


def get_acting_user_optional(x_user_id: str | None = Header(default=None)) -> dict | None:
    """Like get_acting_user but returns None instead of raising if header absent."""
    if not x_user_id:
        return None
    try:
        uid = int(x_user_id)
    except ValueError:
        return None
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT u.*, d.department_id AS dept_id FROM users u "
                "LEFT JOIN departments d ON d.manager_id = u.user_id "
                "WHERE u.user_id = %s AND u.is_active = TRUE",
                (uid,),
            )
            row = cur.fetchone()
    return dict(row) if row else None


# ---------------------------------------------------------------------------
# Permission check helpers
# ---------------------------------------------------------------------------

def require_role_at_least(actor: dict, min_role: str, msg: str | None = None) -> None:
    """Raise 403 if actor's role level is below min_role."""
    if role_level(actor["role"]) < role_level(min_role):
        detail = msg or f"Insufficient permissions. Requires at least '{min_role}' role."
        raise HTTPException(status_code=403, detail=detail)


def require_admin(actor: dict) -> None:
    require_role_at_least(
        actor, "admin",
        "Insufficient permissions. Only admins can perform this action.",
    )


def require_manager_or_admin(actor: dict) -> None:
    require_role_at_least(
        actor, "manager",
        "Insufficient permissions. Requires manager or admin role.",
    )


def require_lead_or_above(actor: dict) -> None:
    require_role_at_least(
        actor, "lead",
        "Insufficient permissions. Only team leads and above can perform this action.",
    )


def can_reopen_incident(actor: dict) -> bool:
    return role_level(actor["role"]) >= role_level("lead")


def can_delete_incident(actor: dict) -> bool:
    return actor["role"] == "admin"


def can_create_postmortem(actor: dict) -> bool:
    return role_level(actor["role"]) >= role_level("senior_engineer")


def can_manage_team(actor: dict, team_department_id: int | None) -> bool:
    """Admin can manage any team.  Manager can manage teams in their department."""
    if actor["role"] == "admin":
        return True
    if actor["role"] == "manager":
        return actor.get("dept_id") == team_department_id
    return False
