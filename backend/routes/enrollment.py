"""Student self-service enrolment and enquiry tracking endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from backend.database.mongodb import get_db, serialize_doc
from backend.security.permissions import get_current_user

router = APIRouter(tags=["Student"])


@router.get("/api/student/enrollments")
def get_my_enrollments(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    """Return only the authenticated student's own enquiries and enrolment records."""
    db = get_db()
    email = current_user["email"]
    user_id = current_user["id"]

    enrol_docs = list(db["enrollments"].find({"user_id": user_id}).sort("created_at", -1))
    lead_docs = list(db["leads"].find({"email": email}).sort("created_at", -1))

    return {
        "enrollments": [serialize_doc(doc) for doc in enrol_docs],
        "enquiries": [
            {
                "lead_reference": doc.get("lead_reference"),
                "course_interest": doc.get("course_interest"),
                "lead_status": doc.get("lead_status"),
                "registration_status": doc.get("registration_status", "Pending"),
                "enrollment_status": doc.get("enrollment_status", "Not Enrolled"),
                "payment_status": doc.get("payment_status", "Not Applicable"),
                "created_at": serialize_doc(doc).get("created_at"),
            }
            for doc in lead_docs
        ],
    }
