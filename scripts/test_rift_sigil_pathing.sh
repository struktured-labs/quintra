#!/usr/bin/env bash
# Regression: controller-only routing must path around cover to collect the
# non-magnetic Rift Sigil. The paired seed used to leave the agent pressing
# into a pillar in room 2 for its entire run.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
OUT="$(mktemp "$QTMP/quintra-rift-sigil-path.XXXXXX")"

# The 31x31 fields make each emulated frame more expensive for the external
# route auditor. Keep the gameplay budget at 7,000 frames; only relax wall
# time. The fixed run-2 route measures just over three minutes on this host.
# The confirm frame draws the world, so it is pinned: relative to the class
# page, a page that draws two frames sooner (#1748) dealt this route another
# dungeon, where the pilot dies in room 2.
QUINTRA_BALANCE_RUNS=2 QUINTRA_BALANCE_CLASSES=0 \
  QUINTRA_BALANCE_TARGET_FRAME=404 \
  QUINTRA_BALANCE_FRAMES=7000 QUINTRA_BALANCE_HOST_TIMEOUT=300 \
  QUINTRA_BALANCE_OUT="$OUT" \
  bash "$ROOT/scripts/run_balance_bot.sh" "$ROM" >/dev/null

max_room=$(awk -F, 'NR == 2 { print $5 }' "$OUT")
test "${max_room:-0}" -ge 6
echo "[rift-sigil-path] PASS room=$max_room"
