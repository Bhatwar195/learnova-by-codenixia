"""Course catalogue and course detail endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, status

from backend.database.mongodb import get_db, serialize_doc

router = APIRouter(tags=["Courses"])


@router.get("/api/courses")
def list_courses(
    track: str | None = Query(default=None, max_length=80),
    q: str | None = Query(default=None, max_length=100),
) -> dict[str, Any]:
    """List active Learnova courses with optional track and search filters."""
    db = get_db()
    flt: dict[str, Any] = {"is_active": True}
    if track and track.lower() != "all":
        flt["track"] = track
    if q and q.strip():
        term = q.strip()
        flt["$or"] = [
            {"title": {"$regex": term, "$options": "i"}},
            {"description": {"$regex": term, "$options": "i"}},
            {"course_code": {"$regex": term, "$options": "i"}},
        ]

    docs = list(db["courses"].find(flt).sort("course_code", 1))
    return {
        "courses": [serialize_doc(doc) for doc in docs],
        "count": len(docs),
    }


@router.get("/api/courses/{course_id}")
def get_course(course_id: str) -> dict[str, Any]:
    """Fetch a single course by database ID or course_code."""
    db = get_db()
    doc = db["courses"].find_one({"course_code": course_id.upper(), "is_active": True})
    if not doc:
        doc = db["courses"].find_one({"_id": course_id, "is_active": True})
    if not doc:
        try:
            from bson import ObjectId

            if ObjectId.is_valid(course_id):
                doc = db["courses"].find_one({"_id": ObjectId(course_id), "is_active": True})
        except Exception:
            doc = None

    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")

    return {"course": serialize_doc(doc)}
