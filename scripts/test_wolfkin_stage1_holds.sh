#!/usr/bin/env bash
# The Wolfkin pilot plays on past Harkstone through stage 1's last rooms
# without a stall or a death on the holds that once had one (#1513).
#
#  - Hold 1 stabbed under a Rope in room 29 for 3,678 frames. The firing-lane
#    test (fold_star_shot_lane) modelled the Fang Stab as a shot, [+2, +9)
#    across the lane, but its segments cover [+4, +12): 3 px below a Rope's
#    6 px box was a "lane" and a 1 px miss. test_bot_fang_lane.py checks the
#    lane test against the cartridge's boxes.
#  - Hold 10, once that was fixed, died in room 27: a Hornet wingmate parked
#    12 px below the hero at the north wall, and the edge rule's inward step
#    (DOWN, no A) replaced the #603 unpin's A pulses every frame.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
uv run --quiet --with lupa python "$ROOT/scripts/test_bot_fang_lane.py"
STATE="$ROOT/tmp/mgba-states-smoke/quintra-stage-01-boss-wolfkin-easy.ss0"
if [ ! -s "$STATE" ]; then
  echo "[wolfkin-stage1-holds] missing $STATE: run make mgba-state-smoke" >&2
  exit 1
fi
bash "$ROOT/scripts/check_mgba_state_rom.sh" "$(dirname "$STATE")" "$ROM"
OUT="$(mktemp "$QTMP/quintra-wolfkin-stage1-holds.XXXXXX")"
trap 'rm -f "$OUT"' EXIT
HOLDS=(${QUINTRA_STAGE1_HOLDS:-1 10})

QUINTRA_MGBA_STATE="$STATE" QUINTRA_BALANCE_RESUME_STATE=1 \
  QUINTRA_BOT_EASY=1 QUINTRA_BALANCE_RUNS=11 QUINTRA_BALANCE_CLASSES=0 \
  QUINTRA_BALANCE_FRAMES=12000 QUINTRA_BALANCE_HOST_TIMEOUT=900 \
  bash "$ROOT/scripts/balance_holds.sh" "$ROM" "$OUT" "${HOLDS[@]}"

awk -F, -v want="${#HOLDS[@]}" '
  NR == 1 { for (i = 1; i <= NF; ++i) col[$i] = i; next }
  {
    rows++
    h = $(col["hold"]); stall = $(col["max_target_stall_frames"])
    printf "[wolfkin-stage1-holds] hold %s: longest stall %s (room %s), min HP %s, rooms %s\n",
      h, stall, $(col["max_target_stall_room"]), $(col["min_hp"]), $(col["rooms_cleared"])
    if ($(col["death_source"]) != 255) {
      print "[wolfkin-stage1-holds] hold " h " died (source " $(col["death_source"]) ")" > "/dev/stderr"; bad = 1
    }
    if (stall > 3600 && $(col["min_hp"]) > 0) {
      print "[wolfkin-stage1-holds] hold " h " stalled " stall " frames" > "/dev/stderr"; bad = 1
    }
  }
  END {
    if (rows != want) { print "[wolfkin-stage1-holds] expected " want " rows, got " rows > "/dev/stderr"; exit 1 }
    if (bad) exit 1
    print "[wolfkin-stage1-holds] PASS the once-stalled and once-fallen holds play on alive, without a stall"
  }
' "$OUT"
