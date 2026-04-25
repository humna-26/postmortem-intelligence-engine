from pymongo import MongoClient, ASCENDING, DESCENDING
from pymongo.database import Database
from pymongo.errors import OperationFailure

from backend.config import settings

_client: MongoClient | None = None
_db: Database | None = None


def get_mongo_db() -> Database:
    global _client, _db
    if _client is None:
        _client = MongoClient(settings.mongodb_uri)
        _db = _client[settings.mongodb_db]
    return _db


def init_indexes() -> None:
    db = get_mongo_db()

    def safe_create_index(collection, keys, **kwargs):
        try:
            collection.create_index(keys, **kwargs)
        except OperationFailure as e:
            if e.code == 85:  # IndexOptionsConflict - index exists with different name
                pass
            else:
                raise

    # investigation_notes
    safe_create_index(db.investigation_notes, [("incident_id", ASCENDING)])
    safe_create_index(db.investigation_notes, [("created_at", DESCENDING)])

    # metric_snapshots
    safe_create_index(db.metric_snapshots, [("incident_id", ASCENDING)])
    safe_create_index(
        db.metric_snapshots, [("incident_id", ASCENDING), ("timestamp", DESCENDING)]
    )

    # log_snippets
    safe_create_index(db.log_snippets, [("incident_id", ASCENDING)])
    safe_create_index(
        db.log_snippets, [("incident_id", ASCENDING), ("log_level", ASCENDING)]
    )

    # similarity cache — unique per incident, auto-expire after 1 hour
    safe_create_index(
        db.similar_incidents_cache, [("incident_id", ASCENDING)], unique=True
    )
    safe_create_index(
        db.similar_incidents_cache, [("cached_at", ASCENDING)], expireAfterSeconds=3600
    )


def close_mongo() -> None:
    global _client, _db
    if _client:
        _client.close()
        _client = None
        _db = None
