"""Pydantic schemas for Module 7 FastAPI endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ChannelType = Literal["sms", "push", "email"]
ToneType = Literal["formal", "friendly", "neutral"]


class NotificationContextSchema(BaseModel):
    category: str | None = Field(default=None, min_length=1, max_length=64)
    notification_type: str | None = Field(default=None, min_length=1, max_length=64)
    tone: ToneType | None = None
    description: str | None = None
    glossary: dict[str, list[str]] = Field(default_factory=dict)


class GlossaryTermCreateRequest(BaseModel):
    source_term: str = Field(..., min_length=1, max_length=128)
    allowed_tamil_stems: list[str] = Field(..., min_length=1)
    category: str = Field(default="global", min_length=1, max_length=64)
    preferred_tamil: str | None = Field(default=None, max_length=255)
    note: str = ""
    is_active: bool = True


class GlossaryTermUpdateRequest(BaseModel):
    source_term: str | None = Field(default=None, min_length=1, max_length=128)
    allowed_tamil_stems: list[str] | None = None
    category: str | None = Field(default=None, min_length=1, max_length=64)
    preferred_tamil: str | None = Field(default=None, max_length=255)
    note: str | None = None
    is_active: bool | None = None


class GlossaryTermResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source_term: str
    category: str
    allowed_tamil_stems: list[str]
    preferred_tamil: str | None
    note: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ValidationIssueSchema(BaseModel):
    code: str
    severity: Literal["error", "warning"]
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class TemplateCreateRequest(BaseModel):
    template_key: str = Field(..., min_length=1, max_length=128)
    name: str = Field(..., min_length=1, max_length=255)
    content: str = Field(..., min_length=1)
    category: str = Field(default="general", min_length=1, max_length=64)
    notification_type: str = Field(default="general", min_length=1, max_length=64)
    tone: ToneType = "neutral"
    context_description: str = ""
    channel: ChannelType = "sms"
    brand_names: list[str] = Field(default_factory=list)
    sample_vars: dict[str, Any] = Field(default_factory=dict)


class TemplateUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    content: str | None = Field(default=None, min_length=1)
    category: str | None = Field(default=None, min_length=1, max_length=64)
    notification_type: str | None = Field(default=None, min_length=1, max_length=64)
    tone: ToneType | None = None
    context_description: str | None = None
    channel: ChannelType | None = None
    brand_names: list[str] | None = None
    sample_vars: dict[str, Any] | None = None


class TemplateVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    version_number: int
    content: str
    content_hash: str
    created_at: datetime


class TemplateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    template_key: str
    name: str
    category: str
    notification_type: str
    tone: str
    context_description: str
    channel: str
    source_language: str
    current_version: int
    content: str
    content_hash: str
    brand_names: list[str]
    sample_vars: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class TranslateRequest(BaseModel):
    target_language: str = "ta"
    channel: ChannelType | None = None
    strategy: Literal["opaque", "hinted"] = "opaque"
    context: NotificationContextSchema | None = None


class EditTranslationRequest(BaseModel):
    translated_content: str = Field(..., min_length=1)
    actor: str | None = None
    notes: str | None = None


class ApproveRejectRequest(BaseModel):
    actor: str | None = None
    notes: str | None = None


class TranslationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    template_id: int
    source_version: int
    target_language: str
    channel: str
    translated_content: str
    model_name: str
    status: str
    is_stale: bool
    validation_passed: bool
    validation_errors: list[ValidationIssueSchema]
    validation_warnings: list[ValidationIssueSchema]
    context_used: dict[str, Any] = Field(default_factory=dict)
    reviewed_by: str | None
    review_notes: str | None
    created_at: datetime
    updated_at: datetime


class RuntimeFetchRequest(BaseModel):
    variables: dict[str, Any] = Field(default_factory=dict)
    target_language: str = "ta"
    channel: ChannelType | None = None


class RuntimeFetchResponse(BaseModel):
    template_key: str
    source_version: int
    target_language: str
    channel: str
    translation_id: int
    translated_content: str
    rendered_content: str


class PreviewRequest(BaseModel):
    sample_vars: dict[str, Any] = Field(default_factory=dict)
    translation_id: int | None = None
    channel: ChannelType | None = None


class PreviewResponse(BaseModel):
    template_key: str
    source_version: int
    translation_id: int
    channel: str
    status: str
    is_stale: bool
    english_template: str
    tamil_template: str
    rendered_english: str
    rendered_tamil: str
    char_count: int
    sms_parts: int | None
    validation_passed: bool
    validation_errors: list[ValidationIssueSchema]
    validation_warnings: list[ValidationIssueSchema]


class HealthResponse(BaseModel):
    status: str
    model_name: str
