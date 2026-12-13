#!/usr/bin/env bash
# A controller trace must expose both exact input and compact observable state
# without mutating ROM state. This checks a short real mGBA run and pins the
# dataset's self-describing schema for replay/RL tooling.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
DIR="$(mktemp -d "$QTMP/quintra-observation-trace.XXXXXX")"
OUT="$DIR/balance.csv"

QUINTRA_BALANCE_RUNS=1 QUINTRA_BALANCE_CLASSES=3 \
  QUINTRA_BALANCE_TARGET_FRAME=440 QUINTRA_BALANCE_FRAMES=7200 \
  QUINTRA_BALANCE_HOST_TIMEOUT=300 QUINTRA_BALANCE_OUT="$OUT" \
  QUINTRA_BALANCE_TRACE_DIR="$DIR" QUINTRA_BALANCE_SKIP_REPORT=1 \
  bash "$ROOT/scripts/run_balance_bot.sh" "$ROM" >/dev/null

OBS=$(find "$DIR" -name '*.obs.csv' -type f -print -quit)
test -n "$OBS"
test -s "$OBS"
# Picsean has no contact-triggered body dash. The generated seven-role route
# can legitimately stay in Crystal's body-heavy roster for this entire short
# sample, so do not invent a projectile/dodge requirement when none exists.
# The trace contract below instead proves that absent threats publish the
# explicit (0,255) sentinel and that the controller still records live input.
awk -F, '
  NR == 1 { next }
  NR == 2 { if ($2 != 3 || $4 < 100) exit 1; found = 1 }
  END { if (!found) exit 1 }
' "$OUT"
# A shield needs a B use (or a shield relic). Since the 3-5 heart starts
# (#479) this sample can end before the pilot ever presses B, so only demand
# a live shield column when the row says B was used; the iframes column
# proves the tail of the record is live either way (#603).
B_USES=$(awk -F, 'NR == 1 { for (i = 1; i <= NF; i++) if ($i == "b_uses") c = i; next }
  NR == 2 { print $c }' "$OUT")
awk -F, '
  NR == 1 { if ($0 != "# quintra-observation-trace-v5") exit 1; next }
  NR == 2 {
    if ($0 != "# frame,room,world_mode,world_screen,px,py,hp,hp_max,mp,mp_max,target_kind,target_hp,target_x,target_y,target_giant,target_pattern,threat,threat_hit_in,threat_x,threat_y,threat_vx,threat_vy,nearest_projectile_x,nearest_projectile_y,nearest_projectile_vx,nearest_projectile_vy,nearest_projectile_distance,keys,room_age,weapon,active_charge,shield_timer,iframes") exit 1
    next
  }
  {
    if (NF != 33) exit 1
    # Surged Picsean Undertow deliberately grants a 112-frame shield, while
    # major rewards and villages can grant 90 invulnerability frames. Reject
    # corrupted bytes above those authored maxima, not legitimate events.
    if ($1 < last_frame || $7 > $8 || $9 > $10 || $17 > 1 || $18 > 255 || $32 > 112 || $33 > 90) exit 1
    if ($17 == 0 && $18 != 255) exit 1
    if ($17 == 1) {
      if ($18 != 255 && ($18 < 1 || $18 > 8)) exit 1
      threats++
    }
    if ($28 == 255 && ($23 != 255 || $24 != 255)) exit 1
    if ($32 > 0) shields++
    if ($33 > 0) iframes++
    last_frame = $1; rows++
  }
  END { if (rows < 100 || iframes < 1 || (b_uses > 0 && shields < 1)) exit 1 }
' b_uses="${B_USES:-0}" "$OBS"
echo "[observation-trace] PASS compact state/action dataset + explicit no-threat contract"
