"""Phase 4 & Phase 5 Verification Tests — Multi-Tenancy, Hashed Keys, Rate Limiting, Probes, PG DDL & Migrations."""

from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO
import sys
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select
from sqlalchemy.dialects import postgresql

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.core import RATE_LIMIT_REQUESTS_ENV, RATE_LIMIT_WINDOW_ENV  # noqa: E402
from app.database import (  # noqa: E402
    Base,
    Project,
    ProjectApiKey,
    Template,
    TranslationJob,
    create_db_engine,
    create_session_factory,
    init_db,
)
from app.main import create_app  # noqa: E402
from app.templates import TemplateManager  # noqa: E402
from app.translation.base import TranslationProvider, TranslationResult  # noqa: E402


class _FakeMTProvider(TranslationProvider):
    model_name = "fake-mt-provider"

    def __init__(self, *, fail_once: bool = False) -> None:
        self.fail_once = fail_once
        self.calls = 0

    def load(self) -> None:
        return None

    def translate(
        self,
        text: str,
        context: dict[str, Any] | None = None,
        src_lang: str = "eng_Latn",
        tgt_lang: str = "tam_Taml",
    ) -> TranslationResult:
        self.calls += 1
        if self.fail_once and self.calls == 1:
            raise RuntimeError("Transient error with postgresql://user:secret@db:5432/app token hf_secret123")
        return TranslationResult(
            source_text=text,
            translated_text=f"வணக்கம் {text}",
            source_lang=src_lang,
            target_lang=tgt_lang,
            model_name=self.model_name,
            latency_ms=1.0,
            device="cpu",
        )

    def translate_batch(
        self,
        texts: list[str],
        context: dict[str, Any] | None = None,
        src_lang: str = "eng_Latn",
        tgt_lang: str = "tam_Taml",
    ) -> list[TranslationResult]:
        return [self.translate(t, context=context, src_lang=src_lang, tgt_lang=tgt_lang) for t in texts]


def _setup_two_tenants(client: TestClient, admin_headers: dict[str, str]):
    u1 = client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={"email": "alice@alpha.dev", "name": "Alice", "role": "developer"},
    ).json()
    u2 = client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={"email": "bob@beta.dev", "name": "Bob", "role": "developer"},
    ).json()

    p1 = client.post(
        "/api/v1/projects",
        headers=admin_headers,
        json={"project_key": "alpha", "name": "Alpha App", "owner_id": u1["id"]},
    ).json()
    p2 = client.post(
        "/api/v1/projects",
        headers=admin_headers,
        json={"project_key": "beta", "name": "Beta App", "owner_id": u2["id"]},
    ).json()

    k1_resp = client.post(
        f"/api/v1/projects/{p1['id']}/keys",
        headers=admin_headers,
        json={"name": "alpha-key", "user_id": u1["id"]},
    ).json()
    k2_resp = client.post(
        f"/api/v1/projects/{p2['id']}/keys",
        headers=admin_headers,
        json={"name": "beta-key", "user_id": u2["id"]},
    ).json()
    return (
        p1,
        {"X-API-Key": k1_resp["plaintext_key"]},
        k1_resp["key"],
        p2,
        {"X-API-Key": k2_resp["plaintext_key"]},
        k2_resp["key"],
    )


def test_two_users_multi_tenant_isolation_templates_glossary_tm_jobs_and_runtime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TAMIL_NOTIFY_API_KEY", "bootstrap-admin-secret")
    db_file = tmp_path / "mt.db"
    app = create_app(database_url=f"sqlite:///{db_file}", provider=_FakeMTProvider())
    admin_headers = {"X-API-Key": "bootstrap-admin-secret"}

    with TestClient(app) as client:
        p1, h1, k1_meta, p2, h2, _k2_meta = _setup_two_tenants(client, admin_headers)

        # Project-scoped keys cannot create projects or list users, and only see their own project
        assert client.get("/api/v1/users", headers=h1).status_code == 403
        assert client.post(
            "/api/v1/projects",
            headers=h1,
            json={"project_key": "rogue", "name": "Rogue"},
        ).status_code == 403
        assert [p["project_key"] for p in client.get("/api/v1/projects", headers=h1).json()] == ["alpha"]
        assert client.get(f"/api/v1/projects/{p2['id']}", headers=h1).status_code == 404

        # Keys list never leaks raw keys or hashes
        keys_list = client.get(f"/api/v1/projects/{p1['id']}/keys", headers=h1).json()
        assert len(keys_list) == 1
        assert "key_hash" not in keys_list[0]
        assert "plaintext_key" not in keys_list[0]
        assert keys_list[0]["key_prefix"] == k1_meta["key_prefix"]
        assert client.get(f"/api/v1/projects/{p2['id']}/keys", headers=h1).status_code == 404

        # Verify DB stores SHA-256 hash, never plaintext
        with app.state.session_factory() as db:
            db_key = db.scalar(select(ProjectApiKey).where(ProjectApiKey.id == k1_meta["id"]))
            assert db_key is not None
            assert db_key.key_hash != h1["X-API-Key"]
            assert len(db_key.key_hash) == 64

        # Both projects create a template with the SAME `template_key` cleanly
        t1 = client.post(
            "/api/v1/templates",
            headers=h1,
            json={"template_key": "order_shipped", "name": "Alpha Order", "content": "Order {id} shipped.", "category": "ecommerce"},
        )
        t2 = client.post(
            "/api/v1/templates",
            headers=h2,
            json={"template_key": "order_shipped", "name": "Beta Order", "content": "Order {id} shipped.", "category": "ecommerce"},
        )
        assert t1.status_code == 201 and t2.status_code == 201
        t1_data, t2_data = t1.json(), t2.json()

        # Cross-project template access by numeric ID fails with 404
        assert client.get(f"/api/v1/templates/{t2_data['id']}", headers=h1).status_code == 404
        assert client.delete(f"/api/v1/templates/{t2_data['id']}", headers=h1).status_code == 404

        # Project 1 creates a glossary term -> Project 2 cannot read/modify/delete it
        g1 = client.post(
            "/api/v1/glossary",
            headers=h1,
            json={"source_term": "shipped", "category": "ecommerce", "allowed_tamil_stems": ["அனுப்பப்பட"]},
        )
        assert g1.status_code == 201
        g1_id = g1.json()["id"]
        assert client.get("/api/v1/glossary", headers=h2).json() == []
        assert client.delete(f"/api/v1/glossary/{g1_id}", headers=h2).status_code == 404

        # Project 1 translates & approves `order_shipped` -> Project 2 TM search & runtime cannot access it!
        tr1 = client.post("/api/v1/templates/order_shipped/translate", headers=h1, json={}).json()
        assert client.post(f"/api/v1/translations/{tr1['id']}/approve", headers=h2, json={}).status_code == 404
        assert client.post(f"/api/v1/translations/{tr1['id']}/approve", headers=h1, json={}).status_code == 200

        # Project 2 TM search returns [] (no cross-tenant leakage) and runtime returns 404
        tm_p2 = client.post(
            "/api/v1/translation-memory/search",
            headers=h2,
            json={"source_content": "Order {id} shipped."},
        ).json()
        assert tm_p2 == []
        assert (
            client.post("/api/v1/templates/order_shipped/runtime", headers=h2, json={"variables": {"id": "99"}}).status_code
            == 404
        )
        # Project 2 translates its own template -> must not hit Project 1 TM
        tr2 = client.post("/api/v1/templates/order_shipped/translate", headers=h2, json={"use_tm": True}).json()
        assert tr2["tm_hit"] is False

        # Async jobs are project-scoped too
        j1 = client.post("/api/v1/templates/order_shipped/translate-async", headers=h1, json={}).json()
        assert client.get(f"/api/v1/jobs/{j1['id']}", headers=h2).status_code == 404
        assert client.get(f"/api/v1/jobs/{j1['id']}/result", headers=h2).status_code == 404
        res1 = client.get(f"/api/v1/jobs/{j1['id']}/result", headers=h1)
        assert res1.status_code == 200
        assert res1.json()["job"]["status"] == "completed"
        assert client.get("/api/v1/dashboard/stats", headers=h2).json()["approved_translations"] == 0


def test_api_key_rotation_revocation_and_unauthorized_requests(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TAMIL_NOTIFY_API_KEY", raising=False)
    app = create_app(database_url=f"sqlite:///{tmp_path / 'keys.db'}", provider=_FakeMTProvider())

    with TestClient(app) as client:
        # Unconfigured env + empty project_api_keys -> 503 fail closed
        assert client.get("/api/v1/templates", headers={"X-API-Key": "anything"}).status_code == 503

        # Turn on bootstrap key to onboard project + key, then turn bootstrap key OFF
        monkeypatch.setenv("TAMIL_NOTIFY_API_KEY", "boot-1")
        p1, h1, k1_meta, *_ = _setup_two_tenants(client, {"X-API-Key": "boot-1"})
        monkeypatch.delenv("TAMIL_NOTIFY_API_KEY", raising=False)

        # DB project key works even when env var is unset! Wrong/missing key gets 401
        assert client.get("/api/v1/templates", headers=h1).status_code == 200
        assert client.get("/api/v1/templates", headers={"X-API-Key": "wrong"}).status_code == 401
        assert client.get("/api/v1/templates").status_code == 401

        # Rotate key -> new key works immediately, old key is rejected cleanly with 401
        rot = client.post(f"/api/v1/projects/{p1['id']}/keys/{k1_meta['id']}/rotate", headers=h1)
        assert rot.status_code == 200
        new_key = rot.json()["plaintext_key"]
        h1_new = {"X-API-Key": new_key}
        assert client.get("/api/v1/templates", headers=h1).status_code == 401
        assert client.get("/api/v1/templates", headers=h1_new).status_code == 200

        # Rotating already-revoked key returns 409
        assert (
            client.post(f"/api/v1/projects/{p1['id']}/keys/{k1_meta['id']}/rotate", headers=h1_new).status_code
            == 409
        )

        # Revoke new key -> rejected immediately with 401
        new_id = rot.json()["key"]["id"]
        assert client.post(f"/api/v1/projects/{p1['id']}/keys/{new_id}/revoke", headers=h1_new).status_code == 200
        assert client.get("/api/v1/templates", headers=h1_new).status_code == 401


def test_standalone_validation_job_retry_sanitization_probes_cors_and_rate_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TAMIL_NOTIFY_API_KEY", "api-sec")
    monkeypatch.setenv(RATE_LIMIT_REQUESTS_ENV, "2")
    monkeypatch.setenv(RATE_LIMIT_WINDOW_ENV, "60")

    provider = _FakeMTProvider(fail_once=True)
    app = create_app(database_url=f"sqlite:///{tmp_path / 'api_features.db'}", provider=provider)
    headers = {"X-API-Key": "api-sec"}

    with TestClient(app) as client:
        # Health & readiness probes (unauthenticated) + CORS headers
        assert client.get("/health/live").json() == {"status": "alive"}
        ready = client.get("/health/ready")
        assert ready.status_code == 200 and ready.json()["database"] == "ok"

        cors_res = client.options(
            "/api/v1/templates",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert cors_res.headers.get("access-control-allow-origin") == "http://localhost:5173"

        # Standalone validation endpoint + persisted translation validate endpoint
        val = client.post(
            "/api/v1/validate",
            headers=headers,
            json={
                "source_content": "Refund of ₹500 for {user_name}",
                "translated_content": "{user_name}-க்கு ₹500 ரீஃபண்ட்",
                "category": "fintech",
                "channel": "push",
            },
        )
        assert val.status_code == 200
        assert val.json()["passed"] is True and val.json()["status"] == "pending_review"

        tpl = client.post(
            "/api/v1/templates",
            headers=headers,
            json={"template_key": "job_tpl", "name": "Job Tpl", "content": "Hello {name}"},
        ).json()

        # First async job fails (provider fail_once=True) and redacts secrets from error_message
        j1 = client.post("/api/v1/templates/job_tpl/translate-async", headers=headers, json={}).json()
        j1_status = client.get(f"/api/v1/jobs/{j1['id']}", headers=headers).json()
        assert j1_status["status"] == "failed"
        assert "postgresql://" not in j1_status["error_message"]
        assert "hf_secret123" not in j1_status["error_message"]
        assert "[REDACTED]" in j1_status["error_message"]
        assert client.get(f"/api/v1/jobs/{j1['id']}/result", headers=headers).status_code == 422

        # Second call (retry) succeeds!
        retry = client.post(f"/api/v1/jobs/{j1['id']}/retry", headers=headers)
        assert retry.status_code == 202
        res_ok = client.get(f"/api/v1/jobs/{j1['id']}/result", headers=headers)
        assert res_ok.status_code == 200
        tr_id = res_ok.json()["translation"]["id"]

        # Persisted translation validate endpoint works cleanly
        reval = client.post(f"/api/v1/translations/{tr_id}/validate", headers=headers)
        assert reval.status_code == 200 and reval.json()["translation_id"] == tr_id

        # 3rd translation/retry call inside 60s window hits rate limit (limit=2)!
        limited = client.post("/api/v1/templates/job_tpl/translate", headers=headers, json={})
        assert limited.status_code == 429
        assert "Retry-After" in limited.headers


def test_postgres_ddl_compatibility_alembic_upgrade_and_transaction_rollback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 1. Verify Alembic offline SQL compiles cleanly for PostgreSQL dialect with FALSE boolean defaults
    sql_buf = StringIO()
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "backend" / "alembic"))
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:pass@localhost:5432/tamilnotify")
    with redirect_stdout(sql_buf):
        command.upgrade(cfg, "head", sql=True)
    pg_sql = sql_buf.getvalue()
    assert "CREATE TABLE project_api_keys" in pg_sql
    assert "uq_template_project_key" in pg_sql
    assert "uq_glossary_project_term_category" in pg_sql
    assert "tm_hit BOOLEAN DEFAULT false NOT NULL" in pg_sql

    # Also verify session.py uses PostgreSQL-compatible `DEFAULT FALSE` (not `DEFAULT 0`)
    session_src = (ROOT / "backend" / "app" / "database" / "session.py").read_text(encoding="utf-8")
    assert "BOOLEAN NOT NULL DEFAULT 0" not in session_src
    assert 'bool_false = "FALSE" if engine.dialect.name != "sqlite" else "0"' in session_src

    # Also verify SQLAlchemy compiles ProjectApiKey model cleanly for PostgreSQL dialect
    create_sql = str(
        CreateTableSQL_helper(ProjectApiKey.__table__, postgresql.dialect())
    )
    assert "CREATE TABLE project_api_keys" in create_sql
    assert "BOOLEAN" in create_sql

    # 2. Verify SQLite backward compatibility: upgrade 0001 DB -> 0002 via real Alembic + init_db
    sqlite_mig_db = tmp_path / "upgrade_0001_to_head.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{sqlite_mig_db}")
    command.upgrade(cfg, "0001_initial_schema")
    command.upgrade(cfg, "head")
    init_db(create_db_engine(f"sqlite:///{sqlite_mig_db}"))
    insp = inspect(create_db_engine(f"sqlite:///{sqlite_mig_db}"))
    assert {"project_api_keys", "translation_jobs", "templates", "glossary_terms"} <= set(insp.get_table_names())

    # 3. Verify transaction rollback behavior leaves zero inconsistent records on failure
    tx_db = tmp_path / "tx_rollback.db"
    engine = create_db_engine(f"sqlite:///{tx_db}")
    init_db(engine)
    SessionFactory = create_session_factory(engine)
    with SessionFactory() as session:
        mgr = TemplateManager(session)
        mgr.create_template("tx_test", "TX Test", "Hello {name}")
        # Trigger IntegrityError inside create_template -> rollback keeps session healthy and count=1
        with pytest.raises(ValueError):
            mgr.create_template("tx_test", "Duplicate", "Hello {name}")
        assert len(mgr.list_templates()) == 1
    engine.dispose()


def CreateTableSQL_helper(table, dialect):
    from sqlalchemy.schema import CreateTable

    return CreateTable(table).compile(dialect=dialect)
