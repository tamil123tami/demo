"""FastAPI endpoints for templates, translations, review workflow, runtime fetch, and preview."""

from __future__ import annotations

from datetime import datetime, timezone
import time
from typing import Generator

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import (
    GlossaryTerm,
    Project,
    Template,
    Translation,
    TranslationJob,
)
from app.intelligence import (
    DuplicateGlossaryTermError,
    GlossaryManager,
    GlossaryTermNotFoundError,
    TranslationMemory,
)
from app.placeholders import PlaceholderValidationError, TemplateSyntaxError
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
    ProjectCreateRequest,
    ProjectResponse,
    RuntimeFetchRequest,
    RuntimeFetchResponse,
    TemplateCreateRequest,
    TemplateResponse,
    TemplateUpdateRequest,
    TemplateVersionResponse,
    TranslateRequest,
    TranslationJobResponse,
    TranslationMemoryMatchResponse,
    TranslationMemorySearchRequest,
    TranslationResponse,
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
from app.validation import (
    EMAIL_BODY_LIMIT,
    EMAIL_SUBJECT_LIMIT,
    PUSH_BODY_LIMIT,
    PUSH_TITLE_LIMIT,
    SMS_SINGLE_UNICODE_LIMIT,
    calculate_unicode_sms_parts,
)

router = APIRouter()


def get_db(request: Request) -> Generator[Session, None, None]:
    session_factory = request.app.state.session_factory
    with session_factory() as session:
        yield session


def get_provider(request: Request) -> TranslationProvider:
    return request.app.state.provider


def _parse_identifier(identifier: str) -> int | str:
    return int(identifier) if identifier.isdigit() else identifier


@router.get("/health", response_model=HealthResponse, tags=["system"])
def health_check(provider: TranslationProvider = Depends(get_provider)) -> HealthResponse:
    model_name = getattr(provider, "model_name", provider.__class__.__name__)
    return HealthResponse(status="ok", model_name=model_name)


@router.post(
    "/api/v1/templates",
    response_model=TemplateResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["templates"],
)
def create_template(
    payload: TemplateCreateRequest, db: Session = Depends(get_db)
) -> TemplateResponse:
    mgr = TemplateManager(db)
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
    db: Session = Depends(get_db),
) -> list[TemplateResponse]:
    mgr = TemplateManager(db)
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
def get_template(identifier: str, db: Session = Depends(get_db)) -> TemplateResponse:
    mgr = TemplateManager(db)
    try:
        tpl = mgr.get_template(_parse_identifier(identifier))
        return TemplateResponse.model_validate(tpl)
    except TemplateNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.put(
    "/api/v1/templates/{identifier}", response_model=TemplateResponse, tags=["templates"]
)
def update_template(
    identifier: str, payload: TemplateUpdateRequest, db: Session = Depends(get_db)
) -> TemplateResponse:
    mgr = TemplateManager(db)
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
def delete_template(identifier: str, db: Session = Depends(get_db)) -> None:
    mgr = TemplateManager(db)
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
    identifier: str, db: Session = Depends(get_db)
) -> list[TemplateVersionResponse]:
    mgr = TemplateManager(db)
    try:
        versions = mgr.get_versions(_parse_identifier(identifier))
        return [TemplateVersionResponse.model_validate(v) for v in versions]
    except TemplateNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/api/v1/templates/{identifier}/translate",
    response_model=TranslationResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["translations"],
)
def translate_template(
    identifier: str,
    payload: TranslateRequest | None = None,
    db: Session = Depends(get_db),
    provider: TranslationProvider = Depends(get_provider),
) -> TranslationResponse:
    req = payload or TranslateRequest()
    mgr = TemplateManager(db)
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
    db: Session = Depends(get_db),
) -> list[TranslationResponse]:
    mgr = TemplateManager(db)
    try:
        items = mgr.list_translations(
            _parse_identifier(identifier), include_stale=include_stale
        )
        return [TranslationResponse.model_validate(tr) for tr in items]
    except TemplateNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.put(
    "/api/v1/translations/{translation_id}",
    response_model=TranslationResponse,
    tags=["reviews"],
)
def edit_translation(
    translation_id: int,
    payload: EditTranslationRequest,
    db: Session = Depends(get_db),
) -> TranslationResponse:
    mgr = TemplateManager(db)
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
    db: Session = Depends(get_db),
) -> TranslationResponse:
    req = payload or ApproveRejectRequest()
    mgr = TemplateManager(db)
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
    db: Session = Depends(get_db),
) -> TranslationResponse:
    req = payload or ApproveRejectRequest()
    mgr = TemplateManager(db)
    try:
        tr = mgr.reject_translation(translation_id, actor=req.actor, notes=req.notes)
        return TranslationResponse.model_validate(tr)
    except TranslationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/api/v1/templates/{identifier}/runtime",
    response_model=RuntimeFetchResponse,
    tags=["runtime"],
)
def fetch_runtime_translation(
    identifier: str,
    payload: RuntimeFetchRequest | None = None,
    db: Session = Depends(get_db),
) -> RuntimeFetchResponse:
    req = payload or RuntimeFetchRequest()
    mgr = TemplateManager(db)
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
    db: Session = Depends(get_db),
) -> PreviewResponse:
    req = payload or PreviewRequest()
    mgr = TemplateManager(db)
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


@router.get("/api/v1/glossary", response_model=list[GlossaryTermResponse], tags=["glossary"])
def list_glossary_terms(
    category: str | None = Query(default=None),
    active_only: bool = Query(default=False),
    query: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[GlossaryTermResponse]:
    gm = GlossaryManager(db)
    terms = gm.list_terms(category=category, active_only=active_only, query=query)
    return [GlossaryTermResponse.model_validate(t) for t in terms]


@router.post(
    "/api/v1/glossary",
    response_model=GlossaryTermResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["glossary"],
)
def create_glossary_term(
    payload: GlossaryTermCreateRequest, db: Session = Depends(get_db)
) -> GlossaryTermResponse:
    gm = GlossaryManager(db)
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
    db: Session = Depends(get_db),
) -> GlossaryTermResponse:
    gm = GlossaryManager(db)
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
def delete_glossary_term(term_id: int, db: Session = Depends(get_db)) -> None:
    gm = GlossaryManager(db)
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
    payload: TranslationMemorySearchRequest, db: Session = Depends(get_db)
) -> list[TranslationMemoryMatchResponse]:
    tm = TranslationMemory(db)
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


def _run_translation_job(
    session_factory,
    provider: TranslationProvider,
    job_id: int,
    template_id: int,
    req: TranslateRequest,
) -> None:
    started = time.perf_counter()
    with session_factory() as db:
        job = db.scalar(select(TranslationJob).where(TranslationJob.id == job_id))
        if job is None:
            return
        job.status = "running"
        db.commit()

        mgr = TemplateManager(db)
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
            job.status = "failed"
            job.error_message = str(exc)
        finally:
            job.latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
            job.completed_at = datetime.now(timezone.utc)
            db.commit()


@router.post(
    "/api/v1/templates/{identifier}/translate-async",
    response_model=TranslationJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["jobs"],
)
def enqueue_translation_job(
    identifier: str,
    background_tasks: BackgroundTasks,
    request: Request,
    payload: TranslateRequest | None = None,
    db: Session = Depends(get_db),
    provider: TranslationProvider = Depends(get_provider),
) -> TranslationJobResponse:
    req = payload or TranslateRequest()
    mgr = TemplateManager(db)
    try:
        tpl = mgr.get_template(_parse_identifier(identifier))
    except TemplateNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    job = TranslationJob(
        template_id=tpl.id,
        target_language=req.target_language,
        channel=req.channel or tpl.channel,
        status="queued",
        model_name=getattr(provider, "model_name", provider.__class__.__name__),
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    background_tasks.add_task(
        _run_translation_job,
        request.app.state.session_factory,
        provider,
        job.id,
        tpl.id,
        req,
    )
    return TranslationJobResponse.model_validate(job)


@router.get("/api/v1/jobs", response_model=list[TranslationJobResponse], tags=["jobs"])
def list_translation_jobs(
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
) -> list[TranslationJobResponse]:
    stmt = select(TranslationJob)
    if status_filter:
        stmt = stmt.where(TranslationJob.status == status_filter)
    stmt = stmt.order_by(TranslationJob.id.desc()).limit(100)
    rows = list(db.scalars(stmt).all())
    return [TranslationJobResponse.model_validate(r) for r in rows]


@router.get("/api/v1/jobs/{job_id}", response_model=TranslationJobResponse, tags=["jobs"])
def get_translation_job(job_id: int, db: Session = Depends(get_db)) -> TranslationJobResponse:
    job = db.scalar(select(TranslationJob).where(TranslationJob.id == job_id))
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Job {job_id} not found.")
    return TranslationJobResponse.model_validate(job)


@router.get("/api/v1/projects", response_model=list[ProjectResponse], tags=["projects"])
def list_projects(db: Session = Depends(get_db)) -> list[ProjectResponse]:
    rows = list(db.scalars(select(Project).order_by(Project.id.asc())).all())
    return [ProjectResponse.model_validate(p) for p in rows]


@router.post(
    "/api/v1/projects",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["projects"],
)
def create_project(payload: ProjectCreateRequest, db: Session = Depends(get_db)) -> ProjectResponse:
    proj = Project(
        project_key=payload.project_key.strip(),
        name=payload.name.strip(),
        description=payload.description.strip(),
    )
    db.add(proj)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Project {payload.project_key!r} already exists.",
        ) from exc
    db.commit()
    db.refresh(proj)
    return ProjectResponse.model_validate(proj)


@router.get("/api/v1/dashboard/stats", response_model=DashboardStatsResponse, tags=["system"])
def get_dashboard_stats(db: Session = Depends(get_db)) -> DashboardStatsResponse:
    return DashboardStatsResponse(
        total_templates=db.scalar(select(func.count(Template.id))) or 0,
        total_translations=db.scalar(select(func.count(Translation.id))) or 0,
        approved_translations=db.scalar(
            select(func.count(Translation.id)).where(Translation.status == "approved")
        )
        or 0,
        pending_review=db.scalar(
            select(func.count(Translation.id)).where(Translation.status == "pending_review")
        )
        or 0,
        rejected_translations=db.scalar(
            select(func.count(Translation.id)).where(Translation.status == "rejected")
        )
        or 0,
        stale_translations=db.scalar(
            select(func.count(Translation.id)).where(Translation.is_stale.is_(True))
        )
        or 0,
        tm_hits=db.scalar(
            select(func.count(Translation.id)).where(Translation.tm_hit.is_(True))
        )
        or 0,
        glossary_terms=db.scalar(select(func.count(GlossaryTerm.id))) or 0,
        jobs_total=db.scalar(select(func.count(TranslationJob.id))) or 0,
        jobs_completed=db.scalar(
            select(func.count(TranslationJob.id)).where(TranslationJob.status == "completed")
        )
        or 0,
    )
