"""Generated Python code is importable with pyfory.

Needs `scripts/ci/generate.sh python` first (tests/e2e/out/python).
"""

from __future__ import annotations

import importlib
import pkgutil
import sys
from pathlib import Path
from typing import Any

import pytest

OUT = Path(__file__).resolve().parent.parent / "out" / "python"


@pytest.fixture(scope="module")
def modules() -> dict[str, Any]:
    if not OUT.is_dir():
        pytest.skip("tests/e2e/out/python missing; run scripts/ci/compile.sh python")
    pytest.importorskip("pyfory", reason="needs the e2e dependency group (uv run --group e2e)")
    sys.path.insert(0, str(OUT))
    names = [m.name for m in pkgutil.iter_modules([str(OUT)])]
    return {name: importlib.import_module(name) for name in names}


def test_all_generated_modules_import(modules: dict[str, Any]) -> None:
    assert sorted(modules) == ["demo_common", "demo_order", "demo_status"]
