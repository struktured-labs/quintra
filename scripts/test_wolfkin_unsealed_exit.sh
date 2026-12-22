#!/usr/bin/env bash
# Regression: an open early room may leave an optional edge Crawler alive.
# Wolfkin's controller must honour that visible forward exit instead of letting
# combat-only border protection turn it back toward a two-HP target forever.
#
# The world is fixed; the holds (balance_holds.sh) are different trajectories
# through it. One trajectory could not carry this contract (#1702): any cycle
# change reroutes the run, and an ordinary death in room 15 after the boundary
# exit failed it. Over holds 0-47 main (0f50586be) met the bar on 48 and #1702,
# whose L1 Wolfkin first showed this, on 46. A controller that turns back at
# the boundary fails every hold, so most of five must pass.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
OUT="$(mktemp "$QTMP/quintra-wolfkin-open-exit.XXXXXX")"
trap 'rm -f "$OUT" "$OUT.lock"' EXIT
HOLDS=(${QUINTRA_OPEN_EXIT_HOLDS:-0 5 10 15 20})

# This is an exit-routing fixture, not a boss-survival gate. Use the coarse
# tester assist and require substantial progress beyond the early optional
# boundary; dedicated policy tests own Colossus performance.
QUINTRA_BOT_EASY=1 QUINTRA_BALANCE_RUNS=4 QUINTRA_BALANCE_CLASSES=0 \
  QUINTRA_BALANCE_TARGET_FRAME=460 QUINTRA_HOLD_JOBS="${QUINTRA_HOLD_JOBS:-2}" \
  QUINTRA_BALANCE_FRAMES="${QUINTRA_OPEN_EXIT_FRAMES:-20000}" \
  QUINTRA_BALANCE_HOST_TIMEOUT=400 \
  bash "$ROOT/scripts/balance_holds.sh" "$ROM" "$OUT" "${HOLDS[@]}"

awk -F, -v want="${#HOLDS[@]}" '
  NR == 1 { for (i = 1; i <= NF; ++i) col[$i] = i; next }
  {
    rows++
    if ($(col["seed"]) != 2064128647) wrong_seed = 1
    # With Road Echo support now hidden behind exploration, this fixed solo
    # world still proves the optional boundary exit by reaching room 10, but
    # visits seven rather than eight unique cells before later attrition.
    ok = $(col["max_room"]) >= 10 && $(col["rooms_seen"]) >= 7
    passed += ok
    printf "[wolfkin-open-exit] hold %s: room %s, %s cells seen%s\n",
      $(col["hold"]), $(col["max_room"]), $(col["rooms_seen"]), ok ? "" : " (short)"
  }
  END {
    if (rows != want) { print "[wolfkin-open-exit] expected " want " rows, got " rows+0 > "/dev/stderr"; exit 1 }
    if (wrong_seed) { print "[wolfkin-open-exit] controller world drifted" > "/dev/stderr"; exit 1 }
    if (passed * 2 <= want) {
      print "[wolfkin-open-exit] optional boundary enemy still prevents forward route (" passed+0 " of " want " holds left it)" > "/dev/stderr"
      exit 1
    }
    print "[wolfkin-open-exit] PASS Wolfkin leaves the unsealed boundary encounter on " passed " of " want " holds"
  }
' "$OUT"
