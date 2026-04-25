import psycopg2
import psycopg2.extras
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.database.postgres import get_db, serialize

router = APIRouter()


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class EscalationPolicyCreate(BaseModel):
    service_id: int
    escalation_level: int
    notify_user_id: int
    notify_after_minutes: int


class EscalationPolicyUpdate(BaseModel):
    notify_user_id: int | None = None
    notify_after_minutes: int | None = None


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.post("/check")
def trigger_escalation_check():
    """
    Call sp_check_escalations() — finds SLA-breached open incidents and
    auto-assigns them to the next escalation level.
    """
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("CALL sp_check_escalations()")
    return {"status": "ok", "message": "Escalation check completed"}


@router.get("/policies")
def list_policies(service_id: int | None = None):
    conditions = ["1=1"]
    params: list = []

    if service_id is not None:
        conditions.append("ep.service_id = %s")
        params.append(service_id)

    where = " AND ".join(conditions)

    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                f"""
                SELECT
                    ep.*,
                    s.service_name,
                    u.full_name AS notify_user_name,
                    u.email AS notify_user_email
                FROM escalation_policies ep
                JOIN services s ON ep.service_id = s.service_id
                JOIN users u ON ep.notify_user_id = u.user_id
                WHERE {where}
                ORDER BY ep.service_id, ep.escalation_level
                """,
                params,
            )
            return serialize(cur.fetchall())


@router.post("/policies", status_code=201)
def create_policy(body: EscalationPolicyCreate):
    if not (1 <= body.escalation_level <= 5):
        raise HTTPException(
            status_code=400, detail="escalation_level must be between 1 and 5"
        )
    if body.notify_after_minutes <= 0:
        raise HTTPException(
            status_code=400, detail="notify_after_minutes must be positive"
        )
    try:
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    """
                    INSERT INTO escalation_policies
                        (service_id, escalation_level, notify_user_id, notify_after_minutes)
                    VALUES (%s, %s, %s, %s)
                    RETURNING *
                    """,
                    (
                        body.service_id, body.escalation_level,
                        body.notify_user_id, body.notify_after_minutes,
                    ),
                )
                return serialize(cur.fetchone())
    except psycopg2.IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="A policy for this service at this escalation level already exists",
        )


@router.get("/policies/{policy_id}")
def get_policy(policy_id: int):
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT ep.*, s.service_name, u.full_name AS notify_user_name
                FROM escalation_policies ep
                JOIN services s ON ep.service_id = s.service_id
                JOIN users u ON ep.notify_user_id = u.user_id
                WHERE ep.policy_id = %s
                """,
                (policy_id,),
            )
            row = cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Escalation policy not found")
    return serialize(row)


@router.put("/policies/{policy_id}")
def update_policy(policy_id: int, body: EscalationPolicyUpdate):
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    if not fields:
        raise HTTPException(status_code=400, detail="No fields provided for update")

    if "notify_after_minutes" in fields and fields["notify_after_minutes"] <= 0:
        raise HTTPException(
            status_code=400, detail="notify_after_minutes must be positive"
        )

    set_clause = ", ".join(f"{k} = %s" for k in fields)
    values = list(fields.values()) + [policy_id]

    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                f"UPDATE escalation_policies SET {set_clause} WHERE policy_id = %s RETURNING *",
                values,
            )
            row = cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Escalation policy not found")
    return serialize(row)


@router.delete("/policies/{policy_id}", status_code=204)
def delete_policy(policy_id: int):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM escalation_policies WHERE policy_id = %s RETURNING policy_id",
                (policy_id,),
            )
            if cur.fetchone() is None:
                raise HTTPException(status_code=404, detail="Escalation policy not found")
