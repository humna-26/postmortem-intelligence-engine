import psycopg2
import psycopg2.extras
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from backend.database.postgres import get_db, serialize
from backend.permissions import get_acting_user, require_admin

router = APIRouter()


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class DepartmentCreate(BaseModel):
    department_name: str
    description: str | None = None
    manager_id: int | None = None


class DepartmentUpdate(BaseModel):
    department_name: str | None = None
    description: str | None = None
    manager_id: int | None = None


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.get("/")
def list_departments():
    """List all departments with manager info and team/member counts."""
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT
                    d.department_id,
                    d.department_name,
                    d.description,
                    d.manager_id,
                    u.full_name   AS manager_name,
                    u.email       AS manager_email,
                    d.created_at,
                    COUNT(DISTINCT t.team_id)  AS team_count,
                    COUNT(DISTINCT m.user_id)  AS member_count
                FROM departments d
                LEFT JOIN users u  ON d.manager_id  = u.user_id
                LEFT JOIN teams t  ON t.department_id = d.department_id
                LEFT JOIN users m  ON m.team_id = t.team_id AND m.is_active = TRUE
                GROUP BY d.department_id, d.department_name, d.description,
                         d.manager_id, u.full_name, u.email, d.created_at
                ORDER BY d.department_name
                """
            )
            return serialize(cur.fetchall())


@router.get("/{department_id}")
def get_department(department_id: int):
    """Single department with all teams and their members."""
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            # Department row
            cur.execute(
                """
                SELECT d.*, u.full_name AS manager_name, u.email AS manager_email
                FROM departments d
                LEFT JOIN users u ON d.manager_id = u.user_id
                WHERE d.department_id = %s
                """,
                (department_id,),
            )
            dept = cur.fetchone()
            if dept is None:
                raise HTTPException(status_code=404, detail="Department not found")

            # Teams in this department
            cur.execute(
                """
                SELECT t.team_id, t.team_name, t.slack_channel,
                       COUNT(u.user_id) AS member_count
                FROM teams t
                LEFT JOIN users u ON u.team_id = t.team_id AND u.is_active = TRUE
                WHERE t.department_id = %s
                GROUP BY t.team_id, t.team_name, t.slack_channel
                ORDER BY t.team_name
                """,
                (department_id,),
            )
            teams = cur.fetchall()

            # Members for each team
            team_ids = [t["team_id"] for t in teams]
            members_by_team: dict[int, list] = {}
            if team_ids:
                cur.execute(
                    """
                    SELECT user_id, full_name, email, role, team_id
                    FROM users
                    WHERE team_id = ANY(%s) AND is_active = TRUE
                    ORDER BY
                        CASE role
                            WHEN 'lead'            THEN 1
                            WHEN 'senior_engineer' THEN 2
                            WHEN 'engineer'        THEN 3
                            ELSE 4
                        END,
                        full_name
                    """,
                    (team_ids,),
                )
                for m in cur.fetchall():
                    members_by_team.setdefault(m["team_id"], []).append(dict(m))

            result = dict(dept)
            result["teams"] = [
                {**dict(t), "members": members_by_team.get(t["team_id"], [])}
                for t in teams
            ]
            return serialize(result)


@router.post("/", status_code=201)
def create_department(
    body: DepartmentCreate,
    actor: dict = Depends(get_acting_user),
):
    require_admin(actor)
    try:
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    """
                    INSERT INTO departments (department_name, description, manager_id)
                    VALUES (%s, %s, %s)
                    RETURNING *
                    """,
                    (body.department_name, body.description, body.manager_id),
                )
                return serialize(cur.fetchone())
    except psycopg2.IntegrityError:
        raise HTTPException(status_code=409, detail="Department name already exists")


@router.put("/{department_id}")
def update_department(
    department_id: int,
    body: DepartmentUpdate,
    actor: dict = Depends(get_acting_user),
):
    require_admin(actor)
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    if not fields:
        raise HTTPException(status_code=400, detail="No fields provided for update")

    set_clause = ", ".join(f"{k} = %s" for k in fields)
    values = list(fields.values()) + [department_id]

    try:
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    f"UPDATE departments SET {set_clause} "
                    f"WHERE department_id = %s RETURNING *",
                    values,
                )
                row = cur.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Department not found")
        return serialize(row)
    except psycopg2.IntegrityError:
        raise HTTPException(status_code=409, detail="Department name already exists")
