"""Floating Learnova AI Assistant chat endpoint."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field, ValidationError, field_validator

from backend.database.mongodb import get_db
from backend.rag.retriever import answer_student_question

router = APIRouter(tags=["Chatbot"])
logger = logging.getLogger(__name__)

MAX_HISTORY_MESSAGES = 6
MAX_HISTORY_MESSAGE_CHARS = 1000


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=MAX_HISTORY_MESSAGE_CHARS)

    @field_validator("content", mode="before")
    @classmethod
    def sanitize_content(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()[:MAX_HISTORY_MESSAGE_CHARS]
        return value


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=500)
    session_id: str | None = Field(default=None, max_length=64)
    history: list[ChatTurn] = Field(default_factory=list, max_length=MAX_HISTORY_MESSAGES)

    @field_validator("history", mode="before")
    @classmethod
    def keep_recent_history(cls, value: Any) -> Any:
        if isinstance(value, list):
            return value[-MAX_HISTORY_MESSAGES:]
        return value


@router.post("/api/chat")
def chat_with_assistant(payload: ChatRequest) -> dict[str, Any]:
    """Process a student chat question via the RAG + Groq pipeline."""
    session_id = (payload.session_id or "").strip() or uuid.uuid4().hex[:16]

    db = get_db()
    history_dicts = [t.model_dump() for t in payload.history]
    if not history_dicts:
        saved = db["chat_sessions"].find_one({"session_id": session_id})
        if saved:
            for turn in saved.get("messages", [])[-MAX_HISTORY_MESSAGES:]:
                try:
                    history_dicts.append(ChatTurn.model_validate(turn).model_dump())
                except ValidationError as exc:
                    logger.warning(
                        "Ignoring invalid saved chat history for session %s: %s",
                        session_id,
                        exc,
                    )
                    continue

    result = answer_student_question(message=payload.message, history=history_dicts)

    updated_messages = (
        history_dicts
        + [
            {"role": "user", "content": payload.message.strip()},
            {"role": "assistant", "content": result["reply"]},
        ]
    )[-MAX_HISTORY_MESSAGES:]

    db["chat_sessions"].update_one(
        {"session_id": session_id},
        {
            "$set": {
                "session_id": session_id,
                "messages": updated_messages,
                "updated_at": datetime.now(timezone.utc),
            }
        },
        upsert=True,
    )

    return {
        "session_id": session_id,
        "reply": result["reply"],
        "sources": result["sources"],
        "status": result["status"],
    }
