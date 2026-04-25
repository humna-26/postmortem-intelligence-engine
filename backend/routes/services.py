import psycopg2
import psycopg2.extras
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from backend.database.postgres import get_db, serialize
from backend.services_layer.blast_radius import get_blast_radius

router = APIRouter()

VALID_CRITICALITY = {"critical", "high", "medium", "low"}
VALID_STATUS = {"active", "degraded", "down", "maintenance", "decommissioned"}
VALID_DEP_TYPES = {"runtime", "data", "auth", "config", "messaging"}


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class ServiceCreate(BaseModel):
    service_name: str
    description: str | None = None
    team_id: int
    criticality: str
    status: str = "active"


class ServiceUpdate(BaseModel):
    service_name: str | None = None
    description: str | None = None
    team_id: int | None = None
    criticality: str | None = None
    status: str | None = None


class DependencyCreate(BaseModel):
    upstream_id: int
    downstream_id: int
    dependency_type: str = "runtime"


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.get("/")
def list_services(
    team_id: int | None = Query(default=None),
    criticality: str | None = Query(default=None),
    status: str | None = Query(default=None),
):
    conditions = ["1=1"]
    params: list = []

    if team_id is not None:
        conditions.append("s.team_id = %s")
        params.append(team_id)
    if criticality is not None:
        conditions.append("s.criticality = %s")
        params.append(criticality)
    if status is not None:
        conditions.append("s.status = %s")
        params.append(status)

    where = " AND ".join(conditions)

    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                f"""
                SELECT s.*, t.team_name
                FROM services s
                JOIN teams t ON s.team_id = t.team_id
                WHERE {where}
                ORDER BY s.service_name
                """,
                params,
            )
            return serialize(cur.fetchall())


@router.post("/", status_code=201)
def create_service(body: ServiceCreate):
    if body.criticality not in VALID_CRITICALITY:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid criticality. Must be one of: {', '.join(VALID_CRITICALITY)}",
        )
    if body.status not in VALID_STATUS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid status. Must be one of: {', '.join(VALID_STATUS)}",
        )
    try:
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    """
                    INSERT INTO services (service_name, description, team_id, criticality, status)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING *
                    """,
                    (
                        body.service_name,
                        body.description,
                        body.team_id,
                        body.criticality,
                        body.status,
                    ),
                )
                return serialize(cur.fetchone())
    except psycopg2.IntegrityError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.get("/{service_id}")
def get_service(service_id: int):
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT s.*, t.team_name
                FROM services s
                JOIN teams t ON s.team_id = t.team_id
                WHERE s.service_id = %s
                """,
                (service_id,),
            )
            row = cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Service not found")
    return serialize(row)


@router.put("/{service_id}")
def update_service(service_id: int, body: ServiceUpdate):
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    if not fields:
        raise HTTPException(status_code=400, detail="No fields provided for update")

    if "criticality" in fields and fields["criticality"] not in VALID_CRITICALITY:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid criticality. Must be one of: {', '.join(VALID_CRITICALITY)}",
        )
    if "status" in fields and fields["status"] not in VALID_STATUS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid status. Must be one of: {', '.join(VALID_STATUS)}",
        )

    set_clause = ", ".join(f"{k} = %s" for k in fields)
    values = list(fields.values()) + [service_id]

    try:
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    f"UPDATE services SET {set_clause} WHERE service_id = %s RETURNING *",
                    values,
                )
                row = cur.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Service not found")
        return serialize(row)
    except psycopg2.IntegrityError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.delete("/{service_id}", status_code=204)
def delete_service(service_id: int):
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM services WHERE service_id = %s RETURNING service_id",
                    (service_id,),
                )
                if cur.fetchone() is None:
                    raise HTTPException(status_code=404, detail="Service not found")
    except psycopg2.IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="Cannot delete service — it has active incidents or escalation policies",
        )


# ---------------------------------------------------------------------------
# Blast radius (calls fn_impact_blast_radius via services_layer)
# ---------------------------------------------------------------------------

@router.get("/{service_id}/blast-radius")
def blast_radius(service_id: int):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT service_id FROM services WHERE service_id = %s", (service_id,)
            )
            if cur.fetchone() is None:
                raise HTTPException(status_code=404, detail="Service not found")

    return {"service_id": service_id, "affected_services": get_blast_radius(service_id)}


# ---------------------------------------------------------------------------
# Service dependencies CRUD
# ---------------------------------------------------------------------------

@router.get("/{service_id}/dependencies")
def get_dependencies(service_id: int):
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT
                    sd.*,
                    us.service_name AS upstream_name,
                    ds.service_name AS downstream_name
                FROM service_dependencies sd
                JOIN services us ON sd.upstream_id = us.service_id
                JOIN services ds ON sd.downstream_id = ds.service_id
                WHERE sd.upstream_id = %s OR sd.downstream_id = %s
                ORDER BY sd.created_at
                """,
                (service_id, service_id),
            )
            return serialize(cur.fetchall())


@router.post("/{service_id}/dependencies", status_code=201)
def add_dependency(service_id: int, body: DependencyCreate):
    if body.dependency_type not in VALID_DEP_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid dependency_type. Must be one of: {', '.join(VALID_DEP_TYPES)}",
        )
    if body.upstream_id == body.downstream_id:
        raise HTTPException(status_code=400, detail="A service cannot depend on itself")

    try:
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    """
                    INSERT INTO service_dependencies (upstream_id, downstream_id, dependency_type)
                    VALUES (%s, %s, %s)
                    RETURNING *
                    """,
                    (body.upstream_id, body.downstream_id, body.dependency_type),
                )
                return serialize(cur.fetchone())
    except psycopg2.IntegrityError:
        raise HTTPException(status_code=409, detail="Dependency already exists")


@router.delete("/{service_id}/dependencies/{dependency_id}", status_code=204)
def remove_dependency(service_id: int, dependency_id: int):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                DELETE FROM service_dependencies
                WHERE dependency_id = %s
                  AND (upstream_id = %s OR downstream_id = %s)
                RETURNING dependency_id
                """,
                (dependency_id, service_id, service_id),
            )
            if cur.fetchone() is None:
                raise HTTPException(status_code=404, detail="Dependency not found")
