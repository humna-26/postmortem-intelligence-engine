import psycopg2
import psycopg2.extras
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from backend.database.postgres import get_db, serialize
from backend.permissions import (
    VALID_ROLES, ROLE_HIERARCHY, role_level,
    get_acting_user, require_admin,
)

router = APIRouter()


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class UserCreate(BaseModel):
    email: str
    full_name: str
    role: str
    team_id: int | None = None


class UserUpdate(BaseModel):
    email: str | None = None
    full_name: str | None = None
    role: str | None = None
    team_id: int | None = None
    is_active: bool | None = None


class RoleChangeRequest(BaseModel):
    new_role: str
    new_team_id: int | None = None
    department_id: int | None = None          # target dept when promoting to manager
    reason: str | None = None
    replacement_lead_id: int | None = None
    previous_manager_action: str | None = None   # 'demote_to_lead' | 'demote_to_engineer' | 'deactivate'
    previous_manager_team_id: int | None = None  # required when demoting outgoing manager


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.get("/")
def list_users(
    team_id: int | None = Query(default=None),
    role: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    department_id: int | None = Query(default=None),
):
    conditions = ["1=1"]
    params: list = []

    if team_id is not None:
        conditions.append("u.team_id = %s")
        params.append(team_id)
    if role is not None:
        conditions.append("u.role = %s")
        params.append(role)
    if is_active is not None:
        conditions.append("u.is_active = %s")
        params.append(is_active)
    if department_id is not None:
        conditions.append("t.department_id = %s")
        params.append(department_id)

    where = " AND ".join(conditions)

    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                f"""
                SELECT u.*, t.team_name,
                       COALESCE(t.department_id, dm.department_id) AS department_id,
                       COALESCE(d.department_name, dm.department_name) AS department_name
                FROM users u
                LEFT JOIN teams t ON u.team_id = t.team_id
                LEFT JOIN departments d ON t.department_id = d.department_id
                LEFT JOIN departments dm ON dm.manager_id = u.user_id
                WHERE {where}
                ORDER BY u.full_name
                """,
                params,
            )
            return serialize(cur.fetchall())


@router.post("/", status_code=201)
def create_user(body: UserCreate):
    if body.role not in VALID_ROLES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid role. Must be one of: {', '.join(sorted(VALID_ROLES))}",
        )
    try:
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    """
                    INSERT INTO users (email, full_name, role, team_id)
                    VALUES (%s, %s, %s, %s)
                    RETURNING *
                    """,
                    (body.email, body.full_name, body.role, body.team_id),
                )
                return serialize(cur.fetchone())
    except psycopg2.IntegrityError as e:
        msg = str(e)
        if "email" in msg:
            raise HTTPException(status_code=409, detail="Email already in use")
        raise HTTPException(status_code=409, detail="Integrity constraint violated")


@router.get("/{user_id}")
def get_user(user_id: int):
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT u.*, t.team_name,
                       COALESCE(t.department_id, dm.department_id) AS department_id,
                       COALESCE(d.department_name, dm.department_name) AS department_name
                FROM users u
                LEFT JOIN teams t ON u.team_id = t.team_id
                LEFT JOIN departments d ON t.department_id = d.department_id
                LEFT JOIN departments dm ON dm.manager_id = u.user_id
                WHERE u.user_id = %s
                """,
                (user_id,),
            )
            row = cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="User not found")
    return serialize(row)


@router.put("/{user_id}")
def update_user(user_id: int, body: UserUpdate):
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    if not fields:
        raise HTTPException(status_code=400, detail="No fields provided for update")
    if "role" in fields and fields["role"] not in VALID_ROLES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid role. Must be one of: {', '.join(sorted(VALID_ROLES))}",
        )

    set_clause = ", ".join(f"{k} = %s" for k in fields)
    values = list(fields.values()) + [user_id]

    try:
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    f"UPDATE users SET {set_clause} WHERE user_id = %s RETURNING *",
                    values,
                )
                row = cur.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="User not found")
        return serialize(row)
    except psycopg2.IntegrityError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.put("/{user_id}/role")
def change_user_role(
    user_id: int,
    body: RoleChangeRequest,
    actor: dict = Depends(get_acting_user),
):
    """
    Change a user's role with full business-logic enforcement.

    Rules:
    - Only admin can promote to any role.
    - Manager can only promote/demote within their department,
      and only between engineer ↔ senior_engineer.
    - Manager can promote senior_engineer → lead ONLY if the target team
      has no existing lead (or if the same team is specified).
    - Promoting a lead → manager is BLOCKED if the lead's team has no
      replacement lead.
    - Promoting to manager sets team_id = NULL.
    - Every change is logged in role_change_log.
    """
    new_role = body.new_role
    if new_role not in VALID_ROLES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid role. Must be one of: {', '.join(sorted(VALID_ROLES))}",
        )

    actor_role = actor["role"]

    if actor_role not in ("admin", "manager"):
        raise HTTPException(
            status_code=403,
            detail="Insufficient permissions. Only admin or manager can change roles.",
        )

    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            # Fetch target user
            cur.execute(
                """
                SELECT u.*, t.department_id AS team_dept_id, t.team_name
                FROM users u
                LEFT JOIN teams t ON u.team_id = t.team_id
                WHERE u.user_id = %s
                """,
                (user_id,),
            )
            target = cur.fetchone()
            if target is None:
                raise HTTPException(status_code=404, detail="User not found")

            old_role    = target["role"]
            old_team_id = target["team_id"]

            # ---- Protect admin and manager accounts from non-admins ----
            if old_role == "admin" and actor_role != "admin":
                raise HTTPException(
                    status_code=403,
                    detail="Only admins can modify admin accounts.",
                )
            if old_role == "manager" and actor_role != "admin":
                raise HTTPException(
                    status_code=403,
                    detail="Only admins can modify manager accounts.",
                )

            # ---- Manager-level enforcement ----
            if actor_role == "manager":
                actor_dept = actor.get("dept_id")

                # Manager can only act within their department
                if target["team_dept_id"] != actor_dept:
                    raise HTTPException(
                        status_code=403,
                        detail="Insufficient permissions. You can only manage users in your department.",
                    )

                allowed_manager_transitions = {
                    ("engineer",        "senior_engineer"),
                    ("senior_engineer", "engineer"),
                    ("senior_engineer", "lead"),
                }
                if (old_role, new_role) not in allowed_manager_transitions:
                    raise HTTPException(
                        status_code=403,
                        detail=(
                            "Managers can only promote/demote between engineer ↔ senior_engineer, "
                            "or promote senior_engineer → lead."
                        ),
                    )

            # ---- Lead → manager: require and apply replacement atomically ----
            if old_role == "lead" and new_role == "manager":
                replacement_lead_id = body.replacement_lead_id
                if replacement_lead_id is None:
                    raise HTTPException(
                        status_code=400,
                        detail=(
                            "Promoting a lead to manager requires specifying a replacement lead "
                            "(replacement_lead_id). The team cannot be left without a lead."
                        ),
                    )

                cur.execute(
                    "SELECT * FROM users WHERE user_id = %s AND is_active = TRUE",
                    (replacement_lead_id,),
                )
                replacement = cur.fetchone()
                if replacement is None:
                    raise HTTPException(status_code=404, detail="Replacement lead not found")
                if replacement["team_id"] != old_team_id:
                    raise HTTPException(
                        status_code=400,
                        detail="Replacement lead must be from the same team as the departing lead.",
                    )
                if replacement["role"] == "lead":
                    raise HTTPException(
                        status_code=400, detail="Replacement user is already a lead."
                    )

                # 1. Promote replacement to lead
                old_replacement_role = replacement["role"]
                cur.execute(
                    "UPDATE users SET role = 'lead', team_id = %s WHERE user_id = %s RETURNING *",
                    (old_team_id, replacement_lead_id),
                )
                cur.execute(
                    """
                    INSERT INTO role_change_log
                        (user_id, old_role, new_role, old_team_id, new_team_id, changed_by, reason)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (replacement_lead_id, old_replacement_role, "lead",
                     replacement["team_id"], old_team_id,
                     actor["user_id"], f"Replacement for {target['full_name']} promoted to manager"),
                )

                # 2. Promote original lead to manager (team_id → NULL handled below)
                # Fall through to the normal update path

            # ---- Promoting to manager: handle existing department manager ----
            if new_role == "manager" and body.department_id is not None:
                cur.execute(
                    """
                    SELECT d.*, u.full_name AS manager_name
                    FROM departments d
                    LEFT JOIN users u ON d.manager_id = u.user_id
                    WHERE d.department_id = %s
                    """,
                    (body.department_id,),
                )
                dept = cur.fetchone()
                if dept is None:
                    raise HTTPException(status_code=404, detail="Department not found")

                # Department already has a different manager
                if dept["manager_id"] is not None and dept["manager_id"] != user_id:
                    if body.previous_manager_action is None:
                        raise HTTPException(
                            status_code=400,
                            detail=(
                                f"Department '{dept['department_name']}' already has a manager "
                                f"({dept['manager_name']}). Specify previous_manager_action: "
                                f"'demote_to_lead', 'demote_to_engineer', or 'deactivate'."
                            ),
                        )

                    old_mgr_id = dept["manager_id"]
                    cur.execute("SELECT * FROM users WHERE user_id = %s", (old_mgr_id,))
                    old_mgr = cur.fetchone()

                    if body.previous_manager_action == "deactivate":
                        cur.execute(
                            "UPDATE users SET is_active = FALSE WHERE user_id = %s",
                            (old_mgr_id,),
                        )
                        cur.execute(
                            """
                            INSERT INTO role_change_log
                                (user_id, old_role, new_role, old_team_id, new_team_id, changed_by, reason)
                            VALUES (%s, %s, %s, %s, %s, %s, %s)
                            """,
                            (old_mgr_id, old_mgr["role"], old_mgr["role"], None, None,
                             actor["user_id"],
                             f"Deactivated — replaced by {target['full_name']} as manager of {dept['department_name']}"),
                        )
                    elif body.previous_manager_action in ("demote_to_lead", "demote_to_engineer"):
                        if body.previous_manager_team_id is None:
                            raise HTTPException(
                                status_code=400,
                                detail="previous_manager_team_id is required when demoting the outgoing manager.",
                            )
                        new_prev_role = "lead" if body.previous_manager_action == "demote_to_lead" else "engineer"

                        if new_prev_role == "lead":
                            cur.execute(
                                "SELECT COUNT(*) AS cnt FROM users "
                                "WHERE team_id = %s AND role = 'lead' AND user_id != %s AND is_active = TRUE",
                                (body.previous_manager_team_id, old_mgr_id),
                            )
                            if cur.fetchone()["cnt"] > 0:
                                raise HTTPException(
                                    status_code=400,
                                    detail="The selected team already has a lead. Choose a different team or role for the outgoing manager.",
                                )

                        cur.execute(
                            "UPDATE users SET role = %s, team_id = %s WHERE user_id = %s",
                            (new_prev_role, body.previous_manager_team_id, old_mgr_id),
                        )
                        cur.execute(
                            """
                            INSERT INTO role_change_log
                                (user_id, old_role, new_role, old_team_id, new_team_id, changed_by, reason)
                            VALUES (%s, %s, %s, %s, %s, %s, %s)
                            """,
                            (old_mgr_id, old_mgr["role"], new_prev_role, None, body.previous_manager_team_id,
                             actor["user_id"],
                             f"Replaced as department manager by {target['full_name']}"),
                        )
                    else:
                        raise HTTPException(
                            status_code=400,
                            detail="Invalid previous_manager_action. Must be 'demote_to_lead', 'demote_to_engineer', or 'deactivate'.",
                        )

                # Assign the new user as manager of the department
                cur.execute(
                    "UPDATE departments SET manager_id = %s WHERE department_id = %s",
                    (user_id, body.department_id),
                )

            # ---- senior_engineer → lead: check no existing lead on target team ----
            if new_role == "lead":
                target_team_id = body.new_team_id or old_team_id
                if target_team_id:
                    cur.execute(
                        "SELECT COUNT(*) AS cnt FROM users "
                        "WHERE team_id = %s AND role = 'lead' AND user_id != %s AND is_active = TRUE",
                        (target_team_id, user_id),
                    )
                    if cur.fetchone()["cnt"] > 0:
                        raise HTTPException(
                            status_code=400,
                            detail="That team already has a lead. Reassign or demote the current lead first.",
                        )

            # ---- Determine new team_id ----
            if new_role == "manager":
                new_team_id = None  # managers have no team
            elif body.new_team_id is not None:
                new_team_id = body.new_team_id
            else:
                new_team_id = old_team_id

            # ---- Apply the change ----
            cur.execute(
                "UPDATE users SET role = %s, team_id = %s WHERE user_id = %s RETURNING *",
                (new_role, new_team_id, user_id),
            )
            updated = cur.fetchone()

            # ---- Log it ----
            cur.execute(
                """
                INSERT INTO role_change_log
                    (user_id, old_role, new_role, old_team_id, new_team_id, changed_by, reason)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (user_id, old_role, new_role, old_team_id, new_team_id,
                 actor["user_id"], body.reason),
            )

        conn.commit()

    return serialize(dict(updated))


@router.get("/{user_id}/role-history")
def get_role_history(user_id: int):
    """Return the role change audit trail for a user."""
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT rcl.*,
                       cb.full_name AS changed_by_name,
                       ot.team_name AS old_team_name,
                       nt.team_name AS new_team_name
                FROM role_change_log rcl
                JOIN users cb ON rcl.changed_by = cb.user_id
                LEFT JOIN teams ot ON rcl.old_team_id = ot.team_id
                LEFT JOIN teams nt ON rcl.new_team_id = nt.team_id
                WHERE rcl.user_id = %s
                ORDER BY rcl.created_at DESC
                """,
                (user_id,),
            )
            return serialize(cur.fetchall())


@router.delete("/{user_id}", status_code=204)
def deactivate_user(user_id: int):
    """Soft-delete: set is_active = false instead of hard deleting."""
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE users SET is_active = FALSE WHERE user_id = %s RETURNING user_id",
                (user_id,),
            )
            if cur.fetchone() is None:
                raise HTTPException(status_code=404, detail="User not found")
