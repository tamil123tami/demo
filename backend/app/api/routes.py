"""FastAPI endpoints for multi-tenant templates, translations, validation, keys, jobs, runtime, and preview."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
import re
import time
from typing import Generator

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import (
    AuthContext,
    generate_api_key,
    rate_limit_translation,
    require_auth_context,
)
from app.database import (
    GlossaryTerm,
    Project,
    ProjectApiKey,
    Template,
    Translation,
    TranslationJob,
    User,
)
from app.intelligence import (
    ContextAnalyzer,
    DuplicateGlossaryTermError,
    GlossaryManager,
    GlossaryTermNotFoundError,
    TranslationMemory,
)
from app.placeholders import ALL_PLACEHOLDER_SYNTAXES, PlaceholderEngine, PlaceholderValidationError, TemplateSyntaxError
from app.schemas import (
    ApproveRejectRequest,
    DashboardStatsResponse,
    EditTranslationRequest,
    GlossaryTermCreateRequest,
    GlossaryTermResponse,
    GlossaryTermUpdateRequest,
    HealthResponse,
    PreviewRequest,
    PreviewResponse,
    ProjectApiKeyCreatedResponse,
    ProjectApiKeyCreateRequest,
    ProjectApiKeyMetadataResponse,
    ProjectCreateRequest,
    ProjectResponse,
    RuntimeFetchRequest,
    RuntimeFetchResponse,
    StandaloneValidateRequest,
    TemplateCreateRequest,
    TemplateResponse,
    TemplateUpdateRequest,
    TemplateVersionResponse,
    TranslateRequest,
    TranslationJobResponse,
    TranslationJobResultResponse,
    TranslationMemoryMatchResponse,
    TranslationMemorySearchRequest,
    TranslationResponse,
    UserCreateRequest,
    UserResponse,
    ValidationResultResponse,
)
from app.templates import (
    ApprovalBlockedError,
    DuplicateTemplateError,
    MissingVariableError,
    TemplateManager,
    TemplateNotFoundError,
    TranslationNotFoundError,
    render_template,
)
from app.translation.base import TranslationProvider
from app.translation.pipeline import TranslationPipelineError
from app.validation import (
    EMAIL_BODY_LIMIT,
    EMAIL_SUBJECT_LIMIT,
    PUSH_BODY_LIMIT,
    PUSH_TITLE_LIMIT,
    SMS_SINGLE_UNICODE_LIMIT,
    TranslationValidator,
    calculate_unicode_sms_parts,
)

router = APIRouter()

_SECRET_URL_RE = re.compile(r"(?:postgresql(?:\+\w+)?|sqlite)://\S+|(?:tn_live_|hf_)[A-Za-z0-9_-]+")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _sanitize_error_message(exc: Exception) -> str:
    """Return a concise single-line error message stripped of DSNs, secrets, and tracebacks."""
    first_line = str(exc).splitlines()[0] if str(exc) else exc.__class__.__name__
    redacted = _SECRET_URL_RE.sub("[REDACTED]", first_line)
    return redacted[:300]


def get_db(request: Request) -> Generator[Session, None, None]:
    session_factory = request.app.state.session_factory
    with session_factory() as session:
        yield session


def get_provider(request: Request) -> TranslationProvider:
    return request.app.state.provider


def _parse_identifier(identifier: str) -> int | str:
    return int(identifier) if identifier.isdigit() else identifier


def _authorize_project_scope(auth: AuthContext, project_id: int, db: Session) -> Project:
    """Ensure caller is authorized for `project_id` and return the `Project` row (or 404)."""
    if auth.auth_type != "bootstrap_env_key" and project_id != auth.project_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project {project_id} not found.",
        )
    proj = db.scalar(select(Project).where(Project.id == project_id))
    if proj is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project {project_id} not found.",
        )
    return proj


@router.get("/health", response_model=HealthResponse, tags=["system"])
def health_check(provider: TranslationProvider = Depends(get_provider)) -> HealthResponse:
    model_name = getattr(provider, "model_name", provider.__class__.__name__)
    return HealthResponse(status="ok", model_name=model_name)


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------


@router.post(
    "/api/v1/templates",
    response_model=TemplateResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["templates"],
)
def create_template(
    payload: TemplateCreateRequest,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> TemplateResponse:
    mgr = TemplateManager(db, project_id=auth.project_id)
    try:
        tpl = mgr.create_template(
            template_key=payload.template_key,
            name=payload.name,
            subject=payload.subject,
            content=payload.content,
            category=payload.category,
            notification_type=payload.notification_type,
            tone=payload.tone,
            context_description=payload.context_description,
            channel=payload.channel,
            brand_names=payload.brand_names,
            sample_vars=payload.sample_vars,
        )
        return TemplateResponse.model_validate(tpl)
    except DuplicateTemplateError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except (TemplateSyntaxError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc


@router.get("/api/v1/templates", response_model=list[TemplateResponse], tags=["templates"])
def list_templates(
    query: str | None = Query(default=None),
    category: str | None = Query(default=None),
    channel: str | None = Query(default=None),
    stale_only: bool = Query(default=False),
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> list[TemplateResponse]:
    mgr = TemplateManager(db, project_id=auth.project_id)
    try:
        items = mgr.list_templates(
            query=query,
            category=category,
            channel=channel,  # type: ignore[arg-type]
            stale_only=stale_only,
        )
        return [TemplateResponse.model_validate(item) for item in items]
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc


@router.get(
    "/api/v1/templates/{identifier}", response_model=TemplateResponse, tags=["templates"]
)
def get_template(
    identifier: str,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> TemplateResponse:
    mgr = TemplateManager(db, project_id=auth.project_id)
    try:
        tpl = mgr.get_template(_parse_identifier(identifier))
        return TemplateResponse.model_validate(tpl)
    except TemplateNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.put(
    "/api/v1/templates/{identifier}", response_model=TemplateResponse, tags=["templates"]
)
def update_template(
    identifier: str,
    payload: TemplateUpdateRequest,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> TemplateResponse:
    mgr = TemplateManager(db, project_id=auth.project_id)
    try:
        tpl = mgr.update_template(
            _parse_identifier(identifier),
            subject=payload.subject,
            content=payload.content,
            name=payload.name,
            category=payload.category,
            notification_type=payload.notification_type,
            tone=payload.tone,
            context_description=payload.context_description,
            channel=payload.channel,
            brand_names=payload.brand_names,
            sample_vars=payload.sample_vars,
        )
        return TemplateResponse.model_validate(tpl)
    except TemplateNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except (TemplateSyntaxError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc


@router.delete(
    "/api/v1/templates/{identifier}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["templates"],
)
def delete_template(
    identifier: str,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> None:
    mgr = TemplateManager(db, project_id=auth.project_id)
    try:
        mgr.delete_template(_parse_identifier(identifier))
    except TemplateNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get(
    "/api/v1/templates/{identifier}/versions",
    response_model=list[TemplateVersionResponse],
    tags=["templates"],
)
def list_template_versions(
    identifier: str,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> list[TemplateVersionResponse]:
    mgr = TemplateManager(db, project_id=auth.project_id)
    try:
        versions = mgr.get_versions(_parse_identifier(identifier))
        return [TemplateVersionResponse.model_validate(v) for v in versions]
    except TemplateNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Translations, Validation & Reviews
# ---------------------------------------------------------------------------


@router.post(
    "/api/v1/templates/{identifier}/translate",
    response_model=TranslationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_translation)],
    tags=["translations"],
)
def translate_template(
    identifier: str,
    payload: TranslateRequest | None = None,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
    provider: TranslationProvider = Depends(get_provider),
) -> TranslationResponse:
    req = payload or TranslateRequest()
    mgr = TemplateManager(db, project_id=auth.project_id)
    try:
        ctx_dict = req.context.model_dump(exclude_none=True) if req.context is not None else None
        tr = mgr.translate_and_save(
            _parse_identifier(identifier),
            provider,
            target_language=req.target_language,
            channel=req.channel,
            strategy=req.strategy,
            raise_on_placeholder_error=True,
            context=ctx_dict,
            use_tm=req.use_tm,
            tm_threshold=req.tm_threshold,
        )
        return TranslationResponse.model_validate(tr)
    except TemplateNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PlaceholderValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "message": str(exc),
                "missing": exc.result.missing,
                "duplicated": exc.result.duplicated,
                "unexpected": exc.result.unexpected,
                "unrestored_tags": exc.result.unrestored_tags,
                "restored_text": exc.result.restored_text,
            },
        ) from exc
    except TranslationPipelineError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=_sanitize_error_message(exc)
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc


@router.get(
    "/api/v1/templates/{identifier}/translations",
    response_model=list[TranslationResponse],
    tags=["translations"],
)
def list_translations(
    identifier: str,
    include_stale: bool = Query(default=True),
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> list[TranslationResponse]:
    mgr = TemplateManager(db, project_id=auth.project_id)
    try:
        items = mgr.list_translations(
            _parse_identifier(identifier), include_stale=include_stale
        )
        return [TranslationResponse.model_validate(tr) for tr in items]
    except TemplateNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/api/v1/validate",
    response_model=ValidationResultResponse,
    tags=["validation"],
)
def validate_standalone(
    payload: StandaloneValidateRequest,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> ValidationResultResponse:
    gm = GlossaryManager(db, project_id=auth.project_id)
    engine = PlaceholderEngine(supported_syntaxes=ALL_PLACEHOLDER_SYNTAXES)
    analyzer = ContextAnalyzer()
    validator = TranslationValidator(placeholder_engine=engine)
    try:
        engine.parse(payload.source_content)
        if payload.source_subject.strip():
            engine.parse(payload.source_subject.strip())
        db_rules = gm.get_rules_for_category(payload.category)
        analyzed = analyzer.analyze(
            payload.source_content,
            {
                "category": payload.category,
                "notification_type": payload.notification_type,
                "tone": payload.tone,
                "description": payload.context_description,
                "glossary": payload.glossary,
            },
            db_rules=db_rules,
        )
        report = validator.validate(
            payload.source_content,
            payload.translated_content,
            brand_names=payload.brand_names,
            channel=payload.channel,
            sample_vars=payload.sample_vars or None,
            glossary_rules=analyzed.glossary_rules,
            context=analyzed.to_provider_context(),
            source_subject=payload.source_subject,
            translated_subject=payload.translated_subject,
        )
    except (TemplateSyntaxError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc

    return ValidationResultResponse(
        translation_id=None,
        passed=report.passed,
        status=report.status,
        errors=[asdict(e) for e in report.errors],
        warnings=[asdict(w) for w in report.warnings],
        metrics=report.metrics,
    )


@router.post(
    "/api/v1/translations/{translation_id}/validate",
    response_model=ValidationResultResponse,
    tags=["validation"],
)
def validate_persisted_translation(
    translation_id: int,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> ValidationResultResponse:
    mgr = TemplateManager(db, project_id=auth.project_id)
    try:
        tr, report = mgr.revalidate_translation(
            translation_id,
            actor=f"key:{auth.key_id}" if auth.key_id is not None else auth.auth_type,
        )
        return ValidationResultResponse(
            translation_id=tr.id,
            passed=report.passed,
            status=tr.status,
            errors=[asdict(e) for e in report.errors],
            warnings=[asdict(w) for w in report.warnings],
            metrics=report.metrics,
        )
    except TranslationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.put(
    "/api/v1/translations/{translation_id}",
    response_model=TranslationResponse,
    tags=["reviews"],
)
def edit_translation(
    translation_id: int,
    payload: EditTranslationRequest,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> TranslationResponse:
    mgr = TemplateManager(db, project_id=auth.project_id)
    try:
        tr = mgr.edit_translation(
            translation_id,
            payload.translated_content,
            new_translated_subject=payload.translated_subject,
            actor=payload.actor,
            notes=payload.notes,
        )
        return TranslationResponse.model_validate(tr)
    except TranslationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/api/v1/translations/{translation_id}/approve",
    response_model=TranslationResponse,
    tags=["reviews"],
)
def approve_translation(
    translation_id: int,
    payload: ApproveRejectRequest | None = None,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> TranslationResponse:
    req = payload or ApproveRejectRequest()
    mgr = TemplateManager(db, project_id=auth.project_id)
    try:
        tr = mgr.approve_translation(translation_id, actor=req.actor, notes=req.notes)
        return TranslationResponse.model_validate(tr)
    except TranslationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ApprovalBlockedError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc


@router.post(
    "/api/v1/translations/{translation_id}/reject",
    response_model=TranslationResponse,
    tags=["reviews"],
)
def reject_translation(
    translation_id: int,
    payload: ApproveRejectRequest | None = None,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> TranslationResponse:
    req = payload or ApproveRejectRequest()
    mgr = TemplateManager(db, project_id=auth.project_id)
    try:
        tr = mgr.reject_translation(translation_id, actor=req.actor, notes=req.notes)
        return TranslationResponse.model_validate(tr)
    except TranslationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Runtime & Preview
# ---------------------------------------------------------------------------


@router.post(
    "/api/v1/templates/{identifier}/runtime",
    response_model=RuntimeFetchResponse,
    tags=["runtime"],
)
def fetch_runtime_translation(
    identifier: str,
    payload: RuntimeFetchRequest | None = None,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> RuntimeFetchResponse:
    req = payload or RuntimeFetchRequest()
    mgr = TemplateManager(db, project_id=auth.project_id)
    try:
        tpl = mgr.get_template(_parse_identifier(identifier))
        tr = mgr.get_runtime_translation(
            tpl.id, target_language=req.target_language, channel=req.channel
        )
    except TemplateNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    if tr is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No approved, non-stale translation available for runtime use.",
        )

    try:
        rendered = render_template(tr.translated_content, req.variables, strict=True)
        rendered_subject = (
            render_template(tr.translated_subject, req.variables, strict=True)
            if tr.translated_subject
            else ""
        )
    except MissingVariableError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "message": str(exc),
                "missing_variables": exc.missing,
            },
        ) from exc

    return RuntimeFetchResponse(
        template_key=tpl.template_key,
        source_version=tr.source_version,
        target_language=tr.target_language,
        channel=tr.channel,
        translation_id=tr.id,
        translated_subject=tr.translated_subject,
        rendered_subject=rendered_subject,
        translated_content=tr.translated_content,
        rendered_content=rendered,
    )


@router.post(
    "/api/v1/templates/{identifier}/preview",
    response_model=PreviewResponse,
    tags=["preview"],
)
def preview_translation(
    identifier: str,
    payload: PreviewRequest | None = None,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> PreviewResponse:
    req = payload or PreviewRequest()
    mgr = TemplateManager(db, project_id=auth.project_id)
    try:
        tpl = mgr.get_template(_parse_identifier(identifier))
        if req.translation_id is not None:
            tr = mgr.get_translation(req.translation_id)
            if tr.template_id != tpl.id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Translation {req.translation_id} does not belong to template {tpl.template_key!r}.",
                )
        else:
            translations = mgr.list_translations(tpl.id, include_stale=False)
            if req.channel is not None:
                translations = [t for t in translations if t.channel == req.channel]
            if not translations:
                translations = mgr.list_translations(tpl.id, include_stale=True)
                if req.channel is not None:
                    translations = [t for t in translations if t.channel == req.channel]
            if not translations:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"No translation found to preview for template {tpl.template_key!r}.",
                )
            tr = translations[0]
    except (TemplateNotFoundError, TranslationNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    version_map = {v.version_number: v for v in mgr.get_versions(tpl.id)}
    ver_obj = version_map.get(tr.source_version)
    english_source = ver_obj.content if ver_obj is not None else tpl.content
    english_subject = ver_obj.subject if ver_obj is not None else tpl.subject

    try:
        rendered_en = render_template(english_source, req.sample_vars, strict=True)
        rendered_ta = render_template(tr.translated_content, req.sample_vars, strict=True)
        rendered_en_subj = (
            render_template(english_subject, req.sample_vars, strict=True)
            if english_subject
            else ""
        )
        rendered_ta_subj = (
            render_template(tr.translated_subject, req.sample_vars, strict=True)
            if tr.translated_subject
            else ""
        )
    except MissingVariableError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "message": str(exc),
                "missing_variables": exc.missing,
            },
        ) from exc

    sms_parts = calculate_unicode_sms_parts(rendered_ta) if tr.channel == "sms" else None
    subject_limit: int | None = None
    body_limit: int | None = None
    if tr.channel == "sms":
        body_limit = SMS_SINGLE_UNICODE_LIMIT
    elif tr.channel == "push":
        subject_limit = PUSH_TITLE_LIMIT
        body_limit = PUSH_BODY_LIMIT
    elif tr.channel == "email":
        subject_limit = EMAIL_SUBJECT_LIMIT
        body_limit = EMAIL_BODY_LIMIT

    return PreviewResponse(
        template_key=tpl.template_key,
        source_version=tr.source_version,
        translation_id=tr.id,
        channel=tr.channel,
        status=tr.status,
        is_stale=tr.is_stale,
        english_subject=english_subject,
        tamil_subject=tr.translated_subject,
        rendered_english_subject=rendered_en_subj,
        rendered_tamil_subject=rendered_ta_subj,
        english_template=english_source,
        tamil_template=tr.translated_content,
        rendered_english=rendered_en,
        rendered_tamil=rendered_ta,
        char_count=len(rendered_ta),
        subject_char_count=len(rendered_ta_subj),
        sms_parts=sms_parts,
        subject_limit=subject_limit,
        body_limit=body_limit,
        validation_passed=tr.validation_passed,
        validation_errors=tr.validation_errors,
        validation_warnings=tr.validation_warnings,
    )


# ---------------------------------------------------------------------------
# Glossary & Translation Memory (Project-Scoped)
# ---------------------------------------------------------------------------


@router.get("/api/v1/glossary", response_model=list[GlossaryTermResponse], tags=["glossary"])
def list_glossary_terms(
    category: str | None = Query(default=None),
    active_only: bool = Query(default=False),
    query: str | None = Query(default=None),
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> list[GlossaryTermResponse]:
    gm = GlossaryManager(db, project_id=auth.project_id)
    terms = gm.list_terms(category=category, active_only=active_only, query=query)
    return [GlossaryTermResponse.model_validate(t) for t in terms]


@router.post(
    "/api/v1/glossary",
    response_model=GlossaryTermResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["glossary"],
)
def create_glossary_term(
    payload: GlossaryTermCreateRequest,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> GlossaryTermResponse:
    gm = GlossaryManager(db, project_id=auth.project_id)
    try:
        term = gm.create_term(
            source_term=payload.source_term,
            allowed_tamil_stems=payload.allowed_tamil_stems,
            category=payload.category,
            preferred_tamil=payload.preferred_tamil,
            note=payload.note,
            is_active=payload.is_active,
        )
        return GlossaryTermResponse.model_validate(term)
    except DuplicateGlossaryTermError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc


@router.put(
    "/api/v1/glossary/{term_id}",
    response_model=GlossaryTermResponse,
    tags=["glossary"],
)
def update_glossary_term(
    term_id: int,
    payload: GlossaryTermUpdateRequest,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> GlossaryTermResponse:
    gm = GlossaryManager(db, project_id=auth.project_id)
    try:
        term = gm.update_term(
            term_id,
            source_term=payload.source_term,
            category=payload.category,
            allowed_tamil_stems=payload.allowed_tamil_stems,
            preferred_tamil=payload.preferred_tamil,
            note=payload.note,
            is_active=payload.is_active,
        )
        return GlossaryTermResponse.model_validate(term)
    except GlossaryTermNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DuplicateGlossaryTermError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc


@router.delete(
    "/api/v1/glossary/{term_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["glossary"],
)
def delete_glossary_term(
    term_id: int,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> None:
    gm = GlossaryManager(db, project_id=auth.project_id)
    try:
        gm.delete_term(term_id)
    except GlossaryTermNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/api/v1/translation-memory/search",
    response_model=list[TranslationMemoryMatchResponse],
    tags=["translation-memory"],
)
def search_translation_memory(
    payload: TranslationMemorySearchRequest,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> list[TranslationMemoryMatchResponse]:
    tm = TranslationMemory(db, project_id=auth.project_id)
    hits = tm.search(
        payload.source_content,
        source_subject=payload.source_subject,
        target_language=payload.target_language,
        category=payload.category,
        channel=payload.channel,
        min_similarity=payload.min_similarity,
        limit=payload.limit,
    )
    return [TranslationMemoryMatchResponse(**hit.__dict__) for hit in hits]


# ---------------------------------------------------------------------------
# Async Translation Jobs
# ---------------------------------------------------------------------------


def _run_translation_job(
    session_factory,
    provider: TranslationProvider,
    job_id: int,
    project_id: int,
    template_id: int,
    req: TranslateRequest,
) -> None:
    started = time.perf_counter()
    with session_factory() as db:
        job = db.scalar(
            select(TranslationJob).where(
                TranslationJob.id == job_id,
                TranslationJob.project_id == project_id,
            )
        )
        if job is None:
            return
        job.status = "running"
        job.error_message = ""
        db.commit()

        mgr = TemplateManager(db, project_id=project_id)
        try:
            ctx_dict = req.context.model_dump(exclude_none=True) if req.context is not None else None
            tr = mgr.translate_and_save(
                template_id,
                provider,
                target_language=req.target_language,
                channel=req.channel,
                strategy=req.strategy,
                raise_on_placeholder_error=False,
                context=ctx_dict,
                use_tm=req.use_tm,
                tm_threshold=req.tm_threshold,
            )
            job.status = "completed"
            job.translation_id = tr.id
            job.model_name = tr.model_name
        except Exception as exc:
            db.rollback()
            job = db.scalar(select(TranslationJob).where(TranslationJob.id == job_id))
            if job is None:
                return
            job.status = "failed"
            job.error_message = _sanitize_error_message(exc)
        finally:
            if job is not None:
                job.latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
                job.completed_at = _utcnow()
                db.commit()


@router.post(
    "/api/v1/templates/{identifier}/translate-async",
    response_model=TranslationJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(rate_limit_translation)],
    tags=["jobs"],
)
def enqueue_translation_job(
    identifier: str,
    background_tasks: BackgroundTasks,
    request: Request,
    payload: TranslateRequest | None = None,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
    provider: TranslationProvider = Depends(get_provider),
) -> TranslationJobResponse:
    req = payload or TranslateRequest()
    mgr = TemplateManager(db, project_id=auth.project_id)
    try:
        tpl = mgr.get_template(_parse_identifier(identifier))
    except TemplateNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    job = TranslationJob(
        project_id=auth.project_id,
        template_id=tpl.id,
        target_language=req.target_language,
        channel=req.channel or tpl.channel,
        status="queued",
        model_name=getattr(provider, "model_name", provider.__class__.__name__),
    )
    db.add(job)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(job)

    background_tasks.add_task(
        _run_translation_job,
        request.app.state.session_factory,
        provider,
        job.id,
        auth.project_id,
        tpl.id,
        req,
    )
    return TranslationJobResponse.model_validate(job)


@router.get("/api/v1/jobs", response_model=list[TranslationJobResponse], tags=["jobs"])
def list_translation_jobs(
    status_filter: str | None = Query(default=None, alias="status"),
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> list[TranslationJobResponse]:
    stmt = select(TranslationJob).where(TranslationJob.project_id == auth.project_id)
    if status_filter:
        stmt = stmt.where(TranslationJob.status == status_filter)
    stmt = stmt.order_by(TranslationJob.id.desc()).limit(100)
    rows = list(db.scalars(stmt).all())
    return [TranslationJobResponse.model_validate(r) for r in rows]


@router.get("/api/v1/jobs/{job_id}", response_model=TranslationJobResponse, tags=["jobs"])
def get_translation_job(
    job_id: int,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> TranslationJobResponse:
    job = db.scalar(
        select(TranslationJob).where(
            TranslationJob.id == job_id,
            TranslationJob.project_id == auth.project_id,
        )
    )
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Job {job_id} not found.")
    return TranslationJobResponse.model_validate(job)


@router.get(
    "/api/v1/jobs/{job_id}/result",
    response_model=TranslationJobResultResponse,
    tags=["jobs"],
)
def get_translation_job_result(
    job_id: int,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> TranslationJobResultResponse:
    job = db.scalar(
        select(TranslationJob).where(
            TranslationJob.id == job_id,
            TranslationJob.project_id == auth.project_id,
        )
    )
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Job {job_id} not found.")
    if job.status in ("queued", "running"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Job {job_id} is currently '{job.status}'.",
        )
    if job.status == "failed":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"status": "failed", "error_message": job.error_message},
        )
    tr_resp: TranslationResponse | None = None
    if job.translation_id is not None:
        mgr = TemplateManager(db, project_id=auth.project_id)
        try:
            tr_resp = TranslationResponse.model_validate(mgr.get_translation(job.translation_id))
        except TranslationNotFoundError:
            tr_resp = None
    return TranslationJobResultResponse(
        job=TranslationJobResponse.model_validate(job),
        translation=tr_resp,
    )


@router.post(
    "/api/v1/jobs/{job_id}/retry",
    response_model=TranslationJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(rate_limit_translation)],
    tags=["jobs"],
)
def retry_translation_job(
    job_id: int,
    background_tasks: BackgroundTasks,
    request: Request,
    payload: TranslateRequest | None = None,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
    provider: TranslationProvider = Depends(get_provider),
) -> TranslationJobResponse:
    job = db.scalar(
        select(TranslationJob).where(
            TranslationJob.id == job_id,
            TranslationJob.project_id == auth.project_id,
        )
    )
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Job {job_id} not found.")
    if job.status != "failed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only failed jobs can be retried (current status: {job.status}).",
        )

    req = payload or TranslateRequest(target_language=job.target_language, channel=job.channel)  # type: ignore[arg-type]
    job.status = "queued"
    job.error_message = ""
    job.completed_at = None
    job.latency_ms = None
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(job)

    background_tasks.add_task(
        _run_translation_job,
        request.app.state.session_factory,
        provider,
        job.id,
        auth.project_id,
        job.template_id,
        req,
    )
    return TranslationJobResponse.model_validate(job)


# ---------------------------------------------------------------------------
# Users, Projects & API Key Management
# ---------------------------------------------------------------------------


@router.get("/api/v1/users", response_model=list[UserResponse], tags=["users"])
def list_users(
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> list[UserResponse]:
    if auth.auth_type != "bootstrap_env_key":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin bootstrap credential required to list workspace users.",
        )
    rows = list(db.scalars(select(User).order_by(User.id.asc())).all())
    return [UserResponse.model_validate(u) for u in rows]


@router.post(
    "/api/v1/users",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["users"],
)
def create_user(
    payload: UserCreateRequest,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> UserResponse:
    if auth.auth_type != "bootstrap_env_key":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin bootstrap credential required to create users.",
        )
    user = User(
        email=payload.email.strip().lower(),
        name=payload.name.strip(),
        role=payload.role.strip().lower(),
    )
    db.add(user)
    try:
        db.flush()
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"User {user.email!r} already exists.",
        ) from exc
    except Exception:
        db.rollback()
        raise
    db.refresh(user)
    return UserResponse.model_validate(user)


@router.get("/api/v1/projects", response_model=list[ProjectResponse], tags=["projects"])
def list_projects(
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> list[ProjectResponse]:
    stmt = select(Project)
    if auth.auth_type != "bootstrap_env_key":
        stmt = stmt.where(Project.id == auth.project_id)
    rows = list(db.scalars(stmt.order_by(Project.id.asc())).all())
    return [ProjectResponse.model_validate(p) for p in rows]


@router.get("/api/v1/projects/{project_id}", response_model=ProjectResponse, tags=["projects"])
def get_project(
    project_id: int,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    proj = _authorize_project_scope(auth, project_id, db)
    return ProjectResponse.model_validate(proj)


@router.post(
    "/api/v1/projects",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["projects"],
)
def create_project(
    payload: ProjectCreateRequest,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    if auth.auth_type != "bootstrap_env_key":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Project-scoped keys cannot create additional tenant projects.",
        )
    if payload.owner_id is not None:
        owner = db.scalar(select(User).where(User.id == payload.owner_id))
        if owner is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Owner user {payload.owner_id} not found.",
            )
    proj = Project(
        project_key=payload.project_key.strip(),
        name=payload.name.strip(),
        description=payload.description.strip(),
        owner_id=payload.owner_id,
    )
    db.add(proj)
    try:
        db.flush()
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Project {payload.project_key!r} already exists.",
        ) from exc
    except Exception:
        db.rollback()
        raise
    db.refresh(proj)
    return ProjectResponse.model_validate(proj)


@router.get(
    "/api/v1/projects/{project_id}/keys",
    response_model=list[ProjectApiKeyMetadataResponse],
    tags=["api-keys"],
)
def list_project_api_keys(
    project_id: int,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> list[ProjectApiKeyMetadataResponse]:
    proj = _authorize_project_scope(auth, project_id, db)
    rows = list(
        db.scalars(
            select(ProjectApiKey)
            .where(ProjectApiKey.project_id == proj.id)
            .order_by(ProjectApiKey.id.asc())
        ).all()
    )
    return [ProjectApiKeyMetadataResponse.model_validate(k) for k in rows]


@router.post(
    "/api/v1/projects/{project_id}/keys",
    response_model=ProjectApiKeyCreatedResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["api-keys"],
)
def create_project_api_key(
    project_id: int,
    payload: ProjectApiKeyCreateRequest | None = None,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> ProjectApiKeyCreatedResponse:
    req = payload or ProjectApiKeyCreateRequest()
    proj = _authorize_project_scope(auth, project_id, db)
    effective_user_id = req.user_id if req.user_id is not None else proj.owner_id
    if effective_user_id is not None:
        user_exists = db.scalar(select(User.id).where(User.id == effective_user_id))
        if user_exists is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User {effective_user_id} not found.",
            )

    plaintext, prefix, key_hash = generate_api_key()
    key_row = ProjectApiKey(
        project_id=proj.id,
        user_id=effective_user_id,
        name=req.name.strip(),
        key_prefix=prefix,
        key_hash=key_hash,
        is_active=True,
    )
    db.add(key_row)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(key_row)
    return ProjectApiKeyCreatedResponse(
        key=ProjectApiKeyMetadataResponse.model_validate(key_row),
        plaintext_key=plaintext,
    )


@router.post(
    "/api/v1/projects/{project_id}/keys/{key_id}/rotate",
    response_model=ProjectApiKeyCreatedResponse,
    tags=["api-keys"],
)
def rotate_project_api_key(
    project_id: int,
    key_id: int,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> ProjectApiKeyCreatedResponse:
    proj = _authorize_project_scope(auth, project_id, db)
    old_key = db.scalar(
        select(ProjectApiKey).where(
            ProjectApiKey.id == key_id,
            ProjectApiKey.project_id == proj.id,
        )
    )
    if old_key is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"API key {key_id} not found for project {project_id}.",
        )
    if not old_key.is_active or old_key.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"API key {key_id} is already revoked.",
        )

    plaintext, prefix, key_hash = generate_api_key()
    old_key.is_active = False
    old_key.revoked_at = _utcnow()
    new_key = ProjectApiKey(
        project_id=proj.id,
        user_id=old_key.user_id,
        name=old_key.name,
        key_prefix=prefix,
        key_hash=key_hash,
        is_active=True,
    )
    db.add(new_key)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(new_key)
    return ProjectApiKeyCreatedResponse(
        key=ProjectApiKeyMetadataResponse.model_validate(new_key),
        plaintext_key=plaintext,
    )


@router.post(
    "/api/v1/projects/{project_id}/keys/{key_id}/revoke",
    response_model=ProjectApiKeyMetadataResponse,
    tags=["api-keys"],
)
def revoke_project_api_key(
    project_id: int,
    key_id: int,
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> ProjectApiKeyMetadataResponse:
    proj = _authorize_project_scope(auth, project_id, db)
    key_row = db.scalar(
        select(ProjectApiKey).where(
            ProjectApiKey.id == key_id,
            ProjectApiKey.project_id == proj.id,
        )
    )
    if key_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"API key {key_id} not found for project {project_id}.",
        )
    key_row.is_active = False
    key_row.revoked_at = key_row.revoked_at or _utcnow()
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(key_row)
    return ProjectApiKeyMetadataResponse.model_validate(key_row)


# ---------------------------------------------------------------------------
# Dashboard Stats (Project-Scoped)
# ---------------------------------------------------------------------------


@router.get("/api/v1/dashboard/stats", response_model=DashboardStatsResponse, tags=["system"])
def get_dashboard_stats(
    auth: AuthContext = Depends(require_auth_context),
    db: Session = Depends(get_db),
) -> DashboardStatsResponse:
    pid = auth.project_id
    tr_base = (
        select(func.count(Translation.id))
        .join(Template, Translation.template_id == Template.id)
        .where(Template.project_id == pid)
    )
    return DashboardStatsResponse(
        project_key=auth.project_key,
        total_templates=db.scalar(
            select(func.count(Template.id)).where(Template.project_id == pid)
        )
        or 0,
        total_translations=db.scalar(tr_base) or 0,
        approved_translations=db.scalar(tr_base.where(Translation.status == "approved")) or 0,
        pending_review=db.scalar(tr_base.where(Translation.status == "pending_review")) or 0,
        rejected_translations=db.scalar(tr_base.where(Translation.status == "rejected")) or 0,
        stale_translations=db.scalar(tr_base.where(Translation.is_stale.is_(True))) or 0,
        tm_hits=db.scalar(tr_base.where(Translation.tm_hit.is_(True))) or 0,
        glossary_terms=db.scalar(
            select(func.count(GlossaryTerm.id)).where(GlossaryTerm.project_id == pid)
        )
        or 0,
        jobs_total=db.scalar(
            select(func.count(TranslationJob.id)).where(TranslationJob.project_id == pid)
        )
        or 0,
        jobs_completed=db.scalar(
            select(func.count(TranslationJob.id)).where(
                TranslationJob.project_id == pid,
                TranslationJob.status == "completed",
            )
        )
        or 0,
    )
