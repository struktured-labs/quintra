#!/usr/bin/env bash
# Controller-only ending proof with exact input replay. The bot plays the
# Void Sanctum to Victory on Easy, then a fresh emulator loaded from the same
# checkpoint replays the recorded buttons and must reproduce Victory. This is
# ordinary controller input, never a RAM/RNG write.
# Re-pinned (#603): the power-on fixed world (2064128163) now dies in stage 2
# to Facet Ram attrition in a Reaper hunt, so the 365k-frame whole-campaign
# route never reaches the ending. This resumes the stage-9 entry smoke
# checkpoint. Measured on main 99e978b9: Victory at frame 35,152 (collision
# threat policy), replay PASS bosses=9 won=1. Relic collection is covered by
# test_boss_relic_collection.sh.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
NOI="${ROM%.gbc}.noi"
STATE="$ROOT/tmp/mgba-states-smoke/quintra-stage-09-entry-picsean-easy.ss0"
if [ ! -s "$STATE" ]; then
  echo "[picsean-victory] missing $STATE: run make mgba-state-smoke" >&2
  exit 1
fi
bash "$ROOT/scripts/check_mgba_state_rom.sh" "$(dirname "$STATE")" "$ROM"
TMP="$(mktemp -d "$QTMP/quintra-picsean-victory.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT
CSV="$TMP/holds.csv"
TRACE_DIR="$TMP/traces"
RESULT="$TMP/replay.result"
MGBA_BIN="${QUINTRA_MGBA_BIN:-mgba-headless}"
# Collision prediction avoids abandoning a valid route for a projectile whose
# lane never intersects the actual 6x6 hurtbox. It changes controller input
# only; the cartridge's Easy assist, enemies, procgen, and bosses remain real.
THREAT_POLICY="${QUINTRA_VICTORY_THREAT_POLICY:-collision}"
FRAME_BUDGET="${QUINTRA_VICTORY_FRAME_BUDGET:-60000}"
# Several trajectories (#914; since #1423 a win rate, below). The replay
# proves a winning hold's recorded buttons, idle hold frames included.
# Hold 11 died in room 212 until #937 taught the bot to step around stage
# 9's note crawlers on the phase plates (#927).
# #1161: on one #1145 build hold 3 replayed room 213's phase-switch phrase
# for 40,000 frames. The plate route turned one pixel short of a plate and
# the hero (1.75 px a frame) ran onto it, a wrong note every attempt. The
# route now keeps a frame's travel from the plates; holds 0-11 all win on
# that build and on main.
# #1412: on #1407's build holds 3 and 6 died to Void Halos in rooms 200 and
# 204, so #1407 ran 0 11. Hold 3 stood in a wide court steering for a seam
# its pillars block, which pre-empted the stall recovery. The bot now benches
# a steering rule that has not moved the hero (the seam after three seconds),
# and Picsean keeps off a Halo volley's eight rays until its shots expire.
# Holds 0-11 win on #1397's and #1407's builds and on main, so the contract
# asserts both Halo holds again.
# #1423: and then #1416's cheaper pivot builds moved frame phase from room
# 200 on and hold 6 lost to plain attrition. A named hold set flips with
# every code-layout shift (the bot is deterministic per ROM, chaotic in frame
# phase), so the contract asserts a win rate over holds 0-11 instead: at least
# VICTORY_MIN_WINS of them finish all nine bosses inside the frame budget
# (about 3% of holds lost across six recent builds: P(3+ losses in 12) is
# about 0.5%). The replay proves the first winning hold's buttons. A hold list
# given in QUINTRA_VICTORY_HOLDS (a repro) still needs every hold to win.
# #1495: 12 holds with a floor of 10 went red at 9/12 on a Facet Ram fix and
# on its layout-only null build alike: three losses of 12 is that noise, not
# a regression. Widened to 24 holds; measured: main db306960e 23/24, main
# 0f0529a86 23/24, the Ram fix 21/24, the null build 21/24. A floor of 19
# keeps main's margin.
# #1807: 18 of 24 on a healthy main (90 of 96 over more holds) stopped every
# PR. Now 24 holds decide only a clear case; an unclear one plays 24 more and
# is judged over all 48, at the same rate as 19 of 24 (79%):
#   wins each hold at   19 of 24 failed   now fails   plays the second lot
#   89% (issue #1807)         4.2%           1.3%           27%
#   94% (before Dec 25)       0.2%           0.0%            5%
#   70% (a real drop)        77.1%          87.7%           88%
# scripts/test_victory_rule.py holds the numbers and every path.
ALL_HOLDS="$(seq -s ' ' 0 23)"
MORE_HOLDS="$(seq -s ' ' 24 47)"
VICTORY_CLEAR_WINS=21     # of the first 24: won, no more to play
VICTORY_MIN_WINS=38       # of all 48
if [ -n "${QUINTRA_VICTORY_HOLDS:-}" ]; then
  HOLDS="$QUINTRA_VICTORY_HOLDS"
  read -ra HOLD_LIST <<< "$HOLDS"
  MIN_WINS="${QUINTRA_VICTORY_MIN_WINS:-${#HOLD_LIST[@]}}"
  MORE_HOLDS=""
else
  HOLDS="$ALL_HOLDS"
  MIN_WINS="$VICTORY_CLEAR_WINS"
fi

RS=$(awk '/DEF _run_state / {print $3}' "$NOI")
PL=$(awk '/DEF _player / {print $3}' "$NOI")
EN=$(awk '/DEF _entities / {print $3}' "$NOI")
TM=$(awk '/DEF _room_tilemap / {print $3}' "$NOI")
LS=$(awk '/DEF _loop_current_screen / {print $3}' "$NOI")
FC=$(awk '/DEF _loop_frame_counter / {print $3}' "$NOI")

# play_holds <csv> <holds...>: a hold with no row (host timeout, crash) is
# reported by balance_holds.sh; when none wrote one, the csv may be missing.
play_holds() {
  local csv=$1
  shift
  QUINTRA_MGBA_STATE="$STATE" QUINTRA_BALANCE_RESUME_STATE=1 \
    QUINTRA_BALANCE_RUNS=1 QUINTRA_BALANCE_CLASSES=3 \
    QUINTRA_BALANCE_FRAMES="$FRAME_BUDGET" QUINTRA_BALANCE_HOST_TIMEOUT=840 \
    QUINTRA_BOT_EASY=1 \
    QUINTRA_BOT_THREAT_POLICY="$THREAT_POLICY" \
    QUINTRA_HOLD_TRACE_DIR="$TRACE_DIR" TMPDIR="$TMP" \
    QUINTRA_HOLD_JOBS="${QUINTRA_HOLD_JOBS:-$(nproc)}" QUINTRA_HOLD_ALLOW_MISSING=1 \
    bash "$ROOT/scripts/balance_holds.sh" "$ROM" "$csv" "$@"
}

# judge <asked> <need>: one line per hold in $CSV on stderr; stdout is
# "<wins> <first winning hold>". A hold that wrote no row counts as a loss:
# the rate is over the holds asked for, not the rows seen.
judge() {
  awk -F, -v frame_budget="$FRAME_BUDGET" -v min_wins="$2" -v asked="$1" '
    NR == 1 { for (i = 1; i <= NF; ++i) col[$i] = i; next }
    {
      n++
      h = $(col["hold"])
      if ($(col["victory"]) != 1 || $(col["bosses"]) != 9) {
        printf "[picsean-victory] hold %s: lost (bosses %s, frames %s, death source %s room %s)\n", \
          h, $(col["bosses"]), $(col["frames"]), $(col["death_source"]), $(col["death_room"]) > "/dev/stderr"
      } else if ($(col["frames"]) >= frame_budget) {
        printf "[picsean-victory] hold %s: frame budget exceeded\n", h > "/dev/stderr"
      } else {
        wins++
        if (first == "") first = h
        printf "[picsean-victory] hold %s: won at frame %s, min HP %s\n", \
          h, $(col["frames"]), $(col["min_hp"]) > "/dev/stderr"
      }
    }
    END {
      printf "[picsean-victory] %d of %d holds won, %d wrote no row (need %d)\n", \
        wins, asked, asked - n, min_wins > "/dev/stderr"
      print wins + 0, first
    }
  ' "$CSV"
}

read -ra HOLD_LIST <<< "$HOLDS"
play_holds "$CSV" "${HOLD_LIST[@]}"
# Keep the rows where CI uploads contract logs on failure.
mkdir -p "$ROOT/tmp/balance-contracts"
cp "$CSV" "$ROOT/tmp/balance-contracts/picsean-victory-holds.csv"
read -r WINS REPLAY_HOLD <<< "$(judge "${#HOLD_LIST[@]}" "$MIN_WINS")"

read -ra MORE_LIST <<< "$MORE_HOLDS"
if [ "$WINS" -lt "$MIN_WINS" ] && [ "${#MORE_LIST[@]}" -gt 0 ]; then
  if [ $((WINS + ${#MORE_LIST[@]})) -lt "$VICTORY_MIN_WINS" ]; then
    echo "[picsean-victory] FAIL: $WINS of holds $HOLDS won; even ${#MORE_LIST[@]} more could not make $VICTORY_MIN_WINS" >&2
    exit 1
  fi
  echo "[picsean-victory] $WINS of ${#HOLD_LIST[@]} is unclear: playing holds $MORE_HOLDS" >&2
  # No row at all from the second lot is 24 losses, not a stop here.
  if play_holds "$TMP/more.csv" "${MORE_LIST[@]}"; then
    tail -n +2 "$TMP/more.csv" >> "$CSV"
  fi
  cp "$CSV" "$ROOT/tmp/balance-contracts/picsean-victory-holds.csv"
  HOLDS="$HOLDS $MORE_HOLDS"
  HOLD_LIST+=("${MORE_LIST[@]}")
  MIN_WINS="$VICTORY_MIN_WINS"
  read -r WINS REPLAY_HOLD <<< "$(judge "${#HOLD_LIST[@]}" "$MIN_WINS")"
fi
if [ "$WINS" -lt "$MIN_WINS" ] || [ -z "$REPLAY_HOLD" ]; then
  echo "[picsean-victory] FAIL: fewer than $MIN_WINS of holds $HOLDS won" >&2
  exit 1
fi
TRACE="$TRACE_DIR/hold-$REPLAY_HOLD.trace"
test -s "$TRACE"

env QUINTRA_RS_ADDR="$RS" QUINTRA_PL_ADDR="$PL" QUINTRA_EN_ADDR="$EN" \
  QUINTRA_TM_ADDR="$TM" QUINTRA_SCREEN_ADDR="$LS" QUINTRA_FRAME_ADDR="$FC" \
  QUINTRA_REPLAY_TRACE="$TRACE" QUINTRA_REPLAY_RESULT="$RESULT" \
  "$MGBA_BIN" -C "savegamePath=$TMP/replay-save" -t "$STATE" "$ROM" --script "$ROOT/scripts/quintra_replay.lua" -l 0 \
  >/dev/null 2>&1 &
REPLAY_PID=$!
# Loaded hosts can replay the controller trace more slowly than the
# decision-making run. Poll for up to fifteen minutes; the result file still
# ends the wait immediately and no emulator is allowed to survive the proof.
for _ in $(seq 1 3600); do
  test -s "$RESULT" && break
  kill -0 "$REPLAY_PID" 2>/dev/null || break
  sleep 0.25
done
kill "$REPLAY_PID" 2>/dev/null || true
wait "$REPLAY_PID" 2>/dev/null || true
test -s "$RESULT"
grep -q '^PASS ' "$RESULT"
grep -q 'bosses=9' "$RESULT"
grep -q 'won=1' "$RESULT"
echo "[picsean-victory] PASS at least $MIN_WINS of holds $HOLDS won; hold $REPLAY_HOLD replay $(cat "$RESULT")"
