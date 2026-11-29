#!/usr/bin/env bash
# Run every test suite against fake connectors (fake2.py), never the real ones.
#
#   bash tests/run_all.sh
#
# The tests create and delete their own database, so they run on a temporary
# COPY of the project: your real gather.db, .env and photos are never touched.
# Browser tests need Playwright (pip install -r tests/requirements-dev.txt &&
# python3 -m playwright install chromium); without it those suites are skipped.
set -u
SRC="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$(mktemp -d)"
trap 'pkill -f "fake2.py 8770" >/dev/null 2>&1; rm -rf "$WORK"' EXIT
tar -C "$SRC" --exclude=.git --exclude=.env --exclude='gather.db*' --exclude=photos --exclude=gate.json \
    --exclude=gate_audit.jsonl --exclude=event.json -cf - . | tar -C "$WORK" -xf -
cd "$WORK"
python3 -c "import playwright" 2>/dev/null && HAVE_PW=1 || HAVE_PW=0
pass=0; fail=0; failed=()
for t in tests/run_*_test.py; do
  name=$(basename "$t" .py)
  if [ $HAVE_PW = 0 ] && grep -q "playwright" "$t"; then echo "SKIP  $name (needs Playwright)"; continue; fi
  pkill -f "fake2.py 8770" >/dev/null 2>&1; sleep 0.3
  (python3 tests/fake2.py 8770 >/tmp/gather-fake.log 2>&1 &); sleep 0.8
  out=$(timeout 300 python3 "$t" 2>&1)
  p=$(grep -c '^PASS' <<<"$out"); f=$(grep -c '^FAIL' <<<"$out")
  pass=$((pass + p)); fail=$((fail + f))
  if [ "$f" -gt 0 ] || grep -q Traceback <<<"$out"; then
    echo "FAIL  $name: $p passed, $f failed"; grep '^FAIL\|Error' <<<"$out" | head -5 | sed 's/^/      /'; failed+=("$name")
  else
    echo "OK    $name: $p checks"
  fi
done
echo
echo "$(date -u '+%Y-%m-%d %H:%M UTC')  $pass checks passed, $fail failed$([ ${#failed[@]} -gt 0 ] && echo " (${failed[*]})")"
[ "$fail" -eq 0 ] && [ ${#failed[@]} -eq 0 ]
