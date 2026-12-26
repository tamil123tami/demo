"""Template parser and placeholder protection engine for `{var_name}` syntax."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Literal

from app.translation.base import TranslationProvider

MaskStrategy = Literal["opaque", "hinted"]

_VALID_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")
_ANY_BRACED_RE = re.compile(r"\{([^{}]*)\}")
_EXISTING_ID_TAG_RE = re.compile(r"[<\[]\s*(?:ID|ஐடி)\s*(\d+)\s*[>\]]", re.IGNORECASE)
_ENTITY_ESTIMATE_RE = re.compile(
    r"https?://\S+|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|\d+[-\/.,:']\d+|[#@]\w+"
)

# Minimal semantic hints used only when `strategy="hinted"` to disambiguate role/direction.
DEFAULT_TYPE_HINTS: dict[str, str] = {
    "merchant": "merchant",
    "app_name": "app",
}


class TemplateSyntaxError(ValueError):
    """Raised when a template has malformed, empty, or invalid `{...}` placeholders."""


class PlaceholderValidationError(ValueError):
    """Raised when translated output loses, duplicates, or corrupts placeholders."""

    def __init__(self, result: PlaceholderValidationResult) -> None:
        self.result = result
        parts: list[str] = []
        if result.missing:
            parts.append(f"missing={result.missing}")
        if result.duplicated:
            parts.append(f"duplicated={result.duplicated}")
        if result.unexpected:
            parts.append(f"unexpected={result.unexpected}")
        if result.unrestored_tags:
            parts.append(f"unrestored_tags={result.unrestored_tags}")
        super().__init__("Placeholder validation failed: " + ", ".join(parts))


@dataclass(frozen=True)
class PlaceholderSpec:
    """Single `{var_name}` occurrence inside a template."""

    name: str
    index: int
    start: int
    end: int


@dataclass(frozen=True)
class MaskedTemplate:
    """Result of masking `{var_name}` placeholders into non-colliding sentinel tags."""

    source_text: str
    masked_text: str
    strategy: MaskStrategy
    placeholders: list[PlaceholderSpec]
    tag_to_var: dict[str, str]
    tag_num_to_var: dict[int, str]
    start_id: int


@dataclass
class PlaceholderValidationResult:
    """Detailed validation result after restoring placeholders."""

    valid: bool
    restored_text: str
    expected_counts: dict[str, int]
    actual_counts: dict[str, int]
    missing: list[str] = field(default_factory=list)
    duplicated: list[str] = field(default_factory=list)
    unexpected: list[str] = field(default_factory=list)
    unrestored_tags: list[str] = field(default_factory=list)
    reordered: bool = False


class PlaceholderEngine:
    """Parses `{var_name}`, masks with non-colliding `<IDk>` tags, restores, and validates."""

    def __init__(
        self,
        min_start_id: int = 901,
        type_hints: dict[str, str] | None = None,
    ) -> None:
        self.min_start_id = min_start_id
        self.type_hints = dict(DEFAULT_TYPE_HINTS if type_hints is None else type_hints)

    def parse(self, text: str) -> list[PlaceholderSpec]:
        """Extract all `{var_name}` placeholders in order and reject malformed braces."""
        # Scan brace balance explicitly so unclosed `{` or stray `}` is caught cleanly.
        depth = 0
        for idx, ch in enumerate(text):
            if ch == "{":
                if depth > 0:
                    raise TemplateSyntaxError(f"Nested '{{' at position {idx} in template: {text!r}")
                depth += 1
            elif ch == "}":
                if depth == 0:
                    raise TemplateSyntaxError(f"Unmatched '}}' at position {idx} in template: {text!r}")
                depth -= 1
        if depth != 0:
            raise TemplateSyntaxError(f"Unclosed '{{' in template: {text!r}")

        specs: list[PlaceholderSpec] = []
        for idx, match in enumerate(_ANY_BRACED_RE.finditer(text)):
            inner = match.group(1)
            if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", inner):
                raise TemplateSyntaxError(
                    f"Invalid placeholder '{{{inner}}}' at position {match.start()} "
                    f"(expected {{var_name}})"
                )
            specs.append(
                PlaceholderSpec(
                    name=inner,
                    index=idx,
                    start=match.start(),
                    end=match.end(),
                )
            )
        return specs

    def _compute_safe_start_id(self, text: str) -> int:
        """Pick a tag start index strictly above existing `<IDn>` tags and entity counts
        so our sentinel tags never collide with IndicProcessor's `<ID1>`, `<ID2>`, ...
        """
        existing_nums = [int(m.group(1)) for m in _EXISTING_ID_TAG_RE.finditer(text)]
        entity_count = len(_ENTITY_ESTIMATE_RE.findall(text))
        safe_floor = max(existing_nums, default=0) + entity_count + 100
        return max(self.min_start_id, safe_floor)

    def mask(self, text: str, strategy: MaskStrategy = "opaque") -> MaskedTemplate:
        """Mask every `{var_name}` occurrence with a unique non-colliding `<IDk>` tag."""
        if strategy not in ("opaque", "hinted"):
            raise ValueError(f"Unsupported mask strategy: {strategy!r}")

        specs = self.parse(text)
        start_id = self._compute_safe_start_id(text)

        parts: list[str] = []
        tag_to_var: dict[str, str] = {}
        tag_num_to_var: dict[int, str] = {}
        cursor = 0

        for i, spec in enumerate(specs):
            parts.append(text[cursor : spec.start])
            tag_num = start_id + i
            tag = f"<ID{tag_num}>"
            tag_to_var[tag] = spec.name
            tag_num_to_var[tag_num] = spec.name

            if strategy == "hinted" and spec.name in self.type_hints:
                parts.append(f"{self.type_hints[spec.name]} {tag}")
            else:
                parts.append(tag)
            cursor = spec.end

        parts.append(text[cursor:])
        return MaskedTemplate(
            source_text=text,
            masked_text="".join(parts),
            strategy=strategy,
            placeholders=specs,
            tag_to_var=tag_to_var,
            tag_num_to_var=tag_num_to_var,
            start_id=start_id,
        )

    def restore(self, translated_text: str, masked: MaskedTemplate) -> str:
        """Restore issued `<IDk>` (and Tamil-transliterated `<ஐடிk>`) tags back to `{var_name}`."""
        out = translated_text
        for tag_num, var_name in masked.tag_num_to_var.items():
            pattern = re.compile(
                rf"[<\[]\s*(?:ID|ஐடி)\s*{tag_num}\s*[>\]]",
                flags=re.IGNORECASE,
            )
            out = pattern.sub(f"{{{var_name}}}", out)

        # Remove accidental space between currency symbols (e.g. `₹`) and `{var_name}`
        # when the English source has no space there.
        for var_name in {p.name for p in masked.placeholders}:
            for sym in ("₹", "$", "€", "£"):
                if f"{sym}{{{var_name}}}" in masked.source_text:
                    out = re.sub(
                        rf"{re.escape(sym)}\s+\{{{re.escape(var_name)}\}}",
                        f"{sym}{{{var_name}}}",
                        out,
                    )
        return out

    def validate(
        self,
        masked: MaskedTemplate,
        restored_text: str,
        raw_translated_text: str = "",
    ) -> PlaceholderValidationResult:
        """Verify exact multiset match of placeholders; reject missing, duplicated, or changed."""
        expected_order = [p.name for p in masked.placeholders]
        expected_counts = Counter(expected_order)

        # Find all `{...}` tokens in the restored text, including corrupted non-identifier braces.
        found_valid: list[str] = []
        unexpected: list[str] = []

        # Also catch unclosed braces in translated output.
        open_braces = restored_text.count("{")
        close_braces = restored_text.count("}")
        if open_braces != close_braces:
            unexpected.append("unbalanced_braces")

        for m in _ANY_BRACED_RE.finditer(restored_text):
            inner = m.group(1)
            if _VALID_PLACEHOLDER_RE.fullmatch(f"{{{inner}}}"):
                found_valid.append(inner)
                if inner not in expected_counts:
                    unexpected.append(inner)
            else:
                unexpected.append(f"{{{inner}}}")

        actual_counts = Counter(found_valid)
        missing = [
            name
            for name, cnt in expected_counts.items()
            for _ in range(max(0, cnt - actual_counts[name]))
        ]
        duplicated = [
            name
            for name, cnt in actual_counts.items()
            if name in expected_counts and cnt > expected_counts[name]
            for _ in range(cnt - expected_counts[name])
        ]

        # Check for leftover unmapped `<IDk>` / `<ஐடிk>` tags in the restored output.
        unrestored_tags = [
            m.group(0)
            for m in _EXISTING_ID_TAG_RE.finditer(restored_text)
            if int(m.group(1)) >= masked.start_id
        ]

        reordered = (
            not missing
            and not duplicated
            and not unexpected
            and found_valid != expected_order
        )
        valid = (
            not missing
            and not duplicated
            and not unexpected
            and not unrestored_tags
        )

        return PlaceholderValidationResult(
            valid=valid,
            restored_text=restored_text,
            expected_counts=dict(expected_counts),
            actual_counts=dict(actual_counts),
            missing=missing,
            duplicated=duplicated,
            unexpected=unexpected,
            unrestored_tags=unrestored_tags,
            reordered=reordered,
        )

    def restore_and_validate(
        self,
        masked: MaskedTemplate,
        raw_translated_text: str,
        strict: bool = True,
    ) -> PlaceholderValidationResult:
        """Restore placeholders and validate structural integrity."""
        restored = self.restore(raw_translated_text, masked)
        result = self.validate(masked, restored, raw_translated_text=raw_translated_text)
        if strict and not result.valid:
            raise PlaceholderValidationError(result)
        return result

    def translate_template(
        self,
        text: str,
        provider: TranslationProvider,
        strategy: MaskStrategy = "opaque",
        strict: bool = True,
        src_lang: str = "eng_Latn",
        tgt_lang: str = "tam_Taml",
        context: dict[str, Any] | None = None,
    ) -> PlaceholderValidationResult:
        """End-to-end Module 2 flow: parse -> mask -> translate -> restore -> validate."""
        masked = self.mask(text, strategy=strategy)
        res = provider.translate(
            masked.masked_text,
            context=context,
            src_lang=src_lang,
            tgt_lang=tgt_lang,
        )
        return self.restore_and_validate(masked, res.translated_text, strict=strict)
