#!/usr/bin/env bash
# Regression: Wolfkin's 64px Fang needs a measured attack/retreat giant lane
# and contextual Howl; firing while diagonally misaligned or walking forward
# through a valid Fang lane reintroduced body attrition. Three native Easy
# boss checkpoints exercise distinct live Colossi, and each must be cleared
# without a live-combat stall.
#
# Re-pinned for #603: this used to start three fresh Normal runs and require
# three bosses each in 18000 frames. Since the 3-5-heart starts (#479) the
# read-only pilot dies to route attrition before any boss (rooms 2-10), so
# the old shape measured the route, not the Fang policy. Like the Sauran,
# Vespine and Corvin boss contracts, it now starts at the checkpoint, so the
# checkpoint supplies progression only and every fight is live.
# Stages 1, 4 and 7 are one Colossus per region. On main 1ac3d01b the policy
# cleared stages 1-4, 7 and 8 and died on 5, 6 and 9 (giant at 76, 40 and
# 151 HP): those are balance data on #603, not this contract.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
OUT="$(mktemp "$QTMP/quintra-wolfkin-boss.XXXXXX")"

for replay in '11 01' '14 04' '17 07'; do
  read -r run stage <<EOF
$replay
EOF
  STATE="$ROOT/tmp/mgba-states-smoke/quintra-stage-${stage}-boss-wolfkin-easy.ss0"
  test -s "$STATE"
  QUINTRA_MGBA_STATE="$STATE" QUINTRA_BALANCE_RESUME_STATE=1 \
    QUINTRA_BOT_EASY=1 QUINTRA_BALANCE_RUNS="$run" QUINTRA_BALANCE_CLASSES=0 \
    QUINTRA_BALANCE_FRAMES=12000 QUINTRA_BALANCE_HOST_TIMEOUT=900 \
    QUINTRA_BALANCE_OUT="$OUT" QUINTRA_BALANCE_APPEND=1 \
    QUINTRA_BALANCE_SKIP_REPORT=1 \
    bash "$ROOT/scripts/run_balance_bot.sh" "$ROM" >/dev/null
done

awk -F, '
  NR == 1 {
    for (i = 1; i <= NF; ++i) col[$i] = i
    next
  }
  {
    rows++
    if ($(col["boss_attempts"]) >= 1 && $(col["boss_clear_frames"]) > 0)
      clears++
    if ($(col["death_source"]) != 255 && $(col["boss_clear_frames"]) == 0)
      early_deaths++
    if ($(col["max_target_stall_frames"]) > 3600 && $(col["min_hp"]) > 0)
      stalled = 1
  }
  END {
    if (rows != 3) { print "[wolfkin-boss] missing checkpoint rows" > "/dev/stderr"; exit 1 }
    if (clears != 3) { print "[wolfkin-boss] Fang policy did not clear all three Colossi" > "/dev/stderr"; exit 1 }
    if (early_deaths > 0) { print "[wolfkin-boss] Fang policy died before a clear" > "/dev/stderr"; exit 1 }
    if (stalled) { print "[wolfkin-boss] live-combat stall" > "/dev/stderr"; exit 1 }
  }
' "$OUT"
echo "[wolfkin-boss] PASS Fang policy cleared three distinct live Colossi without a stall"
