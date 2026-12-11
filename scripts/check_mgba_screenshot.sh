#!/usr/bin/env bash
# Contract for #206: Lua screenshots from mgba-headless are real PNGs.
#
#   scripts/check_mgba_screenshot.sh [ROM]
#
# Stock mgba-headless never gives the core a video buffer, so the core keeps
# its dummy renderer and emu:screenshot() wrote an empty file (and could then
# crash). tools/mgba/headless-video-buffer.patch fixes that; CI builds mGBA
# with it, and scripts/build_mgba_headless.sh builds the same binary locally.
# QUINTRA_MGBA_BIN picks the binary (default: mgba-headless on PATH).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
MGBA_BIN="${QUINTRA_MGBA_BIN:-mgba-headless}"
[ -f "$ROM" ] || { echo "[mgba-shot] missing ROM $ROM" >&2; exit 2; }

# mGBA writes <rom>.sav beside the cartridge; a copy keeps rom/working clean.
mkdir -p "$ROOT/tmp"
WORK="$(mktemp -d "$ROOT/tmp/mgba-shot.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT
cp "$ROM" "$WORK/cart.gbc"

set +e
QUINTRA_SHOT_DIR="$WORK" timeout 60 "$MGBA_BIN" \
  --script "$ROOT/scripts/mgba_screenshot_probe.lua" "$WORK/cart.gbc" \
  >"$WORK/emulator.log" 2>&1
rc=$?
set -e
if [ "$rc" -ne 0 ]; then
  echo "[mgba-shot] FAIL $MGBA_BIN exited $rc" >&2
  tail -5 "$WORK/emulator.log" >&2
  exit 1
fi

python3 - "$WORK/screenshot.png" "$WORK/image.png" <<'PY'
import sys
from PIL import Image

for path in sys.argv[1:]:
    try:
        image = Image.open(path).convert("RGB")
    except Exception as error:  # empty or missing file
        sys.exit(f"[mgba-shot] FAIL {path}: {error}")
    if image.size != (160, 144):
        sys.exit(f"[mgba-shot] FAIL {path}: size {image.size}, expected 160x144")
    colours = len(set(image.getdata()))
    if colours < 4:
        sys.exit(f"[mgba-shot] FAIL {path}: only {colours} colour(s); blank frame")
    print(f"[mgba-shot] {path.rsplit('/', 1)[-1]}: 160x144, {colours} colours")
PY
echo "[mgba-shot] PASS headless Lua screenshots are real PNGs"
