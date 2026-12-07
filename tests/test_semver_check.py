from pathlib import Path

import helpers
import pytest
from google.protobuf import descriptor_pb2
from protoc_gen_fory.semver_check import Bump, compare, load_schema, main, required_bump

BASE = """\
syntax = "proto3";
package shop.v1;

import "fory/options.proto";

enum Status {
  option (fory.enum).id = 100;
  STATUS_UNSPECIFIED = 0;
  STATUS_OPEN = 1;
}

message Item {
  string sku = 1;
}

message Order {
  option (fory.message).id = 101;
  string order_id = 1;
  sint32 count = 2;
  Status status = 3;
  repeated Item items = 4;
  map<string, sint32> stock = 5;
  optional string note = 6;
  oneof payment {
    string card = 7;
    string voucher = 8;
  }
  message Nested {
    string x = 1;
  }
}

message Frozen {
  option (fory.message).evolving = false;
  string x = 1;
}
"""
V2 = 'syntax = "proto3";\npackage shop.v2;\nmessage Order {\n  string order_id = 1;\n}\n'

pytestmark = [
    pytest.mark.needs_buf,
    pytest.mark.skipif(not helpers.buf_available(), reason="buf not on PATH"),
]


def image(work: Path, **files: str) -> descriptor_pb2.FileDescriptorSet:
    src = work / "src"
    for name, text in files.items():
        path = src / "shop" / name / "shop.proto"
        path.parent.mkdir(parents=True)
        path.write_text(text)
    return helpers.buf_image(src, work)


@pytest.fixture(scope="module")
def base(tmp_path_factory: pytest.TempPathFactory) -> descriptor_pb2.FileDescriptorSet:
    return image(tmp_path_factory.mktemp("base"), v1=BASE)


@pytest.mark.parametrize(
    ("old", "new", "bump", "text"),
    [
        # patch
        ("message Item {", "// A comment.\nmessage Item {", Bump.PATCH, None),
        ("string sku = 1;", "string sku = 1 [(fory.field).deprecated = true];", Bump.PATCH, None),
        ("string sku = 1;", "reserved 9;\n  string sku = 1;", Bump.PATCH, None),
        ("message Item {", "message Item {\n  option (fory.message).evolving = true;", Bump.PATCH, None),
        # minor
        ("string sku = 1;", "string sku = 1;\n  string name = 2;", Bump.MINOR, "shop.v1.Item.name = 2 added"),
        ("message Item {", "message Extra {}\nmessage Item {", Bump.MINOR, "message shop.v1.Extra added"),
        ("message Item {", "enum Kind { KIND_UNSPECIFIED = 0; }\nmessage Item {", Bump.MINOR, "enum shop.v1.Kind added"),
        ("string sku = 1;", "string sku = 1;\n  oneof size { string s = 2; string l = 3; }", Bump.MINOR, "shop.v1.Item.s = 2 added"),
        # forbidden: enum values and oneof cases that old readers do not know
        ("STATUS_OPEN = 1;", "STATUS_OPEN = 1;\n  STATUS_DONE = 2;", Bump.FORBIDDEN, "STATUS_DONE = 2 added: old readers fail or misread it"),
        ("string voucher = 8;", "string voucher = 8;\n    string cash = 9;", Bump.FORBIDDEN, "cash = 9 added to oneof payment"),
        # forbidden: enums
        ("  STATUS_OPEN = 1;\n", "", Bump.FORBIDDEN, "STATUS_OPEN = 1 removed or renamed"),
        ("STATUS_OPEN = 1;", "STATUS_OPEN = 2;", Bump.FORBIDDEN, "number changed from 1 to 2"),
        ("(fory.enum).id = 100", "(fory.enum).id = 110", Bump.FORBIDDEN, "from id 100 to id 110"),
        # forbidden: fields
        ("  string order_id = 1;\n", "", Bump.FORBIDDEN, "order_id = 1 removed"),
        ("string order_id = 1;", "string id = 1;", Bump.FORBIDDEN, "order_id = 1 renamed to id"),
        ("string order_id = 1;", "string order_id = 9;", Bump.FORBIDDEN, "order_id = 1 removed"),
        ("sint32 count", "sint64 count", Bump.FORBIDDEN, "from sint32 to sint64"),
        ("sint32 count", "optional sint32 count", Bump.FORBIDDEN, "from sint32 to optional sint32"),
        ("repeated Item items", "Item items", Bump.FORBIDDEN, "from repeated shop.v1.Item to shop.v1.Item"),
        ("map<string, sint32>", "map<string, string>", Bump.FORBIDDEN, "from map<string, sint32> to map<string, string>"),
        ("oneof payment", "oneof paid_by", Bump.FORBIDDEN, "oneof changed from payment to paid_by"),
        ("Item items = 4;", "Item items = 4 [(fory.field).ref = true];", Bump.FORBIDDEN, "option ref changed from unset to True"),
        # forbidden: types
        ("  message Nested {\n    string x = 1;\n  }\n", "", Bump.FORBIDDEN, "message shop.v1.Order.Nested removed"),
        ("(fory.message).id = 101", "(fory.message).id = 111", Bump.FORBIDDEN, "from id 101 to id 111"),
        ("message Item {", 'message Item {\n  option (fory.message).alias = "Thing";', Bump.FORBIDDEN, "from auto id to auto id of alias Thing"),
        ("enum Status {", "option (fory.file).enable_auto_type_id = false;\nenum Status {", Bump.FORBIDDEN, "from auto id to name"),
        ("enum Status {", "option (fory.file).evolving = false;\nenum Status {", Bump.FORBIDDEN, "message shop.v1.Item: evolving changed from true to false"),
        ("evolving = false;\n  string x = 1;", "evolving = false;\n  string x = 1;\n  string y = 2;", Bump.FORBIDDEN, "y = 2 added to a message that is not evolving"),
    ],
)  # fmt: skip
def test_rules(
    base: descriptor_pb2.FileDescriptorSet,
    tmp_path: Path,
    old: str,
    new: str,
    bump: Bump,
    text: str | None,
) -> None:
    assert BASE.count(old) == 1, old
    changes = compare(load_schema(base), load_schema(image(tmp_path, v1=BASE.replace(old, new))))
    assert required_bump(changes) is bump, changes
    if text is None:
        assert changes == []
    else:
        assert any(text in change.text for change in changes), changes


def test_packages(base: descriptor_pb2.FileDescriptorSet, tmp_path: Path) -> None:
    v1 = load_schema(base)
    both = load_schema(image(tmp_path / "both", v1=BASE, v2=V2))
    v2 = load_schema(image(tmp_path / "v2", v2=V2))
    assert set(both) == {"shop.v1", "shop.v2"}  # not fory, not google.protobuf

    assert [(c.bump, c.text) for c in compare(v1, both)] == [(Bump.MINOR, "package shop.v2 added")]
    assert [(c.bump, c.text) for c in compare(both, v2)] == [(Bump.MAJOR, "package shop.v1 removed")]


def test_cli(
    base: descriptor_pb2.FileDescriptorSet, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    old, new, bad = (str(tmp_path / name) for name in ("old.binpb", "new.binpb", "bad.binpb"))
    Path(old).write_bytes(base.SerializeToString())
    Path(new).write_bytes(image(tmp_path / "n", v1=BASE, v2=V2).SerializeToString())
    closed = BASE.replace("STATUS_OPEN = 1;", "STATUS_OPEN = 1;\n  STATUS_DONE = 2;")
    Path(bad).write_bytes(image(tmp_path / "b", v1=closed).SerializeToString())

    assert main([old, new]) == 0
    assert "required bump: minor" in capsys.readouterr().out
    assert main([old, new, "--from", "v1.1.3", "--to", "v1.2.0"]) == 0
    assert "next version: 1.2.0 or higher" in capsys.readouterr().out
    assert main([old, new, "--from", "1.1.3", "--to", "2.0.0"]) == 0
    assert main([old, new, "--from", "1.1.3", "--to", "1.1.4"]) == 1
    assert "1.1.4 is too low after 1.1.3: needs a minor bump (1.2.0)" in capsys.readouterr().err
    assert main([old, old, "--from", "1.1.3", "--to", "1.1.4"]) == 0
    assert main([old, old, "--from", "1.1.3", "--to", "1.1.3"]) == 1
    assert main([old, bad, "--from", "1.1.3", "--to", "2.0.0"]) == 1
    assert "add a new package (vN+1)" in capsys.readouterr().err


def test_cli_rejects_bad_input(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    empty, garbage = tmp_path / "empty", tmp_path / "garbage"
    empty.write_bytes(b"")
    garbage.write_bytes(b"\xff\xff\xff")
    for path, message in ((empty, "no messages or enums"), (garbage, ""), (tmp_path / "x", "No such")):
        assert main([str(path), str(path)]) == 2
        assert message in capsys.readouterr().err
    for args in (["--to", "1.0.0"], ["--from", "1.0"]):
        with pytest.raises(SystemExit) as exc:
            main([str(empty), str(empty), *args])
        assert exc.value.code == 2
