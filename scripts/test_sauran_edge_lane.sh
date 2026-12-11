#!/usr/bin/env bash
# Regression: a Skeleton in Sauran's right-hand sprite strip with a valid
# vertical Tail Spike lane. The old inward-edge guard replaced every thrust
# with LEFT and stalled the fight.
# Re-pinned (#603): the July fixed-seed world no longer exists after the
# procgen rewrite, and the whole-run survival floor it needed was balance,
# not this fix. Skeletons and Mirror Moths now spawn only in stage 4 (Frost
# Vault), so this resumes the stage-4 court smoke checkpoint, which meets
# both. Measured on main 05f17dd8: with the fix the hero ends 20,000 frames
# at min HP 13; with the fix reverted (the lunge clause disabled) she dies at frame 8,489.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
STATE="$ROOT/tmp/mgba-states-smoke/quintra-stage-04-court-sauran-easy.ss0"
if [ ! -s "$STATE" ]; then
  echo "[sauran-edge] missing $STATE: run make mgba-state-smoke" >&2
  exit 1
fi
OUT="$(mktemp -d "${TMPDIR:-/tmp}/quintra-sauran-edge.XXXXXX")"
trap 'rm -rf "$OUT"' EXIT
QUINTRA_MGBA_STATE="$STATE" QUINTRA_BALANCE_RESUME_STATE=1 \
  QUINTRA_BOT_EASY=1 QUINTRA_BALANCE_RUNS=1 QUINTRA_BALANCE_CLASSES=1 \
  QUINTRA_BALANCE_FRAMES=20000 QUINTRA_BALANCE_HOST_TIMEOUT=1500 \
  QUINTRA_MGBA_SAVE_DIR="$OUT/save" QUINTRA_BALANCE_OUT="$OUT/run.csv" \
  QUINTRA_BALANCE_SKIP_REPORT=1 \
  bash "$ROOT/scripts/run_balance_bot.sh" "$ROM" >/dev/null
awk -F, -v bit=3 -v tag=sauran-edge '
  NR == 1 { for (i = 1; i <= NF; ++i) col[$i] = i; next }
  NR == 2 {
    found = 1
    mask = $(col["enemy_mask"])
    if (int(mask / 2 ^ bit) % 2 != 1) {
      print "[" tag "] never met the guarded enemy (kind " bit ")" > "/dev/stderr"; exit 1
    }
    if ($(col["min_hp"]) < 7) {
      printf "[%s] min HP %s < 7 (death source %s)\n", tag, $(col["min_hp"]), $(col["death_source"]) > "/dev/stderr"; exit 1
    }
    if ($(col["max_target_stall_frames"]) > 3600) {
      printf "[%s] live target stall %s frames on kind %s\n", tag, $(col["max_target_stall_frames"]), $(col["max_target_stall_enemy"]) > "/dev/stderr"; exit 1
    }
    printf "[%s] PASS Tail Spike keeps its edge lane (min HP %s, frames %s)\n", tag, $(col["min_hp"]), $(col["frames"])
  }
  END { if (!found) { print "[" tag "] missing deterministic row" > "/dev/stderr"; exit 1 } }
' "$OUT/run.csv"
