"""Safe runtime template rendering using single-pass variable substitution."""

from __future__ import annotations

import re
from typing import Any

_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")


class MissingVariableError(ValueError):
    """Raised when required `{var_name}` values are missing during render."""

    def __init__(self, missing: list[str]) -> None:
        self.missing = missing
        super().__init__(f"Missing required template variables: {missing}")


def extract_variables(template_text: str) -> list[str]:
    """Return unique variable names in order of first appearance."""
    seen: list[str] = []
    for match in _PLACEHOLDER_RE.finditer(template_text):
        name = match.group(1)
        if name not in seen:
            seen.append(name)
    return seen


def render_template(
    template_text: str,
    variables: dict[str, Any] | None = None,
    *,
    strict: bool = True,
) -> str:
    """Safely substitute `{var_name}` placeholders without eval or `.format()`.

    When `strict=True`, raises `MissingVariableError` if any required variable is missing.
    """
    provided = variables or {}
    required = extract_variables(template_text)
    missing = [name for name in required if name not in provided or provided[name] is None]
    if strict and missing:
        raise MissingVariableError(missing)

    def _replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if name in provided and provided[name] is not None:
            return str(provided[name])
        return match.group(0)

    return _PLACEHOLDER_RE.sub(_replace, template_text)
