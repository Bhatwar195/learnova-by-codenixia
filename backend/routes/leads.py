"""Student enquiry and lead capture endpoints."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, status
from pydantic import BaseModel, Field, field_validator

from backend.agents.lead_graph import qualify_lead
from backend.automation.workflows import trigger_new_enquiry_emails
from backend.config import get_settings
from backend.database.mongodb import get_db

router = APIRouter(tags=["Leads"])


class LeadEnquiryRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    email: str = Field(..., max_length=160)
    phone: str = Field(..., min_length=7, max_length=25)
    education: str = Field(..., min_length=2, max_length=120)
    academic_year: str = Field(..., min_length=1, max_length=80)
    course_interest: str = Field(..., min_length=2, max_length=120)
    career_objective: str = Field(..., min_length=3, max_length=250)
    message: str = Field(default="", max_length=600)

    @field_validator("name", "education", "academic_year", "course_interest", "career_objective", "message")
    @classmethod
    def clean_text(cls, value: str) -> str:
        return " ".join(value.strip().split())

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        try:
            info = validate_email(value.strip(), check_deliverability=False)
            return info.normalized.lower()
        except EmailNotValidError as exc:
            raise ValueError(f"Invalid email address: {exc}") from exc

    @field_validator("phone")
    @classmethod
    def normalize_phone(cls, value: str) -> str:
        raw = value.strip()
        has_plus = raw.startswith("+")
        digits = re.sub(r"\D", "", raw)
        if len(digits) < 7 or len(digits) > 15:
            raise ValueError("Phone number must contain between 7 and 15 digits.")
        return f"+{digits}" if has_plus else digits


def _generate_lead_reference() -> str:
    date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    suffix = uuid.uuid4().hex[:4].upper()
    return f"LRN-{date_part}-{suffix}"


@router.post("/api/leads", status_code=status.HTTP_201_CREATED)
def submit_enquiry(payload: LeadEnquiryRequest) -> dict[str, Any]:
    """Validate, deduplicate, qualify via LangGraph, persist, and trigger Brevo emails."""
    settings = get_settings()
    db = get_db()
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=settings.DEDUP_WINDOW_HOURS)

    # Deduplication policy: prevent duplicate submissions for the SAME email + SAME course within 24h,
    # while allowing a student to legitimately enquire about a different course.
    existing = db["leads"].find_one(
        {
            "email": payload.email,
            "course_interest_normalized": payload.course_interest.lower(),
            "created_at": {"$gte": cutoff},
        }
    )
    if existing:
        return {
            "duplicate": True,
            "lead_reference": existing["lead_reference"],
            "lead_category": existing.get("lead_category", "pending"),
            "message": (
                f"We already received your enquiry for '{payload.course_interest}' within the last "
                f"{settings.DEDUP_WINDOW_HOURS} hours under reference {existing['lead_reference']}."
            ),
            "email_automation": {"status": "skipped_duplicate_enquiry"},
        }

    lead_reference = _generate_lead_reference()
    while db["leads"].find_one({"lead_reference": lead_reference}):
        lead_reference = _generate_lead_reference()

    # Run LangGraph lead qualification (returns safe fallback on LLM unavailability)
    qualification = qualify_lead(payload.model_dump())

    lead_doc = {
        "lead_reference": lead_reference,
        "name": payload.name,
        "email": payload.email,
        "phone": payload.phone,
        "education": payload.education,
        "academic_year": payload.academic_year,
        "course_interest": payload.course_interest,
        "course_interest_normalized": payload.course_interest.lower(),
        "career_objective": payload.career_objective,
        "message": payload.message,
        "lead_category": qualification["lead_category"],
        "ai_reason": qualification["ai_reason"],
        "suggested_next_action": qualification["suggested_next_action"],
        "lead_status": "new",
        "registration_status": "Pending",
        "enrollment_status": "Not Enrolled",
        "payment_status": "Not Applicable",
        "admin_notes": "",
        "created_at": now,
        "updated_at": now,
    }
    db["leads"].insert_one(lead_doc)

    # Backend executes authorized Brevo email automation
    email_result = trigger_new_enquiry_emails(lead_doc)

    return {
        "duplicate": False,
        "lead_reference": lead_reference,
        "lead_category": lead_doc["lead_category"],
        "suggested_next_action": lead_doc["suggested_next_action"],
        "message": f"Thank you, {payload.name}. Your enquiry has been recorded with reference {lead_reference}.",
        "email_automation": {
            "student_acknowledgement": email_result["student_acknowledgement"].get("status"),
            "admin_notification": email_result["admin_notification"].get("status"),
        },
    }
