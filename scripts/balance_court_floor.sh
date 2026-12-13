#!/usr/bin/env bash
# Stage-4 court survival floor over several trajectories (#914).
#
# usage: balance_court_floor.sh <rom> <tag> <hero> <class> <enemy-bit>
#   Resumes tmp/mgba-states-smoke/quintra-stage-04-court-<hero>-easy.ss0 on
#   each hold in QUINTRA_COURT_HOLDS (default "0 3 5 7 11 13") for 20,000
#   frames and asserts, across the holds:
#     - the guarded enemy kind <enemy-bit> is met on a majority of holds,
#     - the median of min HP is at least QUINTRA_COURT_MEDIAN_HP (7),
#     - the median of the longest live-target stall is at most 3,600 frames.
#   One trajectory is the wrong unit here: min HP is bimodal per hold (a
#   single unlucky Reaper scythe or Skeleton volley drops it to 2), so a
#   one-run floor flipped red on cycle-only changes (#903, #916). Every
#   hold's row is printed, so a low hold is reproducible with
#   QUINTRA_BOT_RESUME_HOLD=<n> and run_balance_bot.sh.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
ROM=$1; TAG=$2; HERO=$3; CLASS=$4; BIT=$5
STATE="$ROOT/tmp/mgba-states-smoke/quintra-stage-04-court-$HERO-easy.ss0"
if [ ! -s "$STATE" ]; then
  echo "[$TAG] missing $STATE: run make mgba-state-smoke" >&2
  exit 1
fi
OUT="$(mktemp -d "$QTMP/quintra-$TAG.XXXXXX")"
trap 'rm -rf "$OUT"' EXIT
HOLDS="${QUINTRA_COURT_HOLDS:-0 3 5 7 11 13}"
MEDIAN_HP="${QUINTRA_COURT_MEDIAN_HP:-7}"

# shellcheck disable=SC2086
QUINTRA_MGBA_STATE="$STATE" QUINTRA_BALANCE_RESUME_STATE=1 \
  QUINTRA_BOT_EASY=1 QUINTRA_BALANCE_RUNS=1 QUINTRA_BALANCE_CLASSES="$CLASS" \
  QUINTRA_BALANCE_FRAMES=20000 QUINTRA_BALANCE_HOST_TIMEOUT=840 \
  TMPDIR="$OUT" bash "$ROOT/scripts/balance_holds.sh" "$ROM" "$OUT/holds.csv" $HOLDS

awk -F, -v bit="$BIT" -v tag="$TAG" -v floor="$MEDIAN_HP" '
  function median(a, n,    i, j, t) {
    for (i = 2; i <= n; ++i)
      for (j = i; j > 1 && a[j - 1] > a[j]; --j) { t = a[j]; a[j] = a[j - 1]; a[j - 1] = t }
    return n % 2 ? a[(n + 1) / 2] : (a[n / 2] + a[n / 2 + 1]) / 2
  }
  NR == 1 { for (i = 1; i <= NF; ++i) col[$i] = i; next }
  {
    n++
    hp[n] = $(col["min_hp"]) + 0
    stall[n] = $(col["max_target_stall_frames"]) + 0
    if (int($(col["enemy_mask"]) / 2 ^ bit) % 2 == 1) met++
    rows = rows sprintf("  hold %s: min HP %s, stall %s on kind %s, death source %s\n", \
      $(col["hold"]), $(col["min_hp"]), $(col["max_target_stall_frames"]), \
      $(col["max_target_stall_enemy"]), $(col["death_source"]))
  }
  END {
    if (!n) { print "[" tag "] no result rows" > "/dev/stderr"; exit 1 }
    mh = median(hp, n); ms = median(stall, n)
    printf "%s", rows
    if (met * 2 <= n) {
      printf "[%s] met the guarded enemy (kind %s) on only %d of %d holds\n", tag, bit, met, n > "/dev/stderr"; exit 1
    }
    if (mh < floor) {
      printf "[%s] median min HP %s < %s over %d holds\n", tag, mh, floor, n > "/dev/stderr"; exit 1
    }
    if (ms > 3600) {
      printf "[%s] median live target stall %s frames > 3600\n", tag, ms > "/dev/stderr"; exit 1
    }
    printf "[%s] PASS %d holds: median min HP %s, median stall %s, guarded kind %s met on %d\n", tag, n, mh, ms, bit, met
  }
' "$OUT/holds.csv"
