"""Safe runtime template rendering using single-pass multi-syntax substitution."""

from __future__ import annotations

from typing import Any

from app.placeholders import extract_variable_names, replace_placeholders


class MissingVariableError(ValueError):
    """Raised when required template variable values are missing during render."""

    def __init__(self, missing: list[str]) -> None:
        self.missing = missing
        super().__init__(f"Missing required template variables: {missing}")


def extract_variables(template_text: str) -> list[str]:
    """Return unique variable names in order of first appearance across supported syntaxes."""
    return extract_variable_names(template_text)


def render_template(
    template_text: str,
    variables: dict[str, Any] | None = None,
    *,
    strict: bool = True,
) -> str:
    """Safely substitute `{var_name}`, `{{var_name}}`, `${var_name}`, and `%(var_name)s`
    without eval or `.format()`. Raises `MissingVariableError` if `strict=True` and any
    required variable is missing.
    """
    provided = variables or {}
    required = extract_variables(template_text)
    missing = [name for name in required if name not in provided or provided[name] is None]
    if strict and missing:
        raise MissingVariableError(missing)

    def _replace(name: str, raw: str) -> str:
        if name in provided and provided[name] is not None:
            return str(provided[name])
        return raw

    return replace_placeholders(template_text, _replace)
