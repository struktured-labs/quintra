#!/usr/bin/env bash
# Stage-4 court survival floor for Sauran, where Skeletons live.
# The bot keeps Tail Spike's vertical 48 px lane on a Skeleton that shares
# the right-hand sprite strip (4ddf5d2e) instead of the old inward LEFT nudge.
#
# Re-pinned (#914): this used to assert one trajectory and claimed the hero
# died at frame 8,489 with that clause reverted. Measured on #920's bot over
# 8 resume holds, reverting it no longer hurts (min HP median 14 either way;
# every hold >= 13 without it, holds 3 and 17 at 2 with it), and Skeletons
# are met on only 5 of 8 holds. So this is honestly a court survival floor
# over several holds, not an edge-lane proof; see
# scripts/balance_court_floor.sh for the floors.
#
# Twelve holds, not six (#950): Sauran's per-hold min HP is bimodal (0-2 or
# 11-15), and six holds put three in the low mode often enough that the
# median became (best low + worst high) / 2, i.e. 6.5 vs 7.5 on cycle-only
# changes. Over 12 holds main and #950 both hold a median of 12.5-13.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export QUINTRA_COURT_HOLDS="${QUINTRA_COURT_HOLDS:-0 1 2 3 4 5 7 9 11 13 15 17}"
exec bash "$ROOT/scripts/balance_court_floor.sh" \
  "${1:-$ROOT/rom/working/quintra.gbc}" sauran-edge sauran 1 3
