#!/usr/bin/env bash
# Runs every backend test in its own process, in parallel with the frontend tests.
set -uo pipefail

cd "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOGS="$(mktemp -d)"
trap 'rm -rf "$LOGS"' EXIT

pids=()
names=()
run() {
    local name="$1"
    shift
    "$@" > "$LOGS/$name" 2>&1 &
    pids+=("$!")
    names+=("$name")
}

for test in $(sed -n 's/^    async def \(test_[a-z0-9_]*\).*/\1/p' tests/test_auto_disable.py); do
    run "$test" python3 tests/test_auto_disable.py "AutoDisableTest.$test"
done
run frontend node --test --test-timeout=20000 tests/steamProxy.test.ts

failed=0
for i in "${!pids[@]}"; do
    if wait "${pids[$i]}"; then
        echo "ok   ${names[$i]}"
    else
        echo "FAIL ${names[$i]}"
        cat "$LOGS/${names[$i]}"
        failed=1
    fi
done
exit "$failed"
