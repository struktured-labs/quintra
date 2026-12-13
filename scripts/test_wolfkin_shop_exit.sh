#!/usr/bin/env bash
# Regression: an affordable optional counter must never trap the read-only
# Wolfkin pilot. It must visit the merchant, then continue through the
# normal door route without a RAM write.
#
# Re-pinned for #603. The old fixed replay (fresh Normal boot, target frame
# 460, seed 2064128647) no longer generates a counter on the room-four route.
# A sweep of target frames 400..980 found no fresh Normal world where
# Wolfkin reaches one inside 3500 frames. The stage 3 sanctuary checkpoint
# (native Easy) is the one Wolfkin checkpoint whose route crosses a merchant:
# measured on main 1ac3d01b, it visits it and reaches room 77 alive.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
OUT="$(mktemp "$QTMP/quintra-wolfkin-shop-exit.XXXXXX")"
STATE="$ROOT/tmp/mgba-states-smoke/quintra-stage-03-sanctuary-wolfkin-easy.ss0"
test -s "$STATE"

QUINTRA_MGBA_STATE="$STATE" QUINTRA_BALANCE_RESUME_STATE=1 \
  QUINTRA_BOT_EASY=1 QUINTRA_BALANCE_RUNS=1 QUINTRA_BALANCE_CLASSES=0 \
  QUINTRA_BALANCE_FRAMES=8000 QUINTRA_BALANCE_HOST_TIMEOUT=900 \
  QUINTRA_BALANCE_OUT="$OUT" \
  QUINTRA_BALANCE_SKIP_REPORT=1 \
  bash "$ROOT/scripts/run_balance_bot.sh" "$ROM" >/dev/null

awk -F, '
  NR == 1 { for (i = 1; i <= NF; ++i) c[$i] = i; next }
  NR == 2 {
    if ($(c["shop_visits"]) < 1) { print "[wolfkin-shop-exit] never reached the counter" > "/dev/stderr"; exit 1 }
    if ($(c["rooms_seen"]) < 4) { print "[wolfkin-shop-exit] did not continue past the counter" > "/dev/stderr"; exit 1 }
    if ($(c["death_source"]) != 255) { print "[wolfkin-shop-exit] died on the route" > "/dev/stderr"; exit 1 }
    if ($(c["max_target_stall_frames"]) > 3600) { print "[wolfkin-shop-exit] stalled" > "/dev/stderr"; exit 1 }
    ok = 1
  }
  END { exit ok ? 0 : 1 }
' "$OUT"

echo "[wolfkin-shop-exit] PASS optional counter yields to the forward route"
