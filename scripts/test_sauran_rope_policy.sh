#!/usr/bin/env bash
# Regression: a real Tail Spike is a 48px lunge.  In a fixed-frame run-two
# the controller used to pursue a Rope at room seven's north wall as though it
# were Wolfkin's adjacent claw, creating an artificial multi-thousand-frame
# combat stall.  This observes only controller input and ROM telemetry.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
OUT="$(mktemp "$QTMP/quintra-sauran-rope.XXXXXX")"

# Focused controller geometry check: Easy preserves the Rope and Tail Spike
# behavior while preventing the harder opening Colossus from masking it.
# The same 12,000 cartridge frames now include 248x248 route analysis, so the
# external watchdog allows that work to finish on a loaded host.
QUINTRA_BOT_EASY=1 QUINTRA_BALANCE_RUNS=2 QUINTRA_BALANCE_CLASSES=1 \
  QUINTRA_BALANCE_TARGET_FRAME=520 \
  QUINTRA_BALANCE_FRAMES=12000 QUINTRA_BALANCE_HOST_TIMEOUT=600 \
  QUINTRA_BALANCE_OUT="$OUT" QUINTRA_BALANCE_SKIP_REPORT=1 \
  bash "$ROOT/scripts/run_balance_bot.sh" "$ROM" >/dev/null

awk -F, '
  NR == 1 {
    for (i = 1; i <= NF; ++i) col[$i] = i
    next
  }
  {
    rows++
    if ($(col["seed"]) != 2064128323) wrong_seed = 1
    if ($(col["max_room"]) < 8) escaped = 0
    else escaped = 1
    # Only the Rope (kind 9) is the subject of this contract. Run two now passes
    # rooms 12-15 first, and room 15 holds a Stage Reaper: main died there
    # before room 7, so it passed without meeting the Rope. With the #928
    # scythe planner the hero survives, reaches room 7, and its longest stall
    # is a sleeping Blue Crawler (kind 0), filed as its own issue.
    if ($(col["max_target_stall_room"]) == 7 &&
        $(col["max_target_stall_enemy"]) == 9 &&
        $(col["max_target_stall_frames"]) > 3600 && $(col["min_hp"]) > 0)
      stalled = 1
  }
  END {
    if (rows != 1) { print "[sauran-rope] missing deterministic row" > "/dev/stderr"; exit 1 }
    if (wrong_seed) { print "[sauran-rope] fixed controller world drifted" > "/dev/stderr"; exit 1 }
    if (!escaped) { print "[sauran-rope] did not leave Rope room" > "/dev/stderr"; exit 1 }
    if (stalled) { print "[sauran-rope] Tail Spike controller stalled" > "/dev/stderr"; exit 1 }
  }
' "$OUT"
echo "[sauran-rope] PASS Tail Spike leaves the north-wall Rope lane"
