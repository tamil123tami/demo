"""Typed dataclass response models for the TamilNotify Python SDK."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    severity: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ValidationIssue:
        return cls(
            code=str(data.get("code", "")),
            severity=str(data.get("severity", "error")),
            message=str(data.get("message", "")),
            details=dict(data.get("details") or {}),
        )


@dataclass(frozen=True)
class Template:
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
    subject: str
    content: str
    content_hash: str
    brand_names: list[str]
    sample_vars: dict[str, Any]
    created_at: str
    updated_at: str
    project_id: int | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Template:
        return cls(
            id=int(data["id"]),
            template_key=str(data["template_key"]),
            name=str(data["name"]),
            category=str(data["category"]),
            notification_type=str(data["notification_type"]),
            tone=str(data["tone"]),
            context_description=str(data.get("context_description", "")),
            channel=str(data["channel"]),
            source_language=str(data.get("source_language", "en")),
            current_version=int(data["current_version"]),
            subject=str(data.get("subject", "")),
            content=str(data["content"]),
            content_hash=str(data["content_hash"]),
            brand_names=list(data.get("brand_names") or []),
            sample_vars=dict(data.get("sample_vars") or {}),
            created_at=str(data["created_at"]),
            updated_at=str(data["updated_at"]),
            project_id=data.get("project_id"),
            raw=dict(data),
        )


@dataclass(frozen=True)
class TemplateVersion:
    id: int
    version_number: int
    subject: str
    content: str
    content_hash: str
    created_at: str
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TemplateVersion:
        return cls(
            id=int(data["id"]),
            version_number=int(data["version_number"]),
            subject=str(data.get("subject", "")),
            content=str(data["content"]),
            content_hash=str(data["content_hash"]),
            created_at=str(data["created_at"]),
            raw=dict(data),
        )


@dataclass(frozen=True)
class TranslationResult:
    id: int
    template_id: int
    source_version: int
    target_language: str
    channel: str
    translated_subject: str
    translated_content: str
    model_name: str
    status: str
    is_stale: bool
    validation_passed: bool
    validation_errors: list[ValidationIssue]
    validation_warnings: list[ValidationIssue]
    context_used: dict[str, Any]
    tm_hit: bool
    tm_similarity: float | None
    tm_source_translation_id: int | None
    reviewed_by: str | None
    review_notes: str | None
    created_at: str
    updated_at: str
    template_key: str | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def translation(self) -> str:
        """Primary translated Tamil notification string."""
        return self.translated_content

    @property
    def subject(self) -> str:
        """Translated Tamil subject/title (for Push/Email notifications)."""
        return self.translated_subject

    @classmethod
    def from_dict(cls, data: dict[str, Any], *, template_key: str | None = None) -> TranslationResult:
        return cls(
            id=int(data["id"]),
            template_id=int(data["template_id"]),
            source_version=int(data["source_version"]),
            target_language=str(data.get("target_language", "ta")),
            channel=str(data["channel"]),
            translated_subject=str(data.get("translated_subject", "")),
            translated_content=str(data["translated_content"]),
            model_name=str(data["model_name"]),
            status=str(data["status"]),
            is_stale=bool(data["is_stale"]),
            validation_passed=bool(data["validation_passed"]),
            validation_errors=[ValidationIssue.from_dict(e) for e in (data.get("validation_errors") or [])],
            validation_warnings=[ValidationIssue.from_dict(w) for w in (data.get("validation_warnings") or [])],
            context_used=dict(data.get("context_used") or {}),
            tm_hit=bool(data.get("tm_hit", False)),
            tm_similarity=data.get("tm_similarity"),
            tm_source_translation_id=data.get("tm_source_translation_id"),
            reviewed_by=data.get("reviewed_by"),
            review_notes=data.get("review_notes"),
            created_at=str(data["created_at"]),
            updated_at=str(data["updated_at"]),
            template_key=template_key,
            raw=dict(data),
        )


@dataclass(frozen=True)
class ValidationReport:
    translation_id: int | None
    passed: bool
    status: str
    errors: list[ValidationIssue]
    warnings: list[ValidationIssue]
    metrics: dict[str, Any]
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ValidationReport:
        return cls(
            translation_id=data.get("translation_id"),
            passed=bool(data["passed"]),
            status=str(data["status"]),
            errors=[ValidationIssue.from_dict(e) for e in (data.get("errors") or [])],
            warnings=[ValidationIssue.from_dict(w) for w in (data.get("warnings") or [])],
            metrics=dict(data.get("metrics") or {}),
            raw=dict(data),
        )


@dataclass(frozen=True)
class PreviewResult:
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
    rendered_english_subject: str
    rendered_tamil_subject: str
    char_count: int
    sms_parts: int | None
    validation_passed: bool
    validation_errors: list[ValidationIssue]
    validation_warnings: list[ValidationIssue]
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PreviewResult:
        return cls(
            template_key=str(data["template_key"]),
            source_version=int(data["source_version"]),
            translation_id=int(data["translation_id"]),
            channel=str(data["channel"]),
            status=str(data["status"]),
            is_stale=bool(data["is_stale"]),
            english_template=str(data["english_template"]),
            tamil_template=str(data["tamil_template"]),
            rendered_english=str(data["rendered_english"]),
            rendered_tamil=str(data["rendered_tamil"]),
            rendered_english_subject=str(data.get("rendered_english_subject", "")),
            rendered_tamil_subject=str(data.get("rendered_tamil_subject", "")),
            char_count=int(data["char_count"]),
            sms_parts=data.get("sms_parts"),
            validation_passed=bool(data["validation_passed"]),
            validation_errors=[ValidationIssue.from_dict(e) for e in (data.get("validation_errors") or [])],
            validation_warnings=[ValidationIssue.from_dict(w) for w in (data.get("validation_warnings") or [])],
            raw=dict(data),
        )


@dataclass(frozen=True)
class RuntimeNotification:
    template_key: str
    source_version: int
    target_language: str
    channel: str
    translation_id: int | None
    translated_subject: str
    rendered_subject: str
    translated_content: str
    rendered_content: str
    fallback: bool = False
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RuntimeNotification:
        return cls(
            template_key=str(data["template_key"]),
            source_version=int(data["source_version"]),
            target_language=str(data["target_language"]),
            channel=str(data["channel"]),
            translation_id=data.get("translation_id"),
            translated_subject=str(data.get("translated_subject", "")),
            rendered_subject=str(data.get("rendered_subject", "")),
            translated_content=str(data["translated_content"]),
            rendered_content=str(data["rendered_content"]),
            fallback=bool(data.get("fallback", False)),
            raw=dict(data),
        )


@dataclass(frozen=True)
class GlossaryTerm:
    id: int
    source_term: str
    category: str
    allowed_tamil_stems: list[str]
    preferred_tamil: str | None
    note: str
    is_active: bool
    created_at: str
    updated_at: str
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GlossaryTerm:
        return cls(
            id=int(data["id"]),
            source_term=str(data["source_term"]),
            category=str(data["category"]),
            allowed_tamil_stems=list(data.get("allowed_tamil_stems") or []),
            preferred_tamil=data.get("preferred_tamil"),
            note=str(data.get("note", "")),
            is_active=bool(data["is_active"]),
            created_at=str(data["created_at"]),
            updated_at=str(data["updated_at"]),
            raw=dict(data),
        )


@dataclass(frozen=True)
class TranslationMemoryMatch:
    source_translation_id: int
    source_template_key: str
    source_version: int
    source_english: str
    source_subject: str
    translated_content: str
    translated_subject: str
    original_model_name: str
    similarity: float
    match_type: str
    same_category: bool
    same_channel: bool
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TranslationMemoryMatch:
        return cls(
            source_translation_id=int(data["source_translation_id"]),
            source_template_key=str(data["source_template_key"]),
            source_version=int(data["source_version"]),
            source_english=str(data["source_english"]),
            source_subject=str(data.get("source_subject", "")),
            translated_content=str(data["translated_content"]),
            translated_subject=str(data.get("translated_subject", "")),
            original_model_name=str(data["original_model_name"]),
            similarity=float(data["similarity"]),
            match_type=str(data["match_type"]),
            same_category=bool(data["same_category"]),
            same_channel=bool(data["same_channel"]),
            raw=dict(data),
        )


@dataclass(frozen=True)
class TranslationJob:
    id: int
    project_id: int | None
    template_id: int
    translation_id: int | None
    target_language: str
    channel: str
    status: str
    model_name: str
    error_message: str
    latency_ms: float | None
    created_at: str
    completed_at: str | None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TranslationJob:
        return cls(
            id=int(data["id"]),
            project_id=data.get("project_id"),
            template_id=int(data["template_id"]),
            translation_id=data.get("translation_id"),
            target_language=str(data["target_language"]),
            channel=str(data["channel"]),
            status=str(data["status"]),
            model_name=str(data.get("model_name", "")),
            error_message=str(data.get("error_message", "")),
            latency_ms=data.get("latency_ms"),
            created_at=str(data["created_at"]),
            completed_at=data.get("completed_at"),
            raw=dict(data),
        )


@dataclass(frozen=True)
class TranslationJobResult:
    job: TranslationJob
    translation: TranslationResult | None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TranslationJobResult:
        tr = data.get("translation")
        return cls(
            job=TranslationJob.from_dict(data["job"]),
            translation=TranslationResult.from_dict(tr) if isinstance(tr, dict) else None,
            raw=dict(data),
        )


@dataclass(frozen=True)
class Project:
    id: int
    project_key: str
    name: str
    description: str
    owner_id: int | None
    created_at: str
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Project:
        return cls(
            id=int(data["id"]),
            project_key=str(data["project_key"]),
            name=str(data["name"]),
            description=str(data.get("description", "")),
            owner_id=data.get("owner_id"),
            created_at=str(data["created_at"]),
            raw=dict(data),
        )


@dataclass(frozen=True)
class ProjectApiKeyMetadata:
    id: int
    project_id: int
    user_id: int | None
    name: str
    key_prefix: str
    is_active: bool
    revoked_at: str | None
    last_used_at: str | None
    created_at: str
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProjectApiKeyMetadata:
        return cls(
            id=int(data["id"]),
            project_id=int(data["project_id"]),
            user_id=data.get("user_id"),
            name=str(data["name"]),
            key_prefix=str(data["key_prefix"]),
            is_active=bool(data["is_active"]),
            revoked_at=data.get("revoked_at"),
            last_used_at=data.get("last_used_at"),
            created_at=str(data["created_at"]),
            raw=dict(data),
        )


@dataclass(frozen=True)
class ProjectApiKeyCreated:
    key: ProjectApiKeyMetadata
    plaintext_key: str = field(repr=False)
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProjectApiKeyCreated:
        return cls(
            key=ProjectApiKeyMetadata.from_dict(data["key"]),
            plaintext_key=str(data["plaintext_key"]),
            raw=dict(data),
        )


@dataclass(frozen=True)
class HealthStatus:
    status: str
    model_name: str
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HealthStatus:
        return cls(
            status=str(data["status"]),
            model_name=str(data["model_name"]),
            raw=dict(data),
        )
