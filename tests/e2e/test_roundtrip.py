"""Roundtrip between two languages: ``scripts/ci/roundtrip.sh <writer> <reader>``.

Each language has a runner with three commands, all on a directory:

* ``write``: serialize the sample order and tree to ``order.bin`` and ``tree.bin``;
* ``check-order``: read the order and compare it with the same sample;
* ``check-tree``: read the tree. The two children and the named child must come
  back as one object (``ref = true``).

The samples have the same values in every runner.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

E2E = Path(__file__).resolve().parent

# Built by scripts/ci/compile.sh; run in tests/e2e/<lang>/.
RUNNERS = {
    "java": ["build/install/e2e/bin/e2e"],
    "go": ["./runner"],
    "rust": ["target/debug/e2e"],
    "python": [sys.executable, "runner.py"],
    "javascript": ["node_modules/.bin/tsx", "runner.ts"],
    "dart": ["dart", "run", "bin/runner.dart"],
    "kotlin": ["build/install/e2e/bin/e2e"],
    "scala": ["build/install/e2e/bin/e2e"],
    "csharp": ["dotnet", "bin/runner/e2e.dll"],
    "cpp": ["build/e2e"],
}


# Limits of the Fory 1.7.8 runtimes: (writer, reader, part) -> reason. The README
# lists them under "Known limits". A test that starts to pass fails (strict xfail),
# so a Fory update shows which entries can go.
_JS_READER = "JavaScript expects `ref` elements of lists and maps to be nullable, as Java writes them"
KNOWN_FAILURES = {
    **{
        ("rust", reader, "tree"): "Rust orders a single `ref` field differently than the JVM reads it"
        for reader in ("java", "kotlin", "scala")
    },
    ("csharp", "javascript", "order"): "C# marks all messages in lists and maps as `ref`, JavaScript expects an exact match",
    ("csharp", "cpp", "order"): "C# marks message fields as `ref`, C++ rejects the flag for a `unique_ptr`",
    **{
        (writer, "javascript", part): _JS_READER
        for writer in ("go", "rust", "python", "dart", "kotlin", "scala", "cpp")
        for part in ("order", "tree")
    },
}


def run(lang: str, command: str, directory: Path) -> None:
    cwd = E2E / lang
    argv = list(RUNNERS[lang])
    if "/" in argv[0]:
        argv[0] = str(cwd / argv[0])
    proc = subprocess.run(
        [*argv, command, str(directory)], cwd=cwd, capture_output=True, text=True, check=False
    )
    assert proc.returncode == 0, f"{lang} {command} failed:\n{proc.stdout}{proc.stderr}"


@pytest.mark.roundtrip
@pytest.mark.parametrize("part", ["order", "tree"])
def test_roundtrip(
    pair: tuple[str, str], part: str, tmp_path: Path, request: pytest.FixtureRequest
) -> None:
    writer, reader = pair
    run(writer, "write", tmp_path)
    reason = KNOWN_FAILURES.get((writer, reader, part))
    if reason:
        request.node.add_marker(pytest.mark.xfail(reason=reason, strict=True))
    run(reader, f"check-{part}", tmp_path)
