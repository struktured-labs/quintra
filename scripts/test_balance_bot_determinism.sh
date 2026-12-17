#!/usr/bin/env bash
# The balance bot must send the same inputs however fast the host runs and
# whether or not debug logging is on (#1171).
#
# Victory-replay hold 11 once won with QUINTRA_BALANCE_DEBUG=1 and lost
# without it, on the same ROM and bot: the BOTDBG line called door_step and
# target_step, which keep route caches, so printing a route changed the next
# frames' inputs. A contract that flips with logging or host load cannot be
# trusted either way.
#
# Two checks:
#  1. scripts/check_bot_host_inputs.py: the bot's Lua reads no host clock and
#     no host randomness, on any code path. The bot steps the emulator itself
#     (emu:runFrame in its own loop), so that is the only way host speed can
#     reach its inputs. This replaced two runs under an artificial host
#     slowdown, which covered only the path hold 11 takes, burned 171 of the
#     test's 254 CPU-seconds, and pushed it past the contracts suite's 900 s
#     cap on slow CI runners (#1212).
#  2. Stage-9 hold 11 (the victory contract's checkpoint) played to the end
#     twice at once, plain and with debug logging. The two CSV rows and input
#     traces must match byte for byte. #1171's logging bug first diverged at
#     frame 26832, so the run is not shortened.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
python3 "$ROOT/scripts/check_bot_host_inputs.py"
STATE="$ROOT/tmp/mgba-states-smoke/quintra-stage-09-entry-picsean-easy.ss0"
if [ ! -s "$STATE" ]; then
  echo "[bot-determinism] missing $STATE: run make mgba-state-smoke" >&2
  exit 1
fi
bash "$ROOT/scripts/check_mgba_state_rom.sh" "$(dirname "$STATE")" "$ROM"
TMP="$(mktemp -d "$QTMP/quintra-bot-determinism.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT
HOLD="${QUINTRA_DETERMINISM_HOLD:-11}"
# Hold 11 wins near frame 30,000 on main; the budget only bounds a stall.
FRAME_BUDGET="${QUINTRA_DETERMINISM_FRAMES:-40000}"

# Each run's own limit, for both of run_balance_bot.sh's attempts: under the
# contracts suite's 900 s cap, so a stall is named here instead of ending as
# an anonymous suite timeout (#1475). The host timeout matches it, so the
# wrapper's retry cannot run past it either.
RUN_TIMEOUT="${QUINTRA_DETERMINISM_RUN_TIMEOUT:-840}"
HEARTBEAT="${QUINTRA_DETERMINISM_HEARTBEAT:-60}"

# name  debug
VARIANTS=("plain 0" "debug 1")

run_variant() {
  local name=$1 debug=$2 d="$TMP/$1" t0=$SECONDS rc=0
  mkdir -p "$d"
  local dbg=()
  if [ "$debug" = 1 ]; then
    dbg=(QUINTRA_BALANCE_DEBUG=1 QUINTRA_BALANCE_DEBUG_DIR="$d/debug")
  fi
  # GNU timeout signals its whole process group: the holds wrapper, the
  # bot wrapper and mGBA all stop at the limit. It runs in the background so
  # a TERM to this subshell (the suite's own timeout) can be passed on to it;
  # its group is not ours, so nothing else would reach mGBA.
  local tp
  env "${dbg[@]}" QUINTRA_MGBA_STATE="$STATE" QUINTRA_BALANCE_RESUME_STATE=1 \
    QUINTRA_BALANCE_RUNS=1 QUINTRA_BALANCE_CLASSES=3 \
    QUINTRA_BALANCE_FRAMES="$FRAME_BUDGET" \
    QUINTRA_BALANCE_HOST_TIMEOUT="$RUN_TIMEOUT" \
    QUINTRA_BOT_EASY=1 QUINTRA_BOT_THREAT_POLICY=collision \
    QUINTRA_BOT_PROGRESS_OUT="$d/progress" \
    QUINTRA_HOLD_TRACE_DIR="$d/traces" TMPDIR="$d" \
    timeout "$RUN_TIMEOUT" bash "$ROOT/scripts/balance_holds.sh" "$ROM" \
    "$d/holds.csv" "$HOLD" >"$d/run.log" 2>&1 &
  tp=$!
  trap 'kill -TERM "$tp" 2>/dev/null || true' TERM INT
  wait "$tp" || rc=$?
  if [ "$rc" -gt 128 ] && kill -0 "$tp" 2>/dev/null; then
    wait "$tp" || true          # the trap interrupted wait: let it stop
  fi
  echo "$rc $((SECONDS - t0))" >"$d/done"
}

# The last progress line a run wrote (frame, room, bosses, screen, hp), and
# a copy of its bot log's tail: balance_holds.sh deletes its work dir on exit,
# so a killed run would otherwise leave nothing to read.
progress_of() {
  local d="$TMP/$1"
  if [ -s "$d/progress" ]; then head -n 1 "$d/progress"; else echo "frame<1800"; fi
}
keep_bot_tail() {
  local log
  [ -d "$TMP/$1" ] || return 0
  : >"$TMP/$1/bot.tail.new" 2>/dev/null || return 0
  # The wrapper's log, then the live mGBA attempt's (the wrapper prints its
  # BALANCE lines only once an attempt ends).
  for log in "$TMP/$1"/quintra-balance-holds.*/hold-*/bot.log \
      "$TMP/$1"/quintra-balance-holds.*/hold-*/balance-trials/mgba-*.log; do
    [ -f "$log" ] && { echo "== ${log##*/}"; tail -n 6 "$log"; } \
      >>"$TMP/$1/bot.tail.new" 2>/dev/null
  done
  [ -s "$TMP/$1/bot.tail.new" ] && mv "$TMP/$1/bot.tail.new" "$TMP/$1/bot.tail"
  return 0
}

pids=()
names=()
T0=$SECONDS
for v in "${VARIANTS[@]}"; do
  mkdir -p "$TMP/${v%% *}"      # before the heartbeat can look in it
  # shellcheck disable=SC2086
  run_variant $v &
  pids+=("$!")
  names+=("${v%% *}")
  echo "[bot-determinism] run ${v%% *} (hold $HOLD, pid $!) started; " \
    "limit ${RUN_TIMEOUT}s, ${FRAME_BUDGET} frames"
done
# A suite kill (its timeout 900) reaches this shell's group: say where each
# run had got to, and stop them (each passes it on to its own timeout).
on_kill() {
  for i in "${!pids[@]}"; do
    echo "[bot-determinism] killed from outside at $((SECONDS - T0))s:" \
      "run ${names[$i]} at $(progress_of "${names[$i]}")" >&2
  done
  kill -TERM "${pids[@]}" 2>/dev/null || true
  wait 2>/dev/null || true
  exit 143
}
trap on_kill TERM INT

# Heartbeat: the suite keeps these lines even if it kills this script.
next=$HEARTBEAT
while :; do
  live=0
  for i in "${!pids[@]}"; do
    # A run that died without writing done (SIGKILL) must not hold the loop.
    [ -e "$TMP/${names[$i]}/done" ] \
      || { kill -0 "${pids[$i]}" 2>/dev/null && live=1; } || true
    keep_bot_tail "${names[$i]}"
  done
  [ "$live" = 1 ] || break
  if [ $((SECONDS - T0)) -ge "$next" ]; then
    for i in "${!pids[@]}"; do
      [ -e "$TMP/${names[$i]}/done" ] && continue
      echo "[bot-determinism] $((SECONDS - T0))s: run ${names[$i]} at $(progress_of "${names[$i]}")"
    done
    next=$((next + HEARTBEAT))
  fi
  sleep 2
done

# The runs are over: an outside kill from here on is not theirs to report.
trap - TERM INT
fail=0
for i in "${!pids[@]}"; do
  wait "${pids[$i]}" || true
  name=${names[$i]}
  [ -e "$TMP/$name/done" ] || echo "125 $((SECONDS - T0))" >"$TMP/$name/done"
  read -r rc secs <"$TMP/$name/done"
  echo "[bot-determinism] run $name (hold $HOLD) finished rc=$rc in ${secs}s," \
    "last progress $(progress_of "$name")"
  if [ "$rc" = 124 ]; then
    echo "[bot-determinism] FAIL run $name stalled: hit its ${RUN_TIMEOUT}s" \
      "limit at $(progress_of "$name") (QUINTRA_DETERMINISM_RUN_TIMEOUT)" >&2
    fail=1
  elif [ "$rc" != 0 ]; then
    echo "[bot-determinism] FAIL run $name wrote no result (rc=$rc)" >&2
    fail=1
  fi
  if [ "$rc" != 0 ]; then
    tail -n 5 "$TMP/$name/run.log" >&2 2>/dev/null || true
    if [ -s "$TMP/$name/bot.tail" ]; then
      echo "[bot-determinism] $name bot log tail:" >&2
      cat "$TMP/$name/bot.tail" >&2
    fi
  fi
done
[ "$fail" = 0 ] || exit 1

python3 - "$TMP" "$HOLD" "${VARIANTS[@]}" <<'PY'
import hashlib, os, sys

tmp, hold, variants = sys.argv[1], sys.argv[2], [v.split()[0] for v in sys.argv[3:]]


def frames(path):
    keys = []
    for line in open(path):
        if line.startswith("#") or not line.strip():
            continue
        count, mask = line.split(",")[:2]
        keys.extend([int(mask)] * int(count))
    return keys


rows, traces = {}, {}
for name in variants:
    lines = open(os.path.join(tmp, name, "holds.csv")).read().splitlines()
    rows[name] = lines[1]
    path = os.path.join(tmp, name, "traces", f"hold-{hold}.trace")
    traces[name] = open(path, "rb").read()
    fields = dict(zip(lines[0].split(","), lines[1].split(",")))
    print(f"[bot-determinism] {name}: frames {fields['frames']} bosses "
          f"{fields['bosses']} victory {fields['victory']} trace "
          f"{hashlib.sha256(traces[name]).hexdigest()[:12]}")

base = variants[0]
bad = False
for name in variants[1:]:
    if traces[name] != traces[base]:
        a = frames(os.path.join(tmp, base, "traces", f"hold-{hold}.trace"))
        b = frames(os.path.join(tmp, name, "traces", f"hold-{hold}.trace"))
        first = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y),
                     min(len(a), len(b)))
        print(f"[bot-determinism] FAIL {name} inputs leave {base}'s at "
              f"trace frame {first}", file=sys.stderr)
        bad = True
    elif rows[name] != rows[base]:
        print(f"[bot-determinism] FAIL {name} row differs from {base}'s:\n"
              f"  {rows[base]}\n  {rows[name]}", file=sys.stderr)
        bad = True
if bad:
    sys.exit(1)
print(f"[bot-determinism] PASS hold {hold}: {len(variants)} runs, identical "
      "inputs and results")
PY
