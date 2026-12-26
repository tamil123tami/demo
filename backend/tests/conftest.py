"""Shared pytest fixtures and RUN_MODEL_TESTS=1 gating for real IndicTrans2 tests."""

from __future__ import annotations

import gc
import os
import sys
from pathlib import Path
from typing import Any, Iterator

import pytest
import torch

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))


def pytest_collection_modifyitems(items):
    if os.getenv("RUN_MODEL_TESTS") == "1":
        return
    skip = pytest.mark.skip(reason="needs the real model; set RUN_MODEL_TESTS=1")
    for item in items:
        if (
            item.path.name == "test_module1_translation.py"
            or item.name.startswith("test_1b_")
            or "provider_1b" in getattr(item, "fixturenames", ())
        ):
            item.add_marker(skip)


@pytest.fixture(scope="session")
def provider_1b() -> Iterator[Any]:  # type: ignore[name-defined]
    from app.translation.indictrans2 import IndicTrans2Provider

    provider = IndicTrans2Provider()
    provider.load()
    yield provider
    provider._model = None
    provider._tokenizer = None
    provider._processor = None
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
