#!/usr/bin/env bash
# Every menu page keeps its own letters, reached out of any fight (#1900).
#
#   scripts/test_menu_letters_mgba.sh [ROM] [FIRST_BOSS LAST_BOSS]
#
# In mGBA, which drops what a real console drops, PyBoy does not. From each of the
# ten arenas (or those named) the hero leaves by the Pack and the four buttons; wins,
# opens the Pack, and falls in the next one. After each way out
# scripts/menu_letters.lua reads the picture of all 36 letters and digits on the
# gift page, the results, the title, Records, Rush records, help, the Rift Index,
# Choose Your Vessel and the build screen, there also after new deals, heroes
# and modes. The title's pages are opened with a stolen P and 0 already in VRAM,
# as the photo in #1900 shows them, and must put them right. The reader is
# tried on that plant first, so a reader that sees nothing fails.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
NOI="${ROM%.gbc}.noi"
MGBA_BIN="${QUINTRA_MGBA_BIN:-mgba-headless}"
FIRST="${2:-0}"; LAST="${3:-9}"
QTMP="${TMPDIR:-$ROOT/tmp}"
mkdir -p "$QTMP"
WORK="$(mktemp -d "$QTMP/menu-letters.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT
command -v "$MGBA_BIN" >/dev/null
cp "$ROM" "$WORK/cart.gbc"
vars=()
for s in loop_current_screen palette_veil attract_mute run_state player entities \
         procgen_current_room_is_boss hexa_boss_active font_min; do
  a=$(awk -v n="_$s" '$1 == "DEF" && $2 == n {print $3}' "$NOI")
  [ -n "$a" ] || { echo "[menu-letters-mgba] FAIL no _$s in $NOI" >&2; exit 1; }
  vars+=("A_$s=$a")
done
set +e
env "${vars[@]}" LETTERS_OUT="$WORK/out.txt" LETTERS_FIRST="$FIRST" LETTERS_LAST="$LAST" \
  timeout "${LETTERS_TIMEOUT:-840}" "$MGBA_BIN" -C "savegamePath=$WORK" -l 0 \
  --script "$ROOT/scripts/menu_letters.lua" "$WORK/cart.gbc" >"$WORK/emulator.log" 2>&1
rc=$?
set -e
cat "$WORK/out.txt" 2>/dev/null
last=$(tail -n 1 "$WORK/out.txt" 2>/dev/null || true)
case "$last" in
  PASS*) echo "[menu-letters-mgba] PASS arenas $FIRST to $LAST" ;;
  *) echo "[menu-letters-mgba] FAIL (mGBA $rc)" >&2; tail -n 5 "$WORK/emulator.log" >&2; exit 1 ;;
esac
