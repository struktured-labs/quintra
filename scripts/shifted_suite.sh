#!/usr/bin/env bash
# The PyBoy suite on a ROM that differs from this tree's only in time.
#
#   scripts/shifted_suite.sh boot FRAMES [LIST] [JOBS]   the title starts later
#   scripts/shifted_suite.sh loop N      [LIST] [JOBS]   every pass takes ~4N more cycles
#
# A test that is green here and red there reads one exact frame, or one lucky
# seed. Build the tree first (make). The copy and its logs go to
# tmp/shifted/KIND-N; nothing in this tree is touched. A loop delay is a real
# cost, so tests that hold a speed floor may fail on it honestly. The default
# LIST is scripts/pyboy_suite.txt.
#
# The shim holds the run seed still through a slower boot (sitecustomize.py,
# TITLE_CLOCK). QUINTRA_RAW_CLOCK=1 lets the seed move too.
set -euo pipefail
cd "$(dirname "$0")/.."
kind=${1:?boot or loop} n=${2:?how much} list=${3:-scripts/pyboy_suite.txt} jobs=${4:-$(nproc)}
case "$kind" in
  boot) flag=-DQUINTRA_SHIFT_FRAMES=$n ;;
  loop) flag=-DQUINTRA_SHIFT_LOOP=$n ;;
  *) echo "usage: $0 boot|loop N [LIST] [JOBS]" >&2; exit 2 ;;
esac
[ -f rom/working/quintra.gbc ] || { echo "run make first" >&2; exit 2; }
root=$PWD out=$PWD/tmp/shifted/$kind-$n
list=$(realpath "$list")
mkdir -p "$out"
skip=tmp                       # rsync roots this at the tree, not the machine
rsync -a --delete --exclude="/$skip" --exclude=/.git "$root/" "$out/"
mkdir -p "$out/tmp"
cd "$out"
export TMPDIR=$out/tmp
touch src/main.c src/game/loop.c
make EXTRA_CFLAGS="$flag" rom/working/quintra.gbc >tmp/build.log 2>&1 \
  || { tail -n 5 tmp/build.log >&2; exit 1; }
if cmp -s rom/working/quintra.gbc "$root/rom/working/quintra.gbc"; then
  echo "[shifted] the ROM did not change" >&2
  exit 1
fi
PYTHONPATH=scripts/quintra_sitecustomize uv run --quiet --with "${PYBOY_SPEC:-pyboy==2.7.0}" \
  python scripts/make_stage_states.py --rom rom/working/quintra.gbc --out tmp/stage-states \
  >tmp/states.log 2>&1 || { tail -n 3 tmp/states.log >&2; exit 1; }
echo "[shifted] $kind $n: $out"
exec bash scripts/run_pyboy_suite.sh "$list" "$jobs"
