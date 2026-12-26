#!/usr/bin/env bash
# Regression: an open early room may leave an optional edge Crawler alive.
# Wolfkin's controller must honour that visible forward exit instead of letting
# combat-only border protection turn it back toward a two-HP target forever.
#
# The world is fixed; the holds (balance_holds.sh) are different trajectories
# through it. One trajectory could not carry this contract (#1702): any cycle
# change reroutes the run, and an ordinary death in room 15 after the boundary
# exit failed it. So 24 holds must give 21, as the Rope route does.
#
# The holds are 7 frames apart (#1835). One frame apart they were not 24
# trajectories: the controller's own rhythm absorbs a shift of a few frames, so
# holds 0-3 crossed every door on the same frame and one early death counted
# four times. 24 such holds held only 9-17 different runs; 7 apart, all 24
# differ. Measured over 96 holds (0, 7 .. 665): main ad668a84a 93, #1835 94. A
# controller that never yields the optional fight gets 8 of 24, one that stands
# still instead of taking the open door 0 of 24.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
OUT="$(mktemp "$QTMP/quintra-wolfkin-open-exit.XXXXXX")"
trap 'rm -f "$OUT" "$OUT.lock"' EXIT
HOLDS=(${QUINTRA_OPEN_EXIT_HOLDS:-$(seq 0 7 161)})
NEED="${QUINTRA_OPEN_EXIT_NEED:-21}"

# This is an exit-routing fixture, not a boss-survival gate. Use the coarse
# tester assist and require substantial progress beyond the early optional
# boundary; dedicated policy tests own Colossus performance.
QUINTRA_BOT_EASY=1 QUINTRA_BALANCE_RUNS=4 QUINTRA_BALANCE_CLASSES=0 \
  QUINTRA_BALANCE_TARGET_FRAME=460 QUINTRA_HOLD_JOBS="${QUINTRA_HOLD_JOBS:-2}" \
  QUINTRA_BALANCE_FRAMES="${QUINTRA_OPEN_EXIT_FRAMES:-8000}" \
  QUINTRA_BALANCE_HOST_TIMEOUT=400 \
  bash "$ROOT/scripts/balance_holds.sh" "$ROM" "$OUT" "${HOLDS[@]}"

awk -F, -v want="${#HOLDS[@]}" -v need="$NEED" '
  NR == 1 { for (i = 1; i <= NF; ++i) col[$i] = i; next }
  {
    rows++
    if ($(col["seed"]) != 2064128647) wrong_seed = 1
    # Seven cells seen: the pilot left six rooms. The world starts in room 12,
    # so the highest room number says nothing about leaving one.
    ok = $(col["rooms_seen"]) >= 7
    passed += ok
    printf "[wolfkin-open-exit] hold %s: room %s, %s cells seen%s\n",
      $(col["hold"]), $(col["max_room"]), $(col["rooms_seen"]), ok ? "" : " (short)"
  }
  END {
    if (rows != want) { print "[wolfkin-open-exit] expected " want " rows, got " rows+0 > "/dev/stderr"; exit 1 }
    if (wrong_seed) { print "[wolfkin-open-exit] controller world drifted" > "/dev/stderr"; exit 1 }
    if (passed < need) {
      print "[wolfkin-open-exit] optional boundary enemy still prevents forward route (" passed+0 " of " want " holds left it, need " need ")" > "/dev/stderr"
      exit 1
    }
    print "[wolfkin-open-exit] PASS Wolfkin leaves the unsealed boundary encounter on " passed " of " want " holds"
  }
' "$OUT"
