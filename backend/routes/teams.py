import psycopg2
import psycopg2.extras
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.database.postgres import get_db, serialize

router = APIRouter()


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class TeamCreate(BaseModel):
    team_name: str
    slack_channel: str | None = None
    department_id: int | None = None


class TeamUpdate(BaseModel):
    team_name: str | None = None
    slack_channel: str | None = None
    department_id: int | None = None


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.get("/")
def list_teams():
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT t.*, d.department_name
                FROM teams t
                LEFT JOIN departments d ON t.department_id = d.department_id
                ORDER BY t.team_name
                """
            )
            return serialize(cur.fetchall())


@router.post("/", status_code=201)
def create_team(body: TeamCreate):
    try:
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    """
                    INSERT INTO teams (team_name, slack_channel, department_id)
                    VALUES (%s, %s, %s)
                    RETURNING *
                    """,
                    (body.team_name, body.slack_channel, body.department_id),
                )
                return serialize(cur.fetchone())
    except psycopg2.IntegrityError:
        raise HTTPException(status_code=409, detail="Team name already exists")


@router.get("/{team_id}")
def get_team(team_id: int):
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT t.*, d.department_name
                FROM teams t
                LEFT JOIN departments d ON t.department_id = d.department_id
                WHERE t.team_id = %s
                """,
                (team_id,),
            )
            row = cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Team not found")
    return serialize(row)


@router.put("/{team_id}")
def update_team(team_id: int, body: TeamUpdate):
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    if not fields:
        raise HTTPException(status_code=400, detail="No fields provided for update")

    set_clause = ", ".join(f"{k} = %s" for k in fields)
    values = list(fields.values()) + [team_id]

    try:
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    f"UPDATE teams SET {set_clause} WHERE team_id = %s RETURNING *",
                    values,
                )
                row = cur.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Team not found")
        return serialize(row)
    except psycopg2.IntegrityError:
        raise HTTPException(status_code=409, detail="Team name already exists")


@router.get("/{team_id}/members")
def get_team_members(team_id: int):
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT user_id, full_name, role, email
                FROM users
                WHERE team_id = %s
                ORDER BY
                    CASE role
                        WHEN 'lead'            THEN 1
                        WHEN 'senior_engineer' THEN 2
                        WHEN 'engineer'        THEN 3
                        ELSE 4
                    END,
                    full_name
                """,
                (team_id,),
            )
            return serialize(cur.fetchall())


@router.delete("/{team_id}", status_code=204)
def delete_team(team_id: int):
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM teams WHERE team_id = %s RETURNING team_id",
                    (team_id,),
                )
                if cur.fetchone() is None:
                    raise HTTPException(status_code=404, detail="Team not found")
    except psycopg2.IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="Cannot delete team — it has associated services or users",
        )
