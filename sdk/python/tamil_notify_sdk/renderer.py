"""Re-export single-pass renderer from `tamilnotify.renderer`."""

from tamilnotify.renderer import (
    MULTI_SYNTAX_RE,
    MissingVariableError,
    extract_variables,
    render_template,
)

__all__ = [
    "MULTI_SYNTAX_RE",
    "MissingVariableError",
    "extract_variables",
    "render_template",
]
