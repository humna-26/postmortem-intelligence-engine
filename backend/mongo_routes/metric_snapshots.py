from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from backend.database.mongodb import get_mongo_db

router = APIRouter()

COLLECTION = "metric_snapshots"

VALID_SNAPSHOT_TYPES = {"cpu", "memory", "disk", "error_rate", "latency", "throughput", "custom"}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _doc_to_dict(doc: dict) -> dict:
    doc["id"] = str(doc.pop("_id"))
    return doc


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class MetricCreate(BaseModel):
    service_id: int | None = None
    metric_name: str
    value: float
    unit: str | None = None
    snapshot_type: str = "custom"


# ---------------------------------------------------------------------------
# Routes  (prefix "/api/mongo/metrics" applied in main.py)
# ---------------------------------------------------------------------------

@router.get("/incidents/{incident_id}")
def list_snapshots(
    incident_id: int,
    snapshot_type: str | None = Query(default=None),
    service_id: int | None = Query(default=None),
):
    query: dict = {"incident_id": incident_id}
    if snapshot_type is not None:
        query["snapshot_type"] = snapshot_type
    if service_id is not None:
        query["service_id"] = service_id

    db = get_mongo_db()
    docs = list(
        db[COLLECTION].find(query, sort=[("timestamp", -1)])
    )
    return [_doc_to_dict(d) for d in docs]


@router.post("/incidents/{incident_id}", status_code=201)
def create_snapshot(incident_id: int, body: MetricCreate):
    if body.snapshot_type not in VALID_SNAPSHOT_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid snapshot_type. Must be one of: {', '.join(VALID_SNAPSHOT_TYPES)}",
        )
    doc = {
        "incident_id": incident_id,
        "service_id": body.service_id,
        "metric_name": body.metric_name,
        "value": body.value,
        "unit": body.unit,
        "snapshot_type": body.snapshot_type,
        "timestamp": datetime.now(timezone.utc),
    }
    db = get_mongo_db()
    result = db[COLLECTION].insert_one(doc)
    doc["id"] = str(result.inserted_id)
    doc.pop("_id", None)
    return doc


@router.get("/{snapshot_id}")
def get_snapshot(snapshot_id: str):
    if not ObjectId.is_valid(snapshot_id):
        raise HTTPException(status_code=400, detail="Invalid snapshot ID format")
    db = get_mongo_db()
    doc = db[COLLECTION].find_one({"_id": ObjectId(snapshot_id)})
    if doc is None:
        raise HTTPException(status_code=404, detail="Metric snapshot not found")
    return _doc_to_dict(doc)


@router.delete("/{snapshot_id}", status_code=204)
def delete_snapshot(snapshot_id: str):
    if not ObjectId.is_valid(snapshot_id):
        raise HTTPException(status_code=400, detail="Invalid snapshot ID format")
    db = get_mongo_db()
    result = db[COLLECTION].delete_one({"_id": ObjectId(snapshot_id)})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Metric snapshot not found")
