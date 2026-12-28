#!/usr/bin/env bash
# The Picsean pilot beats The Unnamer, the last boss, from his door on Easy.
#
# test_picsean_victory_replay.sh plays all of stage 9 and passes on a win rate.
# It hid a fault for three days: since the curtains came between two World
# Collapses (#1766) the bot took each of them for a Collapse and stood still in
# a corner (void_safe_pocket_step), where 7 in 10 of its hits landed. It still
# won 44 of 48 full runs on one cart, and 33 to 42 on the next ones, so that PRs
# with no part in that fight went red (#1917, #1937).
#
# From the boss-door checkpoint, on 24 holds (balance_holds.sh), a win counts
# within 3,500 frames. Measured on main afba067a3: the bot wins 24 of 24 (72 of
# 72 on more holds, the slowest in 3,164); with the old rule 1 of 24.
# The planted fault: the same bot with the old rule on 8 of the holds. It must
# fall short of the same share, or this check has gone blind.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
STATE="$ROOT/tmp/mgba-states-smoke/quintra-stage-09-boss-picsean-easy.ss0"
if [ ! -s "$STATE" ]; then
  echo "[unnamer-door] missing $STATE: run make mgba-state-smoke" >&2
  exit 1
fi
bash "$ROOT/scripts/check_mgba_state_rom.sh" "$(dirname "$STATE")" "$ROM"
TMP="$(mktemp -d "$QTMP/quintra-unnamer-door.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT
BOT="$ROOT/scripts/quintra_balance_bot.lua"
RULE='target.pattern ~= 8 or target.collapse ~= 1 then'
OLD_RULE='target.pattern ~= 8 or target.collapse == 0 then'
FRAMES=3500
HOLDS="$(seq -s ' ' 0 5 115)"
MIN_WINS=20
FAULT_HOLDS="$(seq -s ' ' 0 5 35)"
FAULT_MAX=6                 # of 8: under MIN_WINS' share of 24

# wins <bot> <holds...>: how many are won. A hold with no row is a loss.
wins() {
  local bot=$1 csv="$TMP/holds.csv"
  shift
  rm -f "$csv"
  QUINTRA_BALANCE_BOT_SCRIPT="$bot" QUINTRA_MGBA_STATE="$STATE" \
    QUINTRA_BALANCE_RESUME_STATE=1 QUINTRA_BOT_EASY=1 QUINTRA_BALANCE_RUNS=1 \
    QUINTRA_BALANCE_CLASSES=3 QUINTRA_BALANCE_FRAMES="$FRAMES" \
    QUINTRA_BALANCE_HOST_TIMEOUT=600 QUINTRA_BOT_THREAT_POLICY=collision \
    QUINTRA_HOLD_JOBS="${QUINTRA_HOLD_JOBS:-$(nproc)}" QUINTRA_HOLD_ALLOW_MISSING=1 \
    TMPDIR="$TMP" bash "$ROOT/scripts/balance_holds.sh" "$ROM" "$csv" "$@" >&2
  awk -F, 'NR == 1 { for (i = 1; i <= NF; ++i) col[$i] = i; next }
    $(col["victory"]) == 1 { n++ }
    { printf "[unnamer-door] hold %s: %s at frame %s, min HP %s\n", $(col["hold"]),
        $(col["victory"]) == 1 ? "won" : "not won", $(col["frames"]), $(col["min_hp"]) > "/dev/stderr" }
    END { print n + 0 }' "$csv"
}

if [ "$(grep -cF "$RULE" "$BOT")" != 1 ]; then
  echo "[unnamer-door] FAIL: the bot's World Collapse rule has moved; plant the fault again" >&2
  exit 1
fi
sed "s/$RULE/$OLD_RULE/" "$BOT" > "$TMP/old-rule.lua"
# shellcheck disable=SC2086
WON="$(wins "$BOT" $HOLDS)"
# shellcheck disable=SC2086
FAULT="$(wins "$TMP/old-rule.lua" $FAULT_HOLDS)"
echo "[unnamer-door] $WON of $(wc -w <<< "$HOLDS") won within $FRAMES frames (need $MIN_WINS); with the old rule planted $FAULT of $(wc -w <<< "$FAULT_HOLDS") (at most $FAULT_MAX)"
if [ "$FAULT" -gt "$FAULT_MAX" ]; then
  echo "[unnamer-door] FAIL: the planted fault passes too" >&2
  exit 1
fi
if [ "$WON" -lt "$MIN_WINS" ]; then
  echo "[unnamer-door] FAIL: too few fights won" >&2
  exit 1
fi
echo "[unnamer-door] PASS"
