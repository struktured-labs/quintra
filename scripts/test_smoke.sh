#!/usr/bin/env bash
# Quintra smoke test — runs the ROM under headless mGBA + a Lua harness
# that takes screenshots at each major screen transition.
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
ROM="${1:-$PROJECT_DIR/rom/working/quintra.gbc}"
OUT_DIR="${QUINTRA_OUT_DIR:-$PROJECT_DIR/tmp/smoketest}"

if [ ! -f "$ROM" ]; then
    echo "FAIL: ROM not found: $ROM"
    exit 1
fi

mkdir -p "$OUT_DIR"
rm -f "$OUT_DIR"/h_*.png "$OUT_DIR/smoke_done" "$OUT_DIR/debug.log"
# Wall-clock budget for the emulator run (timeout and the wait below). The
# harness takes ~5-20 s; a stalled CI runner can need more than the old fixed
# 60 s (#621). Override with QUINTRA_SMOKE_BUDGET.
BUDGET="${QUINTRA_SMOKE_BUDGET:-120}"

# Resolve run_state's WRAM address from the linker map so the Lua
# harness can drive by GAME STATE (room counter) instead of fixed
# frame counts — code-size changes shift timing and made timed walks
# land in the wrong rooms.
RS_ADDR=$(grep 'DEF _run_state ' "${ROM%.gbc}.noi" 2>/dev/null | awk '{print $3}')
PL_ADDR=$(grep 'DEF _player ' "${ROM%.gbc}.noi" 2>/dev/null | awk '{print $3}')
EN_ADDR=$(grep 'DEF _entities ' "${ROM%.gbc}.noi" 2>/dev/null | awk '{print $3}')
TM_ADDR=$(grep 'DEF _room_tilemap ' "${ROM%.gbc}.noi" 2>/dev/null | awk '{print $3}')
LS_ADDR=$(grep 'DEF _loop_current_screen ' "${ROM%.gbc}.noi" 2>/dev/null | awk '{print $3}')
PK_ADDR=$(grep 'DEF _room_puzzle_kind ' "${ROM%.gbc}.noi" 2>/dev/null | awk '{print $3}')
PLK_ADDR=$(grep 'DEF _room_puzzle_locked ' "${ROM%.gbc}.noi" 2>/dev/null | awk '{print $3}')
WW_ADDR=$(grep 'DEF _room_world_width ' "${ROM%.gbc}.noi" 2>/dev/null | awk '{print $3}')
WH_ADDR=$(grep 'DEF _room_world_height ' "${ROM%.gbc}.noi" 2>/dev/null | awk '{print $3}')
SX_ADDR=$(grep 'DEF _room_socket_x ' "${ROM%.gbc}.noi" 2>/dev/null | awk '{print $3}')
SY_ADDR=$(grep 'DEF _room_socket_y ' "${ROM%.gbc}.noi" 2>/dev/null | awk '{print $3}')
MUTE_ADDR=$(grep 'DEF _attract_mute ' "${ROM%.gbc}.noi" 2>/dev/null | awk '{print $3}')
HK_WINDOW_ADDR=$(grep 'DEF _hk_window ' "${ROM%.gbc}.noi" 2>/dev/null | awk '{print $3}')
RLEN_ADDR=$(grep 'DEF _room_row_len ' "${ROM%.gbc}.noi" 2>/dev/null | awk '{print $3}')
RPH_ADDR=$(grep 'DEF _room_row_phrase ' "${ROM%.gbc}.noi" 2>/dev/null | awk '{print $3}')
RECHO_ADDR=$(grep 'DEF _room_echo_mode ' "${ROM%.gbc}.noi" 2>/dev/null | awk '{print $3}')
PC_ADDR=$(grep 'DEF _prism_class ' "${ROM%.gbc}.noi" 2>/dev/null | awk '{print $3}')
LFC_ADDR=$(grep 'DEF _loop_frame_counter ' "${ROM%.gbc}.noi" 2>/dev/null | awk '{print $3}')
RC_ADDR=$(grep 'DEF _room_rune_count ' "${ROM%.gbc}.noi" 2>/dev/null | awk '{print $3}')
RX_ADDR=$(grep 'DEF _room_rune_x ' "${ROM%.gbc}.noi" 2>/dev/null | awk '{print $3}')
RY_ADDR=$(grep 'DEF _room_rune_y ' "${ROM%.gbc}.noi" 2>/dev/null | awk '{print $3}')
RP_ADDR=$(grep 'DEF _room_rune_pitch ' "${ROM%.gbc}.noi" 2>/dev/null | awk '{print $3}')
# #1029: room rebuilds keep the LCD on behind a black palette veil.
VEIL_ADDR=$(grep 'DEF _palette_veil ' "${ROM%.gbc}.noi" 2>/dev/null | awk '{print $3}')

echo "[smoke] running $ROM under headless mGBA (run_state @ ${RS_ADDR:-unknown})..."
unset DISPLAY WAYLAND_DISPLAY
QT_QPA_PLATFORM=offscreen SDL_AUDIODRIVER=dummy \
    QUINTRA_OUT_DIR="$OUT_DIR" QUINTRA_RS_ADDR="$RS_ADDR" QUINTRA_PL_ADDR="$PL_ADDR" \
    QUINTRA_EN_ADDR="$EN_ADDR" QUINTRA_TM_ADDR="$TM_ADDR" QUINTRA_SCREEN_ADDR="$LS_ADDR" \
    QUINTRA_VEIL_ADDR="$VEIL_ADDR" \
    QUINTRA_PUZZLE_KIND_ADDR="$PK_ADDR" QUINTRA_PUZZLE_LOCK_ADDR="$PLK_ADDR" \
    QUINTRA_WORLD_WIDTH_ADDR="$WW_ADDR" QUINTRA_WORLD_HEIGHT_ADDR="$WH_ADDR" \
    QUINTRA_SOCKET_X_ADDR="$SX_ADDR" QUINTRA_SOCKET_Y_ADDR="$SY_ADDR" \
    QUINTRA_ATTRACT_MUTE_ADDR="$MUTE_ADDR" \
    QUINTRA_HK_WINDOW_ADDR="$HK_WINDOW_ADDR" \
    QUINTRA_ROW_LEN_ADDR="$RLEN_ADDR" QUINTRA_ROW_PHRASE_ADDR="$RPH_ADDR" \
    QUINTRA_ROW_ECHO_ADDR="$RECHO_ADDR" \
    QUINTRA_PRISM_CLASS_ADDR="$PC_ADDR" QUINTRA_LFC_ADDR="$LFC_ADDR" \
    QUINTRA_RUNE_COUNT_ADDR="$RC_ADDR" QUINTRA_RUNE_X_ADDR="$RX_ADDR" \
    QUINTRA_RUNE_Y_ADDR="$RY_ADDR" QUINTRA_RUNE_PITCH_ADDR="$RP_ADDR" \
    setsid timeout "$BUDGET" xvfb-run -a mgba-qt "$ROM" \
        --script "$SCRIPT_DIR/quintra_smoketest.lua" \
        -l 0 >"$OUT_DIR/emulator.log" 2>&1 &
# setsid puts timeout, xvfb-run, its Xvfb and mgba-qt in one new process
# group led by this PID, so teardown below reaches exactly those (#622).
EMU_PID=$!

# This mGBA build ignores Lua's frontend:quit. The harness writes
# smoke_done after its last screenshot and log line are complete (#621), so
# stop waiting there. The last PNG alone is not enough: it can appear before
# it is fully written.
WAIT_START=$(date +%s)
EMU_EXITED=0
for _ in $(seq 1 $((BUDGET * 4))); do
    if [ -f "$OUT_DIR/smoke_done" ]; then break; fi
    if ! kill -0 "$EMU_PID" 2>/dev/null; then EMU_EXITED=1; break; fi
    sleep 0.25
done
WAITED=$(( $(date +%s) - WAIT_START ))
if [ ! -f "$OUT_DIR/smoke_done" ]; then
    if [ "$EMU_EXITED" -eq 1 ]; then
        echo "[smoke] HARNESS INCOMPLETE: mGBA exited after ${WAITED}s before the harness finished (see emulator.log below)"
    else
        echo "[smoke] TIMEOUT: harness still running after ${WAITED}s (budget ${BUDGET}s, QUINTRA_SMOKE_BUDGET); the checks below see a partial run, not a cart failure"
    fi
    echo "[smoke] last log line: $(tail -n 1 "$OUT_DIR/debug.log" 2>/dev/null | cut -c1-40)"
fi
# Stop only this run's process group. The old `pkill -9 -f 'Xvfb :'` here
# killed every Xvfb on the host, including other lanes' in-flight captures
# on a shared box (#622).
kill -TERM -- "-$EMU_PID" 2>/dev/null || true
for _ in $(seq 1 20); do
    kill -0 -- "-$EMU_PID" 2>/dev/null || break
    sleep 0.1
done
kill -KILL -- "-$EMU_PID" 2>/dev/null || true
wait "$EMU_PID" 2>/dev/null || true
grep -v 'Window\|Qt\|libpng' "$OUT_DIR/emulator.log" || true

PASS=0 FAIL=0 TOTAL=0
# check <name> <min_colors>: the screenshot must exist AND contain at
# least that many distinct colors. A blank frame is a single color — the
# old size-only check (>400B) passed on 411B all-white PNGs and let six
# boot-broken commits ship. Room-state assertions below supply the stronger
# progression check; room art intentionally uses compact, low-color palettes.
check() {
    local name="$1" mincol="${2:-8}"
    local f="$OUT_DIR/h_${name}.png"
    TOTAL=$((TOTAL+1))
    if [ ! -f "$f" ]; then
        echo "  FAIL $name (file missing)"; FAIL=$((FAIL+1)); return
    fi
    local ncol=$(python3 -c "
from PIL import Image
im = Image.open('$f').convert('RGB')
print(len(im.getcolors(16384)))" 2>/dev/null || echo 0)
    if [ "$ncol" -lt "$mincol" ]; then
        echo "  FAIL $name (${ncol} colors < ${mincol} — blank/degenerate frame)"
        FAIL=$((FAIL+1)); return
    fi
    echo "  PASS $name (${ncol} colors)"; PASS=$((PASS+1))
}

# assert_log <shot-name> <regex>: the debug.log line for that shot must
# match — catches "renders but game state is garbage" (open-bus reads).
assert_log() {
    local name="$1" pat="$2"
    TOTAL=$((TOTAL+1))
    if grep "SHOT ${name}" "$OUT_DIR/debug.log" 2>/dev/null | grep -q "$pat"; then
        echo "  PASS log:${name} ($pat)"; PASS=$((PASS+1))
    else
        echo "  FAIL log:${name} (wanted $pat, got: $(grep "SHOT ${name}" "$OUT_DIR/debug.log" 2>/dev/null | head -1))"
        FAIL=$((FAIL+1))
    fi
}

echo "[smoke] results in $OUT_DIR/"
check 01_title                2      # white-on-navy text between pulses
check 02_class_select         4
check 02b_sauran              4
check 02c_corvin              4
check 02d_picsean             4
check 02e_vespine             4
check 03_room0_enter          10
check 04_room1                7
check 05_room2_sigil          7
check 06_room5_branch         7
check 07_room9_threshold      7
check 07b_room12_switch       7
# The first boss uses an intentional six-color night arena; its active-giant
# log assertion below verifies this is the actual encounter, not an empty UI.
check 08_BOSS_room            6
# 09-13 may legitimately be GAMEOVER/VICTORY screens (sparse colors) —
# the scripted player often dies to the bullet-hell boss. >=3 colors
# still rejects blank frames; progression is pinned by the log asserts.
check 09_boss_under_fire      3
check 10_boss_mid_fight       3
check 11_after_long_assault   3
check 12_pack                 2      # uniform menu palette is intentionally two-tone
check 13_room_return          3
# Exact state assertions use linker-resolved WRAM, not test-only sentinels.
# They prove every requested room was reached and the final room owns one
# active giant boss rather than merely resembling a boss screenshot.
# Wolfkin starts with four hearts, 8 half-hearts, at the first controllable
# room (#207 cut the starter reserve so hearts grow through the run); keep the
# smoke contract tied to the real starter reserve.
assert_log 03_room0_enter     'giants=0 .*hp=8 '
# The opening Trial is a seeded Push Seal, Rune or Prism Toggle (spec 8.1).
assert_log 04_room1           'puz=[126] lock=0 .*solved=0x01 '
assert_log 05_room2_sigil     'sigils=0x0001 '
assert_log 06_room5_branch    'solved=0x8D '
assert_log 07_room9_threshold 'phase=0x80 '
assert_log 07b_room12_switch  'phase=0x84 '
assert_log 08_BOSS_room       'room=19 .*solved=0xCD phase=0x84 .*giants=1 '
# The assault must visibly cost health without killing the seven-heart
# Wolfkin: accept every damaged-alive value (1..13), including two digits.
assert_log 11_after_long_assault 'screen=5 .*room=19 .*bosses=1 .*giants=0 .*hp=\([1-9]\|1[0-3]\)'
assert_log 12_pack            'screen=9 .*bosses=1 .*giants=0 .*hp=\([1-9]\|1[0-3]\)'
assert_log 13_room_return     'screen=5 .*room=19 .*bosses=1 .*giants=0 .*hp=\([1-9]\|1[0-3]\)'

echo "[smoke] $PASS/$TOTAL passed, $FAIL failed"
if [ "$FAIL" -gt 0 ]; then exit 1; fi
exit 0
