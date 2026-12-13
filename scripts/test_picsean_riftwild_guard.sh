#!/usr/bin/env bash
# Regression: Picsean crosses a Riftwild into the next dungeon alive, with the
# smart Tidal Wave guard live for nearby body threats on the mandatory lane.
# Re-pinned (#603): the power-on fixed-seed world (2064128163) now dies in
# stage 2 to Facet Ram attrition in a Reaper hunt before its second boss, so
# this resumes the Riftwild-after-stage-2 smoke checkpoint (Easy). Measured on
# main 99e978b9: the hero leaves the Riftwild (room 40) into the stage-3
# dungeon at about frame 1,100. Note: no body threat forces the guard on this
# checkpoint (disabling it crosses as well), so this guards the crossing
# outcome rather than that one branch.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
STATE="$ROOT/tmp/mgba-states-smoke/quintra-riftwild-after-stage-02-picsean-easy.ss0"
if [ ! -s "$STATE" ]; then
  echo "[picsean-riftwild] missing $STATE: run make mgba-state-smoke" >&2
  exit 1
fi
bash "$ROOT/scripts/check_mgba_state_rom.sh" "$(dirname "$STATE")" "$ROM"
TMP="$(mktemp -d "$QTMP/quintra-picsean-riftwild.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT

QUINTRA_MGBA_STATE="$STATE" QUINTRA_BALANCE_RESUME_STATE=1 \
  QUINTRA_BOT_EASY=1 QUINTRA_BALANCE_RUNS=1 QUINTRA_BALANCE_CLASSES=3 \
  QUINTRA_BALANCE_FRAMES=4000 QUINTRA_BALANCE_HOST_TIMEOUT=900 \
  QUINTRA_MGBA_SAVE_DIR="$TMP/save" QUINTRA_BALANCE_OUT="$TMP/run.csv" \
  QUINTRA_BALANCE_SKIP_REPORT=1 \
  bash "$ROOT/scripts/run_balance_bot.sh" "$ROM" >/dev/null

awk -F, '
  NR == 1 { for (i = 1; i <= NF; ++i) col[$i] = i; next }
  NR == 2 {
    found = 1
    if ($(col["world_mode"]) != 0 || $(col["max_room"]) <= 40 || $(col["world_hops"]) < 1) {
      printf "[picsean-riftwild] did not cross Riftwild into the next dungeon (world %s, room %s, hops %s)\n", \
        $(col["world_mode"]), $(col["max_room"]), $(col["world_hops"]) > "/dev/stderr"; exit 1
    }
    if ($(col["death_source"]) != 255) {
      print "[picsean-riftwild] controller died on the Riftwild route" > "/dev/stderr"; exit 1
    }
    printf "[picsean-riftwild] PASS crossed into room %s, min HP %s\n", $(col["max_room"]), $(col["min_hp"])
  }
  END { if (!found) { print "[picsean-riftwild] missing controller row" > "/dev/stderr"; exit 1 } }
' "$TMP/run.csv"
