"""Database index creation and sample/demo course + initial admin seeding."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from backend.config import get_settings
from backend.database.mongodb import get_db

logger = logging.getLogger(__name__)

DEMO_COURSES: list[dict[str, Any]] = [
    {
        "course_code": "LRN-AIML-101",
        "title": "AI & Machine Learning Foundations",
        "track": "Artificial Intelligence",
        "level": "Beginner to Intermediate",
        "duration": "16 Weeks (Demo)",
        "description": (
            "[DEMO] Master Python scientific workflows, supervised & unsupervised machine learning, "
            "model evaluation, and an end-to-end capstone predictive project."
        ),
        "syllabus": [
            "Python for Data & Scientific Computing (NumPy, Pandas)",
            "Exploratory Data Analysis & Feature Engineering",
            "Supervised Learning: Regression, Trees & Ensembles",
            "Model Evaluation, Cross-Validation & Tuning",
            "Unsupervised Learning: Clustering & PCA",
            "Intro to Neural Networks & Capstone Project",
        ],
        "prerequisites": [
            "Basic Python syntax (variables, loops, functions)",
            "High-school algebra and introductory probability",
        ],
        "skills": ["Python", "NumPy", "Pandas", "scikit-learn", "Model Evaluation"],
        "suitable_for": "Final-year students and software developers entering applied ML.",
        "fees": "Confirmed upon enquiry (Demo listing)",
        "schedule_mode": "To be confirmed by Codenixia Admissions",
        "is_demo": True,
        "is_active": True,
    },
    {
        "course_code": "LRN-DATA-102",
        "title": "Data Analytics & Business Intelligence",
        "track": "Data & Analytics",
        "level": "Beginner-Friendly",
        "duration": "12 Weeks (Demo)",
        "description": (
            "[DEMO] Build practical skills in spreadsheet analytics, SQL querying, Python Pandas "
            "reporting, and executive KPI dashboard storytelling."
        ),
        "syllabus": [
            "Spreadsheet Analytics & KPI Design",
            "SQL Querying: Joins, Aggregations & Window Functions",
            "Python Pandas for Automated Data Cleaning",
            "Data Visualization & Dashboard Storytelling",
            "Business Intelligence Case Studies & Capstone",
        ],
        "prerequisites": [
            "Comfort with spreadsheets (Excel or Google Sheets)",
            "No prior programming required",
        ],
        "skills": ["SQL", "Excel / Sheets", "Pandas", "BI Dashboards", "Data Storytelling"],
        "suitable_for": "Graduates and professionals starting a career in data analytics.",
        "fees": "Confirmed upon enquiry (Demo listing)",
        "schedule_mode": "To be confirmed by Codenixia Admissions",
        "is_demo": True,
        "is_active": True,
    },
    {
        "course_code": "LRN-PYFS-103",
        "title": "Full-Stack Python & FastAPI Development",
        "track": "Software Engineering",
        "level": "Beginner to Intermediate",
        "duration": "14 Weeks (Demo)",
        "description": (
            "[DEMO] Design production-style web applications using responsive HTML/CSS/JS, "
            "FastAPI REST APIs, MongoDB persistence, JWT authentication, and automated testing."
        ),
        "syllabus": [
            "Modern Python Foundations & Typing",
            "Responsive Frontend with HTML5, CSS3, Bootstrap & JS",
            "FastAPI REST APIs & Pydantic Validation",
            "MongoDB Data Modeling & Indexing",
            "Authentication, bcrypt Hashing & Role Permissions",
            "Automated Testing with pytest & Cloud Deployment",
        ],
        "prerequisites": [
            "Basic computer literacy and interest in software development",
            "Helpful: introductory HTML/CSS or programming basics",
        ],
        "skills": ["Python", "FastAPI", "Pydantic", "MongoDB", "HTML/CSS/JS", "JWT Auth"],
        "suitable_for": "Aspiring backend and full-stack software engineers.",
        "fees": "Confirmed upon enquiry (Demo listing)",
        "schedule_mode": "To be confirmed by Codenixia Admissions",
        "is_demo": True,
        "is_active": True,
    },
    {
        "course_code": "LRN-GENAI-104",
        "title": "Generative AI & RAG Systems",
        "track": "Generative AI",
        "level": "Intermediate",
        "duration": "10 Weeks (Demo)",
        "description": (
            "[DEMO] Build grounded AI assistants and agent workflows using Hugging Face embeddings, "
            "ChromaDB vector stores, LangChain RAG, LangGraph, and FastAPI."
        ),
        "syllabus": [
            "LLM Foundations & Grounded Prompt Engineering",
            "Local Embeddings (all-MiniLM-L6-v2) & ChromaDB",
            "Retrieval-Augmented Generation (RAG) Pipelines",
            "Stateful Agent Workflows with LangGraph",
            "Guardrails, Quotas & Cost-Controlled Deployment",
        ],
        "prerequisites": [
            "Solid Python programming skills",
            "Familiarity with REST APIs and JSON",
        ],
        "skills": ["LangChain", "LangGraph", "ChromaDB", "Sentence Transformers", "FastAPI"],
        "suitable_for": "Python developers building AI assistants and workflow automation.",
        "fees": "Confirmed upon enquiry (Demo listing)",
        "schedule_mode": "To be confirmed by Codenixia Admissions",
        "is_demo": True,
        "is_active": True,
    },
]


def ensure_indexes_and_seed() -> None:
    """Create database indexes and seed demo courses + optional initial admin."""
    db = get_db()

    # Indexes
    try:
        db["users"].create_index("email", unique=True)
        db["courses"].create_index("course_code", unique=True)
        db["leads"].create_index("lead_reference", unique=True)
        db["leads"].create_index([("email", 1), ("course_interest", 1), ("created_at", -1)])
        db["leads"].create_index("lead_category")
        db["leads"].create_index("lead_status")
        db["automation_logs"].create_index("event_id", unique=True)
        db["automation_logs"].create_index("lead_reference")
        db["enrollments"].create_index("user_id")
        db[get_settings().MONGODB_VECTOR_COLLECTION].create_index("chunk_id", unique=True)
        db[get_settings().MONGODB_VECTOR_COLLECTION].create_index("source")
    except Exception as exc:
        logger.warning("Index creation warning: %s", exc)

    # Seed clearly labelled demo courses if empty
    if db["courses"].count_documents({}) == 0:
        now = datetime.now(timezone.utc)
        for course in DEMO_COURSES:
            doc = dict(course)
            doc["created_at"] = now
            db["courses"].update_one(
                {"course_code": doc["course_code"]},
                {"$setOnInsert": doc},
                upsert=True,
            )
        logger.info("Seeded %d demo Learnova courses.", len(DEMO_COURSES))

    # Optional admin bootstrap when ADMIN_EMAIL and ADMIN_PASSWORD are configured
    settings = get_settings()
    if settings.ADMIN_EMAIL and settings.ADMIN_PASSWORD:
        existing_admin = db["users"].find_one({"email": settings.ADMIN_EMAIL})
        if not existing_admin:
            from backend.security.auth import hash_password

            db["users"].insert_one(
                {
                    "name": "Codenixia Administrator",
                    "email": settings.ADMIN_EMAIL,
                    "password_hash": hash_password(settings.ADMIN_PASSWORD),
                    "role": "admin",
                    "created_at": datetime.now(timezone.utc),
                }
            )
            logger.info("Bootstrapped initial admin user '%s'.", settings.ADMIN_EMAIL)
