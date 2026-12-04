"""Idempotent email automation workflows with MongoDB/fallback logging."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from backend.automation.email_service import render_branded_email_html, send_transactional_email
from backend.config import get_settings
from backend.database.mongodb import get_db

logger = logging.getLogger(__name__)


def _dispatch_once(
    event_id: str,
    event_type: str,
    lead_reference: str,
    recipient_email: str,
    recipient_name: str,
    subject: str,
    html_content: str,
) -> dict[str, Any]:
    """Prevent duplicate sends using event_id and log every attempt in automation_logs."""
    db = get_db()
    existing = db["automation_logs"].find_one({"event_id": event_id})
    if existing and existing.get("status") == "sent":
        logger.info("Skipping duplicate email event %s (already sent).", event_id)
        return {
            "event_id": event_id,
            "status": "already_sent",
            "attempt_count": existing.get("attempt_count", 1),
        }

    now = datetime.now(timezone.utc)
    status_val = "failed"
    attempt_count = 1
    error_message = ""
    message_id = ""

    settings = get_settings()
    if not settings.BREVO_API_KEY or not settings.BREVO_SENDER_EMAIL:
        status_val = "skipped_unconfigured"
        error_message = "Brevo API key or sender email is not configured."
    else:
        try:
            resp, attempt_count = send_transactional_email(
                recipient_email=recipient_email,
                recipient_name=recipient_name,
                subject=subject,
                html_content=html_content,
                max_attempts=2,
            )
            status_val = "sent"
            message_id = str(resp.get("messageId", ""))
        except Exception as exc:
            status_val = "failed"
            error_message = str(exc)[:400]
            logger.error("Automation email '%s' failed: %s", event_id, error_message)

    log_doc = {
        "event_id": event_id,
        "event_type": event_type,
        "lead_reference": lead_reference,
        "recipient": recipient_email,
        "provider": "brevo",
        "status": status_val,
        "message_id": message_id,
        "attempt_count": attempt_count,
        "error_message": error_message,
        "created_at": now,
    }
    db["automation_logs"].update_one({"event_id": event_id}, {"$set": log_doc}, upsert=True)
    return log_doc


def trigger_new_enquiry_emails(lead: dict[str, Any]) -> dict[str, Any]:
    """Send student acknowledgement and administrator notification emails for a new enquiry."""
    settings = get_settings()
    ref = lead["lead_reference"]
    course = lead.get("course_interest", "General Learning Guidance")

    student_html = render_branded_email_html(
        title=f"Enquiry Received — {ref}",
        paragraphs=[
            f"Hello {lead['name']},",
            f"Thank you for contacting Learnova by Codenixia regarding '{course}'.",
            f"Your enquiry reference ID is {ref}. Our admissions team will review your learning goals and respond with verified program details.",
            "Note: Submitting an enquiry does not represent confirmed registration or enrolment.",
        ],
        footer_note="If you did not submit this enquiry, please disregard this message.",
    )
    student_log = _dispatch_once(
        event_id=f"lead_ack:{ref}",
        event_type="student_enquiry_acknowledgement",
        lead_reference=ref,
        recipient_email=lead["email"],
        recipient_name=lead["name"],
        subject=f"Learnova by Codenixia — Enquiry Received ({ref})",
        html_content=student_html,
    )

    admin_email = settings.ADMIN_NOTIFICATION_EMAIL
    admin_log: dict[str, Any] = {"status": "skipped_no_admin_email"}
    if admin_email:
        category = str(lead.get("lead_category", "pending")).upper()
        admin_html = render_branded_email_html(
            title=f"New Student Enquiry: {ref} [{category}]",
            paragraphs=[
                f"Student Name: {lead['name']}",
                f"Email: {lead['email']} | Phone: {lead.get('phone', 'N/A')}",
                f"Course Interest: {course}",
                f"Education / Status: {lead.get('education', 'N/A')} ({lead.get('academic_year', 'N/A')})",
                f"Career Objective: {lead.get('career_objective', 'N/A')}",
                f"AI Lead Category (Suggested): {category}",
                f"Suggested Next Action: {lead.get('suggested_next_action', 'Review in dashboard')}",
                f"Student Message: {lead.get('message') or 'None provided'}",
            ],
            footer_note="Review and update lead status in the Learnova Admin Dashboard.",
        )
        admin_log = _dispatch_once(
            event_id=f"admin_notify:{ref}",
            event_type="admin_enquiry_notification",
            lead_reference=ref,
            recipient_email=admin_email,
            recipient_name="Learnova Admin",
            subject=f"[Learnova Lead {category}] {lead['name']} — {course} ({ref})",
            html_content=admin_html,
        )

    return {"student_acknowledgement": student_log, "admin_notification": admin_log}


def trigger_registration_confirmation_email(lead: dict[str, Any]) -> dict[str, Any]:
    """Send confirmation email when an administrator explicitly confirms registration."""
    ref = lead["lead_reference"]
    course = lead.get("course_interest", "Selected Course")
    html = render_branded_email_html(
        title=f"Registration Confirmed — {ref}",
        paragraphs=[
            f"Hello {lead['name']},",
            f"An administrator at Learnova by Codenixia has confirmed your registration status for '{course}' (Reference: {ref}).",
            "Please check your student portal or reply to our admissions team for verified onboarding and schedule details.",
        ],
    )
    return _dispatch_once(
        event_id=f"reg_confirm:{ref}",
        event_type="registration_confirmation",
        lead_reference=ref,
        recipient_email=lead["email"],
        recipient_name=lead["name"],
        subject=f"Learnova by Codenixia — Registration Confirmed ({ref})",
        html_content=html,
    )
