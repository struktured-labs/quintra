#!/usr/bin/env bash
# The final Void Sanctum Sigil once exposed the pilot's tile-vs-pixel route
# mismatch. This is a controller-only completion proof: it drives the public
# D-pad/A/B inputs through the whole Void Sanctum, collects its Sigils, and
# requires all nine bosses and the victory, not merely a debugger-side room
# reachability check.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
TMP="$(mktemp -d "$QTMP/quintra-final-sigil-controller.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT
CSV="$TMP/holds.csv"
STATE="$ROOT/tmp/mgba-states-smoke/quintra-stage-09-entry-picsean-easy.ss0"
if [ -z "${QUINTRA_FINAL_SIGIL_CSV:-}" ]; then
  test -s "$STATE"
  bash "$ROOT/scripts/check_mgba_state_rom.sh" "$(dirname "$STATE")" "$ROM"
fi

# The subject is the Void Sanctum route, not a nine-dungeon Normal run. The
# old power-on Normal seed 14 died in room 4 once Picsean started on 3-5
# hearts (#479), so the Sigil was never reached (#603). Resume Picsean on
# Easy at the stage-9 entry instead. Needs `make mgba-state-smoke`.
#
# Several trajectories, every one must win (#914). One resumed trajectory
# flipped on #897 and #903 with no gameplay change: each time a latent bot
# hole (#911) sat on the new route. Removal check on f458c4dc, holds 0 3 7
# 11 17: main won 5/5 at frames 29.6k-32.8k; without #911's immortal-Bubble
# skip hold 17 died to a Bubble in room 213; without its sleeping-Reaper
# rule hold 0 timed out at 60k. "Most holds win" would have hidden both, so
# every hold must win. test_picsean_victory_replay.sh asserts a win rate over holds 0-11 (#1423).
# Hold 7 left the set on #1418 and is back since #1424: the bot stood still
# in Void Sanctum room 206 because its large-court seam rule targeted a
# point under a spike wheel's hub pillar (test_bot_seam_goal.py).
# #1485: and then #1454's merge with main lost hold 0 to a Void Halo in room
# 204 with no change on the route. Over holds 0-23 main won 22 (lost 16 and
# 18) and #1454 won 23, so the named set had only picked which build's bad
# trajectory CI would see. Like the Victory contract since #1423, this now
# asserts a win rate over holds 0-11: at least FINAL_SIGIL_MIN_WINS finish all
# nine bosses inside 60k frames. Recent builds lose about 5.7% of holds (11 of
# 192), so P(4+ losses in 12) is about 0.5%. A bot hole that sinks a quarter
# of the trajectories still fails it, and one that sinks a single hold shows
# up as a named loss line in every log. A hold list in QUINTRA_FINAL_SIGIL_HOLDS
# (a repro) still needs every listed hold to win.
ALL_HOLDS="0 1 2 3 4 5 6 7 8 9 10 11"
FINAL_SIGIL_MIN_WINS=9
FRAME_BUDGET=60000
if [ -n "${QUINTRA_FINAL_SIGIL_HOLDS:-}" ]; then
  HOLDS="$QUINTRA_FINAL_SIGIL_HOLDS"
  read -ra HOLD_LIST <<< "$HOLDS"
  MIN_WINS="${QUINTRA_FINAL_SIGIL_MIN_WINS:-${#HOLD_LIST[@]}}"
else
  HOLDS="$ALL_HOLDS"
  read -ra HOLD_LIST <<< "$HOLDS"
  MIN_WINS="${QUINTRA_FINAL_SIGIL_MIN_WINS:-$FINAL_SIGIL_MIN_WINS}"
fi
if [ -z "${QUINTRA_FINAL_SIGIL_CSV:-}" ]; then
  # shellcheck disable=SC2086
  QUINTRA_MGBA_STATE="$STATE" QUINTRA_BALANCE_RESUME_STATE=1 \
    QUINTRA_BOT_EASY=1 QUINTRA_BALANCE_RUNS=1 QUINTRA_BALANCE_CLASSES=3 \
    QUINTRA_BALANCE_FRAMES="$FRAME_BUDGET" QUINTRA_BALANCE_HOST_TIMEOUT=840 \
    QUINTRA_HOLD_JOBS="${QUINTRA_HOLD_JOBS:-$(nproc)}" QUINTRA_HOLD_ALLOW_MISSING=1 \
    TMPDIR="$TMP" bash "$ROOT/scripts/balance_holds.sh" "$ROM" "$CSV" $HOLDS
else
  # Judge a recorded holds CSV instead of playing (scripts/test_final_sigil_rate.py).
  cp "$QUINTRA_FINAL_SIGIL_CSV" "$CSV"
fi
mkdir -p "$ROOT/tmp/balance-contracts"
cp "$CSV" "$ROOT/tmp/balance-contracts/final-sigil-holds.csv"

# A hold with no row (host timeout, crash) counts as a loss: the rate is over
# the holds asked for, not the rows seen.
awk -F, -v frame_budget="$FRAME_BUDGET" -v min_wins="$MIN_WINS" \
  -v asked="${#HOLD_LIST[@]}" '
  NR == 1 { for (i = 1; i <= NF; ++i) col[$i] = i; next }
  {
    n++
    h = $(col["hold"])
    if ($(col["victory"]) != 1 || $(col["bosses"]) != 9 || $(col["frames"]) >= frame_budget) {
      printf "[final-sigil-controller] hold %s: the Void Sanctum run did not finish (bosses %s, frames %s, death source %s room %s)\n", \
        h, $(col["bosses"]), $(col["frames"]), $(col["death_source"]), $(col["death_room"]) > "/dev/stderr"
    } else {
      wins++
      line = line sprintf(" h%s=%s", h, $(col["frames"]))
    }
  }
  END {
    printf "[final-sigil-controller] %d of %d holds won, %d wrote no row (need %d)\n", \
      wins, asked, asked - n, min_wins > "/dev/stderr"
    if (!n) { print "[final-sigil-controller] FAIL: no result rows" > "/dev/stderr"; exit 1 }
    if (wins < min_wins) { print "[final-sigil-controller] FAIL: too few holds won" > "/dev/stderr"; exit 1 }
    printf "[final-sigil-controller] PASS bosses=9 on %d of %d holds, frames%s\n", wins, asked, line
  }
' "$CSV"
