#!/usr/bin/env bash
# Regression: room 13 in the fixed Sauran world is intentionally unsealed.
# The pilot must move on toward the Sigil instead of treating a split Rift Ooze
# as a mandatory clear and idling in optional combat for the whole run.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
OUT="$ROOT/tmp/sauran-open-room-exit.csv"
mkdir -p "$ROOT/tmp"
TRACE=$(mktemp "${TMPDIR:-$ROOT/tmp}/sauran-open-room.XXXXXX")
trap 'rm -f "$TRACE"' EXIT

# This is an optional-combat routing fixture, not a Normal boss-balance gate.
# Keep the tester assist and the 30,000-frame budget for stall telemetry.
QUINTRA_BOT_EASY=1 QUINTRA_BOT_GIANT_POLICY=baseline \
  QUINTRA_BALANCE_TRACE_DIR="" QUINTRA_BOT_OBS_TRACE_OUT="$TRACE" \
  QUINTRA_FIXED_MATRIX_CLASSES=1 \
  QUINTRA_FIXED_MATRIX_FRAME=1000 \
  QUINTRA_FIXED_MATRIX_SEED=2064128163 \
  QUINTRA_FIXED_MATRIX_FRAMES=30000 \
  QUINTRA_FIXED_MATRIX_HOST_TIMEOUT=900 \
  QUINTRA_FIXED_MATRIX_OUT="$OUT" \
  QUINTRA_FIXED_MATRIX_SAVE_DIR="$ROOT/tmp/sauran-open-room-exit-saves" \
  bash "$ROOT/scripts/fixed_controller_matrix.sh" "$ROM" >/dev/null

awk -F, '
  NR == 1 { for (i = 1; i <= NF; ++i) col[$i] = i; next }
  {
    rows++
    if ($(col["seed"]) != 2064128163) wrong_seed = 1
    if ($(col["max_target_stall_room"]) == 13 && $(col["max_target_stall_frames"]) > 720) ooze_stall = 1
  }
  END {
    if (rows != 1) { print "[sauran-open-room] missing fixed controller row" > "/dev/stderr"; exit 1 }
    if (wrong_seed) { print "[sauran-open-room] fixed controller world drifted" > "/dev/stderr"; exit 1 }
    if (ooze_stall) { print "[sauran-open-room] optional Rift Ooze still stalled room 13" > "/dev/stderr"; exit 1 }
  }
' "$OUT"

# Room IDs name graph cells (#1686). After the trial in 13 the Sigil route
# goes back through 12 to 11. Require onward progress
# so merely bouncing through the entrance cannot pass. A later death in 10
# can leave max_room at 13 even after a successful exit.
awk -F, '
  /^#/ { next }
  # Observation v5 records every room change (frame, room, world_mode).
  $3 != 0 { previous = current = -1; next }
  $2 != current {
    if (previous == 13 && current == 12 && $2 == 11) progressed = 1
    previous = current
    current = $2
  }
  END {
    if (!progressed) {
      print "[sauran-open-room] missing exit from 13 through 12 to 11" > "/dev/stderr"
      exit 1
    }
  }
' "$TRACE"
echo "[sauran-open-room] PASS left room 13 and continued through 12 to 11"
