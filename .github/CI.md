# CI for protoc-gen-fory

| Workflow | Trigger | What it does |
|---|---|---|
| `ci.yml` | push to any branch except `main`, PR, called by release | buf format/lint/breaking on `proto/`, `_gen/` up to date, pytest on Python 3.10–3.14, pytest with the lowest protobuf (5.29.3), mypy, compile + roundtrip for every language with an e2e project |
| `nightly.yml` | daily 02:17 UTC, manual | pytest against the newest `fory-compiler` (ignores the pin), full writer × reader roundtrip matrix |
| `release.yml` | push to `main`, manual | runs CI, fails if `v<version>` already exists, publishes the CI-built package to PyPI (trusted publishing), `buf push` to the BSR, then creates tag `v<version>` and the GitHub release |

Branch protection only needs `CI OK`.

## Build versions and changelog

Every CI run builds the package and uploads it as artifact `dist-<version>`:

| Ref | Version |
|---|---|
| `main` | version from `pyproject.toml`, e.g. `0.1.0` |
| other branch / PR | `<version>+<branch>.<run number>`, e.g. `0.1.0+feature.foo.42` |

The branch name is lowercased and every run of other characters becomes `.`,
as PEP 440 requires (`-` in a local label is normalized to `.` anyway).
Local versions cannot be uploaded to PyPI, so branch builds never get there.
Logic: `scripts/ci/build_version.py`.

`CHANGELOG.md` (Keep a Changelog) must have a section for the version in
`pyproject.toml`, or CI fails. Logic: `scripts/ci/changelog.py`.

## Releases

Every push to `main` releases the version in `pyproject.toml`:

1. CI runs, including the package build (`dist-<version>`).
2. `scripts/ci/release_check.py` fails the run if the tag `v<version>` already
   exists. A push to `main` without a new version therefore fails on purpose.
   It also needs a dated CHANGELOG section (`## [0.2.0] - 2026-12-01`).
3. The CI-built wheel and sdist go to PyPI, and the options module goes to the BSR.
4. Last, the tag `v<version>` and the GitHub release are created, with the
   CHANGELOG section as notes. Pre-release versions (`a`, `b`, `rc`, `.dev`) are
   marked as pre-release.

So every change for `main` (a PR) also bumps `version` in `pyproject.toml`
(`uv version --bump patch` or `uv version 0.2.0`) and adds a dated CHANGELOG section.

Since the tag comes last, it means "fully released". If a run fails after the
PyPI upload (e.g. at the BSR), just rerun it: the version is on PyPI but has
no tag yet, so the check only warns, and `uv publish --check-url` skips the
existing files.

## What the tests cover

- `tests/test_golden.py`: for every fixture in `tests/fixtures/` and each
  language, `buf generate` with the plugin is byte-identical to `foryc` on the
  same files, except for the corrections in `helpers.comparable`. The foryc input is derived from the fixture with
  `helpers.to_foryc_syntax` (old option syntax, no package prefixes).
- `tests/test_adapter.py`: the AST from the adapter equals the AST from foryc's
  parser for every fixture file, positions included.
- `tests/test_options.py`, `test_params.py`, `test_plugin.py`, `test_migrate.py`,
  `test_examples.py`: decoder, parameters, error reporting, managed mode, Go layout,
  migration tool, and the `examples/` project.

## e2e: compile and roundtrip

`scripts/ci/e2e-matrix.sh` finds the languages with a project in
`tests/e2e/<lang>/`: Java, Go, Rust, Python, JavaScript, Dart, C#, Kotlin,
Scala and C++. Each gets a `compile` job. C++ builds the Fory runtime from source
(CMake, about a minute). Kotlin and Scala use the Gradle wrapper in
`tests/e2e/java`. PRs run the roundtrip of every language with Java in both directions, the nightly
job runs all writer × reader pairs.

`tests/e2e/test_roundtrip.py` starts the runners and lists the known failures of the
Fory runtimes as strict xfails: if a Fory update fixes one, the job fails until
the entry is removed (also in the README).

To add a language:

1. `tests/e2e/<lang>/`: a project with lock file that builds against
   `tests/e2e/out/<lang>/` (generated from `tests/fixtures/multi`), with a runner for
   the commands `write`, `check-order` and `check-tree`.
2. Add it to `compile.sh` (build), `e2e-matrix.sh`, `.github/actions/setup` (toolchain)
   and `RUNNERS` in `test_roundtrip.py`.

The runtime versions in these projects must match the `fory-compiler` pin.

Run locally:

```bash
scripts/ci/compile.sh go
scripts/ci/roundtrip.sh go java
```

## One-time setup for releases

- PyPI: add a trusted publisher (repo `resnikal71202/protoc-gen-fory`, workflow `release.yml`, environment `pypi`).
- GitHub: create the environments `pypi` and `bsr`. Add the secret `BUF_TOKEN` (BSR bot token with push rights).
- BSR: set `name:` in `proto/buf.yaml` (e.g. `buf.build/<org>/fory-options`).
- Versioning: PyPI does not accept local versions like `0.1.0+fory1.7`. The Fory
  version is the exact `fory-compiler` pin and goes in the release notes.
