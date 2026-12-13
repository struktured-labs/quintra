#!/usr/bin/env bash
# Regression: Sauran fights through Frost Vault's covered Stone Sentinel
# without an indefinite stall, then clears the stage.
#
# Re-pinned for #603. The old fixed replay (fresh boot, target frame 540,
# seed 2064128343) checked rooms 21/24 of a layout that no longer exists:
# Frost is now rooms 65-87, and that world dies to a Hornet in room 2.
# The stage 4 checkpoints (native Easy) reach Frost directly. From the
# sanctuary checkpoint, on main 5b2bf60d plus the #603 bot fixes (Law gate
# route, release-timed ward, phase-switch solve), Sauran fights a Sentinel
# in room 86, survives, beats the Frost Colossus and reaches room 104.
# Before the ward fix, B held every frame only charged the spell, so the
# Sentinel walked Sauran to death with MP full.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
OUT="$(mktemp "$QTMP/quintra-sauran-frost-lane.XXXXXX")"
trap 'rm -f "$OUT" "$OUT.lock"' EXIT
STATE="$ROOT/tmp/mgba-states-smoke/quintra-stage-04-sanctuary-sauran-easy.ss0"
test -s "$STATE"

QUINTRA_MGBA_STATE="$STATE" QUINTRA_BALANCE_RESUME_STATE=1 \
  QUINTRA_BOT_EASY=1 QUINTRA_BALANCE_RUNS=1 QUINTRA_BALANCE_CLASSES=1 \
  QUINTRA_BALANCE_FRAMES=36000 QUINTRA_BALANCE_HOST_TIMEOUT=1500 \
  QUINTRA_BALANCE_OUT="$OUT" QUINTRA_BALANCE_SKIP_REPORT=1 \
  bash "$ROOT/scripts/run_balance_bot.sh" "$ROM" >/dev/null

awk -F, '
  NR == 1 { for (i = 1; i <= NF; ++i) c[$i] = i; next }
  NR == 2 {
    rows++
    # enemy_mask bit 1 = ENEMY_STONE_SENTINEL engaged.
    if (int($(c["enemy_mask"]) / 2) % 2 == 0) { print "[sauran-frost-lane] never reached the Sentinel" > "/dev/stderr"; exit 1 }
    if ($(c["death_source"]) == 1) { print "[sauran-frost-lane] killed by the Sentinel" > "/dev/stderr"; exit 1 }
    if ($(c["max_target_stall_enemy"]) == 1 && $(c["max_target_stall_frames"]) > 1800) {
      print "[sauran-frost-lane] stalled on the Sentinel" > "/dev/stderr"; exit 1
    }
    if ($(c["bosses"]) < 4 || $(c["max_room"]) < 88) { print "[sauran-frost-lane] did not clear Frost" > "/dev/stderr"; exit 1 }
  }
  END { if (rows != 1) { print "[sauran-frost-lane] missing row" > "/dev/stderr"; exit 1 } }
' "$OUT"
echo "[sauran-frost-lane] PASS Sauran clears the covered Frost Sentinel and the stage"
