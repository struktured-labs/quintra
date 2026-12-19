#!/usr/bin/env bash
# Stage-4 court survival floor for Vespine, where Mirror Moths live.
# Mirror Moths move opposite the hero's input and fire slow reflected bolts;
# the bot holds a body-valid Stinger chase on them (target.kind == 16).
#
# Re-pinned (#914): this used to assert one trajectory (min HP >= 7 after
# 20,000 frames) and claimed it went red with the Mirror Moth branch
# reverted. Measured on f458c4dc and #920 over 8 resume holds, that branch no
# longer moves the result: min HP medians 11.5 with it and 10.5-11 without,
# moth engagement time and HP lost to moths unchanged (#914). The low holds
# were a point-blank Reaper scythe (fixed in #920) and other court enemies.
# So this is honestly a court survival floor over several holds, not a
# Mirror Moth proof; see scripts/balance_court_floor.sh for the floors.
#
# #1626: it is judged as a count over holds 0-23, not as the median of six.
# With six holds, a layout-only change flipped the median, because each
# hold ends near 13 HP or near 0. A hold now passes when it keeps min HP
# >= 9, and at least 17 of the 24 must pass.
#
# Calibrated on rbm-train-2: 48 holds each on main 78ed82bc9 and two
# cycle-only null builds, plus two deliberate Vespine nerfs (+1 damage on
# every hit; +1 on every third hit). On holds 0-23 the number of passing
# holds was:
#   main 21 · nulls 19, 20 · every third hit 17 · every hit 2
# Resampling those holds gives, for 17 of 24 (old median-of-6 >= 7 in
# brackets):
#   false red on layout-only builds 0.7% (1.5%)
#   catches the every-hit nerf      100% (90%)
#   catches the every-third nerf     49% (6%)
# 24 holds cost about 13 CPU-minutes more than six. They fit the suite's
# 900 s per-script cap.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export QUINTRA_COURT_HOLDS="${QUINTRA_COURT_HOLDS:-$(seq -s ' ' 0 23)}"
export QUINTRA_COURT_MIN_OK="${QUINTRA_COURT_MIN_OK-17}"
export QUINTRA_COURT_HOLD_HP="${QUINTRA_COURT_HOLD_HP:-9}"
exec bash "$ROOT/scripts/balance_court_floor.sh" \
  "${1:-$ROOT/rom/working/quintra.gbc}" vespine-mirror vespine 4 16
