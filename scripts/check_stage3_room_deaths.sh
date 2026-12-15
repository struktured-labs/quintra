#!/usr/bin/env bash
# #1103: the stage-3 Normal room death gate, measured tightly enough to fail.
#
# CI's room smoke runs 60 stage-3 fights, too few to judge a 25% gate (about
# 5 points of noise), so there it only flags past 25% and fails past 40%.
# This runs the same fixtures (2 plain + 2 Cinder rooms per hero, average
# tier, Normal) over 18 seeds: 360 fights, about 2 points of noise, and
# fails past 25% (baseline 13%; 15-18% over 18 seeds, see #1103).
#
# usage: scripts/check_stage3_room_deaths.sh [ROM] [SEEDS]
# Opt-in / nightly. About 10 minutes with 8 jobs. Exit 1 past the gate.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
[ -f setenv.sh ] && . ./setenv.sh
ROM="${1:-rom/working/quintra.gbc}"
SEEDS="${2:-18}"
QTMP="${TMPDIR:-$ROOT/tmp}"
OUT="$QTMP/stage3-room-deaths"
rm -rf "$OUT"; mkdir -p "$OUT"
JOBS="${QUINTRA_JOBS:-$(( $(nproc) > 8 ? 8 : $(nproc) ))}"
export PYTHONPATH="$ROOT/scripts/quintra_sitecustomize" QUINTRA_STATE_WAIVE_CHECKS=marked_gate
R=(uv run --quiet --with "pyboy==2.7.0" --with pillow python scripts/balance_rooms.py)
"${R[@]}" fixtures --rom "$ROM" --stages 3 --difficulties normal --rooms 2 --extra "" \
  --cinder 2 --jobs "$JOBS" --out "$OUT/rooms" > "$OUT/fixtures.log" 2>&1 \
  || { tail -20 "$OUT/fixtures.log"; exit 2; }
"${R[@]}" fight --rom "$ROM" --fixtures "$OUT/rooms" --stages 3 --skills average \
  --seeds "$SEEDS" --jobs "$JOBS" --out "$OUT/rooms-normal.csv" > "$OUT/fight.log" 2>&1 \
  || { tail -20 "$OUT/fight.log"; exit 2; }
python3 scripts/balance_rooms_report.py "$OUT/rooms-normal.csv" --out "$OUT/report" \
  --check scripts/balance_thresholds.json
