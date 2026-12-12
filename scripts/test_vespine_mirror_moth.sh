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
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
exec bash "$ROOT/scripts/balance_court_floor.sh" \
  "${1:-$ROOT/rom/working/quintra.gbc}" vespine-mirror vespine 4 16
