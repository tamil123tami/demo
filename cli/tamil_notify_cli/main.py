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
    p_create.add_argument("--content", required=True, help="English source template")
    p_create.add_argument("--category", default="general")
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

    return parser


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
                    "content": args.content,
                    "category": args.category,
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
            resp = http.post(
                f"/api/v1/templates/{ident}/translate",
                headers=headers,
                json={
                    "target_language": args.language,
                    "channel": args.channel,
                    "strategy": args.strategy,
                },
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
        else:
            print(f"Unknown command: {args.command}", file=err)
            return 2

        if resp.status_code >= 400:
            print(f"Error ({resp.status_code}): {resp.text}", file=err)
            return 1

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
