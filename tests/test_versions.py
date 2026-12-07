"""Several major versions of one domain side by side (G1, G2).

``orders.v1.Order`` and ``orders.v2.Order`` share a name. foryc keeps them apart
without plugin changes (only JavaScript needs the plugin's directory layout):

* explicit ``(fory.message).id``: registered by number (the schema owns the ranges);
* no id: the auto id is a hash of ``<package>.<Name>``, so it differs per package;
* ``enable_auto_type_id = false`` and no id: registered by name, namespace = proto package.

``require_evolving=true`` (G2) rejects messages that turn evolving off.
"""

from __future__ import annotations

import re
import textwrap
from pathlib import Path

import pytest

import helpers

pytestmark = pytest.mark.needs_buf


def _versions(root: Path, file_options: str = "", order_options: str = "") -> Path:
    for version in ("v1", "v2"):
        path = root / "orders" / version / "order.proto"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            textwrap.dedent(
                f"""\
                syntax = "proto3";
                package orders.{version};
                import "fory/options.proto";
                {file_options}
                message Order {{
                  {order_options}
                  string id = 1;
                }}
                """
            )
        )
    return root


def _registrations(tree: dict[str, str]) -> list[str]:
    """Registration lines of Order in the generated code, one per package."""
    lines = []
    for path, content in sorted(tree.items()):
        lines += [
            f"{path}: {line.strip()}"
            for line in content.splitlines()
            if re.search(r"(?<!_)[rR]egister\w*[(<].*\b_?[oO]rder(\b|ForySchema)", line)
        ]
    return lines


@pytest.mark.parametrize("lang", ["java", "python", "dart", "javascript", "csharp"])
def test_auto_ids_differ_per_package(tmp_path: Path, lang: str) -> None:
    tree = helpers.run_buf(_versions(tmp_path / "fx"), lang, tmp_path / "w")
    ids = {re.search(r"(\d{4,})", line).group(1) for line in _registrations(tree)}  # type: ignore[union-attr]
    assert len(ids) == 2, _registrations(tree)


@pytest.mark.parametrize(
    ("lang", "v1", "v2"),
    [
        ("java", '"orders.v1", "Order"', '"orders.v2", "Order"'),
        ("python", 'name="orders.v1.Order"', 'name="orders.v2.Order"'),
        ("dart", "name: 'orders.v1.Order'", "name: 'orders.v2.Order'"),
    ],
)
def test_name_registration_uses_the_package_as_namespace(
    tmp_path: Path, lang: str, v1: str, v2: str
) -> None:
    fixture = _versions(tmp_path / "fx", "option (fory.file).enable_auto_type_id = false;")
    lines = "\n".join(_registrations(helpers.run_buf(fixture, lang, tmp_path / "w")))
    assert v1 in lines and v2 in lines, lines


@pytest.mark.parametrize("strategy", ["all", "directory"])
def test_javascript_versions_do_not_collide(tmp_path: Path, strategy: str) -> None:
    """Same file and message names in v1 and v2, with imports inside and across packages."""
    fixture = tmp_path / "fx"
    files = {"common/order.proto": ("common", "", "message Money { int64 cents = 1; }")}
    for version in ("v1", "v2"):
        package = f"orders.{version}"
        files[f"orders/{version}/order_line.proto"] = (
            package,
            'import "common/order.proto";',
            f"message OrderLine {{ string sku_{version} = 1; common.Money price = 2; }}",
        )
        # Imports common/order.proto, which has the same file name.
        files[f"orders/{version}/order.proto"] = (
            package,
            f'import "common/order.proto";\nimport "orders/{version}/order_line.proto";',
            "message Order { repeated OrderLine lines = 1; common.Money total = 2; }",
        )
    for name, (package, imports, body) in files.items():
        path = fixture / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f'syntax = "proto3";\npackage {package};\n{imports}\n{body}\n')

    tree = helpers.run_buf(fixture, "javascript", tmp_path / "w", strategy=strategy)

    assert sorted(tree) == sorted(name.replace(".proto", ".ts") for name in files)
    assert helpers.unresolved_js_imports(tree) == []
    for version in ("v1", "v2"):
        order = tree[f"orders/{version}/order.ts"]
        assert "import { OrderLine } from './order_line';" in order
        assert "import { Money } from '../../common/order';" in order
        assert f"sku{version.upper()}" in tree[f"orders/{version}/order_line.ts"]


def test_require_evolving_accepts_the_default(tmp_path: Path) -> None:
    proc = helpers.run_buf(
        _versions(tmp_path / "fx"), "java", tmp_path / "w", opts=["require_evolving=true"], check=False
    )
    assert proc.returncode == 0, proc.stderr


@pytest.mark.parametrize(
    ("file_options", "order_options", "source", "line"),
    [
        ("option (fory.file).evolving = false;", "", "file", 5),
        ("", "option (fory.message).evolving = false;", "message", 5),
    ],
)
def test_require_evolving_rejects_non_evolving_messages(
    tmp_path: Path, file_options: str, order_options: str, source: str, line: int
) -> None:
    fixture = _versions(tmp_path / "fx", file_options, order_options)
    off = helpers.run_buf(fixture, "python", tmp_path / "off", check=False)
    assert off.returncode == 0, "require_evolving is opt-in"
    proc = helpers.run_buf(
        fixture, "python", tmp_path / "on", opts=["require_evolving=true"], check=False
    )
    assert proc.returncode != 0
    for version in ("v1", "v2"):
        assert (
            f"orders/{version}/order.proto:{line}:1: message Order is not evolving "
            f"(evolving = false set by {source} option)"
        ) in proc.stderr


def test_require_evolving_overrides_by_message(tmp_path: Path) -> None:
    """A message may turn evolving back on under a non-evolving file default."""
    fixture = _versions(
        tmp_path / "fx",
        "option (fory.file).evolving = false;",
        "option (fory.message).evolving = true;",
    )
    proc = helpers.run_buf(
        fixture, "java", tmp_path / "w", opts=["require_evolving=true"], check=False
    )
    assert proc.returncode == 0, proc.stderr
