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

# name  debug
VARIANTS=("plain 0" "debug 1")

run_variant() {
  local name=$1 debug=$2 d="$TMP/$1"
  mkdir -p "$d"
  local dbg=()
  if [ "$debug" = 1 ]; then
    dbg=(QUINTRA_BALANCE_DEBUG=1 QUINTRA_BALANCE_DEBUG_DIR="$d/debug")
  fi
  env "${dbg[@]}" QUINTRA_MGBA_STATE="$STATE" QUINTRA_BALANCE_RESUME_STATE=1 \
    QUINTRA_BALANCE_RUNS=1 QUINTRA_BALANCE_CLASSES=3 \
    QUINTRA_BALANCE_FRAMES="$FRAME_BUDGET" QUINTRA_BALANCE_HOST_TIMEOUT=840 \
    QUINTRA_BOT_EASY=1 QUINTRA_BOT_THREAT_POLICY=collision \
    QUINTRA_HOLD_TRACE_DIR="$d/traces" TMPDIR="$d" \
    bash "$ROOT/scripts/balance_holds.sh" "$ROM" "$d/holds.csv" "$HOLD" \
    >"$d/run.log" 2>&1
}

pids=()
for v in "${VARIANTS[@]}"; do
  # shellcheck disable=SC2086
  run_variant $v &
  pids+=("$!")
done
fail=0
for p in "${pids[@]}"; do wait "$p" || fail=1; done
if [ "$fail" != 0 ]; then
  for v in "${VARIANTS[@]}"; do
    name=${v%% *}
    echo "[bot-determinism] $name:" >&2
    tail -5 "$TMP/$name/run.log" >&2 || true
  done
  echo "[bot-determinism] FAIL a variant wrote no result" >&2
  exit 1
fi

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
