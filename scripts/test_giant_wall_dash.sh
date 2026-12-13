#!/usr/bin/env bash
# Regression: a close-range champion hit by a giant in the top danger strip
# must not begin its eight-frame recovery dash upward into that wall. The fixed
# world reaches that live geometry using only title timing and ordinary
# controller inputs; debug output is read-only telemetry.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
DIR="$(mktemp -d "$QTMP/quintra-giant-wall-dash.XXXXXX")"
OUT="$DIR/balance.csv"

# Debug telemetry plus 248x248 route analysis can exceed two wall-clock
# minutes on a loaded host. The cartridge-side 9,000-frame contract stays
# fixed; only the external process watchdog gets enough time to emit its row.
QUINTRA_BALANCE_RUNS=95 QUINTRA_BALANCE_CLASSES=0 \
  QUINTRA_BALANCE_TARGET_FRAME=460 QUINTRA_BALANCE_FRAMES=9000 \
  QUINTRA_BALANCE_HOST_TIMEOUT=360 QUINTRA_BALANCE_OUT="$OUT" \
  QUINTRA_BALANCE_DEBUG=1 QUINTRA_BALANCE_DEBUG_DIR="$DIR" \
  QUINTRA_BOT_DASH_SELFTEST=1 \
  QUINTRA_BALANCE_SKIP_REPORT=1 \
  bash "$ROOT/scripts/run_balance_bot.sh" "$ROM" >/dev/null

# The bot's debug log, by name: run_balance_bot.sh also writes mGBA console
# logs (balance-trials/mgba-*.log, empty here) under the same directory, and
# "the first *.log find returns" was one of those whenever find descended
# there first (GNU find on the CI runner; bfs lists top-level files first).
# The last attempt is the one whose CSV row was kept.
LOG="$(ls "$DIR"/run-95-class-0-*.log 2>/dev/null | sort | tail -1)"
test -n "$LOG"
python3 - "$LOG" <<'PY'
import re
import sys

dash = re.compile(
    r"BOTBODYDASH f=(\d+) room=(\d+) pos=(\d+),(\d+) "
    r"target=(\d+)@(\d+),(\d+) dir=([0-9A-F]+)"
)
hit = re.compile(
    r"BOTHIT f=(\d+) room=(\d+) world=0:\d+ hp=\d+->\d+ "
    r"src=(\d+) pos=(\d+),(\d+)"
)
edge_dashes = 0
edge_hits = 0
selftest = None
for line in open(sys.argv[1], encoding="utf-8", errors="replace"):
    if "BOTDASHSELFTEST" in line:
        selftest = int(line.rsplit("=", 1)[1], 16)
    found_hit = hit.search(line)
    if found_hit:
        _frame, room, kind, _px, py = found_hit.groups()
        if int(kind) == 1 and int(py) <= 7:
            edge_hits += 1
    found = dash.search(line)
    if not found:
        continue
    _frame, room, _px, py, kind, _tx, ty, direction = found.groups()
    # Giant stage bosses are kind 1 in local room zero. The recovery itself is
    # eight pixels: y<=7 would cross the screen boundary, while y=8+ has a
    # legal full lane. Keep the assertion on the exact illegal strip. 0x40 is
    # UP.
    if int(kind) == 1 and int(py) <= 7:
        edge_dashes += 1
        if int(direction, 16) == 0x40:
            raise SystemExit("[giant-wall-dash] selected UP into the top wall")
if edge_hits == 0 and edge_dashes == 0:
    if selftest is None:
        raise SystemExit("[giant-wall-dash] missing live collision self-test")
    if selftest == 0x40:
        raise SystemExit("[giant-wall-dash] selected UP into the top wall")
PY

echo "[giant-wall-dash] PASS giant recovery avoids a top-wall dash"
