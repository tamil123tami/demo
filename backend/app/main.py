"""FastAPI application entrypoint with single-load model lifespan, API key auth, and UI."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.api import router as api_router
from app.core import require_api_key
from app.database import create_db_engine, create_session_factory, init_db
from app.translation.base import TranslationProvider
from app.translation.indictrans2 import IndicTrans2Provider

_UI_HTML_PATH = Path(__file__).resolve().parent / "ui" / "index.html"
_FRONTEND_DIST_DIR = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def create_app(
    database_url: str | None = None,
    provider: TranslationProvider | None = None,
) -> FastAPI:
    """Build the TamilNotify FastAPI application.
    Loads the translation provider once at startup via lifespan, protects all API
    endpoints using `TAMIL_NOTIFY_API_KEY`, and serves the plain HTML/JS preview UI at `/`.
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = create_db_engine(database_url=database_url)
        init_db(engine)
        app.state.engine = engine
        app.state.session_factory = create_session_factory(engine)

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
        version="0.1.0",
        description="API-first Tamil Notification Template Translation Engine",
        lifespan=lifespan,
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
