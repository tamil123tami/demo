"""FastAPI application entrypoint with single-load model lifespan and API key auth."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI

from app.api import router
from app.core import require_api_key
from app.database import create_db_engine, create_session_factory, init_db
from app.translation.base import TranslationProvider
from app.translation.indictrans2 import IndicTrans2Provider


def create_app(
    database_url: str | None = None,
    provider: TranslationProvider | None = None,
) -> FastAPI:
    """Build the TamilNotify FastAPI application.
    Loads the translation provider once at startup via lifespan and protects every
    endpoint using `TAMIL_NOTIFY_API_KEY`.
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
        dependencies=[Depends(require_api_key)],
    )
    application.include_router(router)
    return application


app = create_app()
