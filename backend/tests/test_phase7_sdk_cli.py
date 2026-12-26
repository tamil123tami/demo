"""Phase 7 Tests — Typed `tamilnotify` SDK, Exceptions, Retries, Backward Compatibility, and Full CLI."""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "cli"))
sys.path.insert(0, str(ROOT / "sdk" / "python"))

from app.main import create_app  # noqa: E402
from app.translation.base import TranslationProvider, TranslationResult as BackendTranslationResult  # noqa: E402
from examples.sdk_quickstart.app_integration import run_quickstart  # noqa: E402
from tamil_notify_cli.main import (  # noqa: E402
    EXIT_API_OR_VALIDATION_ERROR,
    EXIT_AUTH_ERROR,
    EXIT_NETWORK_ERROR,
    EXIT_OK,
    EXIT_RATE_LIMIT,
    EXIT_USAGE_OR_CONFIG,
    run_cli,
)
from tamil_notify_sdk import TamilNotifyAPIError, TamilNotifyClient  # noqa: E402
from tamilnotify import (  # noqa: E402
    AuthenticationError,
    AuthorizationError,
    NetworkError,
    NotFoundError,
    RateLimitError,
    ServerError,
    TamilNotify,
    TranslationError,
    ValidationError,
    __version__,
)


class _Phase7StubProvider(TranslationProvider):
    model_name = "phase7-stub"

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
    ) -> BackendTranslationResult:
        self.calls += 1
        if self.fail_once and self.calls == 1:
            raise RuntimeError("Simulated GPU error")
        return BackendTranslationResult(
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
    ) -> list[BackendTranslationResult]:
        return [self.translate(t, context=context, src_lang=src_lang, tgt_lang=tgt_lang) for t in texts]


def _make_bridge_client(tc: TestClient) -> httpx.Client:
    transport = httpx.MockTransport(
        lambda req: httpx.Response(
            status_code=r.status_code,
            content=r.content,
            headers=dict(r.headers),
        )
        if (
            r := tc.request(
                req.method,
                str(req.url.raw_path.decode("ascii")),
                headers=dict(req.headers),
                content=req.content,
            )
        )
        is not None
        else httpx.Response(500)
    )
    return httpx.Client(base_url="http://testserver", transport=transport)


# ---------------------------------------------------------------------------
# SDK Unit Tests (Mocked HTTP Transport: errors, timeouts, retries)
# ---------------------------------------------------------------------------


def test_sdk_init_redaction_and_exception_mapping(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TAMIL_NOTIFY_API_KEY", raising=False)
    with pytest.raises(ValueError, match="API key must be provided"):
        TamilNotify(base_url="http://localhost:8000")

    secret = "tn_live_supersecret_999"
    with TamilNotify(api_key=secret, base_url="http://localhost:8000/") as sdk:
        assert sdk.base_url == "http://localhost:8000"
        assert secret not in repr(sdk)
        assert __version__ == "0.2.0"

    def _run_error_case(status_code: int, path: str = "/api/v1/templates", headers: dict[str, str] | None = None):
        mock_http = httpx.Client(
            base_url="http://mock",
            transport=httpx.MockTransport(
                lambda _req: httpx.Response(
                    status_code,
                    json={"detail": f"Error referencing {secret}"},
                    headers=headers or {},
                )
            ),
        )
        c = TamilNotify(api_key=secret, max_retries=0, http_client=mock_http)
        return c._request_raw("GET" if path.endswith("/templates") else "POST", path)

    with pytest.raises(AuthenticationError) as exc_401:
        _run_error_case(401)
    assert secret not in str(exc_401.value)

    with pytest.raises(AuthorizationError):
        _run_error_case(403)
    with pytest.raises(NotFoundError):
        _run_error_case(404)
    with pytest.raises(RateLimitError) as exc_429:
        _run_error_case(429, headers={"Retry-After": "12"})
    assert exc_429.value.retry_after == 12
    with pytest.raises(ValidationError):
        _run_error_case(422, path="/api/v1/validate")
    with pytest.raises(TranslationError):
        _run_error_case(502, path="/api/v1/templates/foo/translate")
    with pytest.raises(ServerError):
        _run_error_case(500)


def test_sdk_timeout_and_idempotent_retry_rules() -> None:
    # 1. GET /templates (idempotent) retries transient 503 and succeeds on attempt 2
    get_calls = 0

    def _retry_get(_req: httpx.Request) -> httpx.Response:
        nonlocal get_calls
        get_calls += 1
        if get_calls == 1:
            return httpx.Response(503, json={"detail": "Busy"})
        return httpx.Response(200, json=[])

    sdk_get = TamilNotify(
        api_key="k",
        max_retries=2,
        backoff_factor=0.0,
        http_client=httpx.Client(base_url="http://mock", transport=httpx.MockTransport(_retry_get)),
    )
    assert sdk_get.list_templates() == []
    assert get_calls == 2

    # 2. Non-idempotent POST /templates MUST NOT auto-retry on 503/timeout (no duplicate records)
    post_calls = 0

    def _no_retry_post(_req: httpx.Request) -> httpx.Response:
        nonlocal post_calls
        post_calls += 1
        raise httpx.ReadTimeout("timed out")

    sdk_post = TamilNotify(
        api_key="k",
        max_retries=3,
        backoff_factor=0.0,
        http_client=httpx.Client(base_url="http://mock", transport=httpx.MockTransport(_no_retry_post)),
    )
    with pytest.raises(NetworkError, match="timed out"):
        sdk_post.create_template("k1", "Name", "Hello")
    assert post_calls == 1


# ---------------------------------------------------------------------------
# Full SDK & Quickstart Integration Against Live Test FastAPI App
# ---------------------------------------------------------------------------


def test_sdk_full_lifecycle_adhoc_translate_jobs_glossary_tm_keys_and_quickstart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TAMIL_NOTIFY_API_KEY", "p7-admin-secret")
    app = create_app(database_url=f"sqlite:///{tmp_path / 'p7_sdk.db'}", provider=_Phase7StubProvider())

    with TestClient(app) as tc:
        http_client = _make_bridge_client(tc)
        with TamilNotify(
            api_key="p7-admin-secret",
            base_url="http://testserver",
            http_client=http_client,
        ) as sdk:
            # 1. Clean quickstart interface
            adhoc = sdk.translate(
                text="Hello {user_name}, your order is confirmed.",
                category="ecommerce",
            )
            assert "{user_name}" in adhoc.translation
            assert adhoc.status == "pending_review"
            assert isinstance(sdk.health().model_name, str)

            # 2. Runnable quickstart example
            qs = run_quickstart(sdk)
            assert qs["runtime_language"] == "ta"
            assert "Arun" in qs["runtime_rendered"]

            # 3. Template CRUD + validation + review + TM + Glossary + Runtime
            tpl = sdk.create_template(
                "refund_notice",
                "Refund Notice",
                "Refund of ₹{amt} processed for {user_name}.",
                category="fintech",
                tone="formal",
            )
            assert len(sdk.list_templates(category="fintech")) == 1
            sdk.update_template(tpl.template_key, context_description="Refund alert")

            tr = sdk.translate(tpl.template_key)
            val = sdk.validate(tpl.content, tr.translation, category="fintech")
            assert val.passed is True
            edited = sdk.edit_translation(tr.id, "PayFlow: {user_name} ₹{amt} ரீஃபண்ட்.", actor="dev")
            reval = sdk.validate_translation(edited.id)
            assert reval.passed is True
            approved = sdk.approve_translation(edited.id, actor="lead")
            assert approved.status == "approved"

            prev = sdk.preview(tpl.template_key, sample_vars={"amt": "200", "user_name": "Priya"})
            assert "Priya" in prev.rendered_tamil
            rt = sdk.fetch_runtime(tpl.template_key, variables={"amt": "200", "user_name": "Priya"})
            assert "200" in rt.rendered_content

            tm_hits = sdk.search_translation_memory("Refund of ₹{amt} processed for {user_name}.")
            assert len(tm_hits) >= 1 and tm_hits[0].match_type == "exact"

            term = sdk.create_glossary_term("receipt", ["ரசீத"], category="fintech")
            sdk.update_glossary_term(term.id, note="Updated receipt rule")
            assert any(g.source_term == "receipt" for g in sdk.list_glossary(category="fintech"))
            sdk.delete_glossary_term(term.id)

            # Reject & Delete test
            tr2 = sdk.translate(tpl.template_key, use_tm=False)
            assert sdk.reject_translation(tr2.id, actor="lead").status == "rejected"

            # Async jobs
            job = sdk.submit_job(tpl.template_key)
            assert sdk.get_job(job.id).status == "completed"
            assert any(j.id == job.id for j in sdk.list_jobs())
            job_res = sdk.get_job_result(job.id)
            assert job_res.translation is not None

            # Projects & Keys
            projs = sdk.list_projects()
            default_proj = next(p for p in projs if p.project_key == "default")
            assert sdk.get_project(default_proj.id).project_key == "default"
            p_new = sdk.create_project("billing", "Billing App")
            created_key = sdk.create_project_key(p_new.id, name="worker")
            assert len(sdk.list_project_keys(p_new.id)) == 1
            rot = sdk.rotate_project_key(p_new.id, created_key.key.id)
            rev = sdk.revoke_project_key(p_new.id, rot.key.id)
            assert rev.is_active is False

            # Backward-compatible TamilNotifyClient wrapper
            legacy = TamilNotifyClient(
                base_url="http://testserver",
                api_key="p7-admin-secret",
                http_client=http_client,
            )
            assert isinstance(legacy.get_template(tpl.template_key), dict)
            sdk.delete_template(tpl.template_key)


# ---------------------------------------------------------------------------
# Full CLI Command Groups, Exit Codes, Formats, Help & Security Tests
# ---------------------------------------------------------------------------


def test_cli_all_command_groups_exit_codes_formats_and_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TAMIL_NOTIFY_API_KEY", "cli-secret-xyz")
    provider = _Phase7StubProvider(fail_once=False)
    app = create_app(database_url=f"sqlite:///{tmp_path / 'p7_cli.db'}", provider=provider)

    def _run(client: httpx.Client, argv: list[str]) -> tuple[int, str, str]:
        out = io.StringIO()
        err = io.StringIO()
        code = run_cli(argv, client=client, stdout=out, stderr=err)
        return code, out.getvalue(), err.getvalue()

    # 1. --help documentation
    with pytest.raises(SystemExit) as help_exc:
        run_cli(["--help"])
    assert help_exc.value.code == 0

    # 2. Missing credentials -> EXIT_USAGE_OR_CONFIG (2)
    monkeypatch.delenv("TAMIL_NOTIFY_API_KEY", raising=False)
    assert run_cli(["templates", "list"]) == EXIT_USAGE_OR_CONFIG
    monkeypatch.setenv("TAMIL_NOTIFY_API_KEY", "cli-secret-xyz")

    with TestClient(app) as tc:
        http_client = _make_bridge_client(tc)

        # Auth failure -> EXIT_AUTH_ERROR (3) and secret never leaked in output
        bad_key = "wrong_secret_9876"
        code, out, err = _run(http_client, ["--api-key", bad_key, "templates", "list"])
        assert code == EXIT_AUTH_ERROR
        assert bad_key not in out and bad_key not in err

        # Projects & Keys commands
        code, out, _ = _run(http_client, ["projects", "list"])
        assert code == EXIT_OK and len(json.loads(out)) >= 1

        code, out, _ = _run(http_client, ["projects", "create", "--key", "mobile", "--name", "Mobile"])
        assert code == EXIT_OK
        mobile_id = json.loads(out)["id"]

        code, out, _ = _run(http_client, ["keys", "create", str(mobile_id), "--name", "k1"])
        assert code == EXIT_OK
        key1_id = json.loads(out)["key"]["id"]
        assert _run(http_client, ["keys", "list", str(mobile_id)])[0] == EXIT_OK
        code, out, _ = _run(http_client, ["keys", "rotate", str(mobile_id), str(key1_id)])
        assert code == EXIT_OK
        key2_id = json.loads(out)["key"]["id"]
        assert _run(http_client, ["keys", "revoke", str(mobile_id), str(key2_id)])[0] == EXIT_OK

        # Templates group CRUD + human format
        code, out, _ = _run(
            http_client,
            [
                "templates",
                "create",
                "--key",
                "ord_1",
                "--name",
                "Order 1",
                "--content",
                "Hello {user_name}, order {order_id} confirmed.",
                "--category",
                "ecommerce",
            ],
        )
        assert code == EXIT_OK
        assert _run(http_client, ["--format", "human", "templates", "list"])[0] == EXIT_OK
        assert _run(http_client, ["templates", "get", "ord_1"])[0] == EXIT_OK
        assert _run(http_client, ["templates", "update", "ord_1", "--tone", "formal"])[0] == EXIT_OK

        # Ad-hoc translate + batch CSV translate
        code, out, _ = _run(
            http_client,
            ["translate", "--text", "Pay ₹500 to {merchant}.", "--category", "fintech"],
        )
        assert code == EXIT_OK and "{merchant}" in json.loads(out)["translated_content"]

        csv_path = tmp_path / "batch.csv"
        csv_path.write_text(
            "text,category,channel\nWelcome {user},general,push\nOTP {code},authentication,sms\n",
            encoding="utf-8",
        )
        code, out, _ = _run(http_client, ["translate", "--batch-file", str(csv_path)])
        assert code == EXIT_OK and json.loads(out)["count"] == 2

        # Standalone validate (pass=0, fail=1)
        code_ok, _, _ = _run(
            http_client,
            ["validate", "--source", "Hi {user}", "--translated", "வணக்கம் {user}"],
        )
        assert code_ok == EXIT_OK
        code_bad, _, _ = _run(
            http_client,
            ["validate", "--source", "Hi {user}", "--translated", "வணக்கம்"],
        )
        assert code_bad == EXIT_API_OR_VALIDATION_ERROR

        # Translate template -> validate by ID -> approve -> preview -> runtime -> memory search
        code, out, _ = _run(http_client, ["translate", "ord_1"])
        tr_id = json.loads(out)["id"]
        assert _run(http_client, ["validate", "--translation-id", str(tr_id)])[0] == EXIT_OK
        assert _run(http_client, ["approve", str(tr_id)])[0] == EXIT_OK
        assert _run(http_client, ["preview", "ord_1", "--vars", '{"user_name":"Arun","order_id":"9"}'])[0] == EXIT_OK
        assert _run(http_client, ["runtime", "ord_1", "--vars", '{"user_name":"Arun","order_id":"9"}'])[0] == EXIT_OK
        code, out, _ = _run(
            http_client,
            ["memory", "search", "--text", "Hello {user_name}, order {order_id} confirmed."],
        )
        assert code == EXIT_OK and len(json.loads(out)) >= 1

        # Jobs commands
        code, out, _ = _run(http_client, ["jobs", "submit", "ord_1"])
        assert code == EXIT_OK
        job_id = json.loads(out)["id"]
        assert _run(http_client, ["jobs", "list"])[0] == EXIT_OK
        assert _run(http_client, ["jobs", "status", str(job_id)])[0] == EXIT_OK
        assert _run(http_client, ["jobs", "result", str(job_id)])[0] == EXIT_OK

        # Glossary group
        code, out, _ = _run(
            http_client,
            ["glossary", "add", "--term", "shipment", "--stems", "அனுப்புதல்", "--category", "ecommerce"],
        )
        assert code == EXIT_OK
        g_id = json.loads(out)["id"]
        assert _run(http_client, ["glossary", "update", str(g_id), "--note", "Shipping term", "--paused"])[0] == EXIT_OK
        assert _run(http_client, ["glossary", "delete", str(g_id)])[0] == EXIT_OK

        # Delete template
        assert _run(http_client, ["templates", "delete", "ord_1"])[0] == EXIT_OK
        http_client.close()

    # Exit codes for 429 rate-limit and network failure via mocked transport
    rl_client = httpx.Client(
        base_url="http://mock",
        transport=httpx.MockTransport(lambda _r: httpx.Response(429, json={"detail": "Too many requests"})),
    )
    assert _run(rl_client, ["templates", "list"])[0] == EXIT_RATE_LIMIT

    net_client = httpx.Client(
        base_url="http://mock",
        transport=httpx.MockTransport(lambda _r: (_ for _ in ()).throw(httpx.ConnectError("down"))),
    )
    assert _run(net_client, ["templates", "list"])[0] == EXIT_NETWORK_ERROR
