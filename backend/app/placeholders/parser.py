"""Template parser and placeholder protection engine for `{var_name}`, `{{var_name}}`, `${var_name}`, and `%(var_name)s`."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Callable, Literal

if TYPE_CHECKING:
    from app.translation.base import TranslationProvider

MaskStrategy = Literal["opaque", "hinted"]
PlaceholderSyntax = Literal["curly", "double_curly", "dollar_curly", "python_percent"]

DEFAULT_PLACEHOLDER_SYNTAXES: tuple[PlaceholderSyntax, ...] = ("curly",)
ALL_PLACEHOLDER_SYNTAXES: tuple[PlaceholderSyntax, ...] = (
    "curly",
    "double_curly",
    "dollar_curly",
    "python_percent",
)

_IDENT_RE = re.compile(r"[a-zA-Z_][a-zA-Z0-9_]*")

# Shared fragment & compiled scanner ordering longest/most-specific delimiters first so
# `{var}` does not match inside `{{var}}` or `${var}`.
ANY_PLACEHOLDER_SPAN_PATTERN = (
    r"\$\{[^${}]*\}|\{\{[^{}]*\}\}|%\([^()]*\)s|\{[^{}]*\}"
)
URL_PATTERN = r"https?://[^\s<>\"{}|\\^`]+"
EMAIL_PATTERN = r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"

MULTI_SYNTAX_PLACEHOLDER_RE = re.compile(
    r"\$\{([a-zA-Z_][a-zA-Z0-9_]*)\}"
    r"|\{\{([a-zA-Z_][a-zA-Z0-9_]*)\}\}"
    r"|%\(([a-zA-Z_][a-zA-Z0-9_]*)\)s"
    r"|\{([a-zA-Z_][a-zA-Z0-9_]*)\}"
)

_ANY_SYNTAX_TOKEN_RE = re.compile(
    r"\$\{([^${}]*)\}"
    r"|\{\{([^{}]*)\}\}"
    r"|%\(([^()]*)\)s"
    r"|\{([^{}]*)\}"
)
_BROKEN_PERCENT_RE = re.compile(r"%\([^()]*\)(?!s)")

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
    """Raised when a template has malformed, empty, or invalid placeholders."""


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
    """Single placeholder occurrence inside a template."""

    name: str
    index: int
    start: int
    end: int
    raw: str = ""
    syntax: PlaceholderSyntax = "curly"

    @property
    def token(self) -> str:
        return self.raw or f"{{{self.name}}}"


@dataclass(frozen=True)
class MaskedTemplate:
    """Result of masking placeholders into non-colliding sentinel tags."""

    source_text: str
    masked_text: str
    strategy: MaskStrategy
    placeholders: list[PlaceholderSpec]
    tag_to_var: dict[str, str]
    tag_num_to_var: dict[int, str]
    start_id: int
    tag_num_to_raw: dict[int, str] = field(default_factory=dict)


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


def _match_name_and_syntax(match: re.Match[str]) -> tuple[str, PlaceholderSyntax]:
    if match.group(1) is not None:
        return match.group(1), "dollar_curly"
    if match.group(2) is not None:
        return match.group(2), "double_curly"
    if match.group(3) is not None:
        return match.group(3), "python_percent"
    return match.group(4), "curly"


def extract_variable_names(text: str) -> list[str]:
    """Return unique placeholder variable names across all supported syntaxes in order."""
    seen: list[str] = []
    for match in MULTI_SYNTAX_PLACEHOLDER_RE.finditer(text):
        name, _ = _match_name_and_syntax(match)
        if name not in seen:
            seen.append(name)
    return seen


def replace_placeholders(text: str, replacer: Callable[[str, str], str]) -> str:
    """Replace every valid placeholder across all syntaxes via `replacer(name, raw_token)`."""

    def _sub(match: re.Match[str]) -> str:
        name, _ = _match_name_and_syntax(match)
        return replacer(name, match.group(0))

    return MULTI_SYNTAX_PLACEHOLDER_RE.sub(_sub, text)


def strip_placeholders(text: str, repl: str = " ") -> str:
    """Replace all valid placeholders across all syntaxes with `repl`."""
    return MULTI_SYNTAX_PLACEHOLDER_RE.sub(repl, text)


class PlaceholderEngine:
    """Parses placeholders, masks with non-colliding `<IDk>` tags, restores, and validates."""

    def __init__(
        self,
        min_start_id: int = 901,
        type_hints: dict[str, str] | None = None,
        supported_syntaxes: tuple[PlaceholderSyntax, ...] = DEFAULT_PLACEHOLDER_SYNTAXES,
    ) -> None:
        self.min_start_id = min_start_id
        self.type_hints = dict(DEFAULT_TYPE_HINTS if type_hints is None else type_hints)
        if not supported_syntaxes:
            raise ValueError("supported_syntaxes must not be empty.")
        self.supported_syntaxes: tuple[PlaceholderSyntax, ...] = tuple(supported_syntaxes)

    def _scan_placeholders(self, text: str) -> list[PlaceholderSpec]:
        """Strictly scan `text` left-to-right for placeholders matching `self.supported_syntaxes`."""
        specs: list[PlaceholderSpec] = []
        allowed = set(self.supported_syntaxes)
        n = len(text)
        i = 0

        while i < n:
            if "dollar_curly" in allowed and text.startswith("${", i):
                close = text.find("}", i + 2)
                if close == -1:
                    raise TemplateSyntaxError(f"Unclosed '${{' at position {i} in template: {text!r}")
                inner = text[i + 2 : close]
                if "{" in inner or not _IDENT_RE.fullmatch(inner):
                    raise TemplateSyntaxError(
                        f"Invalid placeholder '${{{inner}}}' at position {i} (expected ${{var_name}})"
                    )
                specs.append(
                    PlaceholderSpec(
                        name=inner,
                        index=len(specs),
                        start=i,
                        end=close + 1,
                        raw=text[i : close + 1],
                        syntax="dollar_curly",
                    )
                )
                i = close + 1
                continue

            if "double_curly" in allowed and text.startswith("{{", i):
                close = text.find("}}", i + 2)
                if close == -1:
                    raise TemplateSyntaxError(f"Unclosed '{{{{' at position {i} in template: {text!r}")
                inner = text[i + 2 : close]
                if "{" in inner or "}" in inner or not _IDENT_RE.fullmatch(inner):
                    raise TemplateSyntaxError(
                        f"Invalid placeholder '{{{{{inner}}}}}' at position {i} (expected {{{{var_name}}}})"
                    )
                specs.append(
                    PlaceholderSpec(
                        name=inner,
                        index=len(specs),
                        start=i,
                        end=close + 2,
                        raw=text[i : close + 2],
                        syntax="double_curly",
                    )
                )
                i = close + 2
                continue

            if "python_percent" in allowed and text.startswith("%(", i):
                close = text.find(")s", i + 2)
                if close == -1:
                    raise TemplateSyntaxError(
                        f"Unclosed '%(' placeholder at position {i} in template: {text!r} (expected %(var_name)s)"
                    )
                inner = text[i + 2 : close]
                if "(" in inner or ")" in inner or not _IDENT_RE.fullmatch(inner):
                    raise TemplateSyntaxError(
                        f"Invalid placeholder '%({inner})s' at position {i} (expected %(var_name)s)"
                    )
                specs.append(
                    PlaceholderSpec(
                        name=inner,
                        index=len(specs),
                        start=i,
                        end=close + 2,
                        raw=text[i : close + 2],
                        syntax="python_percent",
                    )
                )
                i = close + 2
                continue

            if text[i] == "{":
                if "curly" not in allowed:
                    raise TemplateSyntaxError(
                        f"Single-brace placeholder '{{...}}' at position {i} is not enabled "
                        f"(supported={self.supported_syntaxes})"
                    )
                close = text.find("}", i + 1)
                if close == -1:
                    raise TemplateSyntaxError(f"Unclosed '{{' at position {i} in template: {text!r}")
                inner = text[i + 1 : close]
                if "{" in inner:
                    raise TemplateSyntaxError(f"Nested '{{' inside placeholder at position {i} in template: {text!r}")
                if not _IDENT_RE.fullmatch(inner):
                    raise TemplateSyntaxError(
                        f"Invalid placeholder '{{{inner}}}' at position {i} (expected {{var_name}})"
                    )
                specs.append(
                    PlaceholderSpec(
                        name=inner,
                        index=len(specs),
                        start=i,
                        end=close + 1,
                        raw=text[i : close + 1],
                        syntax="curly",
                    )
                )
                i = close + 1
                continue

            if text[i] == "}":
                raise TemplateSyntaxError(f"Unmatched '}}' at position {i} in template: {text!r}")

            i += 1

        return specs

    def parse(self, text: str) -> list[PlaceholderSpec]:
        """Extract all placeholders in order and reject malformed delimiter syntax."""
        return self._scan_placeholders(text)

    def _compute_safe_start_id(self, text: str) -> int:
        """Pick a tag start index strictly above existing `<IDn>` tags and entity counts
        so our sentinel tags never collide with IndicProcessor's `<ID1>`, `<ID2>`, ...
        """
        existing_nums = [int(m.group(1)) for m in _EXISTING_ID_TAG_RE.finditer(text)]
        entity_count = len(_ENTITY_ESTIMATE_RE.findall(text))
        safe_floor = max(existing_nums, default=0) + entity_count + 100
        return max(self.min_start_id, safe_floor)

    def mask(self, text: str, strategy: MaskStrategy = "opaque") -> MaskedTemplate:
        """Mask every placeholder occurrence with a unique non-colliding `<IDk>` tag."""
        if strategy not in ("opaque", "hinted"):
            raise ValueError(f"Unsupported mask strategy: {strategy!r}")

        specs = self.parse(text)
        start_id = self._compute_safe_start_id(text)

        parts: list[str] = []
        tag_to_var: dict[str, str] = {}
        tag_num_to_var: dict[int, str] = {}
        tag_num_to_raw: dict[int, str] = {}
        cursor = 0

        for i, spec in enumerate(specs):
            parts.append(text[cursor : spec.start])
            tag_num = start_id + i
            tag = f"<ID{tag_num}>"
            tag_to_var[tag] = spec.name
            tag_num_to_var[tag_num] = spec.name
            tag_num_to_raw[tag_num] = spec.token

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
            tag_num_to_raw=tag_num_to_raw,
        )

    def restore(self, translated_text: str, masked: MaskedTemplate) -> str:
        """Restore issued `<IDk>` (and Tamil-transliterated `<ஐடிk>`) tags back to original syntax."""
        out = translated_text
        raw_map = masked.tag_num_to_raw or {
            tag_num: f"{{{var_name}}}"
            for tag_num, var_name in masked.tag_num_to_var.items()
        }
        for tag_num, raw_token in raw_map.items():
            pattern = re.compile(
                rf"[<\[]\s*(?:ID|ஐடி)\s*{tag_num}\s*[>\]]",
                flags=re.IGNORECASE,
            )
            out = pattern.sub(lambda _m, tok=raw_token: tok, out)

        # Remove accidental space between currency symbols (e.g. `₹`) and placeholder
        # when the English source has no space there.
        for raw_token in set(raw_map.values()):
            for sym in ("₹", "$", "€", "£"):
                if f"{sym}{raw_token}" in masked.source_text:
                    out = re.sub(
                        rf"{re.escape(sym)}\s+{re.escape(raw_token)}",
                        f"{sym}{raw_token}",
                        out,
                    )
        return out

    def validate(
        self,
        masked: MaskedTemplate,
        restored_text: str,
        raw_translated_text: str = "",
    ) -> PlaceholderValidationResult:
        """Verify exact multiset match of placeholder names and original delimiter syntaxes."""
        expected_order = [p.name for p in masked.placeholders]
        expected_counts = Counter(expected_order)
        expected_raw_counts = Counter(p.token for p in masked.placeholders)

        found_valid: list[str] = []
        found_raws: list[str] = []
        unexpected: list[str] = []

        if restored_text.count("{") != restored_text.count("}"):
            unexpected.append("unbalanced_braces")

        for broken_pct in _BROKEN_PERCENT_RE.finditer(restored_text):
            unexpected.append(broken_pct.group(0))

        for m in _ANY_SYNTAX_TOKEN_RE.finditer(restored_text):
            raw = m.group(0)
            if m.group(1) is not None:
                inner, syn = m.group(1), "dollar_curly"
            elif m.group(2) is not None:
                inner, syn = m.group(2), "double_curly"
            elif m.group(3) is not None:
                inner, syn = m.group(3), "python_percent"
            else:
                inner, syn = m.group(4), "curly"

            if syn in self.supported_syntaxes and _IDENT_RE.fullmatch(inner):
                if raw in expected_raw_counts:
                    found_valid.append(inner)
                    found_raws.append(raw)
                elif inner in expected_counts:
                    # Same variable name, wrong delimiter syntax (e.g. `{{var}}` became `{var}`)
                    unexpected.append(raw)
                else:
                    found_valid.append(inner)
                    unexpected.append(inner)
            else:
                unexpected.append(raw)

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

        # Also catch syntax-level count mismatches when a template uses mixed delimiters for the same var.
        actual_raw_counts = Counter(found_raws)
        for raw_tok, cnt in actual_raw_counts.items():
            if raw_tok in expected_raw_counts and cnt > expected_raw_counts[raw_tok]:
                if raw_tok not in unexpected:
                    unexpected.append(raw_tok)

        # Detect both leftover masking tags (`>= masked.start_id`) and any unexpected
        # `<IDk>` / `<ஐடிk>` tags hallucinated or left behind by the translator beyond
        # what existed in the original source text.
        src_tag_counts = Counter(
            (m.group(1) for m in _EXISTING_ID_TAG_RE.finditer(masked.source_text))
        )
        seen_tag_counts: Counter[str] = Counter()
        unrestored_tags: list[str] = []
        for m in _EXISTING_ID_TAG_RE.finditer(restored_text):
            num_str = m.group(1)
            seen_tag_counts[num_str] += 1
            if int(num_str) >= masked.start_id or seen_tag_counts[num_str] > src_tag_counts[num_str]:
                unrestored_tags.append(m.group(0))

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
        context: dict | None = None,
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
