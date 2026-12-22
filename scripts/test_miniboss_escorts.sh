#!/usr/bin/env bash
# Regression: fixed mini-boss escort coordinates must not overlap seeded crates.
# This uses only controller input through the real mGBA cartridge; before the
# safe-spawn fix, the seed below left room 3 sealed around a Flutterbat inside
# a crate and could not reach room 4.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
OUT="$(mktemp "$QTMP/quintra-miniboss-escort.XXXXXX")"

# Room slides, the Sigil detour, and a real shop purchase all consume
# controller time before the boss threshold. The continuous 31x31 opening
# fields now make the same honest route materially longer than the old compact
# rooms: 4,400 frames expires inside room 3 and 60 host seconds expires before
# mGBA can publish its CSV row. Preserve the controller-only proof with the
# measured current route/host budgets.
# Vespine's ranged fan in Easy tester mode reliably completes this exact route
# without turning a geometry/escort proof into a Normal-balance survival gate.
# The denser Stage 1 curriculum now spends roughly 8,000 frames in the first
# ten cells; 14,000 preserves enough honest controller time to reach cell 12.
# Several trajectories, not one (#953, the #914 way): the single fresh-boot
# run flipped red on #947's bot change and again on #939's cycle-only perf
# change, dying to a different enemy each time while the route itself was
# fine. Each hold idles N frames after the first live room (same seed, same
# map), and the contract asserts over the holds:
#   - a majority reach the Sigil's cell 12 (the seeded nonlinear route),
#   - the median hold clears at least one room.
# Every hold's row is printed; a failing one replays with
# QUINTRA_BOT_RESUME_HOLD=<n> and run_balance_bot.sh.
# Twelve contiguous holds, not six (#1337): a hold either reaches room 16 or
# stalls in room 10's Facet Ram court, on main too (hold 10). A cycle-only
# change (#1337's cheaper crystal draw, one frame at f=5336) moved three
# stalls into the old six-hold set {0,3,5,7,11,13}: 3/6 red, while over
# holds 0-17 main reached 17/18 and the branch 15/18.
HOLDS="${QUINTRA_ESCORT_HOLDS:-0 1 2 3 4 5 6 7 8 9 10 11}"
CSV="$OUT.holds.csv"
trap 'rm -rf "$OUT" "$CSV"' EXIT
# The host timeout only bounds a hang; it judges nothing. A hold takes 20-35 s
# alone, but CI starts all twelve at once on 4 cores beside three other
# contracts that do the same. On a slow runner (#1702: every step 1.5-2x, the
# compile too) three holds passed 300 s twice and the contract failed with no
# verdict on the route.
# shellcheck disable=SC2086
QUINTRA_BOT_EASY=1 QUINTRA_BALANCE_RUNS=1 QUINTRA_BALANCE_CLASSES=4 \
  QUINTRA_BALANCE_FRAMES=14000 QUINTRA_BALANCE_HOST_TIMEOUT=600 \
  bash "$ROOT/scripts/balance_holds.sh" "$ROM" "$CSV" $HOLDS

awk -F, '
  function median(a, n,    i, j, t) {
    for (i = 2; i <= n; ++i)
      for (j = i; j > 1 && a[j - 1] > a[j]; --j) { t = a[j]; a[j] = a[j - 1]; a[j - 1] = t }
    return n % 2 ? a[(n + 1) / 2] : (a[n / 2] + a[n / 2 + 1]) / 2
  }
  NR == 1 { for (i = 1; i <= NF; ++i) col[$i] = i; next }
  {
    n++
    clr[n] = $(col["rooms_cleared"]) + 0
    if ($(col["max_room"]) + 0 >= 12) reached++
    printf "  hold %s: max room %s, cleared %s, death source %s, frames %s\n", \
      $(col["hold"]), $(col["max_room"]), $(col["rooms_cleared"]), \
      $(col["death_source"]), $(col["frames"])
  }
  END {
    if (n == 0) { print "[miniboss-escorts] no hold rows" > "/dev/stderr"; exit 1 }
    mc = median(clr, n)
    if (reached * 2 <= n) {
      printf "[miniboss-escorts] only %d of %d holds reached room 12\n", reached, n > "/dev/stderr"; exit 1
    }
    if (mc < 1) {
      printf "[miniboss-escorts] median clears %s < 1 over %d holds\n", mc, n > "/dev/stderr"; exit 1
    }
    printf "[miniboss-escorts] PASS %d of %d holds reached room 12, median clears %s\n", reached, n, mc
  }
' "$CSV"
