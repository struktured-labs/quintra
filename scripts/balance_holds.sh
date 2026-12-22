#!/usr/bin/env bash
# Run one balance-bot contract over several trajectories (#914).
#
# A resumed checkpoint replays ONE deterministic trajectory, and any CPU-cycle
# change (a perf PR, a bank move) shifts a lag frame and sends the whole run
# somewhere else. Single-trajectory contracts flipped on #897 and #903 with no
# gameplay change. QUINTRA_BOT_RESUME_HOLD makes the hero stand idle N frames
# after the resume, so each hold is a different, reproducible trajectory.
#
# usage: balance_holds.sh <rom> <out.csv> <holds...>
#   The caller exports the usual QUINTRA_BALANCE_* / QUINTRA_BOT_* settings
#   (state, class, frame budget ...). Every hold runs in parallel
#   (QUINTRA_HOLD_JOBS, default: all) in its own save dir; out.csv is the
#   bot CSV with a leading `hold` column, one row per hold, in argument order.
#   Optional QUINTRA_HOLD_TRACE_DIR keeps each hold's controller trace as
#   <dir>/hold-<n>.trace and its observation trace as <dir>/hold-<n>.obs.csv.
# Exit 0 when every hold wrote a row; the caller asserts on the rows.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
ROM=$1; OUT=$2; shift 2
[ "$#" -gt 0 ] || { echo "[balance-holds] no holds given" >&2; exit 2; }
WORK="$(mktemp -d "$QTMP/quintra-balance-holds.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT
JOBS="${QUINTRA_HOLD_JOBS:-$#}"

run_hold() {
  local h=$1 d="$WORK/hold-$1"
  mkdir -p "$d"
  QUINTRA_BOT_RESUME_HOLD="$h" QUINTRA_MGBA_SAVE_DIR="$d/save" \
    QUINTRA_BALANCE_OUT="$d/run.csv" QUINTRA_BALANCE_TRACE_DIR="$d/traces" \
    QUINTRA_BALANCE_SKIP_REPORT=1 TMPDIR="$d" \
    bash "$ROOT/scripts/run_balance_bot.sh" "$ROM" >"$d/bot.log" 2>&1 || true
}

pids=()
for h in "$@"; do
  while [ "$(jobs -rp | wc -l)" -ge "$JOBS" ]; do wait -n || true; done
  run_hold "$h" &
  pids+=("$!")
done
wait "${pids[@]}" || true

# QUINTRA_HOLD_ALLOW_MISSING=1 (a win-rate caller, #1423): a hold that wrote
# no row is reported and left out of out.csv instead of failing the call; the
# caller counts it as a loss. Exit 1 only when no hold wrote a row.
missing=0 present=0
for h in "$@"; do
  csv="$WORK/hold-$h/run.csv"
  if [ "$(wc -l < "$csv" 2>/dev/null || echo 0)" -lt 2 ]; then
    echo "[balance-holds] hold $h wrote no result row" >&2
    tail -5 "$WORK/hold-$h/bot.log" >&2 2>/dev/null || true
    missing=1
  else
    present=1
  fi
done
if [ "${QUINTRA_HOLD_ALLOW_MISSING:-0}" = 1 ]; then
  [ "$present" = 1 ] || exit 1
else
  [ "$missing" = 0 ] || exit 1
fi

first=1
for h in "$@"; do
  csv="$WORK/hold-$h/run.csv"
  [ -f "$csv" ] && [ "$(wc -l < "$csv")" -ge 2 ] || continue
  if [ "$first" = 1 ]; then
    printf 'hold,%s\n' "$(head -1 "$csv")" > "$OUT"
    first=0
  fi
  tail -n +2 "$csv" | sed "s/^/$h,/" >> "$OUT"
  if [ -n "${QUINTRA_HOLD_TRACE_DIR:-}" ]; then
    mkdir -p "$QUINTRA_HOLD_TRACE_DIR"
    for t in "$WORK/hold-$h"/traces/*.trace; do
      [ -e "$t" ] && cp "$t" "$QUINTRA_HOLD_TRACE_DIR/hold-$h.trace"
    done
    for t in "$WORK/hold-$h"/traces/*.obs.csv; do
      [ -e "$t" ] && cp "$t" "$QUINTRA_HOLD_TRACE_DIR/hold-$h.obs.csv"
    done
  fi
done
