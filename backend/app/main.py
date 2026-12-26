"""FastAPI application entrypoint with single-load model lifespan, multi-tenant API key auth, CORS, probes, and UI."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.api import router as api_router
from app.core import SlidingWindowRateLimiter, require_api_key
from app.database import create_db_engine, create_session_factory, init_db
from app.translation.base import TranslationProvider
from app.translation.indictrans2 import IndicTrans2Provider

_UI_HTML_PATH = Path(__file__).resolve().parent / "ui" / "index.html"
_FRONTEND_DIST_DIR = Path(__file__).resolve().parents[2] / "frontend" / "dist"

DEFAULT_CORS_ORIGINS = [
    "http://127.0.0.1:5173",
    "http://localhost:5173",
    "http://127.0.0.1:8000",
    "http://localhost:8000",
]


def _resolve_cors_origins() -> list[str]:
    raw = os.getenv("TAMIL_NOTIFY_CORS_ORIGINS", "")
    if not raw.strip():
        return list(DEFAULT_CORS_ORIGINS)
    origins = [item.strip() for item in raw.split(",") if item.strip() and item.strip() != "*"]
    return origins or list(DEFAULT_CORS_ORIGINS)


def create_app(
    database_url: str | None = None,
    provider: TranslationProvider | None = None,
) -> FastAPI:
    """Build the TamilNotify FastAPI application."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = create_db_engine(database_url=database_url)
        init_db(engine)
        app.state.engine = engine
        app.state.session_factory = create_session_factory(engine)
        app.state.rate_limiter = SlidingWindowRateLimiter()

        active_provider = provider or IndicTrans2Provider(
            model_name=os.getenv("TAMIL_NOTIFY_MODEL_NAME", IndicTrans2Provider.DEFAULT_MODEL)
        )
        active_provider.load()
        app.state.provider = active_provider
        try:
            yield
        finally:
            engine.dispose()

    application = FastAPI(
        title="TamilNotify API",
        version="0.2.0",
        description="Multi-tenant API-first Tamil Notification Template Translation Engine",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=_resolve_cors_origins(),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["X-API-Key", "Content-Type", "Authorization"],
    )

    @application.exception_handler(Exception)
    async def _unhandled_exception_handler(_request: Request, _exc: Exception) -> JSONResponse:
        # Never expose raw tracebacks, SQL statements, or database credentials to API callers.
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error."},
        )

    @application.get("/health/live", tags=["system"])
    def liveness_probe() -> dict[str, str]:
        return {"status": "alive"}

    @application.get("/health/ready", tags=["system"])
    def readiness_probe(request: Request) -> JSONResponse:
        session_factory = getattr(request.app.state, "session_factory", None)
        prov = getattr(request.app.state, "provider", None)
        db_ok = False
        if session_factory is not None:
            try:
                with session_factory() as db:
                    db.execute(text("SELECT 1"))
                db_ok = True
            except Exception:
                db_ok = False

        model_name = getattr(prov, "model_name", prov.__class__.__name__) if prov else "unloaded"
        # For real IndicTrans2Provider, check `_model is not None`; fake/custom providers are ready once attached.
        model_loaded = bool(prov is not None and (not hasattr(prov, "_model") or getattr(prov, "_model") is not None))
        ready = db_ok and model_loaded
        return JSONResponse(
            status_code=status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "ready" if ready else "not_ready",
                "database": "ok" if db_ok else "error",
                "model_loaded": model_loaded,
                "model_name": model_name,
            },
        )

    @application.get("/", response_class=HTMLResponse, include_in_schema=False)
    def serve_preview_ui() -> HTMLResponse:
        # Static HTML/JS shell only; user enters API key in browser, never embedded in code.
        return HTMLResponse(content=_UI_HTML_PATH.read_text(encoding="utf-8"))

    if (_FRONTEND_DIST_DIR / "index.html").exists():
        application.mount(
            "/app",
            StaticFiles(directory=str(_FRONTEND_DIST_DIR), html=True),
            name="react_dashboard",
        )

    application.include_router(api_router, dependencies=[Depends(require_api_key)])
    return application


app = create_app()
