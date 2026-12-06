# protoc-gen-fory

A [buf](https://buf.build) / protoc plugin that generates [Apache Fory](https://fory.apache.org)
serialization code from `.proto` files.

`.proto` files stay the single source of truth. buf handles them (format, lint,
breaking changes, dependencies, BSR) and `buf generate` produces Fory code next
to your other plugins:

- **One command:** Fory code comes out of `buf generate` together with everything else.
- **One parser:** buf compiles the files once and the plugin gets the finished descriptors.
- **Managed mode:** overrides such as `java_package` or `go_package` from `buf.gen.yaml` also apply to the Fory code.

The plugin uses Fory's own compiler (`fory-compiler`) as a library. It only
replaces foryc's lexer and parser with an adapter that builds the same AST from
the descriptors buf sends. Translator, validator and generators are foryc's
unchanged code. The test suite checks that the plugin output is **byte-identical**
to `foryc` on the same schema for all supported languages. The one exception is the
directory layout of JavaScript (see [below](#several-major-versions-side-by-side)).

| | |
|---|---|
| Languages | Java, Python, Go, Rust, JavaScript/TypeScript, Dart |
| Input | proto3 (no proto2, no editions) |
| fory-compiler | 1.7.8 (exact pin) |
| Python | ≥ 3.10 |

## Installation

Add it per project, so the plugin and Fory versions are in the lockfile and every
developer and CI generates the same code.

With uv (recommended):

```bash
uv add --dev --prerelease allow protoc-gen-fory
```

With Poetry:

```bash
poetry add --group dev --allow-prereleases protoc-gen-fory
```

The current releases are pre-releases (`0.1.0a4`): the option syntax may still change.

`uv run` / `poetry run` put the venv's `bin/` on `PATH`, so buf finds
`local: protoc-gen-fory` without a path.

## Setup

A complete project is in [examples/](examples).

**1. The options file.** Fory options are declared in `fory/options.proto`. Until
the module is on the BSR, vendor it into your proto tree:

```bash
uv run protoc-gen-fory --options-proto > proto/fory/options.proto
```

Exclude it from lint and generation (see `examples/buf.yaml`). Once the BSR module
exists, replace the vendored file with `deps: [buf.build/<org>/fory-options]`.

**2. `buf.gen.yaml`:** one entry per target language:

```yaml
version: v2
inputs:
  - directory: proto
    exclude_paths: [proto/fory]
plugins:
  - local: protoc-gen-fory
    out: gen/java
    strategy: all
    opt: [lang=java]
  - local: protoc-gen-fory
    out: gen/go
    strategy: all
    opt: [lang=go, go_module=example.com/acme/gen/go]
```

**3. Generate:**

```bash
uv run buf generate
```

### Parameters (`opt:`)

| Parameter | Values | |
|---|---|---|
| `lang` | `java`, `python`, `go`, `rust`, `javascript`, `dart` | required |
| `go_module` | Go module path of `out` | like a `go.mod` in foryc's `--go_out`: strips the module prefix from `go_package` paths |
| `go_nested_type_style` | `underscore` (default), `camelcase` | same as `foryc --go_nested_type_style` |
| `require_evolving` | `true`, `false` (default) | fail if a generated message is not evolving (see below) |

Use `strategy: all`: one request across all files gives the same output as one
`foryc` run. (`strategy: directory` works too, as long as each package lives in
one directory, which buf's `PACKAGE_DIRECTORY_MATCH` lint rule enforces.)

## Fory options

Options are written per level: `(fory.file)`, `(fory.message)`, `(fory.field)` and `(fory.enum)`:

```proto
import "fory/options.proto";

option (fory.file).evolving = true;

message Node {
  option (fory.message).id = 100;
  Node parent = 1 [(fory.field).weak_ref = true];
  repeated Node children = 2 [(fory.field).ref = true];
  int64 seq = 3 [(fory.field).type = "tagged int64"];
}
```

| Level | Options |
|---|---|
| `fory.file` | `evolving`, `enable_auto_type_id`, `polymorphism`, `use_record_for_java_message`, `go_nested_type_style`, `swift_namespace_style`, `rust_use_chrono_temporal_types`, `kotlin_package` |
| `fory.message` | `id`, `alias`, `evolving`, `use_record_for_java`, `deprecated`, `namespace` |
| `fory.field` | `ref`, `nullable`, `weak_ref`, `thread_safe_pointer`, `deprecated`, `type`, `java_array` |
| `fory.enum` | `id`, `alias`, `deprecated` |

Each option means the same as in the [Fory protobuf IDL docs](https://fory.apache.org/docs/compiler/protobuf-idl).
Standard options (`java_package`, `go_package`, …) are read from the descriptors,
including managed-mode overrides.

### Migrating from foryc syntax

foryc reads `(fory).ref` without a declaration. protoc and buf need one extension
per options type, and a single `fory` extension cannot exist at file, message and
field level at the same time. That is why the syntax differs. Rewrite existing files with:

```bash
uv run protoc-gen-fory-migrate proto/**/*.proto          # rewrite in place
uv run protoc-gen-fory-migrate --check proto/**/*.proto  # CI: exit 1 if needed
```

The tool maps `(fory).x` to `(fory.file|message|field|enum).x` by position and
adds the import. Comments and strings are left alone.

## Several major versions side by side

A common layout keeps each major version in its own package (`acme.orders.v1`,
`acme.orders.v2`) with the same message names. foryc keeps them apart:

| Message has | Registered as |
|---|---|
| `(fory.message).id = N` | number `N`; you own the ranges (e.g. v1 = 100–199, v2 = 200–299) |
| no `id` (default) | auto id, a hash of `<package>.<Name>`: differs per package, same in every language |
| no `id`, `option (fory.file).enable_auto_type_id = false;` | by name, namespace = proto package (`acme.orders.v1` / `Order`) |

Every language gets one Fory instance per package, with all of the package's types
registered and compatible mode on (Java `<Package>ForyModule`, Python `_get_fory()`,
Dart `<Package>ForyModule.getFory()`, …). The generated `toBytes`/`fromBytes`
(`to_bytes`/`from_bytes`) use it, so v1 and v2 never share an instance.

The generated files do not collide either, so one `buf generate` run covers all
versions. For JavaScript/TypeScript, foryc itself drops the directory and writes both
`v1/order.proto` and `v2/order.proto` to `order.ts`. The plugin keeps the proto
file's directory and adjusts the imports between the generated files:

```
acme/orders/v1/order.proto  ->  acme/orders/v1/order.ts
acme/orders/v2/order.proto  ->  acme/orders/v2/order.ts
```

Compatible mode only lets old readers skip new fields of **evolving** messages.
`evolving` is on by default; `option (fory.file).evolving = false` or
`(fory.message).evolving = false` turns it off. With `require_evolving=true` the
plugin rejects such messages (with file:line:column), so "a new field is a minor
change" holds for the whole schema:

```yaml
opt: [lang=java, require_evolving=true]
```

## Dart

`lang=dart` writes one library per package (`<package path>/<last segment>.dart`)
with `@ForyStruct` classes. Fory's Dart builder generates the `part` files:

```yaml
# pubspec.yaml
dependencies:
  fory: 1.7.8          # same release as fory-compiler
dev_dependencies:
  build_runner: ^2.4.0
```

```bash
dart run build_runner build
```

`package:fory` needs Dart ≥ 3.7. The generated code calls helpers that
`package:fory` marks `@internal`, so `dart analyze` reports
`invalid_use_of_internal_member` warnings in it. Exclude the generated
directory in `analysis_options.yaml` or run `dart analyze --no-fatal-warnings`.

## Things to know

- **Type references follow foryc's rules.** foryc resolves types without packages:
  a field of type `demo.common.Money` becomes `Money`. Two cases cannot be expressed
  in foryc, so the plugin reports them as errors (with file:line:column):
  - the same top-level type name in two imported packages;
  - a reference to a top-level type that is shadowed by a nested type of the same name.
- **Several `.proto` files per package work** (e.g. one message per file). foryc
  names the Python module, the Rust module, the Go file, the Dart library and Java's
  `<Package>ForyModule` after the *package*, so with several files each one
  overwrites the previous (Rust: path collision). For Java, Python, Go, Rust and Dart the
  plugin therefore merges the files of a package before generating: the output is
  byte-identical to foryc on one hand-joined file. Error positions still point to
  the original file and line. The files of one package must set the same file
  options (`evolving`, `java_package`, …). JavaScript is generated per file, in the
  proto file's directory.
- **Diamond imports work.** If `a.proto` imports `b.proto` and `c.proto` and both
  import `d.proto`, foryc 1.7.8 sees `d`'s types twice and rejects them as
  duplicates. The plugin keeps one copy of each declaration.
- **Imports that only provide custom options are ignored.** That covers files that
  extend `google.protobuf.*Options` and whose types your fields don't use, such as
  protovalidate or `google/api/annotations.proto`. They may be proto2 or editions.
- **Not supported in v1:** services/gRPC (skipped with a warning), proto2, editions,
  `extend` blocks (ignored), groups. Well-known types: `Timestamp`, `Duration` and
  `Any` map to Fory types. Others (e.g. wrappers) are rejected by foryc as unknown types.
- **foryc-only scalars** (`int8`, `int16`, `uint8`, `uint16`, `float16`) are not
  protobuf types and do not compile under buf.
- `buf breaking` checks protobuf wire rules, not Fory's schema evolution. It is a
  useful lower bound, but not a Fory compatibility check.

## CI for your project

[examples/github-actions/fory-codegen.yml](examples/github-actions/fory-codegen.yml)
runs `buf format`, `lint`, `breaking`, `generate` and fails if checked-in generated code is stale.

## Development

```bash
uv sync                   # venv with dev dependencies
uv run pytest             # unit, adapter, golden tests (needs buf on PATH)
uv run mypy
buf generate              # after changing proto/fory/options.proto
scripts/ci/compile.sh python && scripts/ci/roundtrip.sh python python
scripts/ci/compile.sh dart  # needs the Dart SDK (≥ 3.7)
```

Layout:

| Path | |
|---|---|
| `proto/fory/options.proto` | option declarations (buf module) |
| `src/protoc_gen_fory/plugin.py` | CodeGeneratorRequest → CodeGeneratorResponse |
| `src/protoc_gen_fory/adapter.py` | FileDescriptorProto → foryc's `ProtoSchema` |
| `src/protoc_gen_fory/options.py` | descriptor options → foryc's option dict |
| `src/protoc_gen_fory/generate.py` | runs foryc's compile pipeline on the adapted schemas |
| `src/protoc_gen_fory/migrate.py` | `(fory).x` → `(fory.<level>).x` |
| `tests/test_golden.py` | plugin output == foryc output, per fixture and language |
| `tests/e2e/` | generated code against the Fory runtimes (compile + roundtrip) |

CI, build versions and the release process are described in [.github/CI.md](.github/CI.md).
Changes are listed in [CHANGELOG.md](CHANGELOG.md).
