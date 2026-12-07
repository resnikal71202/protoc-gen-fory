"""foryc 1.7.8 bugs that the plugin corrects (see the docstring of generate.py)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import helpers

pytestmark = pytest.mark.needs_buf

MULTI = helpers.FIXTURES / "multi"


def test_java_ref_annotation_stands_before_the_simple_name(tmp_path: Path) -> None:
    order = helpers.run_buf(MULTI, "java", tmp_path)["com/example/demo/order/Order.java"]
    assert "private List<Order.@Ref Line> lines;" in order
    assert "private Map<String, com.example.demo.common.@Ref(enable=false) Money> totals;" in order
    assert "private Map<@UInt32Type Long, Order.@Ref(enable=false) Line> linesByPos;" in order
    assert not re.search(r"@Ref(\(enable=false\))? \w+\.", order)


def test_go_fields_without_ref_are_not_tracked(tmp_path: Path) -> None:
    tree = helpers.run_buf(MULTI, "go", tmp_path)
    tags = dict(re.findall(r'^\t(\w+) .*`fory:"([^"]*)"`$', tree["order/demo_order.go"], re.MULTILINE))
    assert tags["Price"] == "id=2,nullable,ref=false"  # message
    assert tags["Status"] == "id=6,ref=false"  # enum
    assert tags["Payment"] == "id=7,nullable,ref=false"  # oneof
    assert tags["Blob"] == "id=15,ref=false,type=bytes"
    assert tags["Parent"] == "id=1,nullable,ref"  # weak_ref = true
    assert tags["Tags"] == "id=14"


def test_javascript_refers_to_imported_types_by_their_own_id(tmp_path: Path) -> None:
    tree = helpers.run_buf(MULTI, "javascript", tmp_path)
    source = "\n".join(tree.values())
    registered = set(re.findall(r"register\(__foryRuntime\$Type\.struct\((\d+), ", source))
    referenced = set(re.findall(r"__foryRuntime\$Type\.struct\((\d+)\)", source))
    assert referenced
    assert referenced <= registered


@pytest.mark.parametrize(("lang", "extension"), [("kotlin", "kt"), ("scala", "scala")])
def test_kotlin_and_scala_keep_evolving_false(tmp_path: Path, lang: str, extension: str) -> None:
    tree = helpers.run_buf(MULTI, lang, tmp_path)
    assert "@ForyStruct(evolving = false)\n" in tree[f"demo/order/Iban.{extension}"]
    assert "@ForyStruct\n" in tree[f"demo/order/Order.{extension}"]


def test_scala_oneof_is_a_sealed_trait(tmp_path: Path) -> None:
    order = helpers.run_buf(MULTI, "scala", tmp_path)["demo/order/Order.scala"]
    assert "    sealed trait Payment derives ForySerializer\n\n    object Payment {\n" in order
    assert "        final case class CardToken(value: String) extends Payment\n" in order
    assert "final case class Iban(value: _root_.demo.order.Iban) extends Payment\n" in order
    assert "        enum Kind {" in order  # proto enums stay enums
