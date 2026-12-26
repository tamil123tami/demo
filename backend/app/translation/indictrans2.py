"""IndicTrans2 translation provider using Hugging Face Transformers."""

from __future__ import annotations

import re
import threading
import time
from typing import Any

import torch
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

try:
    from IndicTransToolkit.processor import IndicProcessor
except ImportError:
    from IndicTransToolkit import IndicProcessor

from .base import TranslationProvider, TranslationResult
from .postprocess_fix import normalize_tamil_postprocess

_COMMA_NUMBER_RE = re.compile(r"\b\d+(?:,\d+)+(?:\.\d+)?\b")
_EXISTING_TAG_RE = re.compile(r"[<\[]\s*(?:ID|ஐடி)\s*(\d+)\s*[>\]]", re.IGNORECASE)


def _protect_comma_numbers(texts: list[str]) -> tuple[list[str], list[dict[int, str]]]:
    """Mask comma-grouped numbers (e.g. `2,500.00`, `1,00,000.50`) as atomic `<IDk>` tags
    before `IndicProcessor.preprocess_batch` so its `_URL_PATTERN` cannot split them.
    """
    existing_nums = [int(m.group(1)) for t in texts for m in _EXISTING_TAG_RE.finditer(t)]
    next_id = max(existing_nums, default=0) + 100
    if next_id < 1500:
        next_id = 1500

    masked_texts: list[str] = []
    per_item_maps: list[dict[int, str]] = []
    for src in texts:
        tag_map: dict[int, str] = {}

        def _repl(match: re.Match[str]) -> str:
            nonlocal next_id
            num = match.group(0)
            tid = next_id
            next_id += 1
            tag_map[tid] = num
            return f"<ID{tid}>"

        masked_texts.append(_COMMA_NUMBER_RE.sub(_repl, src))
        per_item_maps.append(tag_map)
    return masked_texts, per_item_maps


def _restore_comma_numbers(
    sources: list[str], translations: list[str], per_item_maps: list[dict[int, str]]
) -> list[str]:
    """Restore atomically masked comma-grouped numbers and preserve tight currency spacing."""
    restored: list[str] = []
    for src, tgt, tag_map in zip(sources, translations, per_item_maps):
        out = tgt
        for tid, num in tag_map.items():
            pattern = re.compile(rf"[<\[]\s*(?:ID|ஐடி)\s*{tid}\s*[>\]]", re.IGNORECASE)
            out = pattern.sub(num, out)
            for sym in ("₹", "$", "€", "£"):
                if f"{sym}{num}" in src:
                    out = re.sub(rf"{re.escape(sym)}\s+{re.escape(num)}", f"{sym}{num}", out)
        restored.append(out)
    return restored


class IndicTrans2Provider(TranslationProvider):
    """English-to-Indic translation provider backed by AI4Bharat IndicTrans2."""

    DEFAULT_MODEL = "ai4bharat/indictrans2-en-indic-1B"
    FAST_MODEL = "ai4bharat/indictrans2-en-indic-dist-200M"

    def __init__(
        self,
        model_name: str = DEFAULT_MODEL,
        device: str | None = None,
        num_beams: int = 5,
        max_length: int = 256,
    ) -> None:
        self.model_name = model_name
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.num_beams = num_beams
        self.max_length = max_length
        self._tokenizer = None
        self._model = None
        self._processor = None
        self._lock = threading.RLock()
        self.load_time_ms: float | None = None

    def load(self) -> None:
        """Load tokenizer, model, and IndicProcessor if not already loaded."""
        with self._lock:
            if self._model is not None:
                return

            start = time.perf_counter()
            dtype = torch.float16 if self.device == "cuda" else torch.float32

            self._tokenizer = AutoTokenizer.from_pretrained(
                self.model_name,
                trust_remote_code=True,
            )
            self._model = AutoModelForSeq2SeqLM.from_pretrained(
                self.model_name,
                trust_remote_code=True,
                dtype=dtype,
            ).to(self.device)
            self._model.eval()
            self._processor = IndicProcessor(inference=True)
            self.load_time_ms = (time.perf_counter() - start) * 1000.0

    def _ensure_loaded(self) -> None:
        if self._model is None:
            self.load()

    def translate(
        self,
        text: str,
        context: dict[str, Any] | None = None,
        src_lang: str = "eng_Latn",
        tgt_lang: str = "tam_Taml",
    ) -> TranslationResult:
        """Translate a single string from src_lang to tgt_lang."""
        return self.translate_batch(
            [text],
            context=context,
            src_lang=src_lang,
            tgt_lang=tgt_lang,
        )[0]

    def translate_batch(
        self,
        texts: list[str],
        context: dict[str, Any] | None = None,
        src_lang: str = "eng_Latn",
        tgt_lang: str = "tam_Taml",
    ) -> list[TranslationResult]:
        """Translate a batch of strings from src_lang to tgt_lang safely under a lock.
        Serializes IndicProcessor (which uses an internal Queue) and GPU inference.
        """
        if not texts:
            return []

        with self._lock:
            self._ensure_loaded()
            if self.device == "cuda":
                torch.cuda.synchronize()
            start = time.perf_counter()

            protected_texts, comma_num_maps = _protect_comma_numbers(texts)
            preprocessed = self._processor.preprocess_batch(
                protected_texts,
                src_lang=src_lang,
                tgt_lang=tgt_lang,
            )
            inputs = self._tokenizer(
                preprocessed,
                truncation=True,
                padding="longest",
                return_tensors="pt",
                return_attention_mask=True,
            ).to(self.device)

            with torch.no_grad():
                generated_tokens = self._model.generate(
                    **inputs,
                    # IndicTrans2 custom modeling_indictrans.py accesses past_key_values[0][0].shape[2],
                    # which fails with transformers>=4.48 EncoderDecoderCache on step 0 when use_cache=True.
                    use_cache=False,
                    min_length=0,
                    max_length=self.max_length,
                    num_beams=self.num_beams,
                    num_return_sequences=1,
                )

            decoded = self._tokenizer.batch_decode(
                generated_tokens,
                skip_special_tokens=True,
                clean_up_tokenization_spaces=True,
            )
            translations = self._processor.postprocess_batch(decoded, lang=tgt_lang)
            translations = _restore_comma_numbers(texts, translations, comma_num_maps)
            if tgt_lang == "tam_Taml":
                translations = [
                    normalize_tamil_postprocess(src, tgt)
                    for src, tgt in zip(texts, translations)
                ]

            if self.device == "cuda":
                torch.cuda.synchronize()
            elapsed_ms = (time.perf_counter() - start) * 1000.0
        per_item_ms = elapsed_ms / len(texts)

        return [
            TranslationResult(
                source_text=src,
                translated_text=tgt,
                source_lang=src_lang,
                target_lang=tgt_lang,
                model_name=self.model_name,
                latency_ms=per_item_ms,
                device=self.device,
                metadata={"batch_size": len(texts), "context": context or {}},
            )
            for src, tgt in zip(texts, translations)
        ]
