#!/usr/bin/env bash
# #1277: build the ROM, then run the splash/credits test and its neighbours
# (the ending, victory, intro and attract tests), one PyBoy at a time and
# memory-capped. Logs go to $QTMP/splash_credits_<pid>.log; prints a short
# summary and exits non-zero on any failure.
#
#     bash scripts/run_splash_credits.sh            # build + all tests
#     SKIP_BUILD=1 bash scripts/run_splash_credits.sh
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"
mkdir -p "$QTMP"
LOG="$QTMP/splash_credits_$$.log"
cd "$ROOT"
[ -f setenv.sh ] && . ./setenv.sh
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$ROOT/scripts/quintra_sitecustomize"

run() {  # name, command...
    local name="$1"; shift
    echo "=== $name" >>"$LOG"
    if "$@" >>"$LOG" 2>&1; then echo "PASS $name"; else echo "FAIL $name"; FAILED=1; fi
}

cap() {
    if command -v systemd-run >/dev/null 2>&1; then
        systemd-run --user --scope -q -p MemoryMax=6G nice -n 19 "$@"
    else
        nice -n 19 "$@"
    fi
}

FAILED=0
: >"$LOG"
if [ "${SKIP_BUILD:-0}" != 1 ]; then
    run build make
    [ "$FAILED" = 0 ] || { echo "build failed; log $LOG"; exit 1; }
fi
PY=(uv run --quiet --with pyboy==2.7.0 --with numpy --with pillow python)
for t in test_splash_credits test_splash_sting test_ending test_victory test_watch_intro test_attract_mode test_hexa_dragmar test_new_game_start; do
    run "$t" cap "${PY[@]}" "scripts/$t.py"
done
echo "log: $LOG"
exit "$FAILED"
