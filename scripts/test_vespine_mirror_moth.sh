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
# >= 9, and at least 16 of the 24 must pass.
#
# Calibrated on rbm-train-2: 48 holds each on main 78ed82bc9 and two
# cycle-only null builds, plus two deliberate Vespine nerfs (+1 damage on
# every hit; +1 on every third hit). Holds keeping >= 9 HP:
#   ROM              of 48   of holds 0-23
#   main               42        21
#   null (2 cycles)    40        19
#   null (7 cycles)    44        20
#   every third hit    33        17
#   every hit           8         2
# Treating each ROM's 48-hold rate as the chance a hold passes (binomial,
# 24 holds), 16 of 24 goes red with these chances:
#   main 0.2% · nulls 1.2% and 0.0% · every third hit 32% · every hit 100%
# The old median of six >= 7, judged the same way, went red on main 1.7%
# and on the weaker null 2.8%, and caught the every-third-hit nerf 6%.
# 17 of 24 catches more (49%) but goes red on the weaker null 3.5%.
# 24 holds cost about 13 CPU-minutes more than six. In the end-to-end run
# on rbm-train-2, all 24 in parallel took 300 s, under the suite's 900 s
# per-script cap.
#
# QUINTRA_COURT_MIN_OK= (set but empty) goes back to the median floor over
# the same holds.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export QUINTRA_COURT_HOLDS="${QUINTRA_COURT_HOLDS:-$(seq -s ' ' 0 23)}"
export QUINTRA_COURT_MIN_OK="${QUINTRA_COURT_MIN_OK-16}"
export QUINTRA_COURT_HOLD_HP="${QUINTRA_COURT_HOLD_HP:-9}"
exec bash "$ROOT/scripts/balance_court_floor.sh" \
  "${1:-$ROOT/rom/working/quintra.gbc}" vespine-mirror vespine 4 16
