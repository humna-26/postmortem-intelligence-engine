import psycopg2
import psycopg2.extras
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.database.postgres import get_db, serialize

router = APIRouter()

VALID_EVENT_TYPES = {
    "created", "acknowledged", "assigned", "escalated",
    "status_change", "severity_change", "comment",
    "investigation_update", "resolved", "closed",
    "action_item_created", "postmortem_published",
}


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class TimelineEventCreate(BaseModel):
    user_id: int | None = None
    event_type: str
    description: str


# ---------------------------------------------------------------------------
# Routes  (prefix "/api/incidents" is applied in main.py)
# ---------------------------------------------------------------------------

@router.get("/{incident_id}/timeline")
def get_timeline(incident_id: int):
    """Return all timeline events for an incident, ordered oldest-first."""
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            # Verify incident exists
            cur.execute(
                "SELECT incident_id FROM incidents WHERE incident_id = %s",
                (incident_id,),
            )
            if cur.fetchone() is None:
                raise HTTPException(status_code=404, detail="Incident not found")

            cur.execute(
                """
                SELECT
                    tl.*,
                    u.full_name AS actor_name
                FROM incident_timeline tl
                LEFT JOIN users u ON tl.user_id = u.user_id
                WHERE tl.incident_id = %s
                ORDER BY tl.created_at ASC
                """,
                (incident_id,),
            )
            return serialize(cur.fetchall())


@router.post("/{incident_id}/timeline", status_code=201)
def add_timeline_event(incident_id: int, body: TimelineEventCreate):
    """Manually add a comment or investigation update to the incident timeline."""
    if body.event_type not in VALID_EVENT_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid event_type. Must be one of: {', '.join(sorted(VALID_EVENT_TYPES))}",
        )

    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT incident_id FROM incidents WHERE incident_id = %s",
                (incident_id,),
            )
            if cur.fetchone() is None:
                raise HTTPException(status_code=404, detail="Incident not found")

            cur.execute(
                """
                INSERT INTO incident_timeline (incident_id, user_id, event_type, description)
                VALUES (%s, %s, %s, %s)
                RETURNING *
                """,
                (incident_id, body.user_id, body.event_type, body.description),
            )
            return serialize(cur.fetchone())
