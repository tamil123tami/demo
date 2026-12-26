"""Developer CLI for TamilNotify supporting grouped resource commands and CI automation."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
from typing import Any, Sequence
from urllib.parse import quote

import httpx

DEFAULT_BASE_URL = "http://127.0.0.1:8000"

EXIT_OK = 0
EXIT_API_OR_VALIDATION_ERROR = 1
EXIT_USAGE_OR_CONFIG = 2
EXIT_AUTH_ERROR = 3
EXIT_RATE_LIMIT = 4
EXIT_NETWORK_ERROR = 5


def _redact(text: str, secret: str) -> str:
    if secret and len(secret) >= 4:
        return text.replace(secret, "[REDACTED]")
    return text


def _parse_json_object(raw: str, flag_name: str) -> dict[str, Any]:
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON for {flag_name}: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ValueError(f"{flag_name} must be a JSON object.")
    return parsed


def _read_text_file(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read()
    except OSError as exc:
        raise ValueError(f"Cannot read file {path!r}: {exc}") from exc


def _load_manifest_templates(file_path: str) -> list[dict[str, Any]]:
    with open(file_path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, dict) and isinstance(data.get("templates"), list):
        items = data["templates"]
    elif isinstance(data, list):
        items = data
    else:
        raise ValueError("Manifest must be a JSON list of templates or {'templates': [...]}.")
    for item in items:
        if not isinstance(item, dict) or not item.get("template_key") or not item.get("content"):
            raise ValueError("Each manifest item must be an object with 'template_key' and 'content'.")
    return items


def _load_batch_items(file_path: str) -> list[dict[str, Any]]:
    lower = file_path.lower()
    if lower.endswith(".json"):
        with open(file_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, list):
            raise ValueError("Batch JSON file must contain a JSON array of items.")
        return [dict(item) for item in data]
    if lower.endswith(".csv"):
        with open(file_path, "r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            return [dict(row) for row in reader]
    raise ValueError("Batch file must end with .json or .csv.")


def _format_human(data: Any) -> str:
    if isinstance(data, dict):
        lines: list[str] = []
        for k, v in data.items():
            if isinstance(v, (dict, list)):
                lines.append(f"{k}: {json.dumps(v, ensure_ascii=False)}")
            else:
                lines.append(f"{k}: {v}")
        return "\n".join(lines)
    if isinstance(data, list):
        if not data:
            return "(empty)"
        chunks = [_format_human(item) for item in data]
        return "\n---\n".join(chunks)
    return str(data)


def _print_result(out: Any, data: Any, fmt: str) -> None:
    if fmt == "human":
        print(_format_human(data), file=out)
    else:
        print(json.dumps(data, ensure_ascii=False, indent=2), file=out)


def _exit_code_for_status(status_code: int) -> int:
    if status_code in (401, 403, 503):
        return EXIT_AUTH_ERROR
    if status_code == 429:
        return EXIT_RATE_LIMIT
    return EXIT_API_OR_VALIDATION_ERROR


def _add_template_create_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--key", required=True, help="Unique template_key")
    p.add_argument("--name", required=True, help="Human-readable template name")
    p.add_argument("--subject", default="", help="Optional Push title or Email subject")
    p.add_argument("--content", default=None, help="English source template text")
    p.add_argument("--content-file", default=None, help="Read English source text from file")
    p.add_argument("--category", default="general")
    p.add_argument("--notification-type", default="general")
    p.add_argument("--tone", default="neutral", choices=["neutral", "formal", "friendly"])
    p.add_argument("--context-desc", default="")
    p.add_argument("--channel", default="sms", choices=["sms", "push", "email"])
    p.add_argument("--brands", default="", help="Comma-separated brand names")
    p.add_argument("--sample-vars", default="{}", help="JSON object of sample vars")


def _add_template_list_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--query", default=None)
    p.add_argument("--category", default=None)
    p.add_argument("--channel", default=None, choices=["sms", "push", "email"])
    p.add_argument("--stale-only", action="store_true")


def _add_runtime_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("identifier", help="Template key or numeric ID")
    p.add_argument("--vars", default="{}", help="JSON object of runtime variables")
    p.add_argument("--channel", default=None, choices=["sms", "push", "email"])
    p.add_argument("--language", default="ta")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tamil-notify",
        description="CLI for TamilNotify Notification Template Translation Engine",
    )
    parser.add_argument(
        "--base-url",
        default=None,
        help="FastAPI server URL (default: TAMIL_NOTIFY_URL or http://127.0.0.1:8000)",
    )
    parser.add_argument(
        "--api-key",
        default=None,
        help="API key (default: TAMIL_NOTIFY_API_KEY env var)",
    )
    parser.add_argument(
        "--format",
        choices=["json", "human"],
        default="json",
        help="Output format (default: json; use 'human' for readable terminal view)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=120.0,
        help="HTTP timeout in seconds (default: 120.0)",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    # Grouped `templates`
    p_tpls = sub.add_parser("templates", help="Manage notification templates")
    tpls_sub = p_tpls.add_subparsers(dest="templates_command", required=True)
    _add_template_create_args(tpls_sub.add_parser("create", help="Create a new template"))
    _add_template_list_args(tpls_sub.add_parser("list", help="List and search templates"))
    p_tpl_get = tpls_sub.add_parser("get", help="Get template details by key or ID")
    p_tpl_get.add_argument("identifier", help="Template key or numeric ID")
    p_tpl_upd = tpls_sub.add_parser("update", help="Update template metadata or source text")
    p_tpl_upd.add_argument("identifier", help="Template key or numeric ID")
    p_tpl_upd.add_argument("--name", default=None)
    p_tpl_upd.add_argument("--subject", default=None)
    p_tpl_upd.add_argument("--content", default=None)
    p_tpl_upd.add_argument("--content-file", default=None)
    p_tpl_upd.add_argument("--category", default=None)
    p_tpl_upd.add_argument("--notification-type", default=None)
    p_tpl_upd.add_argument("--tone", default=None, choices=["neutral", "formal", "friendly"])
    p_tpl_upd.add_argument("--context-desc", default=None)
    p_tpl_upd.add_argument("--channel", default=None, choices=["sms", "push", "email"])
    p_tpl_upd.add_argument("--brands", default=None)
    p_tpl_del = tpls_sub.add_parser("delete", help="Delete a template by key or ID")
    p_tpl_del.add_argument("identifier", help="Template key or numeric ID")

    # Backward-compatible flat aliases: create, list
    _add_template_create_args(sub.add_parser("create", help="Alias for `templates create`"))
    _add_template_list_args(sub.add_parser("list", help="Alias for `templates list`"))

    # translate (single template, ad-hoc --text, or --batch-file)
    p_tr = sub.add_parser(
        "translate",
        help="Translate a template, ad-hoc text (--text), or batch file (--batch-file .json/.csv)",
    )
    p_tr.add_argument("identifier", nargs="?", default=None, help="Template key or numeric ID")
    p_tr.add_argument("--text", default=None, help="Ad-hoc English text to translate")
    p_tr.add_argument("--text-file", default=None, help="Read ad-hoc English text from file")
    p_tr.add_argument("--batch-file", default=None, help="Batch translate rows from .json or .csv")
    p_tr.add_argument("--subject", default="", help="Optional subject/title for ad-hoc text")
    p_tr.add_argument("--brands", default="", help="Comma-separated brand names for ad-hoc text")
    p_tr.add_argument("--channel", default=None, choices=["sms", "push", "email"])
    p_tr.add_argument("--strategy", default="opaque", choices=["opaque", "hinted"])
    p_tr.add_argument("--language", default="ta")
    p_tr.add_argument("--category", default=None)
    p_tr.add_argument("--notification-type", default=None)
    p_tr.add_argument("--tone", default=None, choices=["neutral", "formal", "friendly"])
    p_tr.add_argument("--context-desc", default=None)
    p_tr.add_argument("--glossary", default=None, help="JSON object mapping term -> list of Tamil stems")
    p_tr.add_argument("--no-tm", action="store_true", help="Bypass Translation Memory")
    p_tr.add_argument("--tm-threshold", type=float, default=0.85, help="Minimum TM fuzzy similarity (0.0-1.0)")

    # validate
    p_val = sub.add_parser("validate", help="Validate a saved translation or standalone EN/TA pair")
    p_val.add_argument("--translation-id", type=int, default=None, help="Saved translation ID to revalidate")
    p_val.add_argument("--source", default=None, help="English source content")
    p_val.add_argument("--source-file", default=None, help="Read English source content from file")
    p_val.add_argument("--translated", default=None, help="Tamil translation content")
    p_val.add_argument("--translated-file", default=None, help="Read Tamil translation content from file")
    p_val.add_argument("--source-subject", default="")
    p_val.add_argument("--translated-subject", default="")
    p_val.add_argument("--category", default="general")
    p_val.add_argument("--tone", default="neutral", choices=["neutral", "formal", "friendly"])
    p_val.add_argument("--channel", default="sms", choices=["sms", "push", "email"])
    p_val.add_argument("--brands", default="", help="Comma-separated brand names")
    p_val.add_argument("--vars", default="{}", help="JSON object of sample vars")
    p_val.add_argument("--glossary", default="{}", help="JSON object mapping term -> stems")

    # approve / reject
    p_app = sub.add_parser("approve", help="Approve a translation by translation ID")
    p_app.add_argument("translation_id", type=int, help="Translation ID")
    p_app.add_argument("--actor", default="cli_user")
    p_app.add_argument("--notes", default=None)

    p_rej = sub.add_parser("reject", help="Reject a translation by translation ID")
    p_rej.add_argument("translation_id", type=int, help="Translation ID")
    p_rej.add_argument("--actor", default="cli_user")
    p_rej.add_argument("--notes", default=None)

    # preview & runtime (plus flat `fetch` alias)
    p_prev = sub.add_parser("preview", help="Preview English & Tamil side-by-side")
    p_prev.add_argument("identifier", help="Template key or numeric ID")
    p_prev.add_argument("--vars", default="{}", help="JSON object of sample variables")
    p_prev.add_argument("--translation-id", type=int, default=None)
    p_prev.add_argument("--channel", default=None, choices=["sms", "push", "email"])

    _add_runtime_args(sub.add_parser("runtime", help="Fetch & render approved non-stale runtime translation"))
    _add_runtime_args(sub.add_parser("fetch", help="Alias for `runtime`"))

    # jobs group
    p_jobs = sub.add_parser("jobs", help="Manage asynchronous translation jobs")
    jobs_sub = p_jobs.add_subparsers(dest="jobs_command", required=True)
    p_job_sub = jobs_sub.add_parser("submit", help="Submit an async translation job")
    p_job_sub.add_argument("identifier", help="Template key or numeric ID")
    p_job_sub.add_argument("--channel", default=None, choices=["sms", "push", "email"])
    p_job_sub.add_argument("--language", default="ta")
    p_job_sub.add_argument("--no-tm", action="store_true")
    p_job_list = jobs_sub.add_parser("list", help="List async translation jobs")
    p_job_list.add_argument("--status", default=None, choices=["queued", "running", "completed", "failed"])
    p_job_stat = jobs_sub.add_parser("status", help="Check status of a job")
    p_job_stat.add_argument("job_id", type=int)
    p_job_res = jobs_sub.add_parser("result", help="Retrieve completed job result")
    p_job_res.add_argument("job_id", type=int)
    p_job_ret = jobs_sub.add_parser("retry", help="Retry a failed async job")
    p_job_ret.add_argument("job_id", type=int)

    # projects & keys groups
    p_projs = sub.add_parser("projects", help="List and create tenant projects")
    projs_sub = p_projs.add_subparsers(dest="projects_command", required=True)
    projs_sub.add_parser("list", help="List accessible projects")
    p_proj_create = projs_sub.add_parser("create", help="Create a project (requires admin key)")
    p_proj_create.add_argument("--key", required=True)
    p_proj_create.add_argument("--name", required=True)
    p_proj_create.add_argument("--description", default="")
    p_proj_create.add_argument("--owner-id", type=int, default=None)
    p_proj_get = projs_sub.add_parser("get", help="Get project details")
    p_proj_get.add_argument("project_id", type=int)

    p_keys = sub.add_parser("keys", help="Manage project-scoped API keys")
    keys_sub = p_keys.add_subparsers(dest="keys_command", required=True)
    p_kl = keys_sub.add_parser("list", help="List API key metadata for a project")
    p_kl.add_argument("project_id", type=int)
    p_kc = keys_sub.add_parser("create", help="Create a hashed API key for a project")
    p_kc.add_argument("project_id", type=int)
    p_kc.add_argument("--name", default="default")
    p_kc.add_argument("--user-id", type=int, default=None)
    p_kr = keys_sub.add_parser("rotate", help="Rotate an API key (creates new & revokes old)")
    p_kr.add_argument("project_id", type=int)
    p_kr.add_argument("key_id", type=int)
    p_kv = keys_sub.add_parser("revoke", help="Revoke an active API key")
    p_kv.add_argument("project_id", type=int)
    p_kv.add_argument("key_id", type=int)

    # glossary group
    p_gl = sub.add_parser("glossary", help="Manage database glossary terms")
    gl_sub = p_gl.add_subparsers(dest="glossary_command", required=True)
    p_gl_list = gl_sub.add_parser("list", help="List glossary terms")
    p_gl_list.add_argument("--category", default=None)
    p_gl_list.add_argument("--active-only", action="store_true")
    p_gl_list.add_argument("--query", default=None)

    p_gl_add = gl_sub.add_parser("add", help="Add a glossary term")
    p_gl_add.add_argument("--term", required=True, help="English source term")
    p_gl_add.add_argument("--stems", required=True, help="Comma-separated approved Tamil stems")
    p_gl_add.add_argument("--category", default="global")
    p_gl_add.add_argument("--preferred", default=None)
    p_gl_add.add_argument("--note", default="")

    p_gl_upd = gl_sub.add_parser("update", help="Update a glossary term by ID")
    p_gl_upd.add_argument("term_id", type=int)
    p_gl_upd.add_argument("--term", default=None)
    p_gl_upd.add_argument("--stems", default=None, help="Comma-separated stems")
    p_gl_upd.add_argument("--category", default=None)
    p_gl_upd.add_argument("--preferred", default=None)
    p_gl_upd.add_argument("--note", default=None)
    p_gl_upd.add_argument("--active", dest="is_active", action="store_const", const=True, default=None)
    p_gl_upd.add_argument("--paused", dest="is_active", action="store_const", const=False)

    p_gl_del = gl_sub.add_parser("delete", help="Delete a glossary term by ID")
    p_gl_del.add_argument("term_id", type=int)

    # memory group
    p_mem = sub.add_parser("memory", help="Search project-scoped Translation Memory")
    mem_sub = p_mem.add_subparsers(dest="memory_command", required=True)
    p_mem_search = mem_sub.add_parser("search", help="Search approved TM matches")
    p_mem_search.add_argument("--text", default=None, help="English source text")
    p_mem_search.add_argument("--source-file", default=None)
    p_mem_search.add_argument("--subject", default="")
    p_mem_search.add_argument("--category", default=None)
    p_mem_search.add_argument("--channel", default=None, choices=["sms", "push", "email"])
    p_mem_search.add_argument("--min-similarity", type=float, default=0.6)
    p_mem_search.add_argument("--limit", type=int, default=5)

    # sync / check (CI)
    p_sync = sub.add_parser("sync", help="Sync templates from a JSON manifest file")
    p_sync.add_argument("--file", required=True, help="Path to JSON template manifest")
    p_sync.add_argument("--translate", action="store_true", help="Auto-translate created/updated templates")

    p_check = sub.add_parser(
        "check",
        help="CI check: exit non-zero if any template lacks an approved non-stale translation",
    )
    p_check.add_argument("--file", default=None, help="Optional JSON template manifest")
    p_check.add_argument("--channel", default=None, choices=["sms", "push", "email"])

    return parser


def _build_translate_body(args: argparse.Namespace) -> dict[str, Any]:
    ctx_payload: dict[str, Any] = {}
    if getattr(args, "category", None) is not None:
        ctx_payload["category"] = args.category
    if getattr(args, "notification_type", None) is not None:
        ctx_payload["notification_type"] = args.notification_type
    if getattr(args, "tone", None) is not None:
        ctx_payload["tone"] = args.tone
    if getattr(args, "context_desc", None) is not None:
        ctx_payload["description"] = args.context_desc
    if getattr(args, "glossary", None) is not None:
        parsed_gl = _parse_json_object(args.glossary, "--glossary")
        ctx_payload["glossary"] = {
            str(k): ([str(v)] if isinstance(v, str) else [str(s) for s in v])
            for k, v in parsed_gl.items()
        }
    req_body: dict[str, Any] = {
        "target_language": args.language,
        "channel": args.channel,
        "strategy": getattr(args, "strategy", "opaque"),
        "use_tm": not args.no_tm,
        "tm_threshold": getattr(args, "tm_threshold", 0.85),
    }
    if ctx_payload:
        req_body["context"] = ctx_payload
    return req_body


def _ensure_adhoc_template(
    http: httpx.Client,
    headers: dict[str, str],
    *,
    text: str,
    subject: str,
    category: str,
    channel: str,
    tone: str,
    brands: list[str],
) -> tuple[str, httpx.Response | None]:
    digest = hashlib.sha256(
        json.dumps(
            {
                "text": text,
                "subject": subject,
                "category": category,
                "channel": channel,
                "tone": tone,
                "brands": sorted(brands),
            },
            sort_keys=True,
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()[:12]
    key = f"adhoc_{digest}"
    r = http.post(
        "/api/v1/templates",
        headers=headers,
        json={
            "template_key": key,
            "name": f"Ad-hoc CLI ({category})",
            "subject": subject,
            "content": text,
            "category": category,
            "tone": tone,
            "channel": channel,
            "brand_names": brands,
        },
    )
    if r.status_code in (200, 201, 409):
        return key, None
    return key, r


def run_cli(
    argv: Sequence[str] | None = None,
    *,
    client: httpx.Client | None = None,
    stdout: Any = None,
    stderr: Any = None,
) -> int:
    out = stdout or sys.stdout
    err = stderr or sys.stderr
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    base_url = (args.base_url or os.getenv("TAMIL_NOTIFY_URL") or DEFAULT_BASE_URL).rstrip("/")
    api_key = args.api_key if args.api_key is not None else os.getenv("TAMIL_NOTIFY_API_KEY", "")
    if not api_key:
        print("Error: API key required via --api-key or TAMIL_NOTIFY_API_KEY.", file=err)
        return EXIT_USAGE_OR_CONFIG

    headers = {"X-API-Key": api_key}
    owns_client = client is None
    http = client or httpx.Client(base_url=base_url, timeout=args.timeout)

    try:
        cmd = args.command

        # Templates (group or flat `create`/`list` aliases)
        if cmd in ("create", "list") or cmd == "templates":
            subcmd = cmd if cmd in ("create", "list") else args.templates_command
            if subcmd == "create":
                content = args.content if args.content is not None else (
                    _read_text_file(args.content_file) if args.content_file else None
                )
                if not content:
                    raise ValueError("Provide --content or --content-file.")
                brands = [b.strip() for b in args.brands.split(",") if b.strip()]
                sample_vars = _parse_json_object(args.sample_vars, "--sample-vars")
                resp = http.post(
                    "/api/v1/templates",
                    headers=headers,
                    json={
                        "template_key": args.key,
                        "name": args.name,
                        "subject": args.subject,
                        "content": content,
                        "category": args.category,
                        "notification_type": args.notification_type,
                        "tone": args.tone,
                        "context_description": args.context_desc,
                        "channel": args.channel,
                        "brand_names": brands,
                        "sample_vars": sample_vars,
                    },
                )
            elif subcmd == "list":
                params: dict[str, Any] = {}
                if args.query:
                    params["query"] = args.query
                if args.category:
                    params["category"] = args.category
                if args.channel:
                    params["channel"] = args.channel
                if args.stale_only:
                    params["stale_only"] = "true"
                resp = http.get("/api/v1/templates", headers=headers, params=params)
            elif subcmd == "get":
                ident = quote(str(args.identifier), safe="")
                resp = http.get(f"/api/v1/templates/{ident}", headers=headers)
            elif subcmd == "update":
                ident = quote(str(args.identifier), safe="")
                upd: dict[str, Any] = {}
                if args.name is not None:
                    upd["name"] = args.name
                if args.subject is not None:
                    upd["subject"] = args.subject
                if args.content is not None:
                    upd["content"] = args.content
                elif args.content_file is not None:
                    upd["content"] = _read_text_file(args.content_file)
                if args.category is not None:
                    upd["category"] = args.category
                if args.notification_type is not None:
                    upd["notification_type"] = args.notification_type
                if args.tone is not None:
                    upd["tone"] = args.tone
                if args.context_desc is not None:
                    upd["context_description"] = args.context_desc
                if args.channel is not None:
                    upd["channel"] = args.channel
                if args.brands is not None:
                    upd["brand_names"] = [b.strip() for b in args.brands.split(",") if b.strip()]
                resp = http.put(f"/api/v1/templates/{ident}", headers=headers, json=upd)
            elif subcmd == "delete":
                ident = quote(str(args.identifier), safe="")
                resp = http.delete(f"/api/v1/templates/{ident}", headers=headers)
            else:
                raise ValueError(f"Unknown templates command: {subcmd}")

        elif cmd == "translate":
            if args.batch_file:
                items = _load_batch_items(args.batch_file)
                results: list[dict[str, Any]] = []
                had_error = False
                for idx, item in enumerate(items):
                    item_key = item.get("template_key")
                    item_text = item.get("text") or item.get("content")
                    item_cat = item.get("category") or args.category or "general"
                    item_ch = item.get("channel") or args.channel or "sms"
                    item_tone = item.get("tone") or args.tone or "neutral"
                    item_subj = item.get("subject") or ""
                    brands_raw = item.get("brand_names") or item.get("brands") or ""
                    item_brands = (
                        [b.strip() for b in str(brands_raw).split(",") if b.strip()]
                        if isinstance(brands_raw, str)
                        else list(brands_raw)
                    )
                    if not item_key:
                        if not item_text:
                            results.append({"index": idx, "ok": False, "error": "Missing template_key or text/content"})
                            had_error = True
                            continue
                        item_key, err_resp = _ensure_adhoc_template(
                            http,
                            headers,
                            text=str(item_text),
                            subject=str(item_subj),
                            category=str(item_cat),
                            channel=str(item_ch),
                            tone=str(item_tone),
                            brands=item_brands,
                        )
                        if err_resp is not None:
                            results.append({"index": idx, "ok": False, "status": err_resp.status_code, "error": err_resp.text})
                            had_error = True
                            continue
                    tr_r = http.post(
                        f"/api/v1/templates/{quote(str(item_key), safe='')}/translate",
                        headers=headers,
                        json={"target_language": args.language, "channel": item_ch, "use_tm": not args.no_tm},
                    )
                    if tr_r.status_code >= 400:
                        results.append({"index": idx, "template_key": item_key, "ok": False, "status": tr_r.status_code, "error": tr_r.text})
                        had_error = True
                    else:
                        tr_json = tr_r.json()
                        results.append({"index": idx, "template_key": item_key, "ok": True, "translation": tr_json})
                _print_result(out, {"count": len(results), "results": results}, args.format)
                return EXIT_API_OR_VALIDATION_ERROR if had_error else EXIT_OK

            text_val = args.text if args.text is not None else (
                _read_text_file(args.text_file) if args.text_file else None
            )
            target_ident = args.identifier
            if target_ident is None:
                if not text_val:
                    raise ValueError("Provide template identifier, --text, --text-file, or --batch-file.")
                brands = [b.strip() for b in args.brands.split(",") if b.strip()]
                target_ident, err_resp = _ensure_adhoc_template(
                    http,
                    headers,
                    text=text_val,
                    subject=args.subject,
                    category=args.category or "general",
                    channel=args.channel or "sms",
                    tone=args.tone or "neutral",
                    brands=brands,
                )
                if err_resp is not None:
                    print(_redact(f"Error ({err_resp.status_code}): {err_resp.text}", api_key), file=err)
                    return _exit_code_for_status(err_resp.status_code)

            ident = quote(str(target_ident), safe="")
            resp = http.post(
                f"/api/v1/templates/{ident}/translate",
                headers=headers,
                json=_build_translate_body(args),
            )

        elif cmd == "validate":
            if args.translation_id is not None:
                resp = http.post(f"/api/v1/translations/{args.translation_id}/validate", headers=headers)
            else:
                src = args.source if args.source is not None else (
                    _read_text_file(args.source_file) if args.source_file else None
                )
                tgt = args.translated if args.translated is not None else (
                    _read_text_file(args.translated_file) if args.translated_file else None
                )
                if not src or tgt is None:
                    raise ValueError("Provide --translation-id OR both --source/--source-file and --translated/--translated-file.")
                brands = [b.strip() for b in args.brands.split(",") if b.strip()]
                sample_vars = _parse_json_object(args.vars, "--vars")
                raw_gl = _parse_json_object(args.glossary, "--glossary")
                glossary = {
                    str(k): ([str(v)] if isinstance(v, str) else [str(s) for s in v])
                    for k, v in raw_gl.items()
                }
                resp = http.post(
                    "/api/v1/validate",
                    headers=headers,
                    json={
                        "source_content": src,
                        "translated_content": tgt,
                        "source_subject": args.source_subject,
                        "translated_subject": args.translated_subject,
                        "category": args.category,
                        "tone": args.tone,
                        "channel": args.channel,
                        "brand_names": brands,
                        "sample_vars": sample_vars,
                        "glossary": glossary,
                    },
                )
            if resp.status_code >= 400:
                print(_redact(f"Error ({resp.status_code}): {resp.text}", api_key), file=err)
                return _exit_code_for_status(resp.status_code)
            payload_json = resp.json()
            _print_result(out, payload_json, args.format)
            return EXIT_OK if payload_json.get("passed") else EXIT_API_OR_VALIDATION_ERROR

        elif cmd == "approve":
            resp = http.post(
                f"/api/v1/translations/{args.translation_id}/approve",
                headers=headers,
                json={"actor": args.actor, "notes": args.notes},
            )
        elif cmd == "reject":
            resp = http.post(
                f"/api/v1/translations/{args.translation_id}/reject",
                headers=headers,
                json={"actor": args.actor, "notes": args.notes},
            )
        elif cmd == "preview":
            ident = quote(str(args.identifier), safe="")
            sample_vars = _parse_json_object(args.vars, "--vars")
            resp = http.post(
                f"/api/v1/templates/{ident}/preview",
                headers=headers,
                json={
                    "sample_vars": sample_vars,
                    "translation_id": args.translation_id,
                    "channel": args.channel,
                },
            )
        elif cmd in ("runtime", "fetch"):
            ident = quote(str(args.identifier), safe="")
            variables = _parse_json_object(args.vars, "--vars")
            resp = http.post(
                f"/api/v1/templates/{ident}/runtime",
                headers=headers,
                json={"variables": variables, "target_language": args.language, "channel": args.channel},
            )
        elif cmd == "jobs":
            if args.jobs_command == "submit":
                ident = quote(str(args.identifier), safe="")
                resp = http.post(
                    f"/api/v1/templates/{ident}/translate-async",
                    headers=headers,
                    json={"channel": args.channel, "target_language": args.language, "use_tm": not args.no_tm},
                )
            elif args.jobs_command == "list":
                params = {"status": args.status} if args.status else {}
                resp = http.get("/api/v1/jobs", headers=headers, params=params)
            elif args.jobs_command == "status":
                resp = http.get(f"/api/v1/jobs/{args.job_id}", headers=headers)
            elif args.jobs_command == "result":
                resp = http.get(f"/api/v1/jobs/{args.job_id}/result", headers=headers)
            elif args.jobs_command == "retry":
                resp = http.post(f"/api/v1/jobs/{args.job_id}/retry", headers=headers)
            else:
                raise ValueError(f"Unknown jobs command: {args.jobs_command}")

        elif cmd == "projects":
            if args.projects_command == "list":
                resp = http.get("/api/v1/projects", headers=headers)
            elif args.projects_command == "create":
                body: dict[str, Any] = {
                    "project_key": args.key,
                    "name": args.name,
                    "description": args.description,
                }
                if args.owner_id is not None:
                    body["owner_id"] = args.owner_id
                resp = http.post("/api/v1/projects", headers=headers, json=body)
            elif args.projects_command == "get":
                resp = http.get(f"/api/v1/projects/{args.project_id}", headers=headers)
            else:
                raise ValueError(f"Unknown projects command: {args.projects_command}")

        elif cmd == "keys":
            if args.keys_command == "list":
                resp = http.get(f"/api/v1/projects/{args.project_id}/keys", headers=headers)
            elif args.keys_command == "create":
                k_body: dict[str, Any] = {"name": args.name}
                if args.user_id is not None:
                    k_body["user_id"] = args.user_id
                resp = http.post(f"/api/v1/projects/{args.project_id}/keys", headers=headers, json=k_body)
            elif args.keys_command == "rotate":
                resp = http.post(f"/api/v1/projects/{args.project_id}/keys/{args.key_id}/rotate", headers=headers)
            elif args.keys_command == "revoke":
                resp = http.post(f"/api/v1/projects/{args.project_id}/keys/{args.key_id}/revoke", headers=headers)
            else:
                raise ValueError(f"Unknown keys command: {args.keys_command}")

        elif cmd == "glossary":
            if args.glossary_command == "list":
                params = {}
                if args.category:
                    params["category"] = args.category
                if args.active_only:
                    params["active_only"] = "true"
                if args.query:
                    params["query"] = args.query
                resp = http.get("/api/v1/glossary", headers=headers, params=params)
            elif args.glossary_command == "add":
                stems = [s.strip() for s in args.stems.split(",") if s.strip()]
                resp = http.post(
                    "/api/v1/glossary",
                    headers=headers,
                    json={
                        "source_term": args.term,
                        "allowed_tamil_stems": stems,
                        "category": args.category,
                        "preferred_tamil": args.preferred,
                        "note": args.note,
                    },
                )
            elif args.glossary_command == "update":
                upd = {}
                if args.term is not None:
                    upd["source_term"] = args.term
                if args.stems is not None:
                    upd["allowed_tamil_stems"] = [s.strip() for s in args.stems.split(",") if s.strip()]
                if args.category is not None:
                    upd["category"] = args.category
                if args.preferred is not None:
                    upd["preferred_tamil"] = args.preferred
                if args.note is not None:
                    upd["note"] = args.note
                if args.is_active is not None:
                    upd["is_active"] = args.is_active
                resp = http.put(f"/api/v1/glossary/{args.term_id}", headers=headers, json=upd)
            elif args.glossary_command == "delete":
                resp = http.delete(f"/api/v1/glossary/{args.term_id}", headers=headers)
            else:
                raise ValueError(f"Unknown glossary command: {args.glossary_command}")

        elif cmd == "memory":
            if args.memory_command == "search":
                src = args.text if args.text is not None else (
                    _read_text_file(args.source_file) if args.source_file else None
                )
                if not src:
                    raise ValueError("Provide --text or --source-file for memory search.")
                resp = http.post(
                    "/api/v1/translation-memory/search",
                    headers=headers,
                    json={
                        "source_content": src,
                        "source_subject": args.subject,
                        "category": args.category,
                        "channel": args.channel,
                        "min_similarity": args.min_similarity,
                        "limit": args.limit,
                    },
                )
            else:
                raise ValueError(f"Unknown memory command: {args.memory_command}")

        elif cmd == "sync":
            items = _load_manifest_templates(args.file)
            summary: dict[str, list[str]] = {"created": [], "updated": [], "unchanged": [], "translated": []}
            for item in items:
                key = str(item["template_key"])
                ident = quote(key, safe="")
                get_r = http.get(f"/api/v1/templates/{ident}", headers=headers)
                payload = {
                    "template_key": key,
                    "name": item.get("name", key),
                    "subject": item.get("subject", ""),
                    "content": item["content"],
                    "category": item.get("category", "general"),
                    "notification_type": item.get("notification_type", "general"),
                    "tone": item.get("tone", "neutral"),
                    "context_description": item.get("context_description", ""),
                    "channel": item.get("channel", "sms"),
                    "brand_names": item.get("brand_names", []),
                    "sample_vars": item.get("sample_vars", {}),
                }
                needs_translate = False
                if get_r.status_code == 404:
                    cr = http.post("/api/v1/templates", headers=headers, json=payload)
                    if cr.status_code >= 400:
                        print(_redact(f"Error creating {key} ({cr.status_code}): {cr.text}", api_key), file=err)
                        return _exit_code_for_status(cr.status_code)
                    summary["created"].append(key)
                    needs_translate = True
                elif get_r.status_code >= 400:
                    print(_redact(f"Error fetching {key} ({get_r.status_code}): {get_r.text}", api_key), file=err)
                    return _exit_code_for_status(get_r.status_code)
                else:
                    cur = get_r.json()
                    changed = any(
                        [
                            cur.get("name") != payload["name"],
                            (cur.get("subject") or "") != payload["subject"],
                            cur.get("content") != payload["content"],
                            cur.get("category") != payload["category"],
                            cur.get("channel") != payload["channel"],
                            cur.get("tone") != payload["tone"],
                            cur.get("notification_type") != payload["notification_type"],
                            cur.get("context_description", "") != payload["context_description"],
                            cur.get("brand_names", []) != payload["brand_names"],
                            cur.get("sample_vars", {}) != payload["sample_vars"],
                        ]
                    )
                    if changed:
                        upd_payload = {k: v for k, v in payload.items() if k != "template_key"}
                        ur = http.put(f"/api/v1/templates/{ident}", headers=headers, json=upd_payload)
                        if ur.status_code >= 400:
                            print(_redact(f"Error updating {key} ({ur.status_code}): {ur.text}", api_key), file=err)
                            return _exit_code_for_status(ur.status_code)
                        summary["updated"].append(key)
                        needs_translate = ur.json().get("current_version", 0) > cur.get("current_version", 0)
                    else:
                        summary["unchanged"].append(key)

                if args.translate and needs_translate:
                    tr_r = http.post(f"/api/v1/templates/{ident}/translate", headers=headers, json={})
                    if tr_r.status_code >= 400:
                        print(_redact(f"Error translating {key} ({tr_r.status_code}): {tr_r.text}", api_key), file=err)
                        return _exit_code_for_status(tr_r.status_code)
                    summary["translated"].append(key)

            _print_result(out, summary, args.format)
            return EXIT_OK

        elif cmd == "check":
            keys_to_check: list[str]
            if args.file:
                keys_to_check = [str(item["template_key"]) for item in _load_manifest_templates(args.file)]
            else:
                list_r = http.get(
                    "/api/v1/templates",
                    headers=headers,
                    params={"channel": args.channel} if args.channel else {},
                )
                if list_r.status_code >= 400:
                    print(_redact(f"Error ({list_r.status_code}): {list_r.text}", api_key), file=err)
                    return _exit_code_for_status(list_r.status_code)
                keys_to_check = [t["template_key"] for t in list_r.json()]

            passed_keys: list[str] = []
            issues: list[dict[str, str]] = []
            for key in keys_to_check:
                ident = quote(key, safe="")
                tpl_r = http.get(f"/api/v1/templates/{ident}", headers=headers)
                if tpl_r.status_code == 404:
                    issues.append({"template_key": key, "reason": "missing_on_server"})
                    continue
                if tpl_r.status_code >= 400:
                    print(_redact(f"Error ({tpl_r.status_code}): {tpl_r.text}", api_key), file=err)
                    return _exit_code_for_status(tpl_r.status_code)
                tpl = tpl_r.json()
                target_channel = args.channel or tpl.get("channel")
                trs_r = http.get(
                    f"/api/v1/templates/{ident}/translations",
                    headers=headers,
                    params={"include_stale": "true"},
                )
                if trs_r.status_code >= 400:
                    print(_redact(f"Error ({trs_r.status_code}): {trs_r.text}", api_key), file=err)
                    return _exit_code_for_status(trs_r.status_code)
                trs = trs_r.json()
                has_ready = any(
                    t.get("status") == "approved"
                    and not t.get("is_stale")
                    and t.get("validation_passed")
                    and t.get("source_version") == tpl.get("current_version")
                    and (target_channel is None or t.get("channel") == target_channel)
                    for t in trs
                )
                if has_ready:
                    passed_keys.append(key)
                elif not trs:
                    issues.append({"template_key": key, "reason": "untranslated"})
                elif all(t.get("is_stale") for t in trs):
                    issues.append({"template_key": key, "reason": "stale_only"})
                else:
                    issues.append({"template_key": key, "reason": "not_approved"})

            report = {
                "ok": len(issues) == 0,
                "checked": len(keys_to_check),
                "passed": passed_keys,
                "issues": issues,
            }
            _print_result(out, report, args.format)
            return EXIT_OK if not issues else EXIT_API_OR_VALIDATION_ERROR
        else:
            print(f"Unknown command: {cmd}", file=err)
            return EXIT_USAGE_OR_CONFIG

        if resp.status_code >= 400:
            print(_redact(f"Error ({resp.status_code}): {resp.text}", api_key), file=err)
            return _exit_code_for_status(resp.status_code)

        if resp.status_code == 204 or not resp.content:
            _print_result(out, {"deleted": True}, args.format)
        else:
            _print_result(out, resp.json(), args.format)
        return EXIT_OK
    except httpx.RequestError as exc:
        print(_redact(f"Network error: {exc}", api_key), file=err)
        return EXIT_NETWORK_ERROR
    except ValueError as exc:
        print(_redact(f"Error: {exc}", api_key), file=err)
        return EXIT_USAGE_OR_CONFIG
    finally:
        if owns_client:
            http.close()


def main() -> None:
    raise SystemExit(run_cli())


if __name__ == "__main__":
    main()
