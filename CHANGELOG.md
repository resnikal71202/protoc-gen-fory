# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

The version in `pyproject.toml` must have a section here (CI checks it).
Every push to `main` releases that version, so the section needs a date
instead of `Unreleased` by then; it becomes the GitHub release notes.

## [0.5.0] - 2026-12-07

### Added

- **C++:** `lang=cpp`, one header per package. Needs Fory C++ 1.7.8, built from source with
  CMake (README, C++).
- CI compiles the generated C++ code and exchanges messages with the other languages. All
  pairs work except C# to C++ for message fields without `ref`, and C++ to JavaScript for
  `repeated` and `map` fields with `ref` (README, known limits).
- A warning for C++ maps with fixed-size keys and message values: Fory C++ cannot evolve
  those messages.

The plugin corrects two bugs in foryc 1.7.8's C++ output:

- Messages in `repeated` and `map` fields can get new fields without breaking old readers,
  and maps keep `ref`.
- Messages with a `repeated` or `map` field of messages that contain a message themselves
  compile.

## [0.4.0] - 2026-12-07

### Added

- **Kotlin:** `lang=kotlin`, one file per type and one `<File>ForyModule` per `.proto`
  file. Needs `fory-kotlin` 1.7.8 and its KSP processor.
- **Scala 3:** `lang=scala`, one file per top-level type and one `<Package>ForyModule`.
  Needs `fory-scala` 1.7.8.
- Both report output collisions as an error, like foryc, and are part of the compile and
  roundtrip tests.

The plugin corrects two bugs in foryc 1.7.8's output for them:

- Kotlin and Scala ignore `evolving = false`.
- Scala messages with a `oneof` are only readable for JVM languages. The oneof is
  generated as a `sealed trait` instead of an `enum`.

## [0.3.0] - 2026-12-07

### Added

- **C#:** `lang=csharp`, one file per `.proto` file. Needs the NuGet package
  `Apache.Fory` 1.7.8. Two files that would generate the same C# file or type are
  reported as an error, like in foryc.
- CI compiles the generated C# code and exchanges messages with the other languages.
  All pairs work except C# to JavaScript for `repeated` and `map` fields of messages
  without `ref` (README, known limits).

## [0.2.1] - 2026-12-07

### Fixed

Three bugs in foryc 1.7.8's output, corrected by the plugin:

- **Java:** `repeated` and `map` fields whose message is nested or from another package
  now compile (`List<Order.@Ref Line>` instead of `List<@Ref Order.Line>`).
- **Go:** enum, message, oneof, `Any` and `bytes` fields without `ref` get `ref=false`.
  Before, Go tracked them by default and other languages could not read the result.
  A pointer shared between such fields is now written twice instead of as a reference.
- **JavaScript:** a message from another package without an explicit `id` is referenced
  by its own type id. Before, serializing failed with "uninitSerialize".

### Added

- CI compiles the generated Java, Go, Rust and TypeScript code and exchanges messages
  between all six languages (against Java on every PR, all pairs nightly).
- README: known limits between languages.

## [0.2.0] - 2026-12-07

### Added

- `fory-semver-check OLD.binpb NEW.binpb [--from X.Y.Z [--to X.Y.Z]]`: computes the
  SemVer bump a schema change needs under Fory's rules and fails on changes that
  break Fory readers inside a package. Unlike `buf breaking` it rejects new values
  of an existing enum and new cases of an existing oneof: most generated readers
  fail on them, and Rust silently reads an unknown enum value as the default.
- README: recommended `v1`, `v2`, … package layout and how to move between majors.
- Example workflow runs `fory-semver-check` on pull requests.

## [0.1.0] - 2026-12-06

First release that installs without a pre-release flag. It contains everything
from 0.1.0a1 to 0.1.0a3 and the changes below.

### Changed

- **Breaking for `lang=javascript`:** output keeps the proto file's directory:
  `acme/orders/v1/order.proto` generates `acme/orders/v1/order.ts` instead of
  `order.ts`. Imports between generated files are relative to that
  (`./order_line`, `../../common/money`). Adjust the paths you import from.

### Fixed

- `lang=javascript`: several major versions with the same file names
  (`v1/order.proto`, `v2/order.proto`) generate in one run instead of failing
  with "JavaScript output path collision".

## [0.1.0a3] - 2026-12-06

### Added

- `lang=dart`: passes through fory-compiler's Dart generator. Files of one
  package are merged like for Java, Python, Go and Rust (the Dart library is
  named after the package). Golden tests (byte-identical to foryc) and an e2e
  project that compiles the output with `package:fory` 1.7.8 and runs a roundtrip.
- `require_evolving=true`: fails generation if a message is not evolving (file or
  message option `evolving = false`), reported with file:line:column.
- Tests and README section for several major versions side by side
  (`acme.orders.v1.Order` next to `acme.orders.v2.Order`): auto type ids differ
  per package, and with `enable_auto_type_id = false` types register by name
  with the proto package as namespace.

## [0.1.0a2] - 2026-12-06

### Added

- Several `.proto` files per package (e.g. one message per file). For Java,
  Python, Go and Rust the files of a package are merged before generation, so the
  per-package outputs (Python/Rust module, Go file, Java `<Package>ForyModule`)
  contain every type. Output equals foryc on one hand-joined file. Error positions
  are mapped back to the original file and line. JavaScript is unchanged.
- Error if the files of one package set different file options.

### Fixed

- Diamond imports (two imports that share a dependency) no longer fail with
  "Duplicate type name" (foryc 1.7.8 merges the shared file's types twice).

### Changed

- The warning "… is generated from both … the later one wins" now only appears
  for files without a `package`, which are not merged.

## [0.1.0a1] - 2026-11-24

First pre-release. The option syntax and the extension number (50846) are not
final yet; install with `--prerelease allow` (uv) or `--pre` (pip).

### Added

- `protoc-gen-fory`: buf / protoc plugin that generates Apache Fory code for
  Java, Python, Go, Rust and JavaScript/TypeScript from proto3 files, using
  fory-compiler 1.7.8 for translation and code generation. Output is
  byte-identical to `foryc` on the same schema.
- `fory/options.proto`: Fory options as protobuf extensions, one per level:
  `(fory.file)`, `(fory.message)`, `(fory.field)`, `(fory.enum)`.
- Plugin parameters `lang`, `go_module`, `go_nested_type_style`.
- Managed-mode overrides (`java_package`, `go_package`, …) apply to Fory code.
- Errors for type references foryc cannot express (ambiguous across imported
  packages, shadowed by nested types), with file:line:column.
- Imports that only provide custom options (protovalidate, google/api) are ignored.
- `protoc-gen-fory-migrate`: rewrites `(fory).x` to the new option syntax.
- `protoc-gen-fory --options-proto` prints the options file for vendoring.

[0.1.0a2]: https://github.com/resnikal71202/protoc-gen-fory/releases/tag/v0.1.0a2
[0.1.0a1]: https://github.com/resnikal71202/protoc-gen-fory/releases/tag/v0.1.0a1
