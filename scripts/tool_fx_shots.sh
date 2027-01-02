#!/usr/bin/env bash
# #2059: mGBA pictures of every hero's element cue on every B tool.
#
#   scripts/tool_fx_shots.sh [ROM] [OUT]
#
# For each hero (Easy court checkpoint of stage STAGE, default 2; make
# mgba-state-smoke) and each tool, scripts/tool_fx_shots.lua saves the trail
# during one use and the two frames after a rider procs, then this writes
# OUT/sheet.png: one row per hero, columns trail and proc for each tool.
# Needs the patched headless mGBA (QUINTRA_MGBA_BIN, #206).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
QTMP="${TMPDIR:-$ROOT/tmp}"
OUT="${2:-$QTMP/tool-fx-shots}"
STAGE="${STAGE:-02}"
MGBA_BIN="${QUINTRA_MGBA_BIN:-mgba-headless}"
NOI="${ROM%.gbc}.noi"
sym() { awk -v s="$1" '$1 == "DEF" && $2 == s { print $3; exit }' "$NOI"; }
mkdir -p "$OUT"
for hero in wolfkin sauran corvin picsean vespine; do
  state="$ROOT/tmp/mgba-states-smoke/quintra-stage-$STAGE-court-$hero-easy.ss0"
  [ -s "$state" ] || { echo "[tool-fx-shots] missing $state: make mgba-state-smoke" >&2; exit 1; }
  for tool in 47:morningstar 45:boomerang 46:hookshot 48:bombs; do
    dir="$OUT/$hero-${tool#*:}"
    rm -rf "$dir"; mkdir -p "$dir/save"
    cp "$ROM" "$dir/cart.gbc"
    QUINTRA_SHOT_DIR="$dir" QUINTRA_TOOL="${tool%%:*}" \
      QUINTRA_PL_ADDR="$(sym _player)" QUINTRA_EN_ADDR="$(sym _entities)" \
      QUINTRA_PROCS_ADDR="$(sym _tool_rider_procs)" QUINTRA_VEIL_ADDR="$(sym _palette_veil)" \
      QUINTRA_STATUS_ADDR="$(sym _enemy_status_kind)" \
      QUINTRA_STATUS_TICKS_ADDR="$(sym _enemy_status_ticks)" \
      QUINTRA_STATUS_AUX_ADDR="$(sym _enemy_status_aux)" \
      timeout 120 "$MGBA_BIN" -C "savegamePath=$dir/save" -t "$state" \
        --script "$ROOT/scripts/tool_fx_shots.lua" "$dir/cart.gbc" >"$dir/mgba.log" 2>&1 \
      || echo "[tool-fx-shots] $hero ${tool#*:}: mgba exited $?"
    rm -f "$dir/cart.gbc"
  done
done
python3 - "$OUT" <<'PY'
import sys
from pathlib import Path
from PIL import Image, ImageDraw
out = Path(sys.argv[1])
heroes = ["wolfkin", "sauran", "corvin", "picsean", "vespine"]
tools = ["morningstar", "boomerang", "hookshot", "bombs"]
cols = [(t, f) for t in tools for f in ("trail-2", "proc-1")]
S = 2                      # 2x nearest: the sparks are 8 px
W, H = 160 * S, 144 * S
sheet = Image.new("RGB", (80 + len(cols) * W, 14 + len(heroes) * H), "white")
d = ImageDraw.Draw(sheet)
for c, (t, f) in enumerate(cols):
    d.text((80 + c * W + 4, 2), f"{t} {f.split('-')[0]}", fill="black")
for r, h in enumerate(heroes):
    d.text((4, 14 + r * H + H // 2), h, fill="black")
    for c, (t, f) in enumerate(cols):
        p = out / f"{h}-{t}" / f"{f}.png"
        if p.exists():
            im = Image.open(p).convert("RGB").resize((W, H), Image.NEAREST)
            sheet.paste(im, (80 + c * W, 14 + r * H))
        else:
            d.text((80 + c * W + 40, 14 + r * H + H // 2), "missing", fill="red")
sheet.save(out / "sheet.png")
print(f"[tool-fx-shots] {out / 'sheet.png'}")
PY
