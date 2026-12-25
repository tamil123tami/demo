# Module 1 — Known Issues & Baseline Findings

**Approved Baseline:** `ai4bharat/indictrans2-en-indic-1B` (default) with `ai4bharat/indictrans2-en-indic-dist-200M` retained as a lightweight/fast option.

## Environment & Runtime Notes
- **GPU Verified:** NVIDIA GeForce RTX 4050 Laptop GPU (6 GB VRAM)
- **Warmed-up Batch-8 Performance (20 sample notifications):**
  - `indictrans2-en-indic-1B`: `248.14 ms/item`, `2534.46 MB` peak VRAM
  - `indictrans2-en-indic-dist-200M`: `154.67 ms/item`, `827.01 MB` peak VRAM
- **`transformers==4.57.6` Compatibility:** `IndicTrans2Provider` uses `use_cache=False` because `IndicTrans2`'s custom `modeling_indictrans.py` accesses `past_key_values[0][0].shape[2]` on decoding step 0, which raises `AttributeError` on `EncoderDecoderCache`.
- **Batch Warm-up:** Unwarmed large batches (`batch_size=20`) trigger CUDA caching-allocator defragmentation/OOM retries on 6 GB VRAM; `batch_size=8` (or `4`) after warm-up avoids allocator stalls.

---

## Known Post-Processing Issues (Mitigated in `postprocess_fix.py`)
1. **Colon (`:`) converted to Tamil Aytham (`ஃ`):**
   - IndicTrans2 outputs Devanagari visarga `ः` (`U+0903`) for `:`, which `UnicodeIndicTransliterator("hi" -> "ta")` maps 1-to-1 to Tamil `ஃ` (`U+0B83`).
   - *Fix:* `fix_colon_aytham` converts trailing punctuation `ஃ` back to `:` only up to the number of non-time, non-URL colons in the English source, preserving genuine Tamil words (`எஃகு`, `அஃது`, `ஃபோன்`).
2. **Comma-grouped & Indian lakh currency numbers split/regrouped:**
   - `IndicProcessor._URL_PATTERN` matches decimal tails (e.g. `500.00` in `₹2,500.00`) before `_NUMERAL_PATTERN`, producing `₹2, 500.00`. Indian lakh format `₹1,00,000.50` collapses into `₹100, 000.50`.
   - *Fix:* `fix_split_source_numbers` restores exact comma-grouped source numbers matching the same digit + decimal sequence.

---

## Known Linguistic & Semantic Issues (To Address in Modules 2–4 & 9)

| Template ID | Issue | 200M Output | 1B Output | Planned Mitigation |
|---|---|---|---|---|
| `fintech_refund_processed` | `"refund"` dropped completely; 1B converts `₹1,200` → `1,200 ரூபாய்` | `#ORD-5520 ஆர்டர் செய்ததற்கு ₹1,200...` | `#ORD-5520 ஆர்டருக்கு 1,200 ரூபாய்...` | Domain glossary (`refund` → `பணம் திரும்பப் பெறுதல்` / `ரீஃபண்ட்`) + validation |
| `fintech_bill_due` | `"is due on Dec 30"` translated as request (`நினைவூட்டுங்கள்:` in 200M) or "about to be paid" (`செலுத்தப்பட உள்ளது` in 1B) instead of "must be paid by" (`செலுத்தப்பட வேண்டும்` / `செலுத்த வேண்டும்`) | `நினைவூட்டுங்கள்: டிசம்பர் 30ஆம் தேதி... செலுத்த வேண்டும்.` | `நினைவூட்டல்: ... டிசம்பர் 30 அன்று செலுத்தப்பட உள்ளது.` | Human review / Translation Memory + fintech phrasing guidelines |
| `fintech_payment_failed` | 200M contradicts itself (`நீங்கள் செலுத்திய ₹750 செலுத்தத் தவறிவிட்டது`); 1B fixes contradiction but sounds user-blaming (`நீங்கள் ₹750 செலுத்த தவறிவிட்டீர்கள்`) | `நீங்கள் செலுத்திய ₹750 செலுத்தத் தவறிவிட்டது.` | `நீங்கள் ₹750 செலுத்த தவறிவிட்டீர்கள்.` | Tone rules + Translation Memory |
| `ecom_cart_reminder` | `"stock"` translated as `பங்கு` (share/portion) instead of inventory `கையிருப்பு` | `பங்கு தீரும் முன்...` | `பங்கு முடிவதற்குள்...` | E-commerce domain glossary (`stock` → `கையிருப்பு`) |
| `edu_assignment_due` | `"Reminder"` fixed in 1B (`நினைவூட்டல்:`), but `"assignment"` still translated as `வேலையை` ("job") in both | `நினைவூட்டுங்கள்: ... நிரலாக்க வேலையை...` | `நினைவூட்டல்: ... நிரலாக்க வேலையை...` | Education domain glossary (`assignment` → `ஒப்படைப்பு` / `அசைன்மென்ட்`) |
| `auth_welcome` | Uses 1st-person singular `வரவேற்கிறேன்` ("I welcome") instead of inclusive `வரவேற்கிறோம்`; brand transliteration (`தமிழ்பேக்கு` / `தமிழ் பே-க்கு`). Even when `TamilPay` is masked unchanged, `"Welcome to TamilPay, {user_name}"` produces `"TamilPay, {user_name} க்கு வரவேற்கிறோம்!"` (attaching `-க்கு` "to" onto `{user_name}` so it welcomes TO the user), and deterministic validation still passes (`validation_passed: true`) — no hardcoded correction applied; requires human `pending_review`. | `தமிழ்பேக்கு வரவேற்கிறேன், பிரியா!` | `தமிழ் பே-க்கு வரவேற்கிறேன், பிரியா!` | Brand lock + `pending_review` human edit |
| `fintech_payment_success` | 1B transliterates static uppercase code `TXN99812` → `டிஎக்ஸ்என்99812` | `TXN99812` | `டிஎக்ஸ்என்99812` | Placeholder protection (Module 2) + code/acronym locking (Module 3) |

---

## Placeholder Experiment Insight (`<ID1>`)
- Raw `{var_name}` (**0/10**), `__VAR_0__` (**1/10**), `[[0]]` (**5/10**), `<ID1>` (**10/10** token survival).
- However, replacing semantic nouns with opaque `<ID1>` tokens strips grammatical context:
  - In `fintech_payment_success`, `₹<ID1> to <ID2>` was translated as `₹ <ID1> முதல் <ID2>` ("FROM merchant" instead of "TO merchant").
  - In `auth_welcome`, `Welcome to <ID1>, <ID2>!` attached `-க்கு` to `<ID2>` instead of `<ID1>`.
  - Overall, `<ID1>` achieved **10/10 token survival** but only **4/10 cleanly correct sentences**, motivating typed/hinted placeholder investigation in Module 2.
