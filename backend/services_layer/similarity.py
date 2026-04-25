from datetime import datetime, timezone
from decimal import Decimal

import psycopg2.extras

from backend.database.postgres import get_db, serialize
from backend.database.mongodb import get_mongo_db


def _call_sp_find_similar(incident_id: int) -> list[dict]:
    """
    Call sp_find_similar(incident_id) via a PostgreSQL refcursor.
    Must run inside a transaction (autocommit=False, which is the pool default).
    """
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "CALL sp_find_similar(%s, 'similar_results'::refcursor)",
                (incident_id,),
            )
            cur.execute('FETCH ALL FROM "similar_results"')
            rows = cur.fetchall()
    return serialize(rows)


def find_similar_incidents(incident_id: int) -> list[dict]:
    """
    Return similar past incidents for the given incident_id.
    Results are cached in MongoDB (TTL: 1 hour via index).
    On cache hit the stored list is returned directly.
    On cache miss sp_find_similar is called and the result is cached.
    """
    db = get_mongo_db()

    # --- Cache lookup ---
    cached = db.similar_incidents_cache.find_one({"incident_id": incident_id})
    if cached is not None:
        return cached["results"]

    # --- Call the stored procedure ---
    results = _call_sp_find_similar(incident_id)

    # --- Write to cache ---
    db.similar_incidents_cache.replace_one(
        {"incident_id": incident_id},
        {
            "incident_id": incident_id,
            "results": results,
            "cached_at": datetime.now(timezone.utc),
        },
        upsert=True,
    )

    return results


def invalidate_similarity_cache(incident_id: int) -> None:
    """Remove cached similarity results for an incident (call after tag changes)."""
    db = get_mongo_db()
    db.similar_incidents_cache.delete_one({"incident_id": incident_id})
