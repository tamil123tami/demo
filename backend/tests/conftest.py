"""Skip tests that need the real IndicTrans2 model unless RUN_MODEL_TESTS=1."""

import os

import pytest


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
