#!/usr/bin/env bash
# Roundtrip test (WP6): serialize in <writer>, deserialize in <reader>.
#
#   scripts/ci/roundtrip.sh <writer> <reader>
#
# Builds both languages (compile.sh), then runs tests/e2e/test_roundtrip.py, which
# reads the pair from FORY_RT_WRITER / FORY_RT_READER.
set -euo pipefail

writer="${1:?usage: roundtrip.sh <writer> <reader>}"
reader="${2:?usage: roundtrip.sh <writer> <reader>}"
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

"$root/scripts/ci/compile.sh" "$writer"
[[ "$writer" == "$reader" ]] || "$root/scripts/ci/compile.sh" "$reader"

cd "$root"
FORY_RT_WRITER="$writer" FORY_RT_READER="$reader" \
  uv run --group e2e pytest tests/e2e -m roundtrip -v
