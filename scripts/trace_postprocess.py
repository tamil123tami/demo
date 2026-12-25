"""Trace raw model decode vs IndicProcessor postprocessing for colon and currency spacing."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import torch
from IndicTransToolkit.processor import IndicProcessor
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    model_name = "ai4bharat/indictrans2-en-indic-dist-200M"
    tok = AutoTokenizer.from_pretrained(model_name, trust_remote_code=True)
    mod = (
        AutoModelForSeq2SeqLM.from_pretrained(
            model_name, trust_remote_code=True, dtype=torch.float16
        )
        .to("cuda")
        .eval()
    )
    ip = IndicProcessor(inference=True)

    samples = [
        "Hello Divya, your order #ORD-8841 worth ₹1,499 has been shipped. Expected delivery: Dec 28.",
        "Your payment of ₹2,500.00 to Chennai Metro was successful. Transaction ID: TXN99812.",
        "Reminder: Your electricity bill of ₹1,840 is due on Dec 30. Pay now to avoid late fees.",
        "Alert: Your account balance ending in 4321 is below ₹1,000.",
    ]

    pre = ip.preprocess_batch(samples, src_lang="eng_Latn", tgt_lang="tam_Taml")

    inp = tok(
        pre,
        truncation=True,
        padding="longest",
        return_tensors="pt",
        return_attention_mask=True,
    ).to("cuda")

    with torch.no_grad():
        gen = mod.generate(
            **inp,
            use_cache=False,
            min_length=0,
            max_length=256,
            num_beams=5,
            num_return_sequences=1,
        )

    raw_dec = tok.batch_decode(
        gen, skip_special_tokens=True, clean_up_tokenization_spaces=True
    )
    raw_dec_no_clean = tok.batch_decode(
        gen, skip_special_tokens=True, clean_up_tokenization_spaces=False
    )
    post = ip.postprocess_batch(raw_dec, lang="tam_Taml")

    # Test real Tamil word containing genuine ஃ vs Devanagari visarga / colon
    from indicnlp.transliterate.unicode_transliterate import UnicodeIndicTransliterator

    xlit = UnicodeIndicTransliterator()
    direct_out = [
        {
            "case": "Devanagari visarga ':' confusion -> Tamil aytham",
            "devanagari_input": "डिलीवरीः दिसंबर 28",
            "transliterated_to_ta": xlit.transliterate("डिलीवरीः दिसंबर 28", "hi", "ta"),
        },
        {
            "case": "Real Tamil word with genuine aytham (अः / எஃகு)",
            "devanagari_input": "अः एह्कु",
            "transliterated_to_ta": xlit.transliterate("अः एह्कु", "hi", "ta"),
        },
    ]

    trace = []
    for s, p, r1, r2, po in zip(samples, pre, raw_dec, raw_dec_no_clean, post):
        trace.append(
            {
                "src_en": s,
                "preprocessed": p,
                "raw_decode_clean_true": r1,
                "raw_decode_clean_false": r2,
                "after_postprocess": po,
            }
        )

    out_path = ROOT / "outputs" / "module1_postprocess_trace.json"
    out_path.write_text(
        json.dumps({"samples": trace, "direct_tests": direct_out}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Saved trace to {out_path}")


if __name__ == "__main__":
    main()
