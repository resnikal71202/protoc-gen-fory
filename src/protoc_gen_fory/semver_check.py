"""Compute the SemVer bump that a schema change needs under Fory's rules.

    fory-semver-check OLD.binpb NEW.binpb [--from 1.1.0 [--to 1.2.0]]

The inputs are descriptor sets (``buf build proto -o old.binpb``). The packages
are the major versions of the schema (``acme.orders.v1``, ``acme.orders.v2``):

* no change that Fory sees                         -> patch
* new package, type, or field of an evolving type  -> minor
* package removed                                  -> major
* anything else inside a package                   -> forbidden, add package vN+1

Stricter than ``buf breaking`` where Fory readers are stricter than protobuf's:
most generated readers fail on an enum value or oneof case they do not know, and
Rust silently reads an unknown enum value as the default (README, "SemVer check").
"""

from __future__ import annotations

import argparse
import enum
import io
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from google.protobuf import descriptor_pb2
from google.protobuf.message import DecodeError

# Importing options registers the fory extensions before the inputs are parsed.
from protoc_gen_fory.options import (
    OptionDict,
    enum_options,
    field_options,
    file_options,
    message_options,
)

# Dependencies, not part of the checked schema.
_IGNORED_PACKAGES = {"fory", "google.protobuf"}

_FieldProto = descriptor_pb2.FieldDescriptorProto
_VERSION = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")
Version = tuple[int, int, int]


class Bump(enum.IntEnum):
    PATCH = 0
    MINOR = 1
    MAJOR = 2
    FORBIDDEN = 3


@dataclass(frozen=True)
class Change:
    bump: Bump
    text: str


@dataclass(frozen=True)
class Field:
    name: str
    type: str
    oneof: str | None
    options: OptionDict


@dataclass(frozen=True)
class Type:
    kind: str  # "message" or "enum"
    registration: str
    options: OptionDict
    evolving: bool = True
    fields: dict[int, Field] = field(default_factory=dict)
    values: dict[str, int] = field(default_factory=dict)


# package -> full type name -> type
Schema = dict[str, dict[str, Type]]


def load_schema(files: descriptor_pb2.FileDescriptorSet) -> Schema:
    schema: Schema = {}
    for fd in files.file:
        if fd.package in _IGNORED_PACKAGES or not (fd.message_type or fd.enum_type):
            continue
        types = schema.setdefault(fd.package, {})
        prefix = f"{fd.package}." if fd.package else ""
        options = file_options(fd)
        for enum_type in fd.enum_type:
            types[prefix + enum_type.name] = _enum(enum_type, options)
        for message in fd.message_type:
            _add_message(types, message, prefix, options)
    return schema


def compare(old: Schema, new: Schema) -> list[Change]:
    """Changes from old to new, most severe first."""
    changes: list[Change] = []
    for package in sorted(old.keys() | new.keys()):
        if package not in new:
            changes.append(Change(Bump.MAJOR, f"package {package} removed"))
        elif package not in old:
            changes.append(Change(Bump.MINOR, f"package {package} added"))
        else:
            changes += _compare_package(old[package], new[package])
    return sorted(changes, key=lambda change: -change.bump)


def required_bump(changes: list[Change]) -> Bump:
    return max((change.bump for change in changes), default=Bump.PATCH)


# --- descriptors -> Type -----------------------------------------------------


def _enum(proto: descriptor_pb2.EnumDescriptorProto, file_opts: OptionDict) -> Type:
    options = enum_options(proto)
    return Type(
        kind="enum",
        registration=_registration(options, file_opts),
        options={},
        values={value.name: value.number for value in proto.value},
    )


def _add_message(
    types: dict[str, Type],
    proto: descriptor_pb2.DescriptorProto,
    prefix: str,
    file_opts: OptionDict,
) -> None:
    name = prefix + proto.name
    options = message_options(proto)
    map_entries = {
        f".{name}.{nested.name}": nested
        for nested in proto.nested_type
        if nested.options.map_entry
    }
    types[name] = Type(
        kind="message",
        registration=_registration(options, file_opts),
        options={
            "use_record_for_java": bool(
                options.get(
                    "fory.use_record_for_java",
                    file_opts.get("fory.use_record_for_java_message", False),
                )
            )
        },
        # Same rule as generate.not_evolving: message option, file option, default on.
        evolving=bool(options.get("fory.evolving", file_opts.get("fory.evolving", True))),
        fields={f.number: _field(f, proto, map_entries) for f in proto.field},
    )
    for enum_type in proto.enum_type:
        types[f"{name}.{enum_type.name}"] = _enum(enum_type, file_opts)
    for nested in proto.nested_type:
        if not nested.options.map_entry:
            _add_message(types, nested, f"{name}.", file_opts)


def _registration(options: OptionDict, file_opts: OptionDict) -> str:
    """How Fory identifies the type on the wire."""
    if "fory.id" in options:
        return f"id {options['fory.id']}"
    if file_opts.get("fory.enable_auto_type_id", True):
        alias = options.get("fory.alias")
        return f"auto id of alias {alias}" if alias else "auto id"
    namespace = options.get("fory.namespace")
    return f"name in namespace {namespace}" if namespace else "name"


def _field(
    proto: _FieldProto,
    message: descriptor_pb2.DescriptorProto,
    map_entries: dict[str, descriptor_pb2.DescriptorProto],
) -> Field:
    entry = map_entries.get(proto.type_name)
    if entry is not None:
        type_ = f"map<{_type_name(entry.field[0])}, {_type_name(entry.field[1])}>"
    elif proto.label == _FieldProto.LABEL_REPEATED:
        type_ = f"repeated {_type_name(proto)}"
    elif proto.proto3_optional:
        type_ = f"optional {_type_name(proto)}"
    else:
        type_ = _type_name(proto)
    # proto3 optional fields sit in a synthetic oneof.
    in_oneof = proto.HasField("oneof_index") and not proto.proto3_optional
    return Field(
        name=proto.name,
        type=type_,
        oneof=message.oneof_decl[proto.oneof_index].name if in_oneof else None,
        options={
            key.removeprefix("fory."): value
            for key, value in field_options(proto).items()
            if key.startswith("fory.") and key != "fory.deprecated"
        },
    )


def _type_name(proto: _FieldProto) -> str:
    if proto.type_name:
        return proto.type_name.removeprefix(".")
    return _FieldProto.Type.Name(proto.type).removeprefix("TYPE_").lower()


# --- comparison --------------------------------------------------------------


def _compare_package(old: dict[str, Type], new: dict[str, Type]) -> list[Change]:
    changes: list[Change] = []
    for name in sorted(old.keys() | new.keys()):
        before, after = old.get(name), new.get(name)
        if before is None:
            assert after is not None
            changes.append(Change(Bump.MINOR, f"{after.kind} {name} added"))
        elif after is None:
            changes.append(_forbidden(f"{before.kind} {name} removed"))
        elif before.kind != after.kind:
            changes.append(_forbidden(f"{name} changed from {before.kind} to {after.kind}"))
        else:
            changes += _compare_type(name, before, after)
    return changes


def _compare_type(name: str, old: Type, new: Type) -> list[Change]:
    changes: list[Change] = []
    if old.registration != new.registration:
        changes.append(
            _forbidden(
                f"{old.kind} {name}: type registration changed "
                f"from {old.registration} to {new.registration}"
            )
        )
    if old.evolving != new.evolving:
        changes.append(
            _forbidden(
                f"message {name}: evolving changed "
                f"from {str(old.evolving).lower()} to {str(new.evolving).lower()}"
            )
        )
    changes += _compare_options(f"message {name}", old.options, new.options)
    changes += _compare_fields(name, old, new)
    changes += _compare_values(name, old.values, new.values)
    return changes


def _compare_fields(name: str, old: Type, new: Type) -> list[Change]:
    changes: list[Change] = []
    old_oneofs = {f.oneof for f in old.fields.values() if f.oneof}
    for number in sorted(old.fields.keys() | new.fields.keys()):
        before, after = old.fields.get(number), new.fields.get(number)
        if before is None:
            assert after is not None
            where = f"{name}.{after.name} = {number}"
            if not old.evolving:
                changes.append(_forbidden(f"field {where} added to a message that is not evolving"))
            elif after.oneof in old_oneofs:
                changes.append(
                    _forbidden(f"field {where} added to oneof {after.oneof}: old readers fail or misread it")
                )
            else:
                changes.append(Change(Bump.MINOR, f"field {where} added"))
            continue
        where = f"field {name}.{before.name} = {number}"
        if after is None:
            changes.append(_forbidden(f"{where} removed"))
            continue
        if before.name != after.name:
            changes.append(_forbidden(f"{where} renamed to {after.name}"))
        if before.type != after.type:
            changes.append(
                _forbidden(f"{where}: type changed from {before.type} to {after.type}")
            )
        if before.oneof != after.oneof:
            changes.append(
                _forbidden(
                    f"{where}: oneof changed from {before.oneof or 'none'} to {after.oneof or 'none'}"
                )
            )
        changes += _compare_options(where, before.options, after.options)
    return changes


def _compare_values(name: str, old: dict[str, int], new: dict[str, int]) -> list[Change]:
    changes: list[Change] = []
    for value in sorted(old.keys() | new.keys(), key=lambda v: (old.get(v, new.get(v, 0)), v)):
        before, after = old.get(value), new.get(value)
        if before is None:
            changes.append(
                _forbidden(f"enum value {name}.{value} = {after} added: old readers fail or misread it")
            )
        elif after is None:
            changes.append(_forbidden(f"enum value {name}.{value} = {before} removed or renamed"))
        elif before != after:
            changes.append(
                _forbidden(f"enum value {name}.{value}: number changed from {before} to {after}")
            )
    return changes


def _compare_options(where: str, old: OptionDict, new: OptionDict) -> list[Change]:
    return [
        _forbidden(
            f"{where}: option {key} changed "
            f"from {old.get(key, 'unset')} to {new.get(key, 'unset')}"
        )
        for key in sorted(old.keys() | new.keys())
        if old.get(key) != new.get(key)
    ]


def _forbidden(text: str) -> Change:
    return Change(Bump.FORBIDDEN, text)


# --- versions ----------------------------------------------------------------


def parse_version(text: str) -> Version:
    match = _VERSION.fullmatch(text)
    if match is None:
        raise argparse.ArgumentTypeError(f"{text!r} is not X.Y.Z or vX.Y.Z")
    return int(match[1]), int(match[2]), int(match[3])


def next_version(version: Version, bump: Bump) -> Version:
    major, minor, patch = version
    if bump is Bump.MAJOR:
        return major + 1, 0, 0
    if bump is Bump.MINOR:
        return major, minor + 1, 0
    return major, minor, patch + 1


def _format(version: Version) -> str:
    return ".".join(map(str, version))


# --- CLI ---------------------------------------------------------------------


def _read(path: Path) -> Schema:
    files = descriptor_pb2.FileDescriptorSet.FromString(path.read_bytes())
    schema = load_schema(files)
    if not schema:
        raise ValueError("no messages or enums")
    return schema


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="fory-semver-check",
        description="Compute the SemVer bump a schema change needs under Fory's rules.",
        epilog="Exit status: 0 ok, 1 forbidden change or --to too low, 2 usage or input error.",
    )
    # Piped stdout (CI) is block-buffered: keep the changes above the error.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(line_buffering=True)
    parser.add_argument("old", type=Path, help="descriptor set of the last release (buf build -o)")
    parser.add_argument("new", type=Path, help="descriptor set to check")
    parser.add_argument(
        "--from", dest="from_", type=parse_version, metavar="X.Y.Z", help="version of OLD"
    )
    parser.add_argument(
        "--to", type=parse_version, metavar="X.Y.Z", help="version of NEW; fails if it is too low"
    )
    args = parser.parse_args(argv)
    if args.to and not args.from_:
        parser.error("--to needs --from")

    schemas: list[Schema] = []
    for path in (args.old, args.new):
        try:
            schemas.append(_read(path))
        except (OSError, DecodeError, ValueError) as exc:
            print(f"error: {path}: {exc}", file=sys.stderr)
            return 2

    changes = compare(*schemas)
    for change in changes:
        print(f"{change.bump.name.lower():<9}  {change.text}")
    bump = required_bump(changes)
    if bump is Bump.FORBIDDEN:
        print("error: forbidden within a package; add a new package (vN+1) instead", file=sys.stderr)
        return 1
    print(f"required bump: {bump.name.lower()}")
    if args.from_:
        lowest = next_version(args.from_, bump)
        print(f"next version: {_format(lowest)} or higher")
        if args.to and args.to < lowest:
            print(
                f"error: {_format(args.to)} is too low after {_format(args.from_)}: "
                f"needs a {bump.name.lower()} bump ({_format(lowest)})",
                file=sys.stderr,
            )
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
