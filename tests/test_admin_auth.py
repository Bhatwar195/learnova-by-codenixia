"""Tests for authentication, role-based access control, and admin lead management."""

from __future__ import annotations

from backend.automation import workflows as wf_mod


def _register_and_get_token(client, email: str, password: str = "StudentPass123!") -> str:
    resp = client.post(
        "/api/auth/register",
        json={"name": "Test Student", "email": email, "password": password},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["user"]["role"] == "student"
    return data["access_token"]


def _login_admin(client) -> str:
    resp = client.post(
        "/api/auth/login",
        json={"email": "admin@codenixia.demo", "password": "AdminPass123!"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["user"]["role"] == "admin"
    return data["access_token"]


def test_admin_endpoints_reject_unauthenticated_and_student_users(isolated_app):
    client, _db = isolated_app

    # Unauthenticated -> 401
    assert client.get("/api/admin/overview").status_code == 401
    assert client.get("/api/admin/leads").status_code == 401
    assert client.get("/api/admin/logs").status_code == 401

    # Student token -> 403
    student_token = _register_and_get_token(client, "student1@example.com")
    headers = {"Authorization": f"Bearer {student_token}"}

    assert client.get("/api/admin/overview", headers=headers).status_code == 403
    assert client.get("/api/admin/leads", headers=headers).status_code == 403
    assert client.get("/api/admin/logs", headers=headers).status_code == 403


def test_admin_can_review_and_update_lead_and_student_sees_own_status(isolated_app, monkeypatch):
    client, _db = isolated_app

    monkeypatch.setattr(
        wf_mod,
        "send_transactional_email",
        lambda **kwargs: ({"messageId": "msg-test"}, 1),
    )
    monkeypatch.setattr(
        "backend.routes.leads.qualify_lead",
        lambda _data: {
            "lead_category": "warm",
            "ai_reason": "Comparing AI courses.",
            "suggested_next_action": "Share demo syllabus.",
        },
    )

    student_token = _register_and_get_token(client, "student2@example.com")
    lead_resp = client.post(
        "/api/leads",
        json={
            "name": "Test Student",
            "email": "student2@example.com",
            "phone": "9988776655",
            "education": "BCA",
            "academic_year": "2nd Year",
            "course_interest": "Generative AI & RAG Systems",
            "career_objective": "Build AI assistants",
            "message": "Interested in RAG",
        },
    )
    assert lead_resp.status_code == 201
    ref = lead_resp.json()["lead_reference"]

    admin_token = _login_admin(client)
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    overview = client.get("/api/admin/overview", headers=admin_headers)
    assert overview.status_code == 200
    assert overview.json()["total_enquiries"] == 1
    assert overview.json()["categories"]["warm"] == 1

    patch_resp = client.patch(
        f"/api/admin/leads/{ref}",
        headers=admin_headers,
        json={
            "lead_status": "registration_confirmed",
            "registration_status": "Confirmed",
            "enrollment_status": "Not Enrolled",
            "send_confirmation_email": True,
        },
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["lead"]["registration_status"] == "Confirmed"
    assert patch_resp.json()["confirmation_email"]["status"] == "sent"

    # Student sees only their own updated enquiry status
    student_headers = {"Authorization": f"Bearer {student_token}"}
    my_enr = client.get("/api/student/enrollments", headers=student_headers)
    assert my_enr.status_code == 200
    enquiries = my_enr.json()["enquiries"]
    assert len(enquiries) == 1
    assert enquiries[0]["lead_reference"] == ref
    assert enquiries[0]["registration_status"] == "Confirmed"

    # Automation logs include acknowledgement, admin notification, and registration confirmation
    logs = client.get("/api/admin/logs", headers=admin_headers)
    assert logs.status_code == 200
    assert logs.json()["count"] == 3
