"""CLI client for TamilNotify (`create`, `list`, `translate`, `approve`, `preview`, `fetch`)."""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Sequence
from urllib.parse import quote

import httpx

DEFAULT_BASE_URL = "http://127.0.0.1:8000"


def _parse_json_object(raw: str, flag_name: str) -> dict[str, Any]:
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON for {flag_name}: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ValueError(f"{flag_name} must be a JSON object.")
    return parsed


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

    sub = parser.add_subparsers(dest="command", required=True)

    # create
    p_create = sub.add_parser("create", help="Create a new notification template")
    p_create.add_argument("--key", required=True, help="Unique template_key")
    p_create.add_argument("--name", required=True, help="Human-readable template name")
    p_create.add_argument("--subject", default="", help="Optional Push title or Email subject")
    p_create.add_argument("--content", required=True, help="English source template")
    p_create.add_argument("--category", default="general")
    p_create.add_argument("--notification-type", default="general")
    p_create.add_argument("--tone", default="neutral", choices=["neutral", "formal", "friendly"])
    p_create.add_argument("--context-desc", default="")
    p_create.add_argument("--channel", default="sms", choices=["sms", "push", "email"])
    p_create.add_argument("--brands", default="", help="Comma-separated brand names")
    p_create.add_argument("--sample-vars", default="{}", help="JSON object of sample vars")

    # list
    p_list = sub.add_parser("list", help="List and search templates")
    p_list.add_argument("--query", default=None)
    p_list.add_argument("--category", default=None)
    p_list.add_argument("--channel", default=None, choices=["sms", "push", "email"])
    p_list.add_argument("--stale-only", action="store_true")

    # translate
    p_tr = sub.add_parser("translate", help="Translate a template to Tamil")
    p_tr.add_argument("identifier", help="Template key or numeric ID")
    p_tr.add_argument("--channel", default=None, choices=["sms", "push", "email"])
    p_tr.add_argument("--strategy", default="opaque", choices=["opaque", "hinted"])
    p_tr.add_argument("--language", default="ta")
    p_tr.add_argument("--category", default=None)
    p_tr.add_argument("--notification-type", default=None)
    p_tr.add_argument("--tone", default=None, choices=["neutral", "formal", "friendly"])
    p_tr.add_argument("--context-desc", default=None)
    p_tr.add_argument("--glossary", default=None, help="JSON object mapping term -> list of Tamil stems")
    p_tr.add_argument("--no-tm", action="store_true", help="Bypass Translation Memory and force model inference")
    p_tr.add_argument("--tm-threshold", type=float, default=0.85, help="Minimum TM fuzzy similarity (0.0-1.0)")

    # approve
    p_app = sub.add_parser("approve", help="Approve a translation by translation ID")
    p_app.add_argument("translation_id", type=int, help="Translation ID")
    p_app.add_argument("--actor", default="cli_user")
    p_app.add_argument("--notes", default=None)

    # preview
    p_prev = sub.add_parser("preview", help="Preview English & Tamil side-by-side")
    p_prev.add_argument("identifier", help="Template key or numeric ID")
    p_prev.add_argument("--vars", default="{}", help="JSON object of sample variables")
    p_prev.add_argument("--translation-id", type=int, default=None)
    p_prev.add_argument("--channel", default=None, choices=["sms", "push", "email"])

    # fetch
    p_fetch = sub.add_parser("fetch", help="Fetch & render approved non-stale runtime translation")
    p_fetch.add_argument("identifier", help="Template key or numeric ID")
    p_fetch.add_argument("--vars", default="{}", help="JSON object of runtime variables")
    p_fetch.add_argument("--channel", default=None, choices=["sms", "push", "email"])
    p_fetch.add_argument("--language", default="ta")

    # glossary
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
    p_gl_add.add_argument("--note", default="")

    p_gl_del = gl_sub.add_parser("delete", help="Delete a glossary term by ID")
    p_gl_del.add_argument("term_id", type=int)

    # sync (CI)
    p_sync = sub.add_parser("sync", help="Sync templates from a JSON manifest file")
    p_sync.add_argument("--file", required=True, help="Path to JSON template manifest")
    p_sync.add_argument(
        "--translate",
        action="store_true",
        help="Automatically translate newly created or updated templates",
    )

    # check (CI gate)
    p_check = sub.add_parser(
        "check",
        help="CI check: exit non-zero if any template lacks an approved non-stale translation",
    )
    p_check.add_argument("--file", default=None, help="Optional JSON template manifest to check")
    p_check.add_argument("--channel", default=None, choices=["sms", "push", "email"])

    return parser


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
        return 2

    headers = {"X-API-Key": api_key}
    owns_client = client is None
    http = client or httpx.Client(base_url=base_url, timeout=120.0)

    try:
        if args.command == "create":
            brands = [b.strip() for b in args.brands.split(",") if b.strip()]
            sample_vars = _parse_json_object(args.sample_vars, "--sample-vars")
            resp = http.post(
                "/api/v1/templates",
                headers=headers,
                json={
                    "template_key": args.key,
                    "name": args.name,
                    "subject": args.subject,
                    "content": args.content,
                    "category": args.category,
                    "notification_type": args.notification_type,
                    "tone": args.tone,
                    "context_description": args.context_desc,
                    "channel": args.channel,
                    "brand_names": brands,
                    "sample_vars": sample_vars,
                },
            )
        elif args.command == "list":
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
        elif args.command == "translate":
            ident = quote(str(args.identifier), safe="")
            ctx_payload: dict[str, Any] = {}
            if args.category is not None:
                ctx_payload["category"] = args.category
            if args.notification_type is not None:
                ctx_payload["notification_type"] = args.notification_type
            if args.tone is not None:
                ctx_payload["tone"] = args.tone
            if args.context_desc is not None:
                ctx_payload["description"] = args.context_desc
            if args.glossary is not None:
                parsed_gl = _parse_json_object(args.glossary, "--glossary")
                ctx_payload["glossary"] = {
                    str(k): ([str(v)] if isinstance(v, str) else [str(s) for s in v])
                    for k, v in parsed_gl.items()
                }
            req_body: dict[str, Any] = {
                "target_language": args.language,
                "channel": args.channel,
                "strategy": args.strategy,
                "use_tm": not args.no_tm,
                "tm_threshold": args.tm_threshold,
            }
            if ctx_payload:
                req_body["context"] = ctx_payload
            resp = http.post(
                f"/api/v1/templates/{ident}/translate",
                headers=headers,
                json=req_body,
            )
        elif args.command == "approve":
            resp = http.post(
                f"/api/v1/translations/{args.translation_id}/approve",
                headers=headers,
                json={"actor": args.actor, "notes": args.notes},
            )
        elif args.command == "preview":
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
        elif args.command == "fetch":
            ident = quote(str(args.identifier), safe="")
            variables = _parse_json_object(args.vars, "--vars")
            resp = http.post(
                f"/api/v1/templates/{ident}/runtime",
                headers=headers,
                json={
                    "variables": variables,
                    "target_language": args.language,
                    "channel": args.channel,
                },
            )
        elif args.command == "glossary":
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
                        "note": args.note,
                    },
                )
            elif args.glossary_command == "delete":
                resp = http.delete(f"/api/v1/glossary/{args.term_id}", headers=headers)
            else:
                print(f"Unknown glossary command: {args.glossary_command}", file=err)
                return 2
        elif args.command == "sync":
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
                        print(f"Error creating {key} ({cr.status_code}): {cr.text}", file=err)
                        return 1
                    summary["created"].append(key)
                    needs_translate = True
                elif get_r.status_code >= 400:
                    print(f"Error fetching {key} ({get_r.status_code}): {get_r.text}", file=err)
                    return 1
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
                            print(f"Error updating {key} ({ur.status_code}): {ur.text}", file=err)
                            return 1
                        summary["updated"].append(key)
                        needs_translate = ur.json().get("current_version", 0) > cur.get("current_version", 0)
                    else:
                        summary["unchanged"].append(key)

                if args.translate and needs_translate:
                    tr_r = http.post(f"/api/v1/templates/{ident}/translate", headers=headers, json={})
                    if tr_r.status_code >= 400:
                        print(f"Error translating {key} ({tr_r.status_code}): {tr_r.text}", file=err)
                        return 1
                    summary["translated"].append(key)

            print(json.dumps(summary, ensure_ascii=False, indent=2), file=out)
            return 0
        elif args.command == "check":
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
                    print(f"Error ({list_r.status_code}): {list_r.text}", file=err)
                    return 1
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
                    print(f"Error ({tpl_r.status_code}): {tpl_r.text}", file=err)
                    return 1
                tpl = tpl_r.json()
                target_channel = args.channel or tpl.get("channel")
                trs_r = http.get(
                    f"/api/v1/templates/{ident}/translations",
                    headers=headers,
                    params={"include_stale": "true"},
                )
                if trs_r.status_code >= 400:
                    print(f"Error ({trs_r.status_code}): {trs_r.text}", file=err)
                    return 1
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
            print(json.dumps(report, ensure_ascii=False, indent=2), file=out)
            return 0 if not issues else 1
        else:
            print(f"Unknown command: {args.command}", file=err)
            return 2

        if resp.status_code >= 400:
            print(f"Error ({resp.status_code}): {resp.text}", file=err)
            return 1

        if resp.status_code == 204 or not resp.content:
            print(json.dumps({"deleted": True}, indent=2), file=out)
        else:
            print(json.dumps(resp.json(), ensure_ascii=False, indent=2), file=out)
        return 0
    except ValueError as exc:
        print(f"Error: {exc}", file=err)
        return 2
    finally:
        if owns_client:
            http.close()


def main() -> None:
    raise SystemExit(run_cli())


if __name__ == "__main__":
    main()
