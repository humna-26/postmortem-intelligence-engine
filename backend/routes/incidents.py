import psycopg2
import psycopg2.extras
from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel
from datetime import datetime

from backend.database.postgres import get_db, serialize
from backend.services_layer.similarity import find_similar_incidents
from backend.services_layer.blast_radius import get_blast_radius
from backend.permissions import get_acting_user_optional, can_reopen_incident

router = APIRouter()

VALID_SEVERITY = {"P1", "P2", "P3", "P4"}
VALID_STATUS = {"open", "acknowledged", "investigating", "resolved", "closed"}

# Allowed next states for each current state
VALID_TRANSITIONS: dict[str, list[str]] = {
    "open": ["acknowledged"],
    "acknowledged": ["investigating"],
    "investigating": ["resolved"],
    "resolved": ["closed"],
    "closed": ["open"],
}


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class IncidentCreate(BaseModel):
    title: str
    description: str | None = None
    severity: str
    service_id: int
    reported_by: int
    assigned_to: int | None = None
    detected_at: datetime | None = None


class IncidentUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    severity: str | None = None
    assigned_to: int | None = None


class StatusTransition(BaseModel):
    new_status: str


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.get("/search")
def search_incidents(
    severity: str | None = Query(default=None),
    status: str | None = Query(default=None),
    service_id: int | None = Query(default=None),
    from_date: datetime | None = Query(default=None),
    to_date: datetime | None = Query(default=None),
):
    """Call fn_search_incidents() — dynamic SQL search with optional filters."""
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT * FROM fn_search_incidents(%s, %s, %s, %s, %s)",
                (severity, status, service_id, from_date, to_date),
            )
            return serialize(cur.fetchall())


@router.get("/overdue")
def list_overdue_incidents():
    """Return open/acknowledged incidents that have exceeded their SLA resolution window."""
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT
                    i.incident_id, i.title, i.severity, i.status,
                    i.detected_at, s.service_name,
                    sla.max_resolve_min,
                    ROUND(
                        EXTRACT(EPOCH FROM (CURRENT_TIMESTAMP - i.detected_at)) / 60
                    )::int AS elapsed_minutes
                FROM incidents i
                JOIN services s ON i.service_id = s.service_id
                JOIN sla_config sla ON i.severity = sla.severity
                WHERE i.status NOT IN ('resolved', 'closed')
                  AND EXTRACT(EPOCH FROM (CURRENT_TIMESTAMP - i.detected_at)) / 60
                      > sla.max_resolve_min
                ORDER BY i.severity, i.detected_at
                """
            )
            return serialize(cur.fetchall())


@router.get("/")
def list_incidents(
    severity: str | None = Query(default=None),
    status: str | None = Query(default=None),
    service_id: int | None = Query(default=None),
    assigned_to: int | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    x_user_id: str | None = Header(default=None),
):
    conditions = ["1=1"]
    params: list = []

    if severity is not None:
        conditions.append("i.severity = %s")
        params.append(severity)
    if status is not None:
        conditions.append("i.status = %s")
        params.append(status)
    if service_id is not None:
        conditions.append("i.service_id = %s")
        params.append(service_id)
    if assigned_to is not None:
        conditions.append("i.assigned_to = %s")
        params.append(assigned_to)

    # Role-based filtering: scope incidents to what the acting user is allowed to see
    actor = get_acting_user_optional(x_user_id)
    if actor is not None:
        actor_role = actor["role"]
        if actor_role == "manager":
            # dept_id comes from the departments JOIN (manager_id match);
            # fall back to the user's own department_id column
            dept_id = actor.get("dept_id") or actor.get("department_id")
            if dept_id:
                conditions.append("t.department_id = %s")
                params.append(dept_id)
        elif actor_role in ("lead", "senior_engineer", "engineer"):
            team_id = actor.get("team_id")
            if team_id:
                conditions.append("t.team_id = %s")
                params.append(team_id)
        # admin: no additional filter

    where = " AND ".join(conditions)
    params += [limit, offset]

    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                f"""
                SELECT
                    i.*,
                    s.service_name,
                    t.team_name,
                    u1.full_name AS assigned_to_name,
                    u2.full_name AS reported_by_name
                FROM incidents i
                JOIN services s ON i.service_id = s.service_id
                JOIN teams t ON s.team_id = t.team_id
                LEFT JOIN users u1 ON i.assigned_to = u1.user_id
                JOIN users u2 ON i.reported_by = u2.user_id
                WHERE {where}
                ORDER BY
                    CASE i.severity WHEN 'P1' THEN 1 WHEN 'P2' THEN 2
                                    WHEN 'P3' THEN 3 WHEN 'P4' THEN 4 END,
                    i.detected_at DESC
                LIMIT %s OFFSET %s
                """,
                params,
            )
            return serialize(cur.fetchall())


@router.post("/", status_code=201)
def create_incident(body: IncidentCreate):
    if body.severity not in VALID_SEVERITY:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid severity. Must be one of: {', '.join(VALID_SEVERITY)}",
        )
    # Default assigned_to to the reporter if not explicitly provided
    assigned_to = body.assigned_to if body.assigned_to is not None else body.reported_by
    try:
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                if body.detected_at:
                    cur.execute(
                        """
                        INSERT INTO incidents
                            (title, description, severity, service_id, reported_by, assigned_to, detected_at)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        RETURNING *
                        """,
                        (
                            body.title, body.description, body.severity,
                            body.service_id, body.reported_by, assigned_to,
                            body.detected_at,
                        ),
                    )
                else:
                    cur.execute(
                        """
                        INSERT INTO incidents
                            (title, description, severity, service_id, reported_by, assigned_to)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        RETURNING *
                        """,
                        (
                            body.title, body.description, body.severity,
                            body.service_id, body.reported_by, assigned_to,
                        ),
                    )
                return serialize(cur.fetchone())
    except psycopg2.IntegrityError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.get("/{incident_id}")
def get_incident(incident_id: int):
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT
                    i.*,
                    s.service_name, s.criticality AS service_criticality,
                    t.team_name,
                    u1.full_name AS assigned_to_name,
                    u2.full_name AS reported_by_name
                FROM incidents i
                JOIN services s ON i.service_id = s.service_id
                JOIN teams t ON s.team_id = t.team_id
                LEFT JOIN users u1 ON i.assigned_to = u1.user_id
                JOIN users u2 ON i.reported_by = u2.user_id
                WHERE i.incident_id = %s
                """,
                (incident_id,),
            )
            row = cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    return serialize(row)


@router.put("/{incident_id}")
def update_incident(incident_id: int, body: IncidentUpdate):
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    if not fields:
        raise HTTPException(status_code=400, detail="No fields provided for update")

    if "severity" in fields and fields["severity"] not in VALID_SEVERITY:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid severity. Must be one of: {', '.join(VALID_SEVERITY)}",
        )

    set_clause = ", ".join(f"{k} = %s" for k in fields)
    values = list(fields.values()) + [incident_id]

    try:
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    f"UPDATE incidents SET {set_clause} WHERE incident_id = %s RETURNING *",
                    values,
                )
                row = cur.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Incident not found")
        return serialize(row)
    except psycopg2.IntegrityError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.delete("/{incident_id}", status_code=204)
def delete_incident(incident_id: int):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM incidents WHERE incident_id = %s RETURNING incident_id",
                (incident_id,),
            )
            if cur.fetchone() is None:
                raise HTTPException(status_code=404, detail="Incident not found")


# ---------------------------------------------------------------------------
# Status transitions
# ---------------------------------------------------------------------------

@router.post("/{incident_id}/transition")
def transition_status(
    incident_id: int,
    body: StatusTransition,
    x_user_id: str | None = Header(default=None),
):
    new_status = body.new_status
    if new_status not in VALID_STATUS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid status. Must be one of: {', '.join(VALID_STATUS)}",
        )

    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT status FROM incidents WHERE incident_id = %s",
                (incident_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Incident not found")

            current_status = row["status"]
            allowed = VALID_TRANSITIONS.get(current_status, [])
            if new_status not in allowed:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Cannot transition from '{current_status}' to '{new_status}'. "
                        f"Allowed transitions: {allowed or 'none (terminal state)'}"
                    ),
                )

            # Reopening a closed incident requires lead-or-above
            if current_status == "closed" and new_status == "open":
                actor = get_acting_user_optional(x_user_id)
                if actor is None or not can_reopen_incident(actor):
                    raise HTTPException(
                        status_code=403,
                        detail=(
                            "Insufficient permissions. "
                            "Only team leads and above can reopen incidents."
                        ),
                    )

            cur.execute(
                "UPDATE incidents SET status = %s WHERE incident_id = %s RETURNING *",
                (new_status, incident_id),
            )
            return serialize(cur.fetchone())


# ---------------------------------------------------------------------------
# SLA status (calls fn_sla_status)
# ---------------------------------------------------------------------------

@router.get("/{incident_id}/sla-status")
def get_sla_status(incident_id: int):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT fn_sla_status(%s)", (incident_id,))
            result = cur.fetchone()
    if result is None or result[0] is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    return {"incident_id": incident_id, "sla_status": result[0]}


# ---------------------------------------------------------------------------
# MTTR (calls fn_compute_mttr)
# ---------------------------------------------------------------------------

@router.get("/{incident_id}/mttr")
def get_mttr(incident_id: int):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT fn_compute_mttr(%s)", (incident_id,))
            result = cur.fetchone()
    if result is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    mttr = result[0]
    return {
        "incident_id": incident_id,
        "mttr_minutes": float(mttr) if mttr is not None else None,
        "resolved": mttr != -1 if mttr is not None else False,
    }


# ---------------------------------------------------------------------------
# Similar incidents (calls sp_find_similar via services_layer, caches to MongoDB)
# ---------------------------------------------------------------------------

@router.get("/{incident_id}/similar")
def similar_incidents(incident_id: int):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT incident_id FROM incidents WHERE incident_id = %s",
                (incident_id,),
            )
            if cur.fetchone() is None:
                raise HTTPException(status_code=404, detail="Incident not found")

    results = find_similar_incidents(incident_id)
    return {"incident_id": incident_id, "similar": results}


# ---------------------------------------------------------------------------
# Blast radius (downstream services affected by this incident's service)
# ---------------------------------------------------------------------------

@router.get("/{incident_id}/blast-radius")
def blast_radius_for_incident(incident_id: int):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT service_id FROM incidents WHERE incident_id = %s",
                (incident_id,),
            )
            row = cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    service_id = row[0]
    if service_id is None:
        return []
    return get_blast_radius(service_id)


# ---------------------------------------------------------------------------
# Audit log
# ---------------------------------------------------------------------------

@router.get("/{incident_id}/audit-log")
def get_audit_log(incident_id: int):
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT al.*, u.full_name AS changed_by_name
                FROM incident_audit_log al
                LEFT JOIN users u ON al.changed_by = u.user_id
                WHERE al.incident_id = %s
                ORDER BY al.changed_at DESC
                """,
                (incident_id,),
            )
            return serialize(cur.fetchall())


# ---------------------------------------------------------------------------
# Incident tags
# ---------------------------------------------------------------------------

@router.get("/{incident_id}/tags")
def get_incident_tags(incident_id: int):
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT t.*
                FROM tags t
                JOIN incident_tags it ON t.tag_id = it.tag_id
                WHERE it.incident_id = %s
                ORDER BY t.tag_name
                """,
                (incident_id,),
            )
            return serialize(cur.fetchall())


@router.post("/{incident_id}/tags/{tag_id}", status_code=201)
def add_tag_to_incident(incident_id: int, tag_id: int):
    try:
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    """
                    INSERT INTO incident_tags (incident_id, tag_id)
                    VALUES (%s, %s)
                    ON CONFLICT DO NOTHING
                    RETURNING incident_id, tag_id
                    """,
                    (incident_id, tag_id),
                )
                row = cur.fetchone()
        return {"incident_id": incident_id, "tag_id": tag_id, "added": row is not None}
    except psycopg2.IntegrityError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.delete("/{incident_id}/tags/{tag_id}", status_code=204)
def remove_tag_from_incident(incident_id: int, tag_id: int):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM incident_tags WHERE incident_id = %s AND tag_id = %s RETURNING incident_id",
                (incident_id, tag_id),
            )
            if cur.fetchone() is None:
                raise HTTPException(status_code=404, detail="Tag not found on this incident")
