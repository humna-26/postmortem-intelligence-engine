import psycopg2
import psycopg2.extras
from fastapi import APIRouter, HTTPException, Query

from backend.database.postgres import get_db, serialize

router = APIRouter()


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.get("/active-incidents")
def get_active_incidents():
    """Query v_active_incidents view — all non-closed incidents with SLA context."""
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT * FROM v_active_incidents")
            return serialize(cur.fetchall())


@router.get("/sla-compliance")
def get_sla_compliance(
    severity: str | None = Query(default=None),
    service_id: int | None = Query(default=None),
):
    """Query v_sla_compliance view — breach status per incident."""
    conditions = ["1=1"]
    params: list = []

    if severity is not None:
        conditions.append("severity = %s")
        params.append(severity)
    if service_id is not None:
        conditions.append("service_id = %s")
        params.append(service_id)

    where = " AND ".join(conditions)

    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                f"SELECT * FROM v_sla_compliance WHERE {where} ORDER BY detected_at DESC",
                params,
            )
            return serialize(cur.fetchall())


@router.get("/team-dashboard")
def get_team_dashboard(team_id: int | None = Query(default=None)):
    """Query v_team_dashboard view — per-team incident summary including MTTR and department info."""
    if team_id is not None:
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT v.*, t.department_id, d.department_name,
                           d.manager_id, u.full_name AS manager_name
                    FROM v_team_dashboard v
                    JOIN teams t ON v.team_id = t.team_id
                    LEFT JOIN departments d ON t.department_id = d.department_id
                    LEFT JOIN users u ON d.manager_id = u.user_id
                    WHERE v.team_id = %s
                    """,
                    (team_id,),
                )
                row = cur.fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Team not found")
        return serialize(row)

    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT v.*, t.department_id, d.department_name,
                       d.manager_id, u.full_name AS manager_name
                FROM v_team_dashboard v
                JOIN teams t ON v.team_id = t.team_id
                LEFT JOIN departments d ON t.department_id = d.department_id
                LEFT JOIN users u ON d.manager_id = u.user_id
                ORDER BY d.department_name NULLS LAST, v.team_name
                """
            )
            return serialize(cur.fetchall())


@router.get("/mttr/{incident_id}")
def get_mttr(incident_id: int):
    """Return MTTR in minutes for a specific incident using fn_compute_mttr."""
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT fn_compute_mttr(%s)", (incident_id,))
            result = cur.fetchone()
    if result is None:
        raise HTTPException(status_code=404, detail="Incident not found")

    mttr_val = result[0]
    resolved = mttr_val is not None and mttr_val != -1
    return {
        "incident_id": incident_id,
        "mttr_minutes": float(mttr_val) if resolved else None,
        "resolved": resolved,
    }


@router.get("/summary")
def get_summary():
    """Aggregate dashboard stats: totals, breakdown by severity and status."""
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            # Totals
            cur.execute(
                """
                SELECT
                    COUNT(*) AS total_incidents,
                    COUNT(CASE WHEN status NOT IN ('closed') THEN 1 END) AS active_incidents,
                    COUNT(CASE WHEN status = 'closed' THEN 1 END) AS closed_incidents,
                    COUNT(CASE WHEN severity = 'P1' THEN 1 END) AS p1_total,
                    COUNT(CASE WHEN severity = 'P2' THEN 1 END) AS p2_total,
                    COUNT(CASE WHEN severity = 'P3' THEN 1 END) AS p3_total,
                    COUNT(CASE WHEN severity = 'P4' THEN 1 END) AS p4_total,
                    ROUND(AVG(
                        CASE WHEN resolved_at IS NOT NULL
                            THEN EXTRACT(EPOCH FROM (resolved_at - detected_at)) / 60
                        END
                    )::NUMERIC, 2) AS overall_avg_mttr_minutes
                FROM incidents
                """
            )
            totals = serialize(cur.fetchone())

            # SLA breach count
            cur.execute(
                """
                SELECT COUNT(*) AS sla_breached_count
                FROM v_sla_compliance
                WHERE resolve_sla_met = FALSE
                """
            )
            sla_row = cur.fetchone()

            # Open postmortems
            cur.execute(
                "SELECT COUNT(*) AS open_postmortems FROM postmortems WHERE status != 'published'"
            )
            pm_row = cur.fetchone()

            # Overdue action items
            cur.execute(
                """
                SELECT COUNT(*) AS overdue_action_items
                FROM action_items
                WHERE status NOT IN ('completed', 'cancelled')
                  AND deadline < CURRENT_DATE
                """
            )
            ai_row = cur.fetchone()

    return {
        **totals,
        "sla_breached_count": sla_row["sla_breached_count"] if sla_row else 0,
        "open_postmortems": pm_row["open_postmortems"] if pm_row else 0,
        "overdue_action_items": ai_row["overdue_action_items"] if ai_row else 0,
    }


@router.get("/mttr-by-severity")
def mttr_by_severity():
    """Average MTTR grouped by severity across all resolved incidents."""
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT
                    severity,
                    COUNT(*) AS resolved_count,
                    ROUND(AVG(
                        EXTRACT(EPOCH FROM (resolved_at - detected_at)) / 60
                    )::NUMERIC, 2) AS avg_mttr_minutes,
                    ROUND(MIN(
                        EXTRACT(EPOCH FROM (resolved_at - detected_at)) / 60
                    )::NUMERIC, 2) AS min_mttr_minutes,
                    ROUND(MAX(
                        EXTRACT(EPOCH FROM (resolved_at - detected_at)) / 60
                    )::NUMERIC, 2) AS max_mttr_minutes
                FROM incidents
                WHERE resolved_at IS NOT NULL
                GROUP BY severity
                ORDER BY CASE severity
                    WHEN 'P1' THEN 1 WHEN 'P2' THEN 2 WHEN 'P3' THEN 3 WHEN 'P4' THEN 4
                END
                """
            )
            return serialize(cur.fetchall())
