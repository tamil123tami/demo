"""Zero-dependency safe single-pass template renderer for `{var}`, `{{var}}`, `${var}`, and `%(var)s`."""

from __future__ import annotations

import re
from typing import Any

MULTI_SYNTAX_RE = re.compile(
    r"\$\{([a-zA-Z_][a-zA-Z0-9_]*)\}"
    r"|\{\{([a-zA-Z_][a-zA-Z0-9_]*)\}\}"
    r"|%\(([a-zA-Z_][a-zA-Z0-9_]*)\)s"
    r"|\{([a-zA-Z_][a-zA-Z0-9_]*)\}"
)


class MissingVariableError(ValueError):
    """Raised when required template variable values are missing during render."""

    def __init__(self, missing: list[str]) -> None:
        self.missing = missing
        super().__init__(f"Missing required template variables: {missing}")


def extract_variables(template_text: str) -> list[str]:
    """Return unique placeholder variable names across supported syntaxes in order."""
    seen: list[str] = []
    for m in MULTI_SYNTAX_RE.finditer(template_text):
        name = m.group(1) or m.group(2) or m.group(3) or m.group(4)
        if name and name not in seen:
            seen.append(name)
    return seen


def render_template(
    template_text: str,
    variables: dict[str, Any] | None = None,
    *,
    strict: bool = True,
) -> str:
    """Safely substitute placeholders without `eval()` or `.format()`."""
    provided = variables or {}
    required = extract_variables(template_text)
    missing = [name for name in required if name not in provided or provided[name] is None]
    if strict and missing:
        raise MissingVariableError(missing)

    def _replace(match: re.Match[str]) -> str:
        name = match.group(1) or match.group(2) or match.group(3) or match.group(4)
        if name and name in provided and provided[name] is not None:
            return str(provided[name])
        return match.group(0)

    return MULTI_SYNTAX_RE.sub(_replace, template_text)
