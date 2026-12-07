"""Run foryc's compile pipeline on schemas adapted from a CodeGeneratorRequest.

foryc's CLI does the per-file work: import merging, validation, generator
calls, Go output directories, output collision checks. The plugin reuses
that code as is and only swaps out the source of the schemas:

* Every adapted file gets an empty placeholder at ``<tmp>/src/<proto name>``,
  so foryc's path-based import resolution works like it does on real files.
* ``parse_idl_file`` (imported by name into the CLI and the generators) is
  replaced during the run by a resolver that translates the adapted AST
  instead of reading the placeholder.
* ``resolve_import_path`` is replaced too: buf import paths are relative to
  the module root, while foryc tries the importing file's directory first.
* ``resolve_imports`` is wrapped to drop types that arrive twice through a
  diamond import (A imports B and C, both import D). foryc 1.7.8 appends the
  types of every import and then rejects D's types as duplicates.
* foryc's JavaScript generator writes ``<file stem>.ts`` without a directory and
  imports other modules as ``./<file stem>``, so ``v1/order.proto`` and
  ``v2/order.proto`` collide. It is patched to write next to the proto path
  (``v1/order.ts``) and to import relative to that (``../common/money``).
* foryc's Java generator writes list elements and map values as
  ``@Ref Order.Line``. A type annotation has to stand right before the simple
  name (``Order.@Ref Line``), so nested types and types from other packages do
  not compile. The generated type is corrected.
* foryc's Go generator never writes ``ref=false``. Its runtime then tracks enum,
  message, union, ``Any`` and ``bytes`` fields by default, and other languages
  cannot read the result. The tag is added.
* foryc derives the auto type id of an imported type from the importing file's
  package. JavaScript refers to imported types by id, so the ids are set per
  file, before the imports are merged.
* foryc's Kotlin and Scala generators ignore ``evolving = false``, which makes the
  messages unreadable for Dart. The annotation gets ``evolving = false``.
* foryc's Scala generator writes a oneof as a Scala ``enum``. The Fory macro then
  declares the field as an enum instead of a union, and only JVM languages can
  read the message. It becomes a ``sealed trait`` with the same cases.
* foryc's C++ generator writes ``.list(...)``/``.map(...)`` specs for lists and maps
  of messages. The runtime then takes a path that ignores ``ref`` and the type
  info of the elements, so they cannot evolve. The spec is left out.
* C++ classes with a singular message field can only be moved (``unique_ptr``).
  A class with a list or map of those still looks copyable to Fory, which then
  does not compile. Such classes are declared move-only.
* Output is written to ``<tmp>/out`` and collected afterwards.

Only files in ``file_to_generate`` produce output; their dependencies are
marked as already generated.

Files that share a package are merged into one schema first (see
:mod:`protoc_gen_fory.merge`), because foryc names most outputs after the package.
"""

from __future__ import annotations

import contextlib
import copy
import io
import posixpath
import re
import sys
import tempfile
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import fory_compiler
import fory_compiler.cli as fory_cli
from fory_compiler.frontend.proto.ast import ProtoMessage, ProtoSchema
from fory_compiler.frontend.proto.translator import ProtoTranslator
from fory_compiler.generators.base import BaseGenerator
from fory_compiler.generators.cpp import CppGenerator
from fory_compiler.generators.go import GoGenerator
from fory_compiler.generators.java import JavaGenerator
from fory_compiler.generators.javascript import JavaScriptGenerator
from fory_compiler.generators.kotlin import KotlinGenerator
from fory_compiler.generators.scala import ScalaGenerator
from fory_compiler.ir.ast import ListType, MapType, Message, NamedType, PrimitiveType, Union
from fory_compiler.ir.types import PrimitiveKind
from fory_compiler.ir.validator import SchemaValidator
from google.protobuf import descriptor_pb2

from protoc_gen_fory.adapter import TypeIndex, adapt_file, is_adapted, select_files
from protoc_gen_fory.merge import MergeError, merge_packages
from protoc_gen_fory.params import Params


class GenerationError(Exception):
    """foryc rejected the schema (reported to buf as a user error)."""


@contextlib.contextmanager
def _patched_fory(resolver: Any, src: Path, writers: dict[Path, str]) -> Iterator[None]:
    """Swap in the resolvers and record which source file wrote each output file."""

    def resolve_import_path(
        import_stmt: str, importing_file: Path, import_paths: list[Path]
    ) -> Path | None:
        candidate = (src / import_stmt).resolve()
        return candidate if candidate.exists() else None

    original_resolve_imports = fory_cli.resolve_imports

    def resolve_imports(*args: Any, **kwargs: Any) -> Any:
        schema = original_resolve_imports(*args, **kwargs)
        for attr in ("enums", "messages", "unions"):
            setattr(schema, attr, _unique_types(getattr(schema, attr)))
        return schema

    replacements = {
        "parse_idl_file": resolver,
        "resolve_import_path": resolve_import_path,
        "resolve_imports": resolve_imports,
    }
    patched: list[tuple[Any, str, Any]] = []
    for name, module in list(sys.modules.items()):
        if not (name == "fory_compiler" or name.startswith("fory_compiler.")):
            continue
        for attr, replacement in replacements.items():
            if hasattr(module, attr):
                patched.append((module, attr, getattr(module, attr)))
                setattr(module, attr, replacement)

    original_write = BaseGenerator.write_files

    def write_files(self: Any, files: Any) -> None:
        source = self.schema.source_file or "<input>"
        for file in files:
            target = (self.options.output_dir / file.path).resolve()
            previous = writers.get(target)
            if previous is not None and previous != source:
                # foryc overwrites silently; types from the earlier file are lost.
                print(
                    f"Warning: {file.path} is generated from both {previous} and "
                    f"{source}; the later one wins. Put each package in a single "
                    f".proto file for this language.",
                    file=sys.stderr,
                )
            writers[target] = source
        original_write(self, files)

    patched.append((BaseGenerator, "write_files", original_write))
    setattr(BaseGenerator, "write_files", write_files)
    for attr, replacement in _javascript_layout(src).items():
        patched.append((JavaScriptGenerator, attr, getattr(JavaScriptGenerator, attr)))
        setattr(JavaScriptGenerator, attr, replacement)
    for owner, attr, replacement in (
        (JavaGenerator, "generate_type", _java_generate_type()),
        (CppGenerator, "get_type_spec", _cpp_get_type_spec()),
        (CppGenerator, "generate_message_definition", _cpp_generate_message_definition()),
        (GoGenerator, "generate_field", _go_generate_field()),
        (KotlinGenerator, "generate_data_class", _jvm_evolving(KotlinGenerator.generate_data_class)),
        (KotlinGenerator, "generate_normal_class", _jvm_evolving(KotlinGenerator.generate_normal_class)),
        (ScalaGenerator, "generate_case_class", _jvm_evolving(ScalaGenerator.generate_case_class)),
        (ScalaGenerator, "generate_normal_class", _jvm_evolving(ScalaGenerator.generate_normal_class)),
        (ScalaGenerator, "generate_union", _scala_generate_union()),
    ):
        patched.append((owner, attr, getattr(owner, attr)))
        setattr(owner, attr, replacement)
    try:
        yield
    finally:
        for owner, attr, original in patched:
            setattr(owner, attr, original)


def _javascript_layout(src: Path) -> dict[str, Any]:
    """JavaScriptGenerator methods that keep the proto file's directory."""
    original_generate = JavaScriptGenerator.generate
    original_generate_imports = JavaScriptGenerator.generate_imports

    def directory(schema: Any) -> str:
        return Path(schema.source_file).resolve().parent.relative_to(src).as_posix()

    def generate(self: Any) -> Any:
        files = original_generate(self)
        for file in files:
            file.path = posixpath.normpath(posixpath.join(directory(self.schema), file.path))
        return files

    def module_name_for_schema(self: Any, schema: Any) -> str:
        # foryc only uses this for import specifiers, as f"./{name}".
        target = posixpath.join(directory(schema), Path(schema.source_file).stem)
        return posixpath.relpath(target, directory(self.schema))

    def generate_imports(self: Any) -> list[str]:
        return [line.replace(" from './../", " from '../") for line in original_generate_imports(self)]

    return {
        "generate": generate,
        "generate_imports": generate_imports,
        "_module_name_for_schema": module_name_for_schema,
    }


_JAVA_REF_BEFORE_QUALIFIER = re.compile(
    r"((?:@Nullable )?@Ref(?:\(enable=false\))?) ((?:\w+\.)+)(?=\w)"
)


def _java_generate_type() -> Any:
    """JavaGenerator.generate_type with ``@Ref a.b.C`` corrected to ``a.b.@Ref C``."""
    original = JavaGenerator.generate_type

    def generate_type(self: Any, *args: Any, **kwargs: Any) -> str:
        return _JAVA_REF_BEFORE_QUALIFIER.sub(r"\2\1 ", original(self, *args, **kwargs))

    return generate_type


def _cpp_get_type_spec() -> Any:
    """CppGenerator.get_type_spec without list and map specs that only wrap a default element.

    Integers are varints by default. A map with ``fixed`` or ``tagged`` keys still
    needs its spec.
    """
    original = CppGenerator.get_type_spec

    def get_type_spec(self: Any, field_type: Any, *args: Any, **kwargs: Any) -> str:
        if isinstance(field_type, ListType) and not self.get_type_spec(field_type.element_type):
            return ""
        if (
            isinstance(field_type, MapType)
            and not self.get_type_spec(field_type.value_type)
            and not self.get_type_spec(field_type.key_type).endswith((".fixed()", ".tagged()"))
        ):
            return ""
        spec: str = original(self, field_type, *args, **kwargs)
        return spec

    return get_type_spec


def _cpp_generate_message_definition() -> Any:
    """CppGenerator.generate_message_definition that declares move-only classes as such."""
    original = CppGenerator.generate_message_definition

    def generate_message_definition(
        self: Any, message: Any, parent_stack: Any, *args: Any, **kwargs: Any
    ) -> list[str]:
        lines: list[str] = original(self, message, parent_stack, *args, **kwargs)
        for field in message.fields:
            if (
                isinstance(field.field_type, MapType)
                and self.is_message_type(field.field_type.value_type, [*parent_stack, message])
                and self.get_type_spec(field.field_type)
            ):
                print(
                    f"Warning: {message.name}.{field.name}: Fory C++ ignores evolving and ref for "
                    f"messages in a map with fixed or tagged integer keys. Old readers get wrong "
                    f"data once the message has a new field. Use string or varint keys.",
                    file=sys.stderr,
                )
        if _cpp_holds_move_only_elements(self, message, parent_stack):
            name = self.get_type_identifier(message)
            start = next(i for i, line in enumerate(lines) if line.endswith(f"class {name} final {{"))
            indent = lines[start + 1].removesuffix("public:")
            lines[start + 2 : start + 2] = [
                f"{indent}{name}() = default;",
                f"{indent}{name}({name}&&) = default;",
                f"{indent}{name}& operator=({name}&&) = default;",
            ]
        return lines

    return generate_message_definition


def _cpp_holds_move_only_elements(generator: Any, message: Any, parent_stack: Any) -> bool:
    """Whether a list or map of the message holds objects that cannot be copied."""
    lineage = [*parent_stack, message]
    return any(
        _cpp_move_only(generator, field, lineage, set())
        for field in message.fields
        if isinstance(field.field_type, (ListType, MapType))
    )


def _cpp_move_only(
    generator: Any, field: Any, lineage: Any, seen: set[int], in_union: bool = False
) -> bool:
    """Whether the C++ member of a field cannot be copied. ``ref`` members are ``shared_ptr``."""
    field_type = field.field_type
    singular = isinstance(field_type, NamedType)
    if isinstance(field_type, ListType):
        ref, field_type = field.element_ref or field_type.element_ref, field_type.element_type
    elif isinstance(field_type, MapType):
        ref, field_type = field_type.value_ref, field_type.value_type
    else:
        ref = field.ref
    if ref or not isinstance(field_type, NamedType):
        return False
    target = generator.resolve_named_type(field_type.name, lineage)
    if not isinstance(target, (Message, Union)):
        return False
    if singular and not in_union and isinstance(target, Message):
        return True  # unique_ptr; unions hold their messages by value
    if id(target) in seen:
        return False
    seen.add(id(target))
    stack = generator._parent_stack_for_type(target)
    is_union = isinstance(target, Union)
    inner = stack if is_union else [*stack, target]
    return any(_cpp_move_only(generator, f, inner, seen, is_union) for f in target.fields)


_GO_TAG_START = re.compile(r'(`fory:"id=\d+(?:,nullable(?:=false)?)?)')


def _go_generate_field() -> Any:
    """GoGenerator.generate_field with ``ref=false`` on fields Go would track by default."""
    original = GoGenerator.generate_field

    def generate_field(self: Any, field: Any, *args: Any, **kwargs: Any) -> list[str]:
        lines: list[str] = original(self, field, *args, **kwargs)
        field_type = field.field_type
        tracked_by_default = isinstance(field_type, NamedType) or (
            isinstance(field_type, PrimitiveType)
            and field_type.kind in (PrimitiveKind.ANY, PrimitiveKind.BYTES)
        )
        if field.ref or not tracked_by_default:
            return lines
        return [_GO_TAG_START.sub(r"\1,ref=false", line) for line in lines]

    return generate_field


def _jvm_evolving(original: Any) -> Any:
    """Kotlin/Scala class generator that passes ``evolving = false`` on to ``@ForyStruct``."""

    def generate_class(self: Any, message: Any, *args: Any, **kwargs: Any) -> list[str]:
        lines: list[str] = original(self, message, *args, **kwargs)
        if not self.get_effective_evolving(message) and lines[0].endswith("@ForyStruct"):
            lines[0] += "(evolving = false)"
        return lines

    return generate_class


_SCALA_ENUM = re.compile(r"^( *)enum (\w+) derives ForySerializer \{$")
_SCALA_CASE = re.compile(r"^( *)case (\w+\(.*\))$")


def _scala_generate_union() -> Any:
    """ScalaGenerator.generate_union with a sealed trait instead of an enum."""
    original = ScalaGenerator.generate_union

    def generate_union(self: Any, union: Any, *args: Any, **kwargs: Any) -> list[str]:
        text = []
        for line in original(self, union, *args, **kwargs):
            if match := _SCALA_ENUM.match(line):
                indent, name = match.groups()
                text += [f"{indent}sealed trait {name} derives ForySerializer", "", f"{indent}object {name} {{"]
            else:
                text.append(_SCALA_CASE.sub(rf"\1final case class \2 extends {union.name}", line))
        return text

    return generate_union


def _unique_types(types: list[Any]) -> list[Any]:
    """Keep the first of several copies of the same declaration (same name and position).

    Two different declarations with one name keep different positions, so foryc
    still reports those as duplicates.
    """
    seen: set[tuple[Any, ...]] = set()
    unique = []
    for type_def in types:
        loc = getattr(type_def, "location", None)
        key = (
            type_def.name,
            getattr(loc, "file", None),
            getattr(loc, "line", None),
            getattr(loc, "column", None),
        )
        if loc is not None and key in seen:
            continue
        seen.add(key)
        unique.append(type_def)
    return unique


# Collision checks that foryc's CLI runs before compile_file_recursive.
_PREFLIGHT_CHECKS = {
    "csharp": fory_cli.validate_csharp_files,
    "kotlin": fory_cli.validate_kotlin_generation,
    "scala": fory_cli.validate_scala_generation,
}


def generate(
    proto_files: Sequence[descriptor_pb2.FileDescriptorProto],
    files_to_generate: Sequence[str],
    params: Params,
) -> list[tuple[str, str]]:
    """Return ``(relative path, content)`` of every generated file, sorted by path."""
    adapted_files, imports = select_files(proto_files, files_to_generate)
    index = TypeIndex(adapted_files, imports)

    with tempfile.TemporaryDirectory(prefix="protoc-gen-fory-") as tmp:
        tmp_root = Path(tmp).resolve()
        src = tmp_root / "src"
        out = tmp_root / "out"
        out.mkdir()

        by_name: dict[str, ProtoSchema] = {}
        for fd in adapted_files:
            path = src / fd.name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("")
            by_name[fd.name] = adapt_file(fd, index, str(path))
        if params.require_evolving:
            problems = [
                problem
                for name in files_to_generate
                if name in by_name
                for problem in not_evolving(name, by_name[name])
            ]
            if problems:
                raise GenerationError(
                    "\n".join(problems)
                    + "\nrequire_evolving=true: every message must be evolving "
                    "(Fory compatible mode), otherwise adding a field breaks old readers."
                )
        try:
            merge = merge_packages(by_name, params.lang)
        except MergeError as exc:
            raise GenerationError(str(exc)) from exc
        asts: dict[Path, ProtoSchema] = {
            src / name: schema for name, schema in merge.schemas.items()
        }

        go_mod = out / "go.mod"
        if params.go_module:
            go_mod.write_text(f"module {params.go_module}\n")

        def resolve(file_path: Path | str) -> Any:
            path = Path(file_path).resolve()
            ast = asts.get(path)
            if ast is None:
                raise ValueError(f"{path}: not part of the CodeGeneratorRequest")
            translator = ProtoTranslator(copy.deepcopy(ast))
            schema = translator.translate()
            for warning in translator.warnings:
                print(f"Warning: {warning}", file=sys.stderr)
            SchemaValidator(schema)._apply_type_id_defaults()
            return schema

        targets = list(
            dict.fromkeys(
                src / merge.target(name) for name in files_to_generate if is_adapted(name)
            )
        )
        already_generated = set(asts) - set(targets)

        log = io.StringIO()
        ok = True
        writers: dict[Path, str] = {}
        with _patched_fory(resolve, src, writers), contextlib.redirect_stdout(
            log
        ), contextlib.redirect_stderr(log):
            resolve_cache: dict[Path, Any] = {}
            generated_outputs: dict[Path, Path] = {}
            cpp_namespaces: dict[str, Any] = {}
            validate = _PREFLIGHT_CHECKS.get(params.lang)
            if validate is not None:
                ok = validate(targets, [src])
            for target in targets if ok else []:
                try:
                    ok = fory_cli.compile_file_recursive(
                        target,
                        {params.lang: out},
                        [src],
                        params.go_nested_type_style,
                        None,  # swift_namespace_style
                        False,  # emit_fdl
                        None,  # emit_fdl_path
                        already_generated,
                        set(),
                        resolve_cache,
                        None,  # go_module_root
                        generated_outputs,
                        cpp_namespaces,
                    )
                except fory_cli.ImportError as exc:
                    print(f"Import error: {exc}", file=sys.stderr)
                    ok = False
                if not ok:
                    break

        messages = merge.map_locations(
            log.getvalue().replace(f"{src}/", "").replace(f"{tmp_root}/", "")
        )
        if not ok:
            errors = [
                line
                for line in messages.splitlines()
                if line.strip() and not line.startswith(("Compiling ", "  Generated: ", "  Resolved "))
            ]
            raise GenerationError("\n".join(errors) or "foryc failed without a message")
        for line in messages.splitlines():
            if line.startswith(("Warning", "Error")):
                print(f"protoc-gen-fory: {line}", file=sys.stderr)

        files = []
        for path in sorted(out.rglob("*")):
            if path.is_file() and path != go_mod:
                files.append((path.relative_to(out).as_posix(), path.read_text()))
        return files


def not_evolving(name: str, schema: ProtoSchema) -> list[str]:
    """``file:line:column`` errors for messages that turn evolving off.

    Same rule as foryc's generators: the message option wins, then the file
    option, and evolving is the default.
    """
    file_default = schema.options.get("fory.evolving", True)
    problems: list[str] = []

    def visit(message: ProtoMessage, prefix: str) -> None:
        full_name = f"{prefix}{message.name}"
        if not bool(message.options.get("fory.evolving", file_default)):
            source = "message" if "fory.evolving" in message.options else "file"
            problems.append(
                f"{name}:{message.line}:{message.column}: message {full_name} is not evolving "
                f"(evolving = false set by {source} option)"
            )
        for nested in message.nested_messages:
            visit(nested, f"{full_name}.")

    for message in schema.messages:
        visit(message, "")
    return problems


def fory_compiler_version() -> str:
    return getattr(fory_compiler, "__version__", "unknown")
