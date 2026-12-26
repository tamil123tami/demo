"""Backward-compatible wrapper package; new integrations can import directly from `tamilnotify`."""

from tamilnotify.version import __version__

from .client import TamilNotifyAPIError, TamilNotifyClient, TamilNotifyError
from .renderer import MissingVariableError, extract_variables, render_template

__all__ = [
    "__version__",
    "MissingVariableError",
    "TamilNotifyAPIError",
    "TamilNotifyClient",
    "TamilNotifyError",
    "extract_variables",
    "render_template",
]
