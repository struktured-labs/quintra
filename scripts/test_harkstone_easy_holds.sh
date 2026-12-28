#!/usr/bin/env bash
# The Wolfkin pilot clears Harkstone, the stage-1 Easy Colossus, on every
# hold that once stalled (#1511), with no live-combat stall.
#
# test_wolfkin_boss_policy.sh resumes the stage-1 boss checkpoint once. The
# holds (balance_holds.sh) are different trajectories of the same fight, and
# on them the generic giant orbit clanked on the shut stone and stood across
# the room when a window opened: holds 4 and 8 passed the contract's 3600-frame
# stall cap on main (#1511), and hold 7 spent 4,848 frames between hits with
# #1510's Easy Choir. The bot's Harkstone policy (hark_keys) waits beside the
# well of the next breath landing and fires only while the core is open.
#
# The check is that Harkstone falls and that no gap between two hits passes the
# contract's 3600-frame stall cap (the bot's max_target_stall_frames). It used to
# want the whole fight inside 3600 frames; Easy gives him 136 HP now, not 36, so
# that a player sees his acts. The run stops at 12000 frames: what follows the
# fight is other rooms' business.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
# The policy's geometry and window logic, under lupa (no emulator; a second).
uv run --quiet --with lupa python "$ROOT/scripts/test_bot_harkstone_windows.py"
STATE="$ROOT/tmp/mgba-states-smoke/quintra-stage-01-boss-wolfkin-easy.ss0"
if [ ! -s "$STATE" ]; then
  echo "[harkstone-holds] missing $STATE: run make mgba-state-smoke" >&2
  exit 1
fi
bash "$ROOT/scripts/check_mgba_state_rom.sh" "$(dirname "$STATE")" "$ROM"
OUT="$(mktemp "$QTMP/quintra-harkstone-holds.XXXXXX")"
trap 'rm -f "$OUT"' EXIT
HOLDS=(${QUINTRA_HARKSTONE_HOLDS:-4 7 8})

QUINTRA_MGBA_STATE="$STATE" QUINTRA_BALANCE_RESUME_STATE=1 \
  QUINTRA_BOT_EASY=1 QUINTRA_BALANCE_RUNS=11 QUINTRA_BALANCE_CLASSES=0 \
  QUINTRA_BALANCE_FRAMES=12000 QUINTRA_BALANCE_HOST_TIMEOUT=900 \
  bash "$ROOT/scripts/balance_holds.sh" "$ROM" "$OUT" "${HOLDS[@]}"

awk -F, -v want="${#HOLDS[@]}" '
  NR == 1 { for (i = 1; i <= NF; ++i) col[$i] = i; next }
  {
    rows++
    h = $(col["hold"]); clear = $(col["boss_clear_frames"])
    stall = $(col["max_target_stall_frames"])
    printf "[harkstone-holds] hold %s: Harkstone falls at frame %s, longest stall %s, min HP %s\n",
      h, clear, stall, $(col["min_hp"])
    if (clear <= 0) { print "[harkstone-holds] hold " h " did not clear Harkstone" > "/dev/stderr"; bad = 1 }
    else if (stall > 3600) {
      print "[harkstone-holds] hold " h " went " stall " frames without a hit (cap 3600)" > "/dev/stderr"; bad = 1
    }
  }
  END {
    if (rows != want) { print "[harkstone-holds] expected " want " rows, got " rows > "/dev/stderr"; exit 1 }
    if (bad) exit 1
    print "[harkstone-holds] PASS every once-stalled hold clears Harkstone inside the stall cap"
  }
' "$OUT"
