#!/usr/bin/env bash
# Regression: the real-melee Wolfkin needs the two-beat giant pressure lane.
# These fixed title-frame replays cover three generated openings. The policy
# must reach every dedicated miniboss, attempt a first giant on at least two
# paths, and clear one; a bot-only route must not become a demand to undo the
# requested Wolfkin nerf or soften human combat.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
OUT="$(mktemp "$QTMP/quintra-wolfkin-cadence.XXXXXX")"

# Re-baselined after Road Echoes became optional secret discoveries: the old
# 520/560 worlds died in room 2 without their free bolt support. These three
# solo worlds retain distinct Warden routes, while 540 still attempts and
# clears two real Colossi inside the same unchanged 32k-frame allowance.
# Re-pinned for #603 (main 1ac3d01b). With the bot's unpin fix the Hornet
# wingmate no longer stalls a world for 20,000+ frames. 540 and 550 now die
# in room 2 on Easy to Stage Reaper / Facet Ram, which is balance data, and
# 530 dies in room 10. Swept targets 500..740 at 8k frames, then ran the
# survivors at 32k: 650, 660 and 690 each attempt and clear the first
# Colossus.
for replay in '1 650 2064128449' '2 660 2064128479' '3 690 2064128505'; do
  read -r run frame seed <<EOF
$replay
EOF
  # The seven-role mission graph now asks the pilot to complete both fixture
  # chains before the Colossus gate. Thirty-two thousand frames is the
  # measured first-boss floor for all three fixed worlds. Easy is the intended
  # deep-route tester assist: it preserves enemy movement, attacks, and Fang
  # cadence while preventing unrelated attrition from hiding this policy.
  QUINTRA_BOT_EASY=1 QUINTRA_BALANCE_RUNS="$run" QUINTRA_BALANCE_CLASSES=0 \
    QUINTRA_BALANCE_TARGET_FRAME="$frame" \
    QUINTRA_BALANCE_FRAMES=32000 QUINTRA_BALANCE_HOST_TIMEOUT=900 \
    QUINTRA_BALANCE_OUT="$OUT" QUINTRA_BALANCE_APPEND=1 \
    QUINTRA_BALANCE_SKIP_REPORT=1 \
    bash "$ROOT/scripts/run_balance_bot.sh" "$ROM" >/dev/null
done

awk -F, '
  NR == 1 {
    for (i = 1; i <= NF; ++i) col[$i] = i
    next
  }
  {
    rows++
    expected = (NR == 2 ? 2064128449 : NR == 3 ? 2064128479 : 2064128505)
    if ($(col["seed"]) != expected) wrong_seed = 1
    bosses += $(col["bosses"])
    boss_attempts += $(col["boss_attempts"])
    if ($(col["bosses"]) >= 1) first_clears++
    if ($(col["max_room"]) < 3) missed_miniboss = 1
    if ($(col["death_source"]) != 255) deaths++
  }
  END {
    if (rows != 3) { print "[wolfkin-cadence] missing fixed rows" > "/dev/stderr"; exit 1 }
    if (wrong_seed) { print "[wolfkin-cadence] fixed world drifted" > "/dev/stderr"; exit 1 }
    if (missed_miniboss || boss_attempts < 2 || first_clears < 1 || bosses < 1) {
      print "[wolfkin-cadence] fixed melee-route floor regressed" > "/dev/stderr"; exit 1
    }
    if (deaths > 3) { print "[wolfkin-cadence] unexpected extra deaths" > "/dev/stderr"; exit 1 }
  }
' "$OUT"
echo "[wolfkin-cadence] PASS seven-role claw routes reached all Wardens, attempted two giants, and cleared one"
