"""Tests for student enquiry validation, deduplication, LangGraph qualification, and Brevo automation."""

from __future__ import annotations

from backend.automation import workflows as wf_mod
from backend.agents import lead_graph as lg_mod


def test_submit_valid_lead_and_email_logging(isolated_app, monkeypatch):
    client, db = isolated_app

    sent_emails = []

    def fake_send_email(recipient_email, recipient_name, subject, html_content, max_attempts=2):
        sent_emails.append({"to": recipient_email, "subject": subject})
        return {"messageId": f"msg-{len(sent_emails)}"}, 1

    monkeypatch.setattr(wf_mod, "send_transactional_email", fake_send_email)
    monkeypatch.setattr(
        "backend.routes.leads.qualify_lead",
        lambda _data: {
            "lead_category": "hot",
            "ai_reason": "Student requested immediate details to register.",
            "suggested_next_action": "Call within 4 hours with batch options.",
        },
    )

    payload = {
        "name": "Aarav Sharma",
        "email": "Aarav.Sharma@Example.com",
        "phone": "+91 98765 43210",
        "education": "B.Tech CSE",
        "academic_year": "Final Year",
        "course_interest": "AI & Machine Learning Foundations",
        "career_objective": "Become an ML engineer",
        "message": "Please share how to register for the upcoming cohort.",
    }
    resp = client.post("/api/leads", json=payload)
    assert resp.status_code == 201
    body = resp.json()

    assert body["duplicate"] is False
    assert body["lead_reference"].startswith("LRN-")
    assert body["lead_category"] == "hot"
    assert body["email_automation"]["student_acknowledgement"] == "sent"
    assert body["email_automation"]["admin_notification"] == "sent"
    assert len(sent_emails) == 2

    # Verify normalized persistence and non-enrolled defaults
    saved = db["leads"].find_one({"lead_reference": body["lead_reference"]})
    assert saved is not None
    assert saved["email"] == "aarav.sharma@example.com"
    assert saved["phone"] == "+919876543210"
    assert saved["registration_status"] == "Pending"
    assert saved["enrollment_status"] == "Not Enrolled"


def test_deduplication_allows_different_course_but_flags_same_course(isolated_app, monkeypatch):
    client, _db = isolated_app

    monkeypatch.setattr(
        wf_mod,
        "send_transactional_email",
        lambda **kwargs: ({"messageId": "msg-1"}, 1),
    )
    monkeypatch.setattr(
        "backend.routes.leads.qualify_lead",
        lambda _data: {
            "lead_category": "warm",
            "ai_reason": "Exploring programs.",
            "suggested_next_action": "Send syllabus.",
        },
    )

    base = {
        "name": "Priya Nair",
        "email": "priya@example.com",
        "phone": "9876543210",
        "education": "B.Sc CS",
        "academic_year": "Graduate",
        "course_interest": "Data Analytics & Business Intelligence",
        "career_objective": "Start a data analyst career",
        "message": "Interested in syllabus",
    }

    first = client.post("/api/leads", json=base)
    assert first.status_code == 201
    assert first.json()["duplicate"] is False

    # Same email + same course within 24h -> flagged duplicate without extra email send
    second = client.post("/api/leads", json=base)
    assert second.status_code == 201
    assert second.json()["duplicate"] is True
    assert second.json()["lead_reference"] == first.json()["lead_reference"]

    # Same email + DIFFERENT course -> allowed!
    different_course = dict(base, course_interest="Full-Stack Python & FastAPI Development")
    third = client.post("/api/leads", json=different_course)
    assert third.status_code == 201
    assert third.json()["duplicate"] is False
    assert third.json()["lead_reference"] != first.json()["lead_reference"]


def test_invalid_lead_submission_rejected(isolated_app):
    client, _db = isolated_app
    resp = client.post(
        "/api/leads",
        json={
            "name": "A",
            "email": "not-an-email",
            "phone": "123",
            "education": "B.Tech",
            "academic_year": "2nd Year",
            "course_interest": "AI",
            "career_objective": "Learn",
        },
    )
    assert resp.status_code == 422


def test_malformed_llm_output_falls_back_to_pending():
    result = lg_mod._validate_output_node(
        {
            "status": "classified",
            "raw_response": "This is not valid JSON or allowed categories",
        }
    )
    assert result["lead_category"] == "pending"
    assert result["status"] == "fallback_pending"
