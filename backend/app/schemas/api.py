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
    subject: str = ""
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
    subject: str | None = None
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
    subject: str = ""
    content: str
    content_hash: str
    created_at: datetime


class TemplateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int | None = None
    template_key: str
    name: str
    category: str
    notification_type: str
    tone: str
    context_description: str
    channel: str
    source_language: str
    current_version: int
    subject: str = ""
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
    use_tm: bool = True
    tm_threshold: float = Field(default=0.85, ge=0.0, le=1.0)
    context: NotificationContextSchema | None = None


class EditTranslationRequest(BaseModel):
    translated_content: str = Field(..., min_length=1)
    translated_subject: str | None = None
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
    translated_subject: str = ""
    translated_content: str
    model_name: str
    status: str
    is_stale: bool
    validation_passed: bool
    validation_errors: list[ValidationIssueSchema]
    validation_warnings: list[ValidationIssueSchema]
    context_used: dict[str, Any] = Field(default_factory=dict)
    tm_hit: bool = False
    tm_similarity: float | None = None
    tm_source_translation_id: int | None = None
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
    translated_subject: str = ""
    rendered_subject: str = ""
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
    english_subject: str = ""
    tamil_subject: str = ""
    rendered_english_subject: str = ""
    rendered_tamil_subject: str = ""
    english_template: str
    tamil_template: str
    rendered_english: str
    rendered_tamil: str
    char_count: int
    subject_char_count: int = 0
    sms_parts: int | None
    subject_limit: int | None = None
    body_limit: int | None = None
    validation_passed: bool
    validation_errors: list[ValidationIssueSchema]
    validation_warnings: list[ValidationIssueSchema]


class TranslationMemorySearchRequest(BaseModel):
    source_content: str = Field(..., min_length=1)
    source_subject: str = ""
    target_language: str = "ta"
    category: str | None = None
    channel: ChannelType | None = None
    min_similarity: float = Field(default=0.6, ge=0.0, le=1.0)
    limit: int = Field(default=5, ge=1, le=20)


class TranslationMemoryMatchResponse(BaseModel):
    source_translation_id: int
    source_template_key: str
    source_version: int
    source_english: str
    source_subject: str
    translated_content: str
    translated_subject: str
    original_model_name: str
    similarity: float
    match_type: Literal["exact", "fuzzy"]
    same_category: bool
    same_channel: bool


class UserCreateRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    name: str = Field(..., min_length=1, max_length=255)
    role: str = Field(default="developer", min_length=1, max_length=32)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    name: str
    role: str
    created_at: datetime


class ProjectCreateRequest(BaseModel):
    project_key: str = Field(..., min_length=1, max_length=128)
    name: str = Field(..., min_length=1, max_length=255)
    description: str = ""
    owner_id: int | None = None


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_key: str
    name: str
    description: str
    owner_id: int | None = None
    created_at: datetime


class ProjectApiKeyCreateRequest(BaseModel):
    name: str = Field(default="default", min_length=1, max_length=128)
    user_id: int | None = None


class ProjectApiKeyMetadataResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    user_id: int | None = None
    name: str
    key_prefix: str
    is_active: bool
    revoked_at: datetime | None = None
    last_used_at: datetime | None = None
    created_at: datetime


class ProjectApiKeyCreatedResponse(BaseModel):
    key: ProjectApiKeyMetadataResponse
    plaintext_key: str


class StandaloneValidateRequest(BaseModel):
    source_content: str = Field(..., min_length=1)
    translated_content: str
    source_subject: str = ""
    translated_subject: str = ""
    category: str = Field(default="general", min_length=1, max_length=64)
    notification_type: str = Field(default="general", min_length=1, max_length=64)
    tone: ToneType = "neutral"
    context_description: str = ""
    channel: ChannelType = "sms"
    brand_names: list[str] = Field(default_factory=list)
    sample_vars: dict[str, Any] = Field(default_factory=dict)
    glossary: dict[str, list[str]] = Field(default_factory=dict)


class ValidationResultResponse(BaseModel):
    translation_id: int | None = None
    passed: bool
    status: str
    errors: list[ValidationIssueSchema]
    warnings: list[ValidationIssueSchema]
    metrics: dict[str, Any] = Field(default_factory=dict)


class TranslationJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int | None = None
    template_id: int
    translation_id: int | None = None
    target_language: str
    channel: str
    status: str
    model_name: str
    error_message: str
    latency_ms: float | None = None
    created_at: datetime
    completed_at: datetime | None = None


class TranslationJobResultResponse(BaseModel):
    job: TranslationJobResponse
    translation: TranslationResponse | None = None


class DashboardStatsResponse(BaseModel):
    project_key: str = "default"
    total_templates: int
    total_translations: int
    approved_translations: int
    pending_review: int
    rejected_translations: int
    stale_translations: int
    tm_hits: int
    glossary_terms: int
    jobs_total: int
    jobs_completed: int


class HealthResponse(BaseModel):
    status: str
    model_name: str


class ReadinessResponse(BaseModel):
    status: str
    database: str
    model_loaded: bool
    model_name: str
