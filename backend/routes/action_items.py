import psycopg2
import psycopg2.extras
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from datetime import date, datetime

from backend.database.postgres import get_db, serialize

router = APIRouter()

VALID_PRIORITY = {"critical", "high", "medium", "low"}
VALID_STATUS = {"open", "in_progress", "completed", "cancelled"}


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class ActionItemCreate(BaseModel):
    postmortem_id: int
    description: str
    assignee_id: int
    priority: str = "medium"
    deadline: date


class ActionItemUpdate(BaseModel):
    description: str | None = None
    assignee_id: int | None = None
    priority: str | None = None
    status: str | None = None
    deadline: date | None = None
    completed_at: datetime | None = None


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.get("/overdue")
def list_overdue_action_items():
    """Return open/in_progress action items past their deadline."""
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT
                    ai.*,
                    u.full_name AS assignee_name,
                    u.email AS assignee_email,
                    p.incident_id
                FROM action_items ai
                JOIN users u ON ai.assignee_id = u.user_id
                JOIN postmortems p ON ai.postmortem_id = p.postmortem_id
                WHERE ai.status NOT IN ('completed', 'cancelled')
                  AND ai.deadline < CURRENT_DATE
                ORDER BY ai.priority, ai.deadline
                """
            )
            return serialize(cur.fetchall())


@router.get("/")
def list_action_items(
    postmortem_id: int | None = Query(default=None),
    assignee_id: int | None = Query(default=None),
    status: str | None = Query(default=None),
    priority: str | None = Query(default=None),
):
    conditions = ["1=1"]
    params: list = []

    if postmortem_id is not None:
        conditions.append("ai.postmortem_id = %s")
        params.append(postmortem_id)
    if assignee_id is not None:
        conditions.append("ai.assignee_id = %s")
        params.append(assignee_id)
    if status is not None:
        conditions.append("ai.status = %s")
        params.append(status)
    if priority is not None:
        conditions.append("ai.priority = %s")
        params.append(priority)

    where = " AND ".join(conditions)

    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                f"""
                SELECT
                    ai.*,
                    u.full_name AS assignee_name,
                    u.email AS assignee_email
                FROM action_items ai
                JOIN users u ON ai.assignee_id = u.user_id
                WHERE {where}
                ORDER BY
                    CASE ai.priority
                        WHEN 'critical' THEN 1 WHEN 'high' THEN 2
                        WHEN 'medium' THEN 3 WHEN 'low' THEN 4
                    END,
                    ai.deadline
                """,
                params,
            )
            return serialize(cur.fetchall())


@router.post("/", status_code=201)
def create_action_item(body: ActionItemCreate):
    if body.priority not in VALID_PRIORITY:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid priority. Must be one of: {', '.join(VALID_PRIORITY)}",
        )
    try:
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    """
                    INSERT INTO action_items
                        (postmortem_id, description, assignee_id, priority, deadline)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING *
                    """,
                    (
                        body.postmortem_id, body.description,
                        body.assignee_id, body.priority, body.deadline,
                    ),
                )
                return serialize(cur.fetchone())
    except psycopg2.IntegrityError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.get("/{action_id}")
def get_action_item(action_id: int):
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT ai.*, u.full_name AS assignee_name, u.email AS assignee_email
                FROM action_items ai
                JOIN users u ON ai.assignee_id = u.user_id
                WHERE ai.action_id = %s
                """,
                (action_id,),
            )
            row = cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Action item not found")
    return serialize(row)


@router.put("/{action_id}")
def update_action_item(action_id: int, body: ActionItemUpdate):
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    if not fields:
        raise HTTPException(status_code=400, detail="No fields provided for update")

    if "priority" in fields and fields["priority"] not in VALID_PRIORITY:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid priority. Must be one of: {', '.join(VALID_PRIORITY)}",
        )
    if "status" in fields and fields["status"] not in VALID_STATUS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid status. Must be one of: {', '.join(VALID_STATUS)}",
        )

    # Auto-set completed_at when marking as completed
    if fields.get("status") == "completed" and "completed_at" not in fields:
        fields["completed_at"] = datetime.utcnow()

    set_clause = ", ".join(f"{k} = %s" for k in fields)
    values = list(fields.values()) + [action_id]

    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                f"UPDATE action_items SET {set_clause} WHERE action_id = %s RETURNING *",
                values,
            )
            row = cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Action item not found")
    return serialize(row)


@router.delete("/{action_id}", status_code=204)
def delete_action_item(action_id: int):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM action_items WHERE action_id = %s RETURNING action_id",
                (action_id,),
            )
            if cur.fetchone() is None:
                raise HTTPException(status_code=404, detail="Action item not found")
