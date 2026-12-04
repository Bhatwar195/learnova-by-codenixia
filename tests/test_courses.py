"""Tests for health endpoint, seeded demo courses, and static frontend pages."""

from __future__ import annotations


def test_health_and_courses_endpoints(isolated_app):
    client, _db = isolated_app

    health = client.get("/api/health")
    assert health.status_code == 200
    hdata = health.json()
    assert hdata["status"] == "ok"
    assert hdata["brand"] == "Learnova — BY CODENIXIA"
    assert hdata["tagline"] == "Learn Smarter. Grow Faster."

    courses_resp = client.get("/api/courses")
    assert courses_resp.status_code == 200
    cdata = courses_resp.json()
    assert cdata["count"] == 4
    assert all(c["is_demo"] is True for c in cdata["courses"])

    detail = client.get("/api/courses/LRN-AIML-101")
    assert detail.status_code == 200
    assert detail.json()["course"]["title"] == "AI & Machine Learning Foundations"

    missing = client.get("/api/courses/UNKNOWN-999")
    assert missing.status_code == 404


def test_frontend_pages_served_with_branding(isolated_app):
    client, _db = isolated_app

    for path in (
        "/",
        "/courses.html",
        "/course-details.html",
        "/login.html",
        "/student-dashboard.html",
        "/admin-dashboard.html",
    ):
        resp = client.get(path)
        assert resp.status_code == 200
        assert "Learnova" in resp.text
        assert "BY CODENIXIA" in resp.text

    for asset_path in (
        "/css/style.css",
        "/css/chatbot.css",
        "/components/chatbot-widget.html",
        "/js/api.js",
        "/js/chatbot.js",
        "/js/leads.js",
        "/js/admin.js",
        "/assets/hero-student.jpg",
        "/assets/course-aiml.jpg",
        "/assets/course-data.jpg",
        "/assets/course-fullstack.jpg",
        "/assets/course-genai.jpg",
    ):
        resp = client.get(asset_path)
        assert resp.status_code == 200, f"Asset missing or failed: {asset_path}"
