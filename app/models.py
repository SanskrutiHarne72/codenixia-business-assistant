"""Pydantic models for API request validation and response serialization."""

import re
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

ALLOWED_INTEREST_AREAS = (
    "AI & LLM Internship",
    "Business Process Automation",
    "Custom Chatbot Development",
    "Data & Analytics Consulting",
    "General Inquiry",
)

LEAD_STATUSES = ("new", "contacted", "qualified", "closed")


class ChatRequest(BaseModel):
    """Incoming user chat message payload."""

    session_id: str = Field(..., min_length=4, max_length=64)
    message: str = Field(..., min_length=1, max_length=2000)

    @field_validator("session_id")
    @classmethod
    def validate_session_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{4,64}", cleaned):
            raise ValueError("session_id must contain 4-64 alphanumeric, '_' or '-' characters.")
        return cleaned

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message cannot be empty or whitespace only.")
        return cleaned


class ChatResponse(BaseModel):
    """Chatbot response payload with metadata for transparency and UI triggers."""

    session_id: str
    reply: str
    provider_mode: str
    intent: str
    suggest_lead_capture: bool
    matched_topics: list[str]
    automation_triggered: bool


class LeadCreateRequest(BaseModel):
    """Validated lead submission payload."""

    full_name: str = Field(..., min_length=2, max_length=100)
    email: EmailStr
    phone: str = Field(default="", max_length=30)
    company_or_org: str = Field(default="", max_length=120)
    interest_area: Literal[
        "AI & LLM Internship",
        "Business Process Automation",
        "Custom Chatbot Development",
        "Data & Analytics Consulting",
        "General Inquiry",
    ]
    message: str = Field(..., min_length=10, max_length=2000)
    source: Literal["web_form", "chat_handoff"] = "web_form"

    @field_validator("full_name", "company_or_org", "message")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("full_name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if len(value) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return value

    @field_validator("message")
    @classmethod
    def validate_lead_message(cls, value: str) -> str:
        if len(value) < 10:
            raise ValueError("Please provide at least 10 characters describing your inquiry.")
        return value

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        cleaned = value.strip()
        if cleaned and not re.fullmatch(r"[0-9+\-\s()]{7,20}", cleaned):
            raise ValueError("Phone number contains invalid characters or length.")
        return cleaned


class LeadStatusUpdateRequest(BaseModel):
    """Admin status update payload for a lead."""

    status: Literal["new", "contacted", "qualified", "closed"]
