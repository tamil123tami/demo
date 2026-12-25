"""Generate a formatted Markdown comparison report from `outputs/module2_hints_experiment.json`
separating Token Survival from Sentence Correctness on IndicTrans2-1B."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Manual linguistic evaluation of the 10 outputs recorded in outputs/module2_hints_experiment.json.
EVAL = {
    "auth_otp": (True, True, "Clean in both"),
    "auth_login_alert": (True, True, "Clean SOV reordering in both"),
    "auth_password_reset": (True, True, "Clean in both"),
    "auth_welcome": (
        False,
        True,
        "Opaque attaches `-க்கு` to `{user_name}` (`{app_name}, {user_name} க்கு`); Hinted fixes destination (`பயன்பாட்டிற்கு வரவேற்கிறோம் {app_name}, {user_name}!`)",
    ),
    "ecom_order_placed": (False, False, "`வைக்கப்பட்டுள்ளது` unnatural for order placed"),
    "ecom_order_shipped": (False, False, "`மதிப்பு ₹ {amount}` awkward (`மதிப்புள்ள` missing) + space after `₹`"),
    "ecom_out_for_delivery": (False, False, "Literal `டெலிவரிக்கு வெளியே உள்ளது`"),
    "ecom_order_delivered": (True, True, "Clean in both"),
    "ecom_cart_reminder": (False, False, "Literal `உருப்படிகளை` + `பங்கு` instead of `கையிருப்பு`"),
    "fintech_payment_success": (
        False,
        True,
        "Both preserve direction (`{merchant} க்கு`); Opaque repeats `செலுத்திய ... செலுத்தியது`; Hinted reads cleanly (`வணிகர் {merchant} க்கு ... செலுத்தப்பட்டது`)",
    ),
}


def main() -> None:
    data = json.loads((ROOT / "outputs" / "module2_hints_experiment.json").read_text(encoding="utf-8"))
    rows = data["rows"]

    op_tok = sum(1 for r in rows if r["opaque_token_survived"])
    hi_tok = sum(1 for r in rows if r["hinted_token_survived"])
    op_sent = sum(1 for r in rows if EVAL[r["id"]][0])
    hi_sent = sum(1 for r in rows if EVAL[r["id"]][1])

    md = [
        "# Module 2 Comparison — Opaque (`<ID901>`) vs Type-Hinted (`merchant <ID901>`, `app <ID901>`) on 1B",
        "",
        "## Summary (10 Templates)",
        "",
        "| Strategy | Token Survived | Sentence Correct | Notes |",
        "|---|---:|---:|---|",
        f"| Opaque (`<ID901>`) | {op_tok}/10 | {op_sent}/10 | High tag reliability; `1B` fixes `to {{merchant}}` direction, but `auth_welcome` attaches `-க்கு` to `{{user_name}}` |",
        f"| Minimal Type-Hinted (`app <ID901>`, `merchant <ID901>`) | {hi_tok}/10 | {hi_sent}/10 | Fixes `auth_welcome` role and `fintech_payment_success` phrasing; keeps extra hint noun (`பயன்பாட்டிற்கு`, `வணிகர்`) |",
        "",
        "## Per-Sentence Breakdown",
        "",
        "| ID | Opaque Token OK | Opaque Sentence OK | Hinted Token OK | Hinted Sentence OK | Opaque Output | Hinted Output | Notes |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        o_ok, h_ok, note = EVAL[r["id"]]
        md.append(
            f"| `{r['id']}` | {'YES' if r['opaque_token_survived'] else 'NO'} | {'YES' if o_ok else 'NO'} | "
            f"{'YES' if r['hinted_token_survived'] else 'NO'} | {'YES' if h_ok else 'NO'} | "
            f"{r['opaque_restored']} | {r['hinted_restored']} | {note} |"
        )

    out_path = ROOT / "outputs" / "module2_opaque_vs_hinted_report.md"
    out_path.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"Saved: {out_path}")


if __name__ == "__main__":
    main()
