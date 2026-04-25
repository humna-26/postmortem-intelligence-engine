from datetime import datetime, timezone

from bson import ObjectId
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.database.mongodb import get_mongo_db

router = APIRouter()

COLLECTION = "investigation_notes"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _doc_to_dict(doc: dict) -> dict:
    doc["id"] = str(doc.pop("_id"))
    return doc


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class NoteCreate(BaseModel):
    content: str
    author: str
    tags: list[str] = []


class NoteUpdate(BaseModel):
    content: str | None = None
    tags: list[str] | None = None


# ---------------------------------------------------------------------------
# Routes  (prefix "/api/mongo/notes" applied in main.py)
# ---------------------------------------------------------------------------

@router.get("/incidents/{incident_id}")
def list_notes(incident_id: int):
    db = get_mongo_db()
    docs = list(
        db[COLLECTION].find(
            {"incident_id": incident_id},
            sort=[("created_at", -1)],
        )
    )
    return [_doc_to_dict(d) for d in docs]


@router.post("/incidents/{incident_id}", status_code=201)
def create_note(incident_id: int, body: NoteCreate):
    now = datetime.now(timezone.utc)
    doc = {
        "incident_id": incident_id,
        "content": body.content,
        "author": body.author,
        "tags": body.tags,
        "created_at": now,
        "updated_at": now,
    }
    db = get_mongo_db()
    result = db[COLLECTION].insert_one(doc)
    doc["id"] = str(result.inserted_id)
    doc.pop("_id", None)
    return doc


@router.get("/{note_id}")
def get_note(note_id: str):
    if not ObjectId.is_valid(note_id):
        raise HTTPException(status_code=400, detail="Invalid note ID format")
    db = get_mongo_db()
    doc = db[COLLECTION].find_one({"_id": ObjectId(note_id)})
    if doc is None:
        raise HTTPException(status_code=404, detail="Note not found")
    return _doc_to_dict(doc)


@router.put("/{note_id}")
def update_note(note_id: str, body: NoteUpdate):
    if not ObjectId.is_valid(note_id):
        raise HTTPException(status_code=400, detail="Invalid note ID format")

    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(status_code=400, detail="No fields provided for update")

    updates["updated_at"] = datetime.now(timezone.utc)

    db = get_mongo_db()
    result = db[COLLECTION].find_one_and_update(
        {"_id": ObjectId(note_id)},
        {"$set": updates},
        return_document=True,
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Note not found")
    return _doc_to_dict(result)


@router.delete("/{note_id}", status_code=204)
def delete_note(note_id: str):
    if not ObjectId.is_valid(note_id):
        raise HTTPException(status_code=400, detail="Invalid note ID format")
    db = get_mongo_db()
    result = db[COLLECTION].delete_one({"_id": ObjectId(note_id)})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Note not found")
