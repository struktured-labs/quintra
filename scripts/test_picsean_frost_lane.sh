#!/usr/bin/env bash
# Regression: Picsean's full-room BubbleBolt clears the Frost Spider (boss
# four) alive instead of re-entering the web at short orbit range.
# Re-pinned (#603): the power-on fixed-seed world (2064128163) now dies in
# stage 2 to Facet Ram attrition in a Reaper hunt, long before Frost Vault,
# so this resumes the stage-4 boss-door smoke checkpoint (Easy) and fights
# only the Spider. Measured on main 99e978b9: the Spider falls at about
# frame 2,000, min HP 8. Note: the pattern-3 (Frost Spider) lane clause no
# longer discriminates here; with it disabled Picsean still clears the boss
# (Easy, min HP 10) and both variants die on Normal. This contract now guards
# the fight outcome, not that one clause.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
STATE="$ROOT/tmp/mgba-states-smoke/quintra-stage-04-boss-picsean-easy.ss0"
if [ ! -s "$STATE" ]; then
  echo "[picsean-frost-lane] missing $STATE: run make mgba-state-smoke" >&2
  exit 1
fi
bash "$ROOT/scripts/check_mgba_state_rom.sh" "$(dirname "$STATE")" "$ROM"
TMP="$(mktemp -d "$QTMP/quintra-picsean-frost-lane.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT

QUINTRA_MGBA_STATE="$STATE" QUINTRA_BALANCE_RESUME_STATE=1 \
  QUINTRA_BOT_EASY=1 QUINTRA_BALANCE_RUNS=1 QUINTRA_BALANCE_CLASSES=3 \
  QUINTRA_BOT_THREAT_POLICY=proximity \
  QUINTRA_BALANCE_FRAMES=6000 QUINTRA_BALANCE_HOST_TIMEOUT=900 \
  QUINTRA_MGBA_SAVE_DIR="$TMP/save" QUINTRA_BALANCE_OUT="$TMP/run.csv" \
  QUINTRA_BALANCE_SKIP_REPORT=1 \
  bash "$ROOT/scripts/run_balance_bot.sh" "$ROM" >/dev/null

awk -F, '
  NR == 1 { for (i = 1; i <= NF; ++i) col[$i] = i; next }
  NR == 2 {
    found = 1
    if ($(col["bosses"]) < 4) {
      print "[picsean-frost-lane] BubbleBolt did not clear the Frost Spider" > "/dev/stderr"; exit 1
    }
    if ($(col["death_source"]) != 255 || $(col["min_hp"]) < 4) {
      printf "[picsean-frost-lane] min HP %s (death source %s)\n", \
        $(col["min_hp"]), $(col["death_source"]) > "/dev/stderr"; exit 1
    }
    printf "[picsean-frost-lane] PASS Frost Spider cleared at frame %s, min HP %s\n", \
      $(col["boss_clear_frames"]), $(col["min_hp"])
  }
  END { if (!found) { print "[picsean-frost-lane] missing controller row" > "/dev/stderr"; exit 1 } }
' "$TMP/run.csv"
