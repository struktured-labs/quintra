#!/usr/bin/env bash
# Regression: the controller-only balance pilot must collect the guaranteed
# post-colossus relics it uses to assess the game's real run-power curve.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
OUT="$(mktemp "$QTMP/quintra-boss-relics.XXXXXX")"
STATE="$ROOT/tmp/mgba-states-smoke/quintra-stage-01-boss-sauran-easy.ss0"
test -s "$STATE"
bash "$ROOT/scripts/check_mgba_state_rom.sh" "$(dirname "$STATE")" "$ROM"

# Relic pickup behavior is the contract; a Colossus win is merely setup.
# Since the 3-5 heart starts (#479) Easy Picsean no longer clears this
# Colossus inside any budget; Sauran does (~5500 frames), so it is the setup
# champion now (#603). Needs `make mgba-state-smoke`.
# Harkstone (#1445) is armour outside its landing windows: the Easy kill now
# lands around frame 5,000-7,000, so the budget is 9,000 to leave the walk to
# the relic.
# Campaign-wide repeated collection belongs to the nine-boss victory replay,
# which requires six physical collections and explicitly accounts for at most
# two far-side misses now that Road Echo combat support is an optional secret.
QUINTRA_MGBA_STATE="$STATE" QUINTRA_BALANCE_RESUME_STATE=1 \
  QUINTRA_BOT_EASY=1 QUINTRA_BALANCE_RUNS=1 QUINTRA_BALANCE_CLASSES=1 \
  QUINTRA_BALANCE_FRAMES=9000 \
  QUINTRA_BALANCE_HOST_TIMEOUT=1200 QUINTRA_BALANCE_OUT="$OUT" \
  QUINTRA_BALANCE_SKIP_REPORT=1 \
  bash "$ROOT/scripts/run_balance_bot.sh" "$ROM" >/dev/null

awk -F, '
  NR == 1 { for (i = 1; i <= NF; ++i) col[$i] = i; next }
  NR == 2 {
    if ($(col["bosses"]) < 1) exit 1
    if ($(col["boss_relics_seen"]) < 1) exit 1
    # A two-Iron-Heart roll at HP_CAP and full HP is refused by the cart
    # itself; the pilot still had to reach and stand on it (#1029 run).
    if ($(col["boss_relics_collected"]) + $(col["boss_relics_capped"]) \
        != $(col["boss_relics_seen"])) exit 1
    if ($(col["boss_relics_missed"]) != 0) exit 1
    found = 1
  }
  END { if (!found) exit 1 }
' "$OUT"

echo "[boss-relics] PASS controller collected the observed post-boss relic"
