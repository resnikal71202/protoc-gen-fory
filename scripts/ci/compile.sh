#!/usr/bin/env bash
# Compile test (WP6): generate Fory code for one language with buf + protoc-gen-fory
# and check it with that language's toolchain against the Fory runtime.
#
#   scripts/ci/compile.sh <rust|java|go|python|javascript|dart|csharp|kotlin|scala|cpp>
#
# Each language has a small project in tests/e2e/<lang>/ (see .github/CI.md). The
# build includes the runner that tests/e2e/test_roundtrip.py starts.
set -euo pipefail

lang="${1:?usage: compile.sh <lang>}"
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
e2e="$root/tests/e2e"

if [[ ! -d "$e2e/$lang" ]]; then
  echo "no e2e project for $lang in tests/e2e/$lang" >&2
  exit 2
fi
"$root/scripts/ci/generate.sh" "$lang"

# Replace tests/e2e/<lang>/<dir>/<name> with the generated directory <name>.
copy_generated() {
  local dir="$1" name
  shift
  mkdir -p "$dir"
  for name in "$@"; do
    rm -rf "${dir:?}/$name"
    cp -R "$e2e/out/$lang/$name" "$dir/"
  done
}

case "$lang" in
  python)
    # Import every generated module with the pinned pyfory runtime.
    # (mypy is not part of the check: foryc's oneof classes assign attributes
    # outside __slots__, which mypy rejects. That is upstream generator output.)
    cd "$root"
    uv run --group e2e pytest "tests/e2e/python" -k "import" -v
    ;;
  rust)
    cargo build --locked --manifest-path "$e2e/rust/Cargo.toml"
    ;;
  java | kotlin | scala)
    "$e2e/java/gradlew" -p "$e2e/$lang" installDist --no-daemon
    ;;
  go)
    copy_generated "$e2e/go" common order status
    cd "$e2e/go"
    go vet ./...
    go build -o runner .
    ;;
  javascript)
    copy_generated "$e2e/javascript" demo
    cd "$e2e/javascript"
    npm ci
    npx tsc
    ;;
  dart)
    # Fory's Dart builder writes the *.fory.dart parts.
    # Generated code uses @internal helpers of package:fory (analyzer warnings
    # from upstream output), so only errors fail the build.
    copy_generated "$e2e/dart/lib" demo
    cd "$e2e/dart"
    dart pub get
    dart run build_runner build
    dart analyze --no-fatal-warnings
    ;;
  csharp)
    cd "$e2e/csharp"
    dotnet restore --locked-mode
    dotnet build --no-restore -o bin/runner
    ;;
  cpp)
    # Builds the Fory runtime from source (CMake FetchContent).
    cmake -S "$e2e/cpp" -B "$e2e/cpp/build"
    cmake --build "$e2e/cpp/build" --target e2e --parallel 2
    ;;
  *)
    echo "unknown language: $lang" >&2
    exit 2
    ;;
esac
