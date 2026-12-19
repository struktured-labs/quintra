#!/usr/bin/env bash
# Stage-4 court survival floor over several trajectories (#914).
#
# usage: balance_court_floor.sh <rom> <tag> <hero> <class> <enemy-bit>
#   Resumes tmp/mgba-states-smoke/quintra-stage-04-court-<hero>-easy.ss0 on
#   each hold in QUINTRA_COURT_HOLDS (default "0 3 5 7 11 13") for 20,000
#   frames and asserts, across the holds:
#     - the guarded enemy kind <enemy-bit> is met on a majority of holds,
#     - the median of min HP is at least QUINTRA_COURT_MEDIAN_HP (7), or in
#       rate mode (below) enough holds keep a floor,
#     - the median of the longest live-target stall is at most 3,600 frames.
#   One trajectory is the wrong unit here: min HP is bimodal per hold (a
#   single unlucky Reaper scythe or Skeleton volley drops it to 2), so a
#   one-run floor flipped red on cycle-only changes (#903, #916). Every
#   hold's row is printed, so a low hold is reproducible with
#   QUINTRA_BOT_RESUME_HOLD=<n> and run_balance_bot.sh.
#
#   Rate mode (#1626): with QUINTRA_COURT_MIN_OK=<k> set, the HP check is a
#   count instead of the median: at least k holds must end with min HP >=
#   QUINTRA_COURT_HOLD_HP (default 2). A median of six bimodal holds is a
#   coin flip near the floor; a count over many holds moves by one hold per
#   unlucky trajectory. The met and stall checks are unchanged.
#
#   QUINTRA_COURT_ROWS=<holds.csv> judges rows already played and runs no
#   mGBA. It says so on stderr and in the verdict line, so a stale export
#   cannot pass as a real run.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
ROM=$1; TAG=$2; HERO=$3; CLASS=$4; BIT=$5
HOLDS="${QUINTRA_COURT_HOLDS:-0 3 5 7 11 13}"
MEDIAN_HP="${QUINTRA_COURT_MEDIAN_HP:-7}"
MIN_OK="${QUINTRA_COURT_MIN_OK:-}"
HOLD_HP="${QUINTRA_COURT_HOLD_HP:-2}"
for v in "$MEDIAN_HP" "$HOLD_HP" ${MIN_OK:+"$MIN_OK"}; do
  [[ $v =~ ^[0-9]+$ ]] || { echo "[$TAG] court floor settings must be counts, got '$v'" >&2; exit 2; }
done

# QUINTRA_COURT_ROWS=<holds.csv> judges rows already played (a sweep's
# output, or the ROM-free self-test) instead of running mGBA.
SOURCE=played
if [ -n "${QUINTRA_COURT_ROWS:-}" ]; then
  ROWS="$QUINTRA_COURT_ROWS"; SOURCE="judged from $ROWS, no mGBA run"
  echo "[$TAG] QUINTRA_COURT_ROWS is set: judging $ROWS, no mGBA run" >&2
else
  STATE="$ROOT/tmp/mgba-states-smoke/quintra-stage-04-court-$HERO-easy.ss0"
  if [ ! -s "$STATE" ]; then
    echo "[$TAG] missing $STATE: run make mgba-state-smoke" >&2
    exit 1
  fi
  OUT="$(mktemp -d "$QTMP/quintra-$TAG.XXXXXX")"
  trap 'rm -rf "$OUT"' EXIT
  ROWS="$OUT/holds.csv"
  # shellcheck disable=SC2086
  QUINTRA_MGBA_STATE="$STATE" QUINTRA_BALANCE_RESUME_STATE=1 \
    QUINTRA_BOT_EASY=1 QUINTRA_BALANCE_RUNS=1 QUINTRA_BALANCE_CLASSES="$CLASS" \
    QUINTRA_BALANCE_FRAMES=20000 QUINTRA_BALANCE_HOST_TIMEOUT=840 \
    TMPDIR="$OUT" bash "$ROOT/scripts/balance_holds.sh" "$ROM" "$ROWS" $HOLDS
fi

awk -F, -v bit="$BIT" -v tag="$TAG" -v floor="$MEDIAN_HP" -v min_ok="$MIN_OK" \
  -v hold_hp="$HOLD_HP" -v want="$(echo $HOLDS | wc -w)" -v source="$SOURCE" '
  function median(a, n,    i, j, t) {
    for (i = 2; i <= n; ++i)
      for (j = i; j > 1 && a[j - 1] > a[j]; --j) { t = a[j]; a[j] = a[j - 1]; a[j - 1] = t }
    return n % 2 ? a[(n + 1) / 2] : (a[n / 2] + a[n / 2 + 1]) / 2
  }
  NR == 1 {
    for (i = 1; i <= NF; ++i) col[$i] = i
    split("hold min_hp max_target_stall_frames max_target_stall_enemy death_source enemy_mask", need, " ")
    for (i in need) if (!(need[i] in col)) {
      printf "[%s] holds CSV has no %s column\n", tag, need[i] > "/dev/stderr"; bad = 1; exit 1
    }
    next
  }
  {
    n++
    hp[n] = $(col["min_hp"]) + 0
    if (hp[n] >= hold_hp) ok++
    stall[n] = $(col["max_target_stall_frames"]) + 0
    if (int($(col["enemy_mask"]) / 2 ^ bit) % 2 == 1) met++
    rows = rows sprintf("  hold %s: min HP %s, stall %s on kind %s, death source %s\n", \
      $(col["hold"]), $(col["min_hp"]), $(col["max_target_stall_frames"]), \
      $(col["max_target_stall_enemy"]), $(col["death_source"]))
  }
  END {
    if (bad) exit 1
    if (!n) { print "[" tag "] no result rows" > "/dev/stderr"; exit 1 }
    if (n != want) {
      printf "[%s] %d result rows for %d holds\n", tag, n, want > "/dev/stderr"; exit 1
    }
    mh = median(hp, n); ms = median(stall, n)
    printf "%s", rows
    if (met * 2 <= n) {
      printf "[%s] met the guarded enemy (kind %s) on only %d of %d holds\n", tag, bit, met, n > "/dev/stderr"; exit 1
    }
    if (min_ok != "" && ok < min_ok + 0) {
      printf "[%s] only %d of %d holds kept min HP >= %d (want >= %d)\n", tag, ok, n, hold_hp, min_ok > "/dev/stderr"; exit 1
    }
    if (min_ok == "" && mh < floor) {
      printf "[%s] median min HP %s < %s over %d holds\n", tag, mh, floor, n > "/dev/stderr"; exit 1
    }
    if (ms > 3600) {
      printf "[%s] median live target stall %s frames > 3600\n", tag, ms > "/dev/stderr"; exit 1
    }
    printf "[%s] PASS %d holds (%s): median min HP %s, %d kept >= %d HP, median stall %s, guarded kind %s met on %d\n", tag, n, source, mh, ok, hold_hp, ms, bit, met
  }
' "$ROWS"
