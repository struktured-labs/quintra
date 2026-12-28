#!/usr/bin/env bash
# Regression: controller-only routing must path around cover to collect the
# non-magnetic Rift Sigil, on most of 24 different runs from the title.
#
# This used to play one run, dealt by confirm frame 404, and wanted room 6.
# The confirm frame and the clock deal the world and every monster in it, so any
# cycle change replays another run: #1748 moved the frame for that, and #1917,
# which adds only sounds, went red when that run died in room 1. The runs start
# on 24 consecutive confirm frames now, each a different world.
#
# A run passes when it reaches room 6 and did not end stuck: half its frames in
# one room. The room alone tells little, as a good pilot often dies early.
#
#   pilot                                      runs that pass
#   as shipped, main 7c4cbe84a                    17 of 24
#   as shipped, #1917                             46 of 72
#   cannot path around cover (target_step          4 of 24
#     walks straight at its goal)
# At 46 of 72, needing 10 goes red by chance about once in 140 checks.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
FRAMES=(${QUINTRA_SIGIL_FRAMES:-$(seq 404 427)})
NEED="${QUINTRA_SIGIL_NEED:-10}"
JOBS="${QUINTRA_HOLD_JOBS:-$(nproc)}"
WORK="$(mktemp -d "$QTMP/quintra-rift-sigil-path.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT

# The 31x31 fields make each emulated frame more expensive for the external
# route auditor. Keep the gameplay budget at 7,000 frames; only relax wall time.
run_frame() {
  local d="$WORK/$1"
  mkdir -p "$d"
  QUINTRA_BALANCE_RUNS=2 QUINTRA_BALANCE_CLASSES=0 \
    QUINTRA_BALANCE_TARGET_FRAME="$1" \
    QUINTRA_BALANCE_FRAMES=7000 QUINTRA_BALANCE_HOST_TIMEOUT=600 \
    QUINTRA_MGBA_SAVE_DIR="$d/save" QUINTRA_BALANCE_TRACE_DIR="$d/traces" \
    QUINTRA_BALANCE_SKIP_REPORT=1 QUINTRA_BALANCE_OUT="$d/run.csv" TMPDIR="$d" \
    bash "$ROOT/scripts/run_balance_bot.sh" "$ROM" >"$d/bot.log" 2>&1 || true
}
for f in "${FRAMES[@]}"; do
  while [ "$(jobs -rp | wc -l)" -ge "$JOBS" ]; do wait -n || true; done
  run_frame "$f" &
done
wait

passed=0 seeds=()
for f in "${FRAMES[@]}"; do
  row="$(awk -F, 'NR == 2 { print $3, $5, $13, $4, $18, $25, $26 }' "$WORK/$f/run.csv" 2>/dev/null || true)"
  if [ -z "$row" ]; then
    echo "[rift-sigil-path] confirm frame $f wrote no row" >&2
    tail -5 "$WORK/$f/bot.log" >&2 || true
    exit 1
  fi
  read -r seed room hp frames here route route_room <<<"$row"
  seeds+=("$seed")
  why=""
  if [ "$room" -lt 6 ]; then why=", too shallow"; fi
  if [ "$here" -ge 3500 ]; then why="$why, stuck in a room"; fi
  if [ -z "$why" ]; then passed=$((passed + 1)); fi
  echo "[rift-sigil-path] confirm frame $f: seed $seed, room $room, min HP $hp, frames $frames, $here of them in its last room, longest route $route (room $route_room)$why"
done
worlds="$(printf '%s\n' "${seeds[@]}" | sort -u | wc -l)"
if [ "$passed" -lt "$NEED" ]; then
  echo "[rift-sigil-path] only $passed of ${#FRAMES[@]} runs path to room 6, need $NEED ($worlds worlds)" >&2
  exit 1
fi
echo "[rift-sigil-path] PASS $passed of ${#FRAMES[@]} runs path to room 6 ($worlds worlds)"
