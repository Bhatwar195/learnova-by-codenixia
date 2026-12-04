"""Authentication and student profile endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from email_validator import EmailNotValidError, validate_email

from backend.database.mongodb import get_db, serialize_doc
from backend.security.auth import create_access_token, hash_password, verify_password
from backend.security.permissions import get_current_user

router = APIRouter(tags=["Authentication"])


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    email: str = Field(..., max_length=160)
    password: str = Field(..., min_length=8, max_length=72)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        try:
            info = validate_email(value.strip(), check_deliverability=False)
            return info.normalized.lower()
        except EmailNotValidError as exc:
            raise ValueError(f"Invalid email address: {exc}") from exc

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if len(cleaned) < 2:
            raise ValueError("Name must be at least 2 characters.")
        return cleaned


class LoginRequest(BaseModel):
    email: str = Field(..., max_length=160)
    password: str = Field(..., min_length=1, max_length=72)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


@router.post("/api/auth/register", status_code=status.HTTP_201_CREATED)
def register_student(payload: RegisterRequest) -> dict[str, Any]:
    """Register a new student account. Role is always enforced as 'student' server-side."""
    db = get_db()
    if db["users"].find_one({"email": payload.email}):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user_doc = {
        "name": payload.name,
        "email": payload.email,
        "password_hash": hash_password(payload.password),
        "role": "student",
        "created_at": datetime.now(timezone.utc),
    }
    res = db["users"].insert_one(user_doc)
    user_doc["_id"] = res.inserted_id

    token = create_access_token(subject=payload.email, role="student")
    public_user = serialize_doc(user_doc)
    public_user.pop("password_hash", None)

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": public_user,
    }


@router.post("/api/auth/login")
def login(payload: LoginRequest) -> dict[str, Any]:
    """Authenticate student or administrator and issue a signed JWT."""
    db = get_db()
    user_doc = db["users"].find_one({"email": payload.email})
    if not user_doc or not verify_password(payload.password, user_doc.get("password_hash", "")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    role = user_doc.get("role", "student")
    token = create_access_token(subject=user_doc["email"], role=role)
    public_user = serialize_doc(user_doc)
    public_user.pop("password_hash", None)

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": public_user,
    }


@router.get("/api/student/me")
def get_me(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    """Return the currently authenticated user's profile."""
    return {"user": current_user}
