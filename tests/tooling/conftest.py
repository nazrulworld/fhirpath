"""Load ``scripts/release_tools.py`` (a standalone script, not a package) for tests."""

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "release_tools.py"


@pytest.fixture(scope="session")
def rt() -> ModuleType:
    spec = importlib.util.spec_from_file_location("release_tools", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # dataclasses resolve string annotations through sys.modules
    sys.modules["release_tools"] = module
    spec.loader.exec_module(module)
    return module
