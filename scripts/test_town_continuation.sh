#!/usr/bin/env bash
# Regression: a controller run that reaches the three-screen town must take
# its north gate into the next dungeon rather than pacing at the gate lip.
# Picsean on Easy, from the Riftwild just after the stage-3 Colossus: it
# walks into the town, makes the deliberate market + forge/apothecary detour,
# then leaves by the north gate.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
OUT="$(mktemp "$QTMP/quintra-town-continuation.XXXXXX")"
STATE="$ROOT/tmp/mgba-states-smoke/quintra-riftwild-after-stage-03-picsean-easy.ss0"
test -s "$STATE"
bash "$ROOT/scripts/check_mgba_state_rom.sh" "$(dirname "$STATE")" "$ROM"

# This is a town-geometry/controller fixture, not a combat-balance gate. It
# used to play the whole run from power-on (town entry near frame 153k), so
# any combat or route change in stages 1-3 broke it before it reached the
# town (#603: a spike-walled room-48 route, then a full-MP wisp the cart
# refused). Resume at the town's doorstep instead. Needs
# `make mgba-state-smoke`. On 02cdf367 the town is entered at frame ~1.3k and
# left by the north gate at ~2.2k; 10k frames keeps the 3,600-frame
# town-gate stall assertion below meaningful.
QUINTRA_MGBA_STATE="$STATE" QUINTRA_BALANCE_RESUME_STATE=1 \
  QUINTRA_BOT_EASY=1 QUINTRA_BALANCE_RUNS=1 QUINTRA_BALANCE_CLASSES=3 \
  QUINTRA_BALANCE_FRAMES=10000 QUINTRA_BALANCE_HOST_TIMEOUT=1200 \
  QUINTRA_BALANCE_TARGET_FRAME=1000 QUINTRA_BOT_THREAT_POLICY=collision \
  QUINTRA_BALANCE_OUT="$OUT" QUINTRA_BALANCE_SKIP_REPORT=1 \
  bash "$ROOT/scripts/run_balance_bot.sh" "$ROM" >/dev/null

awk -F, '
  NR == 1 {
    for (i = 1; i <= NF; ++i) col[$i] = i
    next
  }
  NR == 2 {
    found = 1
    if ($(col["towns"]) < 1) {
      print "[town-continuation] did not reach the town" > "/dev/stderr"
      exit 1
    }
    if ($(col["town_market_visits"]) < 1 || $(col["town_quarter_visits"]) < 1) {
      print "[town-continuation] did not visit both town build-choice screens" > "/dev/stderr"
      exit 1
    }
    # The town-63 north gate enters room 64, the first room of the
    # next dungeon. Requiring later cells would accidentally couple this gate
    # to surviving two subsequent randomized combat rooms and to whichever
    # optional weapon build the controller happened to take.
    if ($(col["max_room"]) < 64) {
      print "[town-continuation] north gate did not continue the run" > "/dev/stderr"
      exit 1
    }
    # `max_route_frames` covers the rest of the run too. Only a prolonged
    # dwell in room 63 is evidence that the actual town north gate failed;
    # a later procedural dungeon route must not be mislabeled as this gate.
    if ($(col["max_route_room"]) == 63 && $(col["max_route_frames"]) > 3600) {
      print "[town-continuation] town north-gate route stall" > "/dev/stderr"
      exit 1
    }
  }
  END {
    if (!found) {
      print "[town-continuation] missing controller row" > "/dev/stderr"
      exit 1
    }
  }
' "$OUT"
echo "[town-continuation] PASS north civic lane reaches the next dungeon"
