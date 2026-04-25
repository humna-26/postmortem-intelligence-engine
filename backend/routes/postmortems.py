import psycopg2
import psycopg2.extras
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from backend.database.postgres import get_db, serialize

router = APIRouter()

VALID_STATUS = {"draft", "in_review", "published"}


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class PostmortemCreate(BaseModel):
    incident_id: int
    summary: str
    root_cause: str
    impact_description: str | None = None
    lessons_learned: str | None = None
    author_id: int


class PostmortemUpdate(BaseModel):
    summary: str | None = None
    root_cause: str | None = None
    impact_description: str | None = None
    lessons_learned: str | None = None
    status: str | None = None


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.get("/")
def list_postmortems(
    status: str | None = Query(default=None),
    author_id: int | None = Query(default=None),
):
    conditions = ["1=1"]
    params: list = []

    if status is not None:
        conditions.append("p.status = %s")
        params.append(status)
    if author_id is not None:
        conditions.append("p.author_id = %s")
        params.append(author_id)

    where = " AND ".join(conditions)

    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                f"""
                SELECT
                    p.*,
                    i.title AS incident_title,
                    i.severity AS incident_severity,
                    u.full_name AS author_name
                FROM postmortems p
                JOIN incidents i ON p.incident_id = i.incident_id
                JOIN users u ON p.author_id = u.user_id
                WHERE {where}
                ORDER BY p.created_at DESC
                """,
                params,
            )
            return serialize(cur.fetchall())


@router.post("/", status_code=201)
def create_postmortem(body: PostmortemCreate):
    # Verify incident exists and is in a valid state for a postmortem
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT status FROM incidents WHERE incident_id = %s",
                (body.incident_id,),
            )
            inc = cur.fetchone()
    if inc is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    if inc[0] not in ("resolved", "closed"):
        raise HTTPException(
            status_code=400,
            detail="Postmortems can only be created for resolved or closed incidents",
        )

    try:
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    """
                    INSERT INTO postmortems
                        (incident_id, summary, root_cause, impact_description, lessons_learned, author_id)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING *
                    """,
                    (
                        body.incident_id, body.summary, body.root_cause,
                        body.impact_description, body.lessons_learned, body.author_id,
                    ),
                )
                return serialize(cur.fetchone())
    except psycopg2.IntegrityError as e:
        msg = str(e)
        if "unique" in msg.lower():
            raise HTTPException(
                status_code=409,
                detail="A postmortem already exists for this incident",
            )
        raise HTTPException(status_code=409, detail=msg)


@router.get("/{postmortem_id}")
def get_postmortem(postmortem_id: int):
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT
                    p.*,
                    i.title AS incident_title,
                    i.severity AS incident_severity,
                    i.status AS incident_status,
                    u.full_name AS author_name
                FROM postmortems p
                JOIN incidents i ON p.incident_id = i.incident_id
                JOIN users u ON p.author_id = u.user_id
                WHERE p.postmortem_id = %s
                """,
                (postmortem_id,),
            )
            row = cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Postmortem not found")
    return serialize(row)


@router.put("/{postmortem_id}")
def update_postmortem(postmortem_id: int, body: PostmortemUpdate):
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    if not fields:
        raise HTTPException(status_code=400, detail="No fields provided for update")
    if "status" in fields and fields["status"] not in VALID_STATUS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid status. Must be one of: {', '.join(VALID_STATUS)}",
        )

    set_clause = ", ".join(f"{k} = %s" for k in fields)
    values = list(fields.values()) + [postmortem_id]

    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                f"UPDATE postmortems SET {set_clause} WHERE postmortem_id = %s RETURNING *",
                values,
            )
            row = cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Postmortem not found")
    return serialize(row)


@router.post("/{postmortem_id}/publish")
def publish_postmortem(postmortem_id: int):
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                UPDATE postmortems
                SET status = 'published', published_at = CURRENT_TIMESTAMP
                WHERE postmortem_id = %s
                RETURNING *
                """,
                (postmortem_id,),
            )
            row = cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Postmortem not found")

    # Log to incident timeline
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO incident_timeline (incident_id, event_type, description)
                SELECT incident_id, 'postmortem_published',
                       'Post-mortem published for this incident'
                FROM postmortems WHERE postmortem_id = %s
                """,
                (postmortem_id,),
            )

    return serialize(row)


@router.delete("/{postmortem_id}", status_code=204)
def delete_postmortem(postmortem_id: int):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM postmortems WHERE postmortem_id = %s RETURNING postmortem_id",
                (postmortem_id,),
            )
            if cur.fetchone() is None:
                raise HTTPException(status_code=404, detail="Postmortem not found")
