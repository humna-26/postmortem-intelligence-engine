import psycopg2.extras
from backend.database.postgres import get_db, serialize


def get_blast_radius(service_id: int) -> list[dict]:
    """
    Call fn_impact_blast_radius(service_id) — recursive CTE that walks
    the service dependency graph and returns all downstream affected services.
    """
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT * FROM fn_impact_blast_radius(%s)",
                (service_id,),
            )
            return serialize(cur.fetchall())
