#!/usr/bin/env bash
# Run a list of PyBoy contract scripts in parallel against rom/working.
#
#   scripts/run_pyboy_suite.sh [LIST] [JOBS]
#
# LIST defaults to scripts/pyboy_suite.txt (one scripts/test_*.py per line,
# '#' comments allowed; a line may end in timeout=SECONDS to lift the
# PYBOY_SUITE_TIMEOUT cap for that test alone, #1495). A scripts/test_*.sh line is an mGBA balance-bot
# contract, run as `bash SCRIPT rom/working/quintra.gbc`
# (scripts/balance_contracts.txt). Each test writes tmp/pyboy-suite/<name>.log; the
# summary lists failures with their last assertion line. Exit status is 1
# when any test fails or leaves cartridge RAM next to the ROM.
#
# Tests share rom/working/quintra.gbc. A stray quintra.gbc.ram or
# quintra.sav there is loaded by every later PyBoy boot and shifts the boot
# seed, which silently changed results across the whole sweep (#369, #385),
# so the runner removes them first and fails if a test creates one.
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
LIST="${1:-scripts/pyboy_suite.txt}"
JOBS="${2:-$(nproc)}"
OUT="${PYBOY_SUITE_OUT:-$ROOT/tmp/pyboy-suite}"
PYBOY_SPEC="${PYBOY_SPEC:-pyboy==2.7.0}"
TIMEOUT="${PYBOY_SUITE_TIMEOUT:-600}"
export PYTHONPATH="$ROOT/scripts/quintra_sitecustomize${PYTHONPATH:+:$PYTHONPATH}"

if [ ! -f rom/working/quintra.gbc ] || [ ! -f rom/working/quintra.noi ]; then
  echo "[pyboy-suite] missing rom/working/quintra.gbc or .noi; run make first" >&2
  exit 2
fi
rm -f rom/working/quintra.gbc.ram rom/working/quintra.sav
rm -rf "$OUT"
mkdir -p "$OUT"

mapfile -t TESTS < <(sed -e 's/#.*//' -e 's/[[:space:]]*$//' "$LIST" | awk 'NF')
if [ "${#TESTS[@]}" -eq 0 ]; then
  echo "[pyboy-suite] $LIST lists no tests" >&2
  exit 2
fi

run_one() {
  # A line is "SCRIPT [timeout=SECONDS]" (word-split on purpose).
  set -- $1
  local script=$1 name start rc TIMEOUT=$TIMEOUT
  case "${2:-}" in timeout=*) TIMEOUT=${2#timeout=} ;; esac
  name=$(basename "$script"); name=${name%.*}
  start=$SECONDS
  case "$script" in
    # mGBA balance-bot contracts (#603) take the ROM as their argument.
    *.sh) timeout "$TIMEOUT" bash "$script" rom/working/quintra.gbc \
            >"$OUT/$name.log" 2>&1 ;;
    # lupa: the balance-bot unit tests load quintra_balance_bot.lua (#1442).
    *) timeout "$TIMEOUT" uv run --quiet --with "$PYBOY_SPEC" --with pillow \
         --with numpy --with lupa python "$script" >"$OUT/$name.log" 2>&1 ;;
  esac
  rc=$?
  printf '%s %d %d %d\n' "$name" "$rc" "$((SECONDS - start))" "$TIMEOUT" >>"$OUT/results.txt"
}
export -f run_one
export OUT PYBOY_SPEC TIMEOUT

printf '%s\n' "${TESTS[@]}" | xargs -P "$JOBS" -I{} bash -c 'run_one "$@"' _ {}

status=0
total=$(wc -l <"$OUT/results.txt")
if [ "$total" -ne "${#TESTS[@]}" ]; then
  # A worker that died before recording (OOM, signal) must not vanish.
  echo "[pyboy-suite] FAIL only $total of ${#TESTS[@]} tests reported a result"
  status=1
fi
failed=$(awk '$2 != 0' "$OUT/results.txt" | sort)
echo "[pyboy-suite] $((total - $(printf '%s' "$failed" | awk 'NF' | wc -l)))/$total passed"
# A passing mGBA contract's verdict carries its margin (holds kept of holds
# run, #1780); CI uploads the logs only on failure, so print it here.
for line in "${TESTS[@]}"; do
  set -- $line
  case "$1" in *.sh) ;; *) continue ;; esac
  name=$(basename "$1"); name=${name%.*}
  awk -v n="$name" '$1 == n && $2 == 0 { ok = 1 } END { exit !ok }' "$OUT/results.txt" || continue
  verdict=$(command grep -a -E '\] PASS' "$OUT/$name.log" | tail -1 | cut -c1-240)
  [ -n "$verdict" ] && echo "  $verdict"
done
if [ -n "$failed" ]; then
  status=1
  while read -r name rc secs cap; do
    last=$(command grep -a -E 'Error|ERROR|FAIL' "$OUT/$name.log" | tail -1 | cut -c1-200)
    [ "$rc" = 124 ] && last="timed out after ${cap}s"
    echo "  FAIL $name (rc=$rc, ${secs}s): $last"
  done <<<"$failed"
fi
for leak in rom/working/quintra.gbc.ram rom/working/quintra.sav; do
  if [ -e "$leak" ]; then
    echo "  FAIL a test left $leak behind (stop() without save=False?)"
    status=1
  fi
done
exit "$status"
