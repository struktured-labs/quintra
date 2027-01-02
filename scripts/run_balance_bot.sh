#!/usr/bin/env bash
# Run five honest controller-only agents against the built ROM.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BOT_SCRIPT="${QUINTRA_BALANCE_BOT_SCRIPT:-$ROOT/scripts/quintra_balance_bot.lua}"
source "$ROOT/scripts/balance_csv_header.sh"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
OUT="${QUINTRA_BALANCE_OUT:-$ROOT/tmp/balance-runs.csv}"
TRIAL_DIR="${QUINTRA_BALANCE_TRIAL_DIR:-$(dirname "$OUT")/balance-trials}"
FRAMES="${QUINTRA_BALANCE_FRAMES:-10800}"
REPS="${QUINTRA_BALANCE_REPS:-3}"
MIN_WINS="${QUINTRA_BALANCE_MIN_WINS:-0}"
MIN_SHOP_RUNS="${QUINTRA_BALANCE_MIN_SHOP_RUNS:-0}"
STALL_FRAMES="${QUINTRA_BALANCE_STALL_FRAMES:-3600}"
MAX_COMBAT_STALLS="${QUINTRA_BALANCE_MAX_COMBAT_STALLS:-}"
MAX_ROUTE_STALLS="${QUINTRA_BALANCE_MAX_ROUTE_STALLS:-}"
MAX_WORLD_HOPS="${QUINTRA_BALANCE_MAX_WORLD_HOPS:-}"
REQUIRED_ENEMIES="${QUINTRA_BALANCE_REQUIRED_ENEMIES:-}"
# Wall-clock cap per mGBA attempt. 180 s fits the default 10,800-frame
# trial, but a 90k-frame Endurance trial takes ~155 s on a GitHub runner, so
# a fixed 180 s cap dropped slow rows and failed the matrix (#203). Scale the
# default with the frame budget: FRAMES/150 s, never below 180 s.
DEFAULT_HOST_TIMEOUT=$(( FRAMES / 150 > 180 ? FRAMES / 150 : 180 ))
HOST_TIMEOUT="${QUINTRA_BALANCE_HOST_TIMEOUT:-$DEFAULT_HOST_TIMEOUT}"
MGBA_BIN="${QUINTRA_MGBA_BIN:-mgba-headless}"
MGBA_STATE="${QUINTRA_MGBA_STATE:-}"
RESUME_STATE="${QUINTRA_BALANCE_RESUME_STATE:-0}"
# GBC cartridges are battery-backed. Every controller trial gets an isolated
# save directory by default: otherwise mGBA can reuse the ROM-adjacent .sav
# (or a prior trial's suspended run), making nominally paired seeds depend on
# launch order. A caller may choose the parent directory, but never shares one
# save file across (run, class, attempt) rows.
# A trial directory may be deliberately retained for CSV/debug inspection, but
# its battery SRAM must never be reused by a later invocation with the same
# run/class numbers. A process-unique child keeps every wrapper launch cold;
# callers that intentionally need a replayable save location may still supply
# QUINTRA_MGBA_SAVE_DIR explicitly.
MGBA_SAVE_ROOT="${QUINTRA_MGBA_SAVE_DIR:-$TRIAL_DIR/savegames-$$}"
mkdir -p "$MGBA_SAVE_ROOT"
TRACE_DIR="${QUINTRA_BALANCE_TRACE_DIR:-}"
DEBUG_DIR="${QUINTRA_BALANCE_DEBUG_DIR:-}"
DEBUG="${QUINTRA_BALANCE_DEBUG:-0}"
# Optional exact pre-confirm loop frame for a controller replay. The wrapper
# forwards it unchanged; ordinary endurance samples leave it unset and retain
# their title-idle entropy.
TARGET_FRAME="${QUINTRA_BALANCE_TARGET_FRAME:-}"
APPEND="${QUINTRA_BALANCE_APPEND:-0}"
SKIP_REPORT="${QUINTRA_BALANCE_SKIP_REPORT:-0}"
read -r -a CLASS_IDS <<< "${QUINTRA_BALANCE_CLASSES:-0 1 2 3 4}"
if [ -n "${QUINTRA_BALANCE_RUNS:-}" ]; then
  read -r -a RUN_IDS <<< "$QUINTRA_BALANCE_RUNS"
else
  mapfile -t RUN_IDS < <(seq 1 "$REPS")
fi
RUN_COUNT="${#RUN_IDS[@]}"
NOI="${ROM%.gbc}.noi"

RS=$(awk '/DEF _run_state / {print $3}' "$NOI")
PL=$(awk '/DEF _player / {print $3}' "$NOI")
EN=$(awk '/DEF _entities / {print $3}' "$NOI")
TM=$(awk '/DEF _room_tilemap / {print $3}' "$NOI")
WX=$(awk '/DEF _room_world_extension / {print $3}' "$NOI")
WB=$(awk '/DEF _room_world_bottom / {print $3}' "$NOI")
WW=$(awk '/DEF _room_world_width / {print $3}' "$NOI")
WH=$(awk '/DEF _room_world_height / {print $3}' "$NOI")
CAMX=$(awk '/DEF _room_camera_x / {print $3}' "$NOI")
CAMY=$(awk '/DEF _room_camera_y / {print $3}' "$NOI")
LS=$(awk '/DEF _loop_current_screen / {print $3}' "$NOI")
FC=$(awk '/DEF _loop_frame_counter / {print $3}' "$NOI")
GH=$(awk '/DEF _g_hitstop / {print $3}' "$NOI")
SEALED=$(awk '/DEF _room_combat_sealed / {print $3}' "$NOI")
PUZZLE_KIND=$(awk '/DEF _room_puzzle_kind / {print $3}' "$NOI")
PUZZLE_LOCKED=$(awk '/DEF _room_puzzle_locked / {print $3}' "$NOI")
PUZZLE_PHASE_BIT=$(awk '/DEF _room_puzzle_phase_bit / {print $3}' "$NOI")
SOCKET_X=$(awk '/DEF _room_socket_x / {print $3}' "$NOI")
SOCKET_Y=$(awk '/DEF _room_socket_y / {print $3}' "$NOI")
PUSH_ROUTE=$(awk '/DEF _rune_order / {print $3}' "$NOI")
CINDER_OPEN=$(awk '/DEF _cinder_damage_open / {print $3}' "$NOI")
WY_MODE=$(awk '/DEF _wy_mode / {print $3}' "$NOI")
WY_OPEN=$(awk '/DEF _wy_open / {print $3}' "$NOI")
WY_DEAD=$(awk '/DEF _wy_dead / {print $3}' "$NOI")
WY_TX=$(awk '/DEF _wy_tx / {print $3}' "$NOI")
WY_TY=$(awk '/DEF _wy_ty / {print $3}' "$NOI")
WY_SUNK=$(awk '/DEF _wy_sunk / {print $3}' "$NOI")
WY_EYE_X=$(awk '/DEF _wy_eye_x / {print $3}' "$NOI")
WY_EYE_Y=$(awk '/DEF _wy_eye_y / {print $3}' "$NOI")
WY_IC_X=$(awk '/DEF _wy_ic_x / {print $3}' "$NOI")
WY_IC_Y=$(awk '/DEF _wy_ic_y / {print $3}' "$NOI")
WY_IC_T=$(awk '/DEF _wy_ic_t / {print $3}' "$NOI")
# Bogheart (#1575): its beat, valve, bladders and spore marks.
BOG_MODE=$(awk '/DEF _bog_mode / {print $3}' "$NOI")
BOG_OPEN=$(awk '/DEF _bog_open / {print $3}' "$NOI")
BOG_DEAD=$(awk '/DEF _bog_dead / {print $3}' "$NOI")
BOG_BL=$(awk '/DEF _bog_bl / {print $3}' "$NOI")
BOG_BL_X=$(awk '/DEF _bog_bl_x / {print $3}' "$NOI")
BOG_BL_Y=$(awk '/DEF _bog_bl_y / {print $3}' "$NOI")
BOG_SP_X=$(awk '/DEF _bog_sp_x / {print $3}' "$NOI")
BOG_SP_Y=$(awk '/DEF _bog_sp_y / {print $3}' "$NOI")
BOG_SP_T=$(awk '/DEF _bog_sp_t / {print $3}' "$NOI")
# The Kiln King (#1480): live while kiln_on; hurt through its open door, and
# through any brick during a backdraft (kiln_mode 2).
KILN_ON=$(awk '/DEF _kiln_on / {print $3}' "$NOI")
KILN_DOOR=$(awk '/DEF _kiln_door / {print $3}' "$NOI")
KILN_MODE=$(awk '/DEF _kiln_mode / {print $3}' "$NOI")
KILN_TX=$(awk '/DEF _kiln_tx / {print $3}' "$NOI")
KILN_TY=$(awk '/DEF _kiln_ty / {print $3}' "$NOI")
# Boss bar v2 (#1577): the Doom Strike's state, reach_queue bytes 614..640
# (boss_doom.c SCRATCH_DOOM: state, T, LEN, N, three tx,ty,w,h safe rects).
REACH_QUEUE=$(awk '/DEF _reach_queue / {print $3}' "$NOI")
DOOM_ADDR=""
if [ -n "$REACH_QUEUE" ]; then DOOM_ADDR=$(printf '0x%X' $((REACH_QUEUE + 614))); fi
# #1623: the omen is believed only in a boss room that is not Hexa's; a
# standing huge boss's statue box (SCRATCH_GOLEM) is a wall to its route;
# Briar Crown's Bramble Creep bands, while its hedge is live.
BOSS_ROOM=$(awk '/DEF _procgen_current_room_is_boss / {print $3}' "$NOI")
HEXA_ACTIVE=$(awk '/DEF _hexa_boss_active / {print $3}' "$NOI")
LARGE_BOSS=$(awk '/DEF _large_boss_index / {print $3}' "$NOI")
SUN_STATE=$(awk '/DEF _sun_state / {print $3}' "$NOI")
BB_PHASE=$(awk '/DEF _bb_phase / {print $3}' "$NOI")
BB_SIDE=$(awk '/DEF _bb_side / {print $3}' "$NOI")
SENTRY_COUNT=$(awk '/DEF _trap_sentry_count / {print $3}' "$NOI")
SERPENT_TAIL=$(awk '/DEF _serpent_tail_active / {print $3}' "$NOI")
HK_WELL=$(awk '/DEF _hk_well / {print $3}' "$NOI")
HK_WINDOW=$(awk '/DEF _hk_window / {print $3}' "$NOI")
HK_BEAT=$(awk '/DEF _hk_beat / {print $3}' "$NOI")
HK_DEAD=$(awk '/DEF _hk_dead / {print $3}' "$NOI")
EXIT_CONFIRM=$(awk '/DEF _exit_confirm_state / {print $3}' "$NOI")
SL_N=$(awk '/DEF _sl_n / {print $3}' "$NOI")
SL_X=$(awk '/DEF _sl_x / {print $3}' "$NOI")
SL_Y=$(awk '/DEF _sl_y / {print $3}' "$NOI")
SL_KIND=$(awk '/DEF _sl_kind / {print $3}' "$NOI")
SL_ANG=$(awk '/DEF _sl_ang / {print $3}' "$NOI")
SL_SOLVED=$(awk '/DEF _sl_solved_ang / {print $3}' "$NOI")
SL_CRYSTAL_X=$(awk '/DEF _sl_crystal_x / {print $3}' "$NOI")
SL_CRYSTAL_Y=$(awk '/DEF _sl_crystal_y / {print $3}' "$NOI")
# Law Lock tables for the bot's gate-aware dungeon route, and the hero-magic
# charge/ward state its Stoneskin hold reads (#603).
law_env=()
for sym in ll_gate_n ll_gate_a ll_gate_b ll_gate_dir ll_gate_open ll_altar_n ll_altar \
    law_lock_tag law_lock_has_altar law_lock_altar_x law_lock_altar_y \
    magic_hold magic_ward_ticks magic_ward_cd; do
  law_env+=("QUINTRA_$(echo "$sym" | tr '[:lower:]' '[:upper:]')_ADDR=$(awk -v s="DEF _$sym" '$0 ~ "^"s" " {print $3}' "$NOI")")
done
PRISM_CLASS=$(awk '/DEF _prism_class / {print $3}' "$NOI")
PRISM_RAISED=$(awk '/DEF _prism_raised / {print $3}' "$NOI")
PRISM_FLIPS=$(awk '/DEF _prism_flips / {print $3}' "$NOI")
RUNE_LIT=$(awk '/DEF _room_rune_lit_mask / {print $3}' "$NOI")
RUNE_N=$(awk '/DEF _room_rune_count / {print $3}' "$NOI")
RUNE_X=$(awk '/DEF _room_rune_x / {print $3}' "$NOI")
RUNE_Y=$(awk '/DEF _room_rune_y / {print $3}' "$NOI")
GLITCH=$(awk '/DEF _room_row_phrase / {print $3}' "$NOI")
RUNE_PITCH=$(awk '/DEF _room_rune_pitch / {print $3}' "$NOI")
mkdir -p "$(dirname "$OUT")"
mkdir -p "$TRIAL_DIR"
# An endurance matrix can outlive a `make` in the same tree. Pin every trial to
# the cartridge this invocation started with; a rebuild mid-trial otherwise
# hands mGBA a different ROM and yields an impossible row (world_mode=2).
ROM_SNAPSHOT="$TRIAL_DIR/rom-$$.gbc"
cp "$ROM" "$ROM_SNAPSHOT"
trap 'rm -f "$ROM_SNAPSHOT"' EXIT
# The mGBA below runs under `timeout`, which makes its own process group, so
# a TERM to this wrapper's group (a contract suite's timeout, a caller's own
# limit) never reached it: mGBA played on for up to HOST_TIMEOUT, loading the
# host under every later contract (#1475). Pass the signal on, then go.
pid=""
stop_mgba() {
  if [ -n "$pid" ]; then
    kill -TERM "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
  fi
  exit 143
}
trap stop_mgba TERM INT HUP
ROM="$ROM_SNAPSHOT"
if [ -n "$TRACE_DIR" ]; then mkdir -p "$TRACE_DIR"; fi
if [ -n "$DEBUG_DIR" ]; then mkdir -p "$DEBUG_DIR"; fi
HEADER="$(quintra_balance_csv_header)"
if [ "$APPEND" != 1 ] || [ ! -s "$OUT" ]; then
  echo "$HEADER" > "$OUT"
fi

if ! command -v "$MGBA_BIN" >/dev/null; then
  echo "[balance] ERROR mGBA not found: $MGBA_BIN (set QUINTRA_MGBA_BIN)" >&2
  exit 2
fi
for run in "${RUN_IDS[@]}"; do
  for class in "${CLASS_IDS[@]}"; do
    # Resume is idempotent. A host timeout can arrive after mGBA's final CSV
    # append but before the wrapper reports completion; never run the same
    # numbered trial/class pair twice when an experiment is resumed. Ordinary
    # trials intentionally derive a fresh seed from title-idle timing.
    if [ "$APPEND" = 1 ] && awk -F, -v run="$run" -v class="$class" '
      NR > 1 && $1 == run && $2 == class { found = 1; exit }
      END { exit found ? 0 : 1 }
    ' "$OUT"; then
      echo "[balance] run $run class $class already recorded; skipping"
      continue
    fi
    # `REPS` is the entropy-sample default, not necessarily the number of
    # literal replay IDs.  Fixed-world proofs commonly request just run 4;
    # report that as 4/1 rather than the misleading historical 4/3.
    echo "[balance] run $run/$RUN_COUNT class $class"
    completed=false
    # mGBA occasionally drops the Lua process before its final CSV append.
    # Retry just that controller-only trial once; a matrix is never silently
    # reported with a missing class/seed row.
    for attempt in 1 2; do
      # Never let a late mGBA process write into the shared matrix.  A row is
      # committed only after this attempt's own CSV has completed, which makes
      # interruption/resume deterministic instead of producing duplicate or
      # missing seed/class pairs.
      trial_csv=$(mktemp "$TRIAL_DIR/balance-$run-$class-attempt-$attempt.XXXXXX")
      echo "$HEADER" > "$trial_csv"
      before=$(wc -l < "$trial_csv")
      log="$TRIAL_DIR/mgba-$run-$class-$attempt.log"
      attempt_start=$SECONDS
      save_dir="$MGBA_SAVE_ROOT/run-$run-class-$class-attempt-$attempt"
      mkdir -p "$save_dir"
      mgba_save_args=(-C "savegamePath=$save_dir")
      if [ -n "$MGBA_STATE" ]; then mgba_save_args+=(-t "$MGBA_STATE"); fi
      # A patched mgba-headless renders video so Lua screenshots work (#206);
      # that costs ~25% speed, so skip it unless a debug screenshot is asked
      # for. Stock mGBA ignores the unknown key.
      if [ -z "${QUINTRA_BOT_DEBUG_SCREEN:-}" ]; then
        mgba_save_args+=(-C headlessVideo=0)
      fi
      trace_env=()
      debug_env=()
      if [ -n "$TRACE_DIR" ]; then
        trace_env+=("QUINTRA_BOT_TRACE_OUT=$TRACE_DIR/run-$run-class-$class-$attempt.trace")
        trace_env+=("QUINTRA_BOT_OBS_TRACE_OUT=$TRACE_DIR/run-$run-class-$class-$attempt.obs.csv")
      fi
      if [ -n "$DEBUG_DIR" ]; then
        debug_env+=("QUINTRA_BOT_DEBUG_OUT=$DEBUG_DIR/run-$run-class-$class-$attempt.log")
      fi
      env "${trace_env[@]}" "${debug_env[@]}" "${law_env[@]}" \
        QUINTRA_BOT_DEBUG="$DEBUG" \
        QUINTRA_RS_ADDR="$RS" QUINTRA_PL_ADDR="$PL" QUINTRA_EN_ADDR="$EN" QUINTRA_TM_ADDR="$TM" \
        QUINTRA_WORLD_EXT_ADDR="$WX" QUINTRA_WORLD_BOTTOM_ADDR="$WB" \
        QUINTRA_WORLD_WIDTH_ADDR="$WW" QUINTRA_WORLD_HEIGHT_ADDR="$WH" \
        QUINTRA_CAMERA_X_ADDR="$CAMX" QUINTRA_CAMERA_Y_ADDR="$CAMY" \
        QUINTRA_SCREEN_ADDR="$LS" \
        QUINTRA_FRAME_ADDR="$FC" \
        QUINTRA_WY_MODE_ADDR="$WY_MODE" QUINTRA_WY_OPEN_ADDR="$WY_OPEN" QUINTRA_WY_DEAD_ADDR="$WY_DEAD" \
        QUINTRA_WY_TX_ADDR="$WY_TX" QUINTRA_WY_TY_ADDR="$WY_TY" QUINTRA_WY_SUNK_ADDR="$WY_SUNK" \
        QUINTRA_WY_EYE_X_ADDR="$WY_EYE_X" QUINTRA_WY_EYE_Y_ADDR="$WY_EYE_Y" \
        QUINTRA_WY_IC_X_ADDR="$WY_IC_X" QUINTRA_WY_IC_Y_ADDR="$WY_IC_Y" QUINTRA_WY_IC_T_ADDR="$WY_IC_T" \
        QUINTRA_BOG_MODE_ADDR="$BOG_MODE" QUINTRA_BOG_OPEN_ADDR="$BOG_OPEN" QUINTRA_BOG_DEAD_ADDR="$BOG_DEAD" \
        QUINTRA_BOG_BL_ADDR="$BOG_BL" QUINTRA_BOG_BL_X_ADDR="$BOG_BL_X" QUINTRA_BOG_BL_Y_ADDR="$BOG_BL_Y" \
        QUINTRA_BOG_SP_X_ADDR="$BOG_SP_X" QUINTRA_BOG_SP_Y_ADDR="$BOG_SP_Y" QUINTRA_BOG_SP_T_ADDR="$BOG_SP_T" \
        QUINTRA_HITSTOP_ADDR="$GH" \
        QUINTRA_SEALED_ADDR="$SEALED" \
        QUINTRA_PUZZLE_KIND_ADDR="$PUZZLE_KIND" \
        QUINTRA_PUZZLE_LOCKED_ADDR="$PUZZLE_LOCKED" \
        QUINTRA_PUZZLE_PHASE_BIT_ADDR="$PUZZLE_PHASE_BIT" \
        QUINTRA_SOCKET_X_ADDR="$SOCKET_X" QUINTRA_SOCKET_Y_ADDR="$SOCKET_Y" \
        QUINTRA_ROUTE_ADDR="$PUSH_ROUTE" QUINTRA_PUSH_SEAL_C="$ROOT/src/game/push_seal.c" \
        QUINTRA_CINDER_OPEN_ADDR="$CINDER_OPEN" \
        QUINTRA_KILN_ON_ADDR="$KILN_ON" QUINTRA_KILN_DOOR_ADDR="$KILN_DOOR" \
        QUINTRA_KILN_MODE_ADDR="$KILN_MODE" QUINTRA_KILN_TX_ADDR="$KILN_TX" QUINTRA_KILN_TY_ADDR="$KILN_TY" \
        QUINTRA_DOOM_ADDR="$DOOM_ADDR" \
        QUINTRA_REACH_QUEUE_ADDR="$REACH_QUEUE" QUINTRA_BOSS_ROOM_ADDR="$BOSS_ROOM" \
        QUINTRA_HEXA_ACTIVE_ADDR="$HEXA_ACTIVE" QUINTRA_LARGE_BOSS_ADDR="$LARGE_BOSS" \
        QUINTRA_SUN_STATE_ADDR="$SUN_STATE" \
        QUINTRA_BB_PHASE_ADDR="$BB_PHASE" QUINTRA_BB_SIDE_ADDR="$BB_SIDE" \
        QUINTRA_SERPENT_TAIL_ADDR="$SERPENT_TAIL" QUINTRA_SENTRY_COUNT_ADDR="$SENTRY_COUNT" \
        QUINTRA_HK_WELL_ADDR="$HK_WELL" QUINTRA_HK_WINDOW_ADDR="$HK_WINDOW" \
        QUINTRA_HK_BEAT_ADDR="$HK_BEAT" QUINTRA_HK_DEAD_ADDR="$HK_DEAD" \
        QUINTRA_EXIT_CONFIRM_ADDR="$EXIT_CONFIRM" QUINTRA_SL_N_ADDR="$SL_N" \
        QUINTRA_SL_X_ADDR="$SL_X" QUINTRA_SL_Y_ADDR="$SL_Y" QUINTRA_SL_KIND_ADDR="$SL_KIND" \
        QUINTRA_SL_ANG_ADDR="$SL_ANG" QUINTRA_SL_SOLVED_ADDR="$SL_SOLVED" \
        QUINTRA_SL_CRYSTAL_X_ADDR="$SL_CRYSTAL_X" QUINTRA_SL_CRYSTAL_Y_ADDR="$SL_CRYSTAL_Y" \
        QUINTRA_PRISM_CLASS_ADDR="$PRISM_CLASS" QUINTRA_PRISM_RAISED_ADDR="$PRISM_RAISED" \
        QUINTRA_PRISM_FLIPS_ADDR="$PRISM_FLIPS" \
        QUINTRA_RUNE_LIT_ADDR="$RUNE_LIT" \
        QUINTRA_RUNE_N_ADDR="$RUNE_N" QUINTRA_RUNE_X_ADDR="$RUNE_X" \
        QUINTRA_RUNE_Y_ADDR="$RUNE_Y" QUINTRA_GLITCH_ADDR="$GLITCH" \
        QUINTRA_RUNE_PITCH_ADDR="$RUNE_PITCH" \
        QUINTRA_BOT_RUN="$run" QUINTRA_BOT_CLASS="$class" \
        QUINTRA_BOT_RESUME_STATE="$RESUME_STATE" \
        QUINTRA_BOT_TARGET_FRAME="$TARGET_FRAME" \
        QUINTRA_BOT_FRAMES="$FRAMES" QUINTRA_BOT_OUT="$trial_csv" \
        timeout "$HOST_TIMEOUT" "$MGBA_BIN" "${mgba_save_args[@]}" "$ROM" --script "$BOT_SCRIPT" -l 0 \
        >"$log" 2>&1 &
      pid=$!
      # This mGBA build does not honor frontend:quit from Lua reliably. The
      # completed CSV row is the transaction boundary; stop the wrapper then.
      for _ in $(seq 1 $((HOST_TIMEOUT * 4))); do
          now=$(wc -l < "$trial_csv")
          if [ "$now" -gt "$before" ]; then break; fi
          if ! kill -0 "$pid" 2>/dev/null; then break; fi
          # A crashed mGBA can leave the background timeout wrapper as an
          # unreaped zombie. `kill -0` still reports that PID as alive, which
          # formerly turned an immediate frontend drop into a full five-minute
          # silent wait before the existing second-attempt retry. Detect that
          # terminal state without reaping it early; the wait below remains
          # the single process cleanup point.
          if [ -r "/proc/$pid/stat" ]; then
            read -r _ _ process_state _ < "/proc/$pid/stat"
            if [ "$process_state" = Z ]; then break; fi
          fi
          sleep 0.25
      done
      # Headless mGBA exits once the Lua observer returns.  The timeout process
      # is the direct child here; avoiding background setsid prevents us from
      # mistaking its forked parent for a completed emulator.
      kill "$pid" 2>/dev/null || true
      wait "$pid" 2>/dev/null || true
      pid=""                    # reaped: stop_mgba must not signal it
      grep 'BALANCE' "$log" || true
      if [ "$now" -eq $((before + 1)) ]; then
        # A previous wrapper can finish while a resumed wrapper is already in
        # flight.  Serialize the final check-and-append: one and only one
        # controller process may commit a deterministic (run,class) result.
        if (
          flock -x 9
          if awk -F, -v run="$run" -v class="$class" '
            NR > 1 && $1 == run && $2 == class { found = 1; exit }
            END { exit found ? 0 : 1 }
          ' "$OUT"; then
            exit 2
          fi
          tail -n 1 "$trial_csv" >> "$OUT"
        ) 9>>"$OUT.lock"; then
          completed=true
          break
        else
          commit_status=$?
          if [ "$commit_status" -eq 2 ]; then
            echo "[balance] run $run class $class committed by another wrapper; skipping"
            completed=true
            break
          fi
          echo "[balance] ERROR could not commit run $run class $class" >&2
        fi
      fi
      elapsed=$((SECONDS - attempt_start))
      if [ "$elapsed" -ge "$HOST_TIMEOUT" ]; then
        echo "[balance] run $run class $class hit the ${HOST_TIMEOUT}s host timeout (QUINTRA_BALANCE_HOST_TIMEOUT)" >&2
      fi
      echo "[balance] missing or duplicate trial row; retrying run $run class $class (attempt $attempt/2, ${elapsed}s)" >&2
    done
    if [ "$completed" != true ]; then
      echo "[balance] ERROR no CSV row for run $run class $class after retry" >&2
      exit 1
    fi
  done
done
if [ "$SKIP_REPORT" = 1 ]; then
  echo "[balance] batch recorded: $OUT"
  exit 0
fi
REPORT_ARGS=(report "$OUT" --runs "${#RUN_IDS[@]}" --classes "${#CLASS_IDS[@]}" \
  --min-wins "$MIN_WINS" --min-shop-runs "$MIN_SHOP_RUNS" \
  --stall-frames "$STALL_FRAMES")
if [ -n "$MAX_COMBAT_STALLS" ]; then
  REPORT_ARGS+=(--max-combat-stalls "$MAX_COMBAT_STALLS")
fi
if [ -n "$MAX_ROUTE_STALLS" ]; then
  REPORT_ARGS+=(--max-route-stalls "$MAX_ROUTE_STALLS")
fi
if [ -n "$MAX_WORLD_HOPS" ]; then
  REPORT_ARGS+=(--max-world-hops "$MAX_WORLD_HOPS")
fi
if [ -n "$REQUIRED_ENEMIES" ]; then
  for enemy in $REQUIRED_ENEMIES; do REPORT_ARGS+=(--require-enemy "$enemy"); done
fi
cargo run --quiet --manifest-path "$ROOT/Cargo.toml" -p quintra-mgba -- \
  "${REPORT_ARGS[@]}"
