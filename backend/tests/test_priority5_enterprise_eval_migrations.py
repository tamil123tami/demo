"""Priority 5 Verification tests — Multi-tenant projects, async jobs, dashboard stats, Alembic parity & 120-eval."""

from __future__ import annotations

import importlib.util
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

from app.database import Base, create_db_engine, create_session_factory, init_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.placeholders import ALL_PLACEHOLDER_SYNTAXES, PlaceholderEngine  # noqa: E402
from app.translation.base import TranslationProvider, TranslationResult  # noqa: E402
from eval_dataset_chrf import compute_chrf, compute_sentence_bleu, evaluate_dataset  # noqa: E402


class P5FakeProvider(TranslationProvider):
    model_name = "p5-fake-provider"

    def load(self) -> None:
        return None

    def translate(
        self,
        text: str,
        context: dict[str, Any] | None = None,
        src_lang: str = "eng_Latn",
        tgt_lang: str = "tam_Taml",
    ) -> TranslationResult:
        return self.translate_batch([text], context=context, src_lang=src_lang, tgt_lang=tgt_lang)[0]

    def translate_batch(
        self,
        texts: list[str],
        context: dict[str, Any] | None = None,
        src_lang: str = "eng_Latn",
        tgt_lang: str = "tam_Taml",
    ) -> list[TranslationResult]:
        return [
            TranslationResult(
                source_text=t,
                translated_text=f"வணக்கம் {t}",
                source_lang=src_lang,
                target_lang=tgt_lang,
                model_name=self.model_name,
                latency_ms=1.0,
                device="cpu",
            )
            for t in texts
        ]


def test_projects_async_jobs_and_dashboard_stats_api(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TAMIL_NOTIFY_API_KEY", "p5-secret")
    db_file = tmp_path / "p5.db"
    app = create_app(database_url=f"sqlite:///{db_file}", provider=P5FakeProvider())
    headers = {"X-API-Key": "p5-secret"}

    with TestClient(app) as client:
        # Default workspace project seeded automatically
        projs = client.get("/api/v1/projects", headers=headers)
        assert projs.status_code == 200
        assert any(p["project_key"] == "default" for p in projs.json())

        p_create = client.post(
            "/api/v1/projects",
            headers=headers,
            json={"project_key": "mobile_app", "name": "Mobile App", "description": "Consumer mobile alerts"},
        )
        assert p_create.status_code == 201
        assert client.post(
            "/api/v1/projects",
            headers=headers,
            json={"project_key": "mobile_app", "name": "Dup"},
        ).status_code == 409

        # Enqueue async translation job and inspect job completion
        assert (
            client.post(
                "/api/v1/templates",
                headers=headers,
                json={"template_key": "async_otp", "name": "Async OTP", "content": "OTP is {otp}."},
            ).status_code
            == 201
        )
        job_resp = client.post("/api/v1/templates/async_otp/translate-async", headers=headers, json={})
        assert job_resp.status_code == 202
        job_id = job_resp.json()["id"]

        job_status = client.get(f"/api/v1/jobs/{job_id}", headers=headers)
        assert job_status.status_code == 200
        assert job_status.json()["status"] == "completed"
        assert job_status.json()["translation_id"] is not None

        stats = client.get("/api/v1/dashboard/stats", headers=headers).json()
        assert stats["total_templates"] == 1
        assert stats["total_translations"] == 1
        assert stats["pending_review"] == 1
        assert stats["jobs_total"] == 1
        assert stats["jobs_completed"] == 1


def test_alembic_initial_migration_matches_orm_tables_and_legacy_db_upgrades(tmp_path: Path) -> None:
    from alembic import command
    from alembic.config import Config

    mig_dir = ROOT / "backend" / "alembic" / "versions"
    mig_paths = sorted(p for p in mig_dir.glob("*.py") if not p.name.startswith("__"))
    recorded_tables: list[str] = []

    class _FakeBatch:
        def __enter__(self) -> _FakeBatch:
            return self

        def __exit__(self, *_args: Any) -> None:
            return None

        def add_column(self, *_args: Any, **_kwargs: Any) -> None:
            return None

        def create_index(self, *_args: Any, **_kwargs: Any) -> None:
            return None

        def create_foreign_key(self, *_args: Any, **_kwargs: Any) -> None:
            return None

        def drop_constraint(self, *_args: Any, **_kwargs: Any) -> None:
            return None

        def create_unique_constraint(self, *_args: Any, **_kwargs: Any) -> None:
            return None

    class _FakeOp:
        @staticmethod
        def create_table(name: str, *_args: Any, **_kwargs: Any) -> None:
            recorded_tables.append(name)

        @staticmethod
        def create_index(*_args: Any, **_kwargs: Any) -> None:
            return None

        @staticmethod
        def drop_table(*_args: Any, **_kwargs: Any) -> None:
            return None

        @staticmethod
        def batch_alter_table(*_args: Any, **_kwargs: Any) -> _FakeBatch:
            return _FakeBatch()

    class _FakeContext:
        @staticmethod
        def is_offline_mode() -> bool:
            return True

    fake_alembic = type(sys)("alembic")
    fake_alembic.op = _FakeOp  # type: ignore[attr-defined]
    fake_alembic.context = _FakeContext  # type: ignore[attr-defined]
    orig_alembic = sys.modules.get("alembic")
    sys.modules["alembic"] = fake_alembic
    try:
        for idx, mig_path in enumerate(mig_paths):
            spec = importlib.util.spec_from_file_location(f"m_mig_{idx}", mig_path)
            assert spec and spec.loader
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            mod.upgrade()
    finally:
        if orig_alembic is not None:
            sys.modules["alembic"] = orig_alembic
        else:
            sys.modules.pop("alembic", None)

    assert set(recorded_tables) == set(Base.metadata.tables.keys())

    # Real Alembic online upgrade test on a fresh SQLite DB
    alembic_db = tmp_path / "alembic_online.db"
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "backend" / "alembic"))
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("DATABASE_URL", f"sqlite:///{alembic_db}")
        command.upgrade(cfg, "head")
    alembic_engine = create_db_engine(f"sqlite:///{alembic_db}")
    assert set(Base.metadata.tables.keys()) <= set(inspect(alembic_engine).get_table_names())
    alembic_engine.dispose()

    # Legacy SQLite DB upgrade test
    legacy = tmp_path / "legacy_p5.db"
    conn = sqlite3.connect(legacy)
    conn.execute("CREATE TABLE templates (id INTEGER PRIMARY KEY, template_key TEXT, name TEXT, category TEXT, channel TEXT, source_language TEXT, current_version INTEGER, content TEXT, content_hash TEXT, brand_names JSON, sample_vars JSON, created_at DATETIME, updated_at DATETIME)")
    conn.commit()
    conn.close()

    engine = create_db_engine(f"sqlite:///{legacy}")
    init_db(engine)
    insp = inspect(engine)
    tpl_cols = {c["name"] for c in insp.get_columns("templates")}
    assert {"project_id", "subject", "tone", "notification_type"} <= tpl_cols
    assert "translation_jobs" in insp.get_table_names()
    assert "projects" in insp.get_table_names()
    assert "users" in insp.get_table_names()
    engine.dispose()


def test_120_eval_dataset_integrity_and_metrics() -> None:
    ds_path = ROOT / "datasets" / "notifications_eval_120.json"
    items = json.loads(ds_path.read_text(encoding="utf-8"))
    assert len(items) == 120

    cat_counts: dict[str, int] = {}
    engine = PlaceholderEngine(supported_syntaxes=ALL_PLACEHOLDER_SYNTAXES)
    for item in items:
        cat_counts[item["category"]] = cat_counts.get(item["category"], 0) + 1
        masked = engine.mask(item["source_en"])
        res = engine.validate(masked, item["reference_ta"])
        assert res.valid is True, f"Reference placeholder mismatch in {item['id']}: {res}"

    assert cat_counts == {
        "authentication": 20,
        "ecommerce": 20,
        "fintech": 20,
        "education": 20,
        "healthcare": 20,
        "general": 20,
    }

    assert compute_chrf("வணக்கம் உலகம்", "வணக்கம் உலகம்") == 100.0
    assert compute_sentence_bleu("வணக்கம் உலகம்", "வணக்கம் உலகம்") == 100.0

    # Smoke test evaluate_dataset on top 10 samples with fake provider
    report = evaluate_dataset(ds_path, P5FakeProvider(), limit=10)
    assert report["summary"]["total"] == 10
    assert report["summary"]["reference_metrics_verified"] is False
    assert "AI-generated" in report["summary"]["reference_translations_author"]
    assert "avg_chrf_unverified" in report["summary"]
    assert "avg_bleu_unverified" in report["summary"]
    assert report["summary"]["placeholder_preservation_rate"] == 100.0
    assert report["summary"]["validation_pass_rate"] == 100.0
    assert (ROOT / "docker-compose.yml").exists()
