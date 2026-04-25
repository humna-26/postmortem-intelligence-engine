import psycopg2
import psycopg2.extras
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.database.postgres import get_db, serialize

router = APIRouter()


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class TagCreate(BaseModel):
    tag_name: str


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.get("/")
def list_tags():
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT t.*, COUNT(it.incident_id) AS usage_count
                FROM tags t
                LEFT JOIN incident_tags it ON t.tag_id = it.tag_id
                GROUP BY t.tag_id, t.tag_name
                ORDER BY t.tag_name
                """
            )
            return serialize(cur.fetchall())


@router.post("/", status_code=201)
def create_tag(body: TagCreate):
    try:
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    "INSERT INTO tags (tag_name) VALUES (%s) RETURNING *",
                    (body.tag_name.lower().strip(),),
                )
                return serialize(cur.fetchone())
    except psycopg2.IntegrityError:
        raise HTTPException(status_code=409, detail="Tag already exists")


@router.get("/{tag_id}")
def get_tag(tag_id: int):
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT * FROM tags WHERE tag_id = %s", (tag_id,))
            row = cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Tag not found")
    return serialize(row)


@router.delete("/{tag_id}", status_code=204)
def delete_tag(tag_id: int):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM tags WHERE tag_id = %s RETURNING tag_id",
                (tag_id,),
            )
            if cur.fetchone() is None:
                raise HTTPException(status_code=404, detail="Tag not found")
