"""State and Pydantic output models for the LangGraph lead qualification workflow."""

from __future__ import annotations

from typing import Literal, TypedDict

from pydantic import BaseModel, Field


class LeadQualificationOutput(BaseModel):
    lead_category: Literal["hot", "warm", "cold"] = Field(
        description="Suggested priority category: hot, warm, or cold."
    )
    ai_reason: str = Field(
        description="Concise 1-2 sentence rationale based on the student's enquiry."
    )
    course_interest: str = Field(
        description="Normalized or identified course interest."
    )
    career_objective: str = Field(
        description="Concise summary of the student's stated career goal."
    )
    suggested_next_action: str = Field(
        description="Practical next step for the Codenixia administrator."
    )


class LeadQualificationState(TypedDict, total=False):
    name: str
    education: str
    academic_year: str
    course_interest: str
    career_objective: str
    message: str

    prepared_prompt: str
    raw_response: str

    lead_category: str
    ai_reason: str
    suggested_next_action: str
    status: str
    error: str
