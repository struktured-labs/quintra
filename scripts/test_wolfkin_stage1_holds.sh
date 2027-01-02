#!/usr/bin/env bash
# The Wolfkin pilot plays on past Harkstone through stage 1's last rooms
# without a stall or a death, on at least 22 of 24 different runs (#1513).
#
# This used to play holds 1 and 10, which once stalled under a Rope (room 29)
# and died to a Hornet wingmate (room 27). Two holds are two single runs: any
# cycle change sends them elsewhere. #1847 went red on hold 1 alone, the only
# failure in 216 holds of that ROM. And they no longer guard those two faults:
# on main 57b24601f both holds pass with either one put back. The Rope's lane is
# test_bot_fang_lane.py's (run below).
#
# 14,400 frames, 12,000 before Easy gave Harkstone 136 HP for 36: he lasts about
# 40 seconds longer, and the rooms after him are the subject.
#
# A hold passes when the pilot is alive at the end, never fought 3,600 frames
# without a hit, and saw at least 10 rooms. Without the room count, a pilot
# that stood in one spot from Harkstone on would pass.
#
#   pilot, on main 57b24601f                   holds that pass   verdict
#   as shipped                                    216 of 216      pass
#   frozen one second in two                        2 of 24       fail
#   walks into the body it fights                  18 of 24       fail
#   stands still instead of leaving a fight        20 of 24       fail
#   either #1513 fault put back                    95 of 96       pass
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
HOLDS=(${QUINTRA_STAGE1_HOLDS:-$(seq 0 7 161)})
NEED="${QUINTRA_STAGE1_NEED:-22}"

QUINTRA_MGBA_STATE="$STATE" QUINTRA_BALANCE_RESUME_STATE=1 \
  QUINTRA_BOT_EASY=1 QUINTRA_BALANCE_RUNS=11 QUINTRA_BALANCE_CLASSES=0 \
  QUINTRA_BALANCE_FRAMES=14400 QUINTRA_BALANCE_HOST_TIMEOUT=900 \
  bash "$ROOT/scripts/balance_holds.sh" "$ROM" "$OUT" "${HOLDS[@]}"

awk -F, -v want="${#HOLDS[@]}" -v need="$NEED" '
  NR == 1 { for (i = 1; i <= NF; ++i) col[$i] = i; next }
  {
    rows++
    stall = $(col["max_target_stall_frames"]) + 0; why = ""
    if ($(col["death_source"]) != 255)
      why = why ", died in room " $(col["death_room"]) " (source " $(col["death_source"]) ")"
    if (stall > 3600) why = why ", stalled"
    if ($(col["rooms_seen"]) + 0 < 10) why = why ", too few rooms"
    if (why == "") passed++
    printf "[wolfkin-stage1-holds] hold %s: %s rooms seen, min HP %s, longest stall %s (room %s)%s\n",
      $(col["hold"]), $(col["rooms_seen"]), $(col["min_hp"]), stall,
      $(col["max_target_stall_room"]), why
  }
  END {
    if (rows != want) { print "[wolfkin-stage1-holds] expected " want " rows, got " rows+0 > "/dev/stderr"; exit 1 }
    if (passed + 0 < need + 0) {
      print "[wolfkin-stage1-holds] only " passed+0 " of " want " holds play on past Harkstone, need " need > "/dev/stderr"; exit 1
    }
    print "[wolfkin-stage1-holds] PASS " passed " of " want " holds play on past Harkstone, alive and without a stall"
  }
' "$OUT"
