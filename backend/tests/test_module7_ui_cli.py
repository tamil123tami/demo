"""Verification Gate tests for the minimal HTML/JS Preview UI and CLI."""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "cli"))

from app.main import create_app  # noqa: E402
from app.translation.base import TranslationProvider, TranslationResult  # noqa: E402
from tamil_notify_cli import run_cli  # noqa: E402


class StubProvider(TranslationProvider):
    model_name = "stub-provider"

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


def test_preview_ui_served_without_embedded_api_key_and_api_remains_protected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    secret = "super-secret-ui-key-98765"
    monkeypatch.setenv("TAMIL_NOTIFY_API_KEY", secret)
    app = create_app(database_url=f"sqlite:///{tmp_path / 'ui.db'}", provider=StubProvider())

    with TestClient(app) as client:
        html_res = client.get("/")
        assert html_res.status_code == 200
        assert "text/html" in html_res.headers["content-type"]
        html = html_res.text

        # Plain HTML/JS only, never embeds the server API key
        assert secret not in html
        assert "React" not in html
        assert 'id="apiKeyInput"' in html
        for control_id in [
            "templateList",
            "createBtn",
            "translateBtn",
            "previewBtn",
            "saveEditBtn",
            "approveBtn",
            "rejectBtn",
            "validationBox",
        ]:
            assert f'id="{control_id}"' in html

        # API routes still require X-API-Key
        assert client.get("/health").status_code == 401
        assert client.get("/api/v1/templates").status_code == 401


def test_cli_create_list_translate_approve_preview_and_fetch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TAMIL_NOTIFY_API_KEY", "cli-test-key")
    app = create_app(database_url=f"sqlite:///{tmp_path / 'cli.db'}", provider=StubProvider())

    with TestClient(app) as client:
        def _invoke(argv: list[str]) -> tuple[int, str, str]:
            out_buf = io.StringIO()
            err_buf = io.StringIO()
            code = run_cli(argv, client=client, stdout=out_buf, stderr=err_buf)
            return code, out_buf.getvalue(), err_buf.getvalue()

        # 1. create
        code, out, err = _invoke(
            [
                "create",
                "--key",
                "otp_sms",
                "--name",
                "OTP SMS",
                "--content",
                "Your OTP is {otp}.",
                "--category",
                "authentication",
                "--channel",
                "sms",
                "--brands",
                "TamilPay",
            ]
        )
        assert code == 0, err
        assert json.loads(out)["template_key"] == "otp_sms"

        # 2. list
        code, out, err = _invoke(["list", "--query", "OTP"])
        assert code == 0, err
        listed = json.loads(out)
        assert len(listed) == 1 and listed[0]["template_key"] == "otp_sms"

        # 3. translate
        code, out, err = _invoke(["translate", "otp_sms"])
        assert code == 0, err
        tr = json.loads(out)
        assert tr["status"] == "pending_review"
        assert "{otp}" in tr["translated_content"]
        tr_id = tr["id"]

        # fetch before approve -> fails with non-zero exit code
        code, _, _ = _invoke(["fetch", "otp_sms", "--vars", '{"otp": "482910"}'])
        assert code == 1

        # 4. preview (with vars -> succeeds; missing vars -> fails)
        code_bad_prev, _, _ = _invoke(["preview", "otp_sms", "--vars", "{}"])
        assert code_bad_prev == 1

        code, out, err = _invoke(["preview", "otp_sms", "--vars", '{"otp": "482910"}'])
        assert code == 0, err
        prev = json.loads(out)
        assert prev["rendered_english"] == "Your OTP is 482910."
        assert "482910" in prev["rendered_tamil"]

        # 5. approve
        code, out, err = _invoke(["approve", str(tr_id), "--actor", "cli_qa"])
        assert code == 0, err
        assert json.loads(out)["status"] == "approved"

        # 6. fetch (with vars -> succeeds; missing vars -> fails)
        code_bad_fetch, _, _ = _invoke(["fetch", "otp_sms", "--vars", "{}"])
        assert code_bad_fetch == 1

        code, out, err = _invoke(["fetch", "otp_sms", "--vars", '{"otp": "482910"}'])
        assert code == 0, err
        rt = json.loads(out)
        assert "482910" in rt["rendered_content"]
        assert "{otp}" not in rt["rendered_content"]
