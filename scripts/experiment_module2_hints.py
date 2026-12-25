"""Module 2 Experiment on IndicTrans2-1B:
Compare:
1. Opaque `<ID901>` tags
2. Typed-tag names (`<MERCHANT902>`)
3. Natural-type-hinted `<ID901>` (`merchant <ID902>`, `app <ID901>`, keeping names/devices opaque where hints hurt)
Also tests mixed entities (numbers, URLs, emails + `{var_name}`) and Tamil suffix attachment.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.translation.indictrans2 import IndicTrans2Provider  # noqa: E402

PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")

# Minimal semantic hints ONLY where opaque `<ID>` causes grammatical/role ambiguity
# (e.g. `to {merchant}`, `to {app_name}`), avoiding noisy/unstable hints like `person` or `device`.
MINIMAL_TYPE_HINTS = {
    "merchant": "merchant",
    "app_name": "app",
}


def mask_opaque(text: str, start_id: int = 901) -> tuple[str, dict[str, str]]:
    mapping: dict[str, str] = {}
    idx = start_id

    def _sub(m: re.Match[str]) -> str:
        nonlocal idx
        tag = f"<ID{idx}>"
        mapping[tag] = m.group(1)
        idx += 1
        return tag

    return PLACEHOLDER_RE.sub(_sub, text), mapping


def mask_type_hinted(text: str, start_id: int = 901) -> tuple[str, dict[str, str]]:
    mapping: dict[str, str] = {}
    idx = start_id

    def _sub(m: re.Match[str]) -> str:
        nonlocal idx
        var = m.group(1)
        tag = f"<ID{idx}>"
        mapping[tag] = var
        idx += 1
        hint = MINIMAL_TYPE_HINTS.get(var)
        return f"{hint} {tag}" if hint else tag

    return PLACEHOLDER_RE.sub(_sub, text), mapping


def restore_tags(tamil_text: str, mapping: dict[str, str]) -> str:
    out = tamil_text
    for tag, var in mapping.items():
        num = tag[3:-1]
        out = re.sub(
            rf"[<\[]\s*(?:ID|ஐடி)\s*{num}\s*[>\]]",
            f"{{{var}}}",
            out,
            flags=re.IGNORECASE,
        )
    return out


def main() -> None:
    items = json.loads(
        (ROOT / "datasets" / "sample_notifications.json").read_text(encoding="utf-8")
    )[:10]
    provider = IndicTrans2Provider()
    provider.load()

    rows = []
    for it in items:
        src = it["text"]
        op_en, op_map = mask_opaque(src)
        hi_en, hi_map = mask_type_hinted(src)

        op_raw = provider.translate(op_en).translated_text
        hi_raw = provider.translate(hi_en).translated_text

        op_restored = restore_tags(op_raw, op_map)
        hi_restored = restore_tags(hi_raw, hi_map)

        expected_vars = set(PLACEHOLDER_RE.findall(src))
        op_survived = set(PLACEHOLDER_RE.findall(op_restored)) == expected_vars
        hi_survived = set(PLACEHOLDER_RE.findall(hi_restored)) == expected_vars

        rows.append(
            {
                "id": it["id"],
                "template_en": src,
                "opaque_input": op_en,
                "opaque_raw": op_raw,
                "opaque_restored": op_restored,
                "opaque_token_survived": op_survived,
                "hinted_input": hi_en,
                "hinted_raw": hi_raw,
                "hinted_restored": hi_restored,
                "hinted_token_survived": hi_survived,
            }
        )

    # Probe whether custom named XML tags like <MERCHANT902> survive on 1B
    named_tag_probe = provider.translate(
        "Your payment of ₹<AMT901> to <MERCHANT902> was successful. Transaction ID: <TXN903>."
    ).translated_text

    # Probe Tamil suffixes adjacent to variables on 1B
    suffix_probes = [
        "Hi {user_name}, your order #{order_id} was sent to {merchant} in {location}.",
        "Check {user_name}'s balance and pay ₹{amount} from {source} to {merchant}.",
    ]
    suffix_out = []
    for s in suffix_probes:
        en_masked, mp = mask_type_hinted(s)
        raw_ta = provider.translate(en_masked).translated_text
        suffix_out.append(
            {
                "src": s,
                "masked": en_masked,
                "raw_ta": raw_ta,
                "restored": restore_tags(raw_ta, mp),
            }
        )

    # Mixed entity templates (numbers, URLs, emails + {var_name})
    mixed_cases = [
        "Hi {user_name}, pay ₹2,500.00 to {merchant} at https://pay.example.com/inv?id=42 or email support@tamilpay.in. Order #{order_id}.",
        "Your OTP {otp} expires in 10 minutes. Visit http://auth.tamilpay.in or contact help@tamilpay.in for order #ORD-991.",
    ]
    mixed_out = []
    for m_src in mixed_cases:
        op_en, op_map = mask_opaque(m_src)
        hi_en, hi_map = mask_type_hinted(m_src)
        op_raw = provider.translate(op_en).translated_text
        hi_raw = provider.translate(hi_en).translated_text
        mixed_out.append(
            {
                "src": m_src,
                "opaque_raw": op_raw,
                "opaque_restored": restore_tags(op_raw, op_map),
                "hinted_raw": hi_raw,
                "hinted_restored": restore_tags(hi_raw, hi_map),
            }
        )

    out_path = ROOT / "outputs" / "module2_hints_experiment.json"
    out_path.write_text(
        json.dumps(
            {
                "rows": rows,
                "named_tag_probe": named_tag_probe,
                "suffix_probes": suffix_out,
                "mixed_cases": mixed_out,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Saved: {out_path}")


if __name__ == "__main__":
    main()
