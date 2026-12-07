"""Several .proto files per package: generated like one hand-joined file."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

import helpers
from protoc_gen_fory.merge import LINE_STRIDE, PER_PACKAGE_LANGUAGES

MERGE = helpers.REPO / "tests" / "merge_fixtures"
SPLIT = MERGE / "split"  # one type per file in package shop.v1
JOINED = MERGE / "joined"  # the same types in one file per package

pytestmark = pytest.mark.needs_buf


def _write(root: Path, files: dict[str, str]) -> Path:
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(content))
    return root


@pytest.mark.parametrize("lang", sorted(PER_PACKAGE_LANGUAGES))
def test_split_package_equals_foryc_on_joined_file(tmp_path: Path, lang: str) -> None:
    expected = helpers.run_foryc(JOINED, lang, tmp_path / "foryc")
    proc = helpers.run_buf(SPLIT, lang, tmp_path / "buf", check=False)
    assert proc.returncode == 0, proc.stderr
    assert "generated from both" not in proc.stderr
    actual = helpers.read_tree(tmp_path / "buf" / "buf-out")
    expected, actual = helpers.comparable(lang, expected), helpers.comparable(lang, actual)
    assert actual == expected, sorted(actual)


@pytest.mark.parametrize("lang", sorted(PER_PACKAGE_LANGUAGES))
def test_directory_strategy_gives_the_same_files(tmp_path: Path, lang: str) -> None:
    expected = helpers.run_buf(SPLIT, lang, tmp_path / "all", strategy="all")
    actual = helpers.run_buf(SPLIT, lang, tmp_path / "dir", strategy="directory")
    assert actual == expected


def test_python_module_has_every_type(tmp_path: Path) -> None:
    tree = helpers.run_buf(SPLIT, "python", tmp_path)
    module = tree["shop_v1.py"]
    for name in ("class Item", "class Order", "class Status"):
        assert name in module
    for type_id in (10, 11, 12):
        assert f"type_id={type_id})" in module


def test_java_module_registers_every_type(tmp_path: Path) -> None:
    tree = helpers.run_buf(SPLIT, "java", tmp_path)
    module = next(c for p, c in tree.items() if p.endswith("V1ForyModule.java"))
    for type_name, type_id in (("Status", 10), ("Item", 11), ("Order", 12)):
        assert f"register({type_name}.class, {type_id}L)" in module


def test_javascript_keeps_one_output_per_file(tmp_path: Path) -> None:
    tree = helpers.run_buf(SPLIT, "javascript", tmp_path)
    assert sorted(tree) == [
        "shop/common/money.ts",
        "shop/report/report.ts",
        "shop/v1/item.ts",
        "shop/v1/order.ts",
        "shop/v1/status.ts",
    ]
    assert helpers.unresolved_js_imports(tree) == []
    assert " from './item';" in tree["shop/v1/order.ts"]


def test_csharp_keeps_one_output_per_file(tmp_path: Path) -> None:
    tree = helpers.run_buf(SPLIT, "csharp", tmp_path)
    assert sorted(tree) == [
        "shop/common/Money.cs",
        "shop/report/Report.cs",
        "shop/v1/Item.cs",
        "shop/v1/Order.cs",
        "shop/v1/Status.cs",
    ]


def test_kotlin_keeps_one_module_per_file(tmp_path: Path) -> None:
    tree = helpers.run_buf(SPLIT, "kotlin", tmp_path)
    assert sorted(path for path in tree if path.endswith("ForyModule.kt")) == [
        "shop/common/MoneyForyModule.kt",
        "shop/report/ReportForyModule.kt",
        "shop/v1/ItemForyModule.kt",
        "shop/v1/OrderForyModule.kt",
        "shop/v1/StatusForyModule.kt",
    ]


def test_kotlin_collisions_are_errors(tmp_path: Path) -> None:
    """Two packages mapped to one Kotlin package, both with a type Order."""
    fixture = _write(
        tmp_path / "fx",
        {
            f"p/{v}/{v}.proto": f"""\
                syntax = "proto3";
                package p.{v};
                import "fory/options.proto";
                option (fory.file).kotlin_package = "p";
                message Order {{ string id = 1; }}
                """
            for v in ("v1", "v2")
        },
    )
    proc = helpers.run_buf(fixture, "kotlin", tmp_path / "w", check=False)
    assert proc.returncode != 0
    assert "Kotlin generated file path collision" in proc.stderr


def test_csharp_collisions_are_errors(tmp_path: Path) -> None:
    """foryc checks this in its CLI, above the functions the plugin calls."""
    fixture = _write(
        tmp_path / "fx",
        {
            f"p/{v}/{v}.proto": f"""\
                syntax = "proto3";
                package p.{v};
                option csharp_namespace = "P";
                message Order {{ string id = 1; }}
                """
            for v in ("v1", "v2")
        },
    )
    proc = helpers.run_buf(fixture, "csharp", tmp_path / "w", check=False)
    assert proc.returncode != 0
    assert "C# top-level symbol collision" in proc.stderr
    assert "P.Order: p/v1/v1.proto schema type Order, p/v2/v2.proto schema type Order" in proc.stderr


def test_errors_point_to_the_original_file_and_line(tmp_path: Path) -> None:
    fixture = _write(
        tmp_path / "fx",
        {
            "p/a.proto": 'syntax = "proto3";\npackage p;\nmessage A { int32 x = 1; }\n',
            "p/b.proto": """\
            syntax = "proto3";
            package p;
            import "google/protobuf/wrappers.proto";
            message B {
              google.protobuf.StringValue s = 1;
            }
            """,
        },
    )
    proc = helpers.run_buf(fixture, "python", tmp_path / "w", check=False)
    assert proc.returncode != 0
    assert "p/b.proto:5:3: Unknown type 'google.protobuf.StringValue'" in proc.stderr
    assert str(LINE_STRIDE) not in proc.stderr


def test_different_file_options_in_one_package_are_an_error(tmp_path: Path) -> None:
    fixture = _write(
        tmp_path / "fx",
        {
            "p/a.proto": """\
            syntax = "proto3";
            package p;
            import "fory/options.proto";
            option (fory.file).evolving = true;
            message A { int32 x = 1; }
            """,
            "p/b.proto": 'syntax = "proto3";\npackage p;\nmessage B { int32 y = 1; }\n',
        },
    )
    proc = helpers.run_buf(fixture, "java", tmp_path / "w", check=False)
    assert proc.returncode != 0
    assert "package p: p/a.proto and p/b.proto set different file options" in proc.stderr


def test_only_generated_package_files_are_merged(tmp_path: Path) -> None:
    """Excluding a file from generation still lets other files import it."""
    tree = helpers.run_buf(
        SPLIT, "python", tmp_path, inputs_exclude=["shop/report"]
    )
    assert sorted(tree) == ["shop_common.py", "shop_v1.py"]


@pytest.mark.parametrize("lang", helpers.LANGUAGES)
def test_diamond_import_across_packages(tmp_path: Path, lang: str) -> None:
    """a imports b and c, both import d: foryc 1.7.8 rejects d's types as duplicates."""
    header = 'syntax = "proto3";\npackage {};\n'
    fixture = _write(
        tmp_path / "fx",
        {
            "d/d.proto": header.format("d") + "message D { string v = 1; }\n",
            "b/b.proto": header.format("b") + 'import "d/d.proto";\nmessage B { d.D d = 1; }\n',
            "c/c.proto": header.format("c") + 'import "d/d.proto";\nmessage C { d.D d = 1; }\n',
            "a/a.proto": header.format("a")
            + 'import "b/b.proto";\nimport "c/c.proto";\nmessage A { b.B b = 1; c.C c = 2; }\n',
        },
    )
    code, _ = helpers.run_foryc(fixture, lang, tmp_path / "foryc", check=False)
    assert code != 0, "foryc fixed diamond imports; the workaround can go"
    proc = helpers.run_buf(fixture, lang, tmp_path / "w", check=False)
    assert proc.returncode == 0, proc.stderr


def test_merged_python_module_round_trips(tmp_path: Path) -> None:
    pytest.importorskip("pyfory")
    import datetime
    import importlib.util
    import sys

    helpers.run_buf(SPLIT, "python", tmp_path)
    out = tmp_path / "buf-out"
    sys.path.insert(0, str(out))
    try:
        spec = importlib.util.spec_from_file_location("shop_v1", out / "shop_v1.py")
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules["shop_v1"] = mod
        spec.loader.exec_module(mod)
        item = mod.Item(sku="TEA", quantity=2)
        # Timestamp fields default to None but are not nullable (foryc 1.7.8): set them.
        placed_at = datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)
        order = mod.Order(
            id="o1", items=[item], status=mod.Status.DONE, placed_at=placed_at, featured=item
        )
        back = mod.Order.from_bytes(order.to_bytes())
        assert back.id == "o1" and back.status == mod.Status.DONE
        assert back.items[0].sku == "TEA"
    finally:
        sys.path.remove(str(out))
        for name in ("shop_v1", "shop_common"):
            sys.modules.pop(name, None)


def test_managed_mode_per_file_outer_classname_is_fine(tmp_path: Path) -> None:
    """buf managed mode sets java_outer_classname per file (and java_multiple_files)."""
    managed = textwrap.dedent(
        """\
        managed:
          enabled: true
          override:
            - file_option: java_package_prefix
              value: org.managed
        """
    )
    for lang in sorted(PER_PACKAGE_LANGUAGES):
        tree = helpers.run_buf(SPLIT, lang, tmp_path / lang, managed=managed)
        assert tree, lang


def test_outer_classname_must_match_without_multiple_files(tmp_path: Path) -> None:
    header = 'syntax = "proto3";\npackage p;\noption java_outer_classname = "{}";\n'
    fixture = _write(
        tmp_path / "fx",
        {
            "p/a.proto": header.format("AProto") + "message A { int32 x = 1; }\n",
            "p/b.proto": header.format("BProto") + "message B { int32 y = 1; }\n",
        },
    )
    proc = helpers.run_buf(fixture, "java", tmp_path / "w", check=False)
    assert proc.returncode != 0
    assert "different file options (java_outer_classname)" in proc.stderr
