#!/usr/bin/env bash
# Seeded pocket playthroughs, one PyBoy at a time (memory-capped).
#
#   scripts/qa_pocket_seeds.sh [OUT]      # default OUT=tmp/qa-pockets
#
# Each pocket test runs once per seed in its list; ford_room and kite_room
# loop over their own seeds. OUT/results.txt gets one PASS / SKIP / FAIL line
# per run (SKIP: the seed's floor has no such pocket), then DONE.
#
# The Rime list starts with seeds known to have a chamber: the stage-state
# seed 0x51A6D00D has none (an ambient Law altar owns its cell, #1035), and
# is kept last to check that test_rime_room skips it cleanly.
set -u
ROOT=$(cd "$(dirname "$0")/.." && pwd)
OUT=${1:-$ROOT/tmp/qa-pockets}
mkdir -p "$OUT"
: > "$OUT/results.txt"
cd "$ROOT"
[ -f setenv.sh ] && . ./setenv.sh

RIME_SEEDS="0xCAFE1234 0x0BADF00D 0x5EED5EED 0x13579BDF 0x2468ACE0 0x51A6D00D"
CRUX_SEEDS="0x51A6D00D 0x0BADF00D 0x5EED5EED 0x13579BDF 0x2468ACE0"
TONE_SEEDS="0x51A6D00D 0x0BADF00D 0x5EED5EED 0x13579BDF 0x2468ACE0"

run() {  # test env-var seed
    local log="$OUT/$1-$3.log" rc verdict
    systemd-run --user --scope -q -p MemoryMax=6G nice -n 19 \
        env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$ROOT/scripts/quintra_sitecustomize" \
        "$2=$3" timeout 1800 \
        uv run -q --with "pyboy==2.7.0" --with pillow python "scripts/test_$1.py" \
        > "$log" 2>&1
    rc=$?
    if [ $rc != 0 ]; then verdict="FAIL($rc)"
    elif command grep -a -q '] SKIP' "$log"; then verdict=SKIP
    else verdict=PASS; fi
    echo "$verdict $1 $3 $(command grep -a -E 'SKIP|AssertionError|Error' "$log" | tail -1)" \
        >> "$OUT/results.txt"
}

for s in $RIME_SEEDS; do run rime_room RIME_SEED "$s"; done
for s in $CRUX_SEEDS; do run crux_room CRUX_SEED "$s"; done
for s in $TONE_SEEDS; do run tone_room TONE_SEED "$s"; done
run ford_room NO_SEED 0
run kite_room NO_SEED 0
echo DONE >> "$OUT/results.txt"
command grep -a -c '^FAIL' "$OUT/results.txt" | { read -r n; [ "$n" = 0 ]; }
