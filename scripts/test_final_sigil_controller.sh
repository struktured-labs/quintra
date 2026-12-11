#!/usr/bin/env bash
# The final Void Sanctum Sigil once exposed the pilot's tile-vs-pixel route
# mismatch. This is a controller-only completion proof: it drives the public
# D-pad/A/B inputs through the whole Void Sanctum, collects its Sigils, and
# requires all nine bosses and the victory, not merely a debugger-side room
# reachability check.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
TMP="$(mktemp -d /tmp/quintra-final-sigil-controller.XXXXXX)"
CSV="$TMP/run.csv"
STATE="$ROOT/tmp/mgba-states-smoke/quintra-stage-09-entry-picsean-easy.ss0"
test -s "$STATE"
bash "$ROOT/scripts/check_mgba_state_rom.sh" "$(dirname "$STATE")" "$ROM"

# The subject is the Void Sanctum route, not a nine-dungeon Normal run. The
# old power-on Normal seed 14 died in room 4 once Picsean started on 3-5
# hearts (#479), so the Sigil was never reached (#603). Resume Picsean on
# Easy at the stage-9 entry instead. Needs `make mgba-state-smoke`. On
# 02cdf367 it collects every Sigil and wins at frame ~30k.
QUINTRA_MGBA_STATE="$STATE" QUINTRA_BALANCE_RESUME_STATE=1 \
  QUINTRA_BOT_EASY=1 QUINTRA_BALANCE_RUNS=1 QUINTRA_BALANCE_CLASSES=3 \
  QUINTRA_BALANCE_FRAMES=60000 QUINTRA_BALANCE_HOST_TIMEOUT=2400 \
  QUINTRA_MGBA_SAVE_DIR="$TMP/save" QUINTRA_BALANCE_OUT="$CSV" \
  QUINTRA_BALANCE_SKIP_REPORT=1 \
  bash "$ROOT/scripts/run_balance_bot.sh" "$ROM" >/dev/null

awk -F, '
  NR == 1 { for (i = 1; i <= NF; ++i) col[$i] = i; next }
  NR == 2 {
    if ($(col["victory"]) != 1 || $(col["bosses"]) != 9 || $(col["frames"]) >= 60000) {
      print "[final-sigil-controller] the Void Sanctum run did not finish" > "/dev/stderr"
      exit 1
    }
    printf "[final-sigil-controller] PASS bosses=%s frames=%s\n", \
      $(col["bosses"]), $(col["frames"])
    found = 1
  }
  END { if (!found) exit 1 }
' "$CSV"
