"""Priority 6 verification test — Built React+TS+Tailwind dashboard mounted at `/app/`."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.main import create_app  # noqa: E402
from app.translation.base import TranslationProvider, TranslationResult  # noqa: E402


class _NoopProvider(TranslationProvider):
    model_name = "noop"

    def load(self) -> None:
        return None

    def translate(self, text: str, context=None, src_lang="eng_Latn", tgt_lang="tam_Taml") -> TranslationResult:
        return TranslationResult(text, text, src_lang, tgt_lang, "noop", 0.0, "cpu")

    def translate_batch(self, texts, context=None, src_lang="eng_Latn", tgt_lang="tam_Taml"):
        return [self.translate(t) for t in texts]


def test_react_dashboard_served_at_app_mount(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dist_index = ROOT / "frontend" / "dist" / "index.html"
    assert dist_index.exists(), "Expected frontend/dist/index.html from npm run build"

    monkeypatch.setenv("TAMIL_NOTIFY_API_KEY", "p6-secret")
    app = create_app(database_url=f"sqlite:///{tmp_path / 'p6.db'}", provider=_NoopProvider())
    with TestClient(app) as client:
        r_app = client.get("/app/")
        assert r_app.status_code == 200
        assert "/app/assets/" in r_app.text
        assert "p6-secret" not in r_app.text

        # Lightweight static shell at `/` still remains available
        r_root = client.get("/")
        assert r_root.status_code == 200
        assert "TamilNotify" in r_root.text
