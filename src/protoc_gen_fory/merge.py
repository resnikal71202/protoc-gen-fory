"""Merge all .proto files of one package into one schema before foryc sees it.

foryc names most outputs after the *package*, not the file: the Python module,
the Rust module, the Go file, the Dart library, the C++ header and the
``<Package>ForyModule`` of Java and Scala. With several
files per package, each file's output overwrites the previous one and types are
lost (Rust and C++ fail with a path collision). protobuf style, on the other hand,
often puts one message per file.

So files that share a package are merged into one ``ProtoSchema``: the result
is the same as foryc on one hand-concatenated file. The merged schema lives at
the path of the package's first file (sorted by name); imports of the other
files are redirected there.

Line numbers of the n-th file are shifted by ``n * LINE_STRIDE`` so that error
messages can be mapped back to the original file and line
(:meth:`PackageMerge.map_locations`).

JavaScript, C# and Kotlin name their output after the file (Kotlin: the
``<File>ForyModule``) and are not merged. JavaScript files keep the proto file's directory (see :mod:`protoc_gen_fory.generate`), C# and
Kotlin files go to the directory of their namespace or package.
"""

from __future__ import annotations

import copy
import dataclasses
import re
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from fory_compiler.frontend.proto.ast import ProtoSchema

# Languages whose generated file names come from the package.
PER_PACKAGE_LANGUAGES = frozenset({"java", "python", "go", "rust", "dart", "scala", "cpp"})

LINE_STRIDE = 1_000_000


class MergeError(Exception):
    """Files of one package cannot be merged (reported to buf as a user error)."""


@dataclass
class PackageMerge:
    """Result of :func:`merge_packages`, keyed by proto file name (module-relative)."""

    schemas: dict[str, ProtoSchema]
    # Merged-away file -> file that now holds its types.
    redirects: dict[str, str] = field(default_factory=dict)
    # Representative file -> member files in merge order (index = line shift).
    groups: dict[str, list[str]] = field(default_factory=dict)

    def target(self, name: str) -> str:
        return self.redirects.get(name, name)

    def map_locations(self, text: str) -> str:
        """Rewrite ``<rep>:<shifted line>`` back to ``<member>:<line>``."""
        for rep, members in self.groups.items():

            def repl(match: re.Match[str], members: list[str] = members) -> str:
                line = int(match.group(1))
                index, original = divmod(line, LINE_STRIDE)
                if index >= len(members):
                    return match.group(0)
                return f"{members[index]}:{original}"

            text = re.sub(rf"(?<![\w/.]){re.escape(rep)}:(\d+)", repl, text)
        return text


def merge_packages(schemas: Mapping[str, ProtoSchema], lang: str) -> PackageMerge:
    """Merge files that share a (non-empty) package, for per-package languages."""
    result = PackageMerge(schemas=dict(schemas))
    if lang not in PER_PACKAGE_LANGUAGES:
        return result

    by_package: dict[str, list[str]] = defaultdict(list)
    for name, schema in schemas.items():
        if schema.package:
            by_package[schema.package].append(name)

    for package, names in sorted(by_package.items()):
        if len(names) < 2:
            continue
        members = sorted(names)
        rep = members[0]
        _check_options(package, members, schemas)

        merged = copy.deepcopy(schemas[rep])
        merged.imports = []
        merged.enums, merged.messages, merged.services = [], [], []
        for index, name in enumerate(members):
            part = copy.deepcopy(schemas[name])
            _shift_lines(part, index * LINE_STRIDE)
            merged.enums.extend(part.enums)
            merged.messages.extend(part.messages)
            merged.services.extend(part.services)
            merged.imports.extend(part.imports)
            if name != rep:
                result.redirects[name] = rep
                del result.schemas[name]
        result.schemas[rep] = merged
        result.groups[rep] = members

    # Point every import at the file that now holds the types; drop self-imports.
    for name, schema in result.schemas.items():
        seen: set[str] = set()
        imports = []
        for imp in schema.imports:
            target = result.target(imp)
            if target != name and target not in seen:
                seen.add(target)
                imports.append(target)
        schema.imports = imports
    return result


# Per-file by nature; buf managed mode sets it to <File>Proto for every file. It
# only shapes the output if java_multiple_files is off (all types nested in it).
_PER_FILE_OPTIONS = {"java_outer_classname"}


def _check_options(package: str, members: list[str], schemas: Mapping[str, ProtoSchema]) -> None:
    multiple_files = all(schemas[n].options.get("java_multiple_files") is True for n in members)
    ignored = _PER_FILE_OPTIONS if multiple_files else set()
    first = schemas[members[0]].options
    for name in members[1:]:
        other = schemas[name].options
        differing = sorted(
            k
            for k in set(first) | set(other)
            if k not in ignored and first.get(k) != other.get(k)
        )
        if differing:
            raise MergeError(
                f"package {package}: {members[0]} and {name} set different file options "
                f"({', '.join(differing)}). Files of one package are generated together, "
                f"so their file options must match."
            )


def _shift_lines(node: Any, offset: int) -> None:
    """Add ``offset`` to every ``line`` in a dataclass tree (positions of AST nodes)."""
    if offset == 0:
        return
    if isinstance(node, list):
        for item in node:
            _shift_lines(item, offset)
        return
    if not dataclasses.is_dataclass(node) or isinstance(node, type):
        return
    for f in dataclasses.fields(node):
        value = getattr(node, f.name)
        if f.name == "line" and isinstance(value, int) and value > 0:
            setattr(node, f.name, value + offset)
        elif isinstance(value, (list,)) or dataclasses.is_dataclass(value):
            _shift_lines(value, offset)
