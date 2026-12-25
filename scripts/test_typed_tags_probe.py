"""Probe named semantic tags like <USER901>, <APP901>, <MERCHANT902> vs <ID901> on 1B."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.translation.indictrans2 import IndicTrans2Provider  # noqa: E402

PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")

SEMANTIC_PREFIX = {
    "user_name": "USER",
    "doctor_name": "DOCTOR",
    "merchant": "MERCHANT",
    "app_name": "APP",
    "device": "DEVICE",
    "location": "CITY",
    "amount": "AMT",
    "order_id": "ORDER",
    "transaction_id": "TXN",
    "otp": "OTP",
    "pin": "PIN",
    "minutes": "NUM",
    "item_count": "NUM",
    "delivery_date": "DATE",
}


def mask_typed(text: str, start_id: int = 901) -> tuple[str, dict[str, tuple[str, str]]]:
    mapping: dict[str, tuple[str, str]] = {}
    idx = start_id

    def _sub(m: re.Match[str]) -> str:
        nonlocal idx
        var = m.group(1)
        prefix = SEMANTIC_PREFIX.get(var, "VAR")
        tag = f"<{prefix}{idx}>"
        mapping[tag] = (var, prefix)
        idx += 1
        return tag

    return PLACEHOLDER_RE.sub(_sub, text), mapping


def main() -> None:
    items = json.loads((ROOT / "datasets" / "sample_notifications.json").read_text(encoding="utf-8"))[:10]
    mixed = [
        "Hi {user_name}, pay ₹2,500.00 to {merchant} at https://pay.example.com/inv?id=42 or email support@tamilpay.in. Order #{order_id}.",
        "Your OTP {otp} expires in 10 minutes. Visit http://auth.tamilpay.in or contact help@tamilpay.in for order #ORD-991.",
    ]

    p = IndicTrans2Provider()
    p.load()

    results = []
    for it in items:
        src = it["text"]
        masked, mp = mask_typed(src)
        raw_ta = p.translate(masked).translated_text
        exact_survived = all(tag in raw_ta for tag in mp)
        results.append(
            {
                "id": it["id"],
                "masked": masked,
                "raw_ta": raw_ta,
                "exact_survived": exact_survived,
            }
        )

    mixed_res = []
    for src in mixed:
        masked, mp = mask_typed(src)
        raw_ta = p.translate(masked).translated_text
        exact_survived = all(tag in raw_ta for tag in mp)
        mixed_res.append({"masked": masked, "raw_ta": raw_ta, "exact_survived": exact_survived})

    out_path = ROOT / "outputs" / "module2_typed_tags_probe.json"
    out_path.write_text(
        json.dumps({"rows": results, "mixed": mixed_res}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Saved: {out_path}")


if __name__ == "__main__":
    main()
