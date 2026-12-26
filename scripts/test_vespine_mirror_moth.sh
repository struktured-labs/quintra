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
# #1626: it is judged as a count over 24 holds, not as the median of six. With
# six holds, a layout-only change flipped the median, because each hold ends
# near 13 HP or near 0. A hold passes when it keeps min HP >= 9.
#
# #1847 went red with 15 of 24 on the old bar of 16. That bar was set when main
# (78ed82bc9) kept 42 of 48 holds, 88%. Main 57b24601f keeps 282 of 384, 73%,
# so 16 went red about one time in six with nothing wrong. The bar is now 12.
# The holds are 7 frames apart, like the 384 the rate was measured on.
#
#   pilot, on main 57b24601f                   holds >= 9 HP   goes red
#   as shipped                                    282 of 384      0.4%
#   frozen one second in two                        0 of 24       100%
#   walks into the body it fights                   1 of 24       100%
#   stands still instead of leaving a fight        61 of 96         6%
#   ignores shots                                  76 of 96         0%
#   no Mirror Moth chase                           82 of 96         0%
# ("goes red" treats the rate as each hold's chance: binomial, 24 holds.)
# So this catches a pilot that fights badly, not every fault. The fourth is
# test_wolfkin_unsealed_exit.sh's job; the last two cost no HP in this court,
# and no bar on min HP can see them.
#
# QUINTRA_COURT_MIN_OK= (set but empty) goes back to the median floor over
# the same holds.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export QUINTRA_COURT_HOLDS="${QUINTRA_COURT_HOLDS:-$(seq -s ' ' 0 7 161)}"
export QUINTRA_COURT_MIN_OK="${QUINTRA_COURT_MIN_OK-12}"
export QUINTRA_COURT_HOLD_HP="${QUINTRA_COURT_HOLD_HP:-9}"
exec bash "$ROOT/scripts/balance_court_floor.sh" \
  "${1:-$ROOT/rom/working/quintra.gbc}" vespine-mirror vespine 4 16
