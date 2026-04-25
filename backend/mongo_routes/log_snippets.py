from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from backend.database.mongodb import get_mongo_db

router = APIRouter()

COLLECTION = "log_snippets"

VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARN", "ERROR", "FATAL"}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _doc_to_dict(doc: dict) -> dict:
    doc["id"] = str(doc.pop("_id"))
    return doc


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class LogCreate(BaseModel):
    log_level: str
    source: str
    message: str
    context: dict | None = None


# ---------------------------------------------------------------------------
# Routes  (prefix "/api/mongo/logs" applied in main.py)
# ---------------------------------------------------------------------------

@router.get("/incidents/{incident_id}")
def list_logs(
    incident_id: int,
    log_level: str | None = Query(default=None),
    source: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=1000),
):
    query: dict = {"incident_id": incident_id}
    if log_level is not None:
        query["log_level"] = log_level.upper()
    if source is not None:
        query["source"] = source

    db = get_mongo_db()
    docs = list(
        db[COLLECTION].find(query, sort=[("timestamp", -1)]).limit(limit)
    )
    return [_doc_to_dict(d) for d in docs]


@router.post("/incidents/{incident_id}", status_code=201)
def create_log(incident_id: int, body: LogCreate):
    level = body.log_level.upper()
    if level not in VALID_LOG_LEVELS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid log_level. Must be one of: {', '.join(VALID_LOG_LEVELS)}",
        )
    doc = {
        "incident_id": incident_id,
        "log_level": level,
        "source": body.source,
        "message": body.message,
        "context": body.context or {},
        "timestamp": datetime.now(timezone.utc),
    }
    db = get_mongo_db()
    result = db[COLLECTION].insert_one(doc)
    doc["id"] = str(result.inserted_id)
    doc.pop("_id", None)
    return doc


@router.get("/{log_id}")
def get_log(log_id: str):
    if not ObjectId.is_valid(log_id):
        raise HTTPException(status_code=400, detail="Invalid log ID format")
    db = get_mongo_db()
    doc = db[COLLECTION].find_one({"_id": ObjectId(log_id)})
    if doc is None:
        raise HTTPException(status_code=404, detail="Log snippet not found")
    return _doc_to_dict(doc)


@router.delete("/{log_id}", status_code=204)
def delete_log(log_id: str):
    if not ObjectId.is_valid(log_id):
        raise HTTPException(status_code=400, detail="Invalid log ID format")
    db = get_mongo_db()
    result = db[COLLECTION].delete_one({"_id": ObjectId(log_id)})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Log snippet not found")
