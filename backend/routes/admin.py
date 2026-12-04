"""Protected administrator dashboard APIs with strict server-side role verification."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from backend.automation.workflows import trigger_registration_confirmation_email
from backend.database.mongodb import get_db, serialize_doc
from backend.security.permissions import require_admin

router = APIRouter(tags=["Admin"])


class LeadUpdateRequest(BaseModel):
    lead_status: Literal[
        "new",
        "contacted",
        "qualified",
        "registration_confirmed",
        "enrollment_confirmed",
        "closed",
    ] | None = None
    lead_category: Literal["hot", "warm", "cold", "pending"] | None = None
    registration_status: Literal["Pending", "Confirmed", "Rejected"] | None = None
    enrollment_status: Literal["Not Enrolled", "Enrolment Confirmed"] | None = None
    payment_status: Literal["Not Applicable", "Pending", "Paid", "Failed"] | None = None
    admin_notes: str | None = Field(default=None, max_length=500)
    send_confirmation_email: bool = False


@router.get("/api/admin/overview")
def admin_overview(_admin: dict[str, Any] = Depends(require_admin)) -> dict[str, Any]:
    """Return database-backed counts for the admin dashboard."""
    db = get_db()
    all_leads = list(db["leads"].find({}))

    category_counts = Counter(doc.get("lead_category", "pending") for doc in all_leads)
    status_counts = Counter(doc.get("lead_status", "new") for doc in all_leads)
    course_counts = Counter(doc.get("course_interest", "Other") for doc in all_leads)

    total_logs = db["automation_logs"].count_documents({})
    sent_logs = db["automation_logs"].count_documents({"status": "sent"})
    failed_logs = db["automation_logs"].count_documents({"status": "failed"})

    return {
        "total_enquiries": len(all_leads),
        "new_enquiries": status_counts.get("new", 0),
        "categories": {
            "hot": category_counts.get("hot", 0),
            "warm": category_counts.get("warm", 0),
            "cold": category_counts.get("cold", 0),
            "pending": category_counts.get("pending", 0),
        },
        "statuses": dict(status_counts),
        "course_interest_summary": [
            {"course": course, "count": count}
            for course, count in course_counts.most_common(10)
        ],
        "automation": {
            "total_events": total_logs,
            "sent": sent_logs,
            "failed": failed_logs,
        },
    }


@router.get("/api/admin/leads")
def list_leads(
    q: str | None = Query(default=None, max_length=100),
    category: str | None = Query(default=None, max_length=20),
    lead_status: str | None = Query(default=None, max_length=40),
    course: str | None = Query(default=None, max_length=120),
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    """Search and filter student leads."""
    db = get_db()
    flt: dict[str, Any] = {}

    if category and category.lower() != "all":
        flt["lead_category"] = category.lower()
    if lead_status and lead_status.lower() != "all":
        flt["lead_status"] = lead_status.lower()
    if course and course.lower() != "all":
        flt["course_interest"] = {"$regex": course.strip(), "$options": "i"}
    if q and q.strip():
        term = q.strip()
        flt["$or"] = [
            {"name": {"$regex": term, "$options": "i"}},
            {"email": {"$regex": term, "$options": "i"}},
            {"lead_reference": {"$regex": term, "$options": "i"}},
            {"course_interest": {"$regex": term, "$options": "i"}},
        ]

    docs = list(db["leads"].find(flt).sort("created_at", -1))
    return {
        "leads": [serialize_doc(doc) for doc in docs],
        "count": len(docs),
    }


def _find_lead(db, lead_id: str) -> dict[str, Any] | None:
    doc = db["leads"].find_one({"lead_reference": lead_id})
    if not doc:
        doc = db["leads"].find_one({"_id": lead_id})
    if not doc:
        try:
            from bson import ObjectId

            if ObjectId.is_valid(lead_id):
                doc = db["leads"].find_one({"_id": ObjectId(lead_id)})
        except Exception:
            doc = None
    return doc


@router.patch("/api/admin/leads/{lead_id}")
def update_lead(
    lead_id: str,
    payload: LeadUpdateRequest,
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    """Update lead status, registration/enrolment flags, and optionally trigger confirmation email."""
    db = get_db()
    lead = _find_lead(db, lead_id)
    if not lead:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found.")

    updates: dict[str, Any] = {"updated_at": datetime.now(timezone.utc)}
    for field_name in (
        "lead_status",
        "lead_category",
        "registration_status",
        "enrollment_status",
        "payment_status",
        "admin_notes",
    ):
        val = getattr(payload, field_name)
        if val is not None:
            updates[field_name] = val

    db["leads"].update_one({"_id": lead["_id"]}, {"$set": updates})
    updated_lead = db["leads"].find_one({"_id": lead["_id"]})

    # Sync enrollment record when registration or enrolment is confirmed
    reg_status = updated_lead.get("registration_status")
    enr_status = updated_lead.get("enrollment_status")
    if reg_status == "Confirmed" or enr_status == "Enrolment Confirmed":
        student_user = db["users"].find_one({"email": updated_lead["email"]})
        course_doc = db["courses"].find_one(
            {"title": {"$regex": updated_lead.get("course_interest", ""), "$options": "i"}}
        )
        enr_doc = {
            "user_id": str(student_user["_id"]) if student_user else None,
            "student_email": updated_lead["email"],
            "lead_reference": updated_lead["lead_reference"],
            "course_id": str(course_doc["_id"]) if course_doc else None,
            "course_title": updated_lead.get("course_interest"),
            "registration_status": reg_status,
            "enrollment_status": enr_status,
            "payment_status": updated_lead.get("payment_status", "Not Applicable"),
            "updated_at": datetime.now(timezone.utc),
        }
        db["enrollments"].update_one(
            {"lead_reference": updated_lead["lead_reference"]},
            {"$set": enr_doc, "$setOnInsert": {"created_at": datetime.now(timezone.utc)}},
            upsert=True,
        )

    confirmation_log = None
    if payload.send_confirmation_email and reg_status == "Confirmed":
        confirmation_log = trigger_registration_confirmation_email(updated_lead)

    return {
        "lead": serialize_doc(updated_lead),
        "confirmation_email": confirmation_log,
    }


@router.get("/api/admin/logs")
def list_automation_logs(
    status_filter: str | None = Query(default=None, alias="status", max_length=40),
    lead_reference: str | None = Query(default=None, max_length=40),
    _admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    """View email automation delivery logs."""
    db = get_db()
    flt: dict[str, Any] = {}
    if status_filter and status_filter.lower() != "all":
        flt["status"] = status_filter
    if lead_reference and lead_reference.strip():
        flt["lead_reference"] = lead_reference.strip()

    docs = list(db["automation_logs"].find(flt).sort("created_at", -1).limit(200))
    return {
        "logs": [serialize_doc(doc) for doc in docs],
        "count": len(docs),
    }
