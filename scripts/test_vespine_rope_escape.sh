#!/usr/bin/env bash
# Route smoke: Vespine's long Rope route on Easy reaches a Rope, gets past
# it and goes on toward the Colossus threshold. (Its origin: the Stinger
# route once let a wall-adjacent Rope drain the whole run.) Easy keeps the
# Rope's movement and body-pin geometry; the direct boss checkpoint owns
# giant performance separately.
#
# #1495: it used to judge one trajectory (hold 0), and a Facet Ram change
# that only shifted RNG draws flipped it. A layout-only null build moved it
# the same way. It now asserts a rate over ROPE_HOLDS, as picsean-victory
# does (#1423): a hold passes when it targets a Rope, leaves that room, and
# does not die to it. Measured: main db306960e 24/24, main 0f0529a86 24/24;
# the Ram fix and its null build 23/24.
#
# It guards the ROUTE, not a Rope threat: on these holds no Rope ever
# touches the hero. With the Rope's contact damage tripled, every hold's
# row was identical to main's. Disabling the bot's Rope body-dash, lunge
# panic, Rope targeting or Rope B-fan also left 24/24. A real Rope-charge
# check belongs to #1551.
ROPE_HOLDS="${QUINTRA_ROPE_HOLDS:-$(seq -s ' ' 0 23)}"
ROPE_MIN="${QUINTRA_ROPE_MIN:-21}"
[[ $ROPE_MIN =~ ^[0-9]+$ ]] || { echo "[vespine-rope] QUINTRA_ROPE_MIN must be a count, got '$ROPE_MIN'" >&2; exit 2; }

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ROM="${1:-$ROOT/rom/working/quintra.gbc}"
QTMP="${TMPDIR:-$ROOT/tmp}"   # never /tmp (scripts/quintra_tmp.py)
mkdir -p "$QTMP"
TMP="$(mktemp -d "$QTMP/quintra-vespine-rope.XXXXXX")"
trap '[ -n "${KEEP_TMP:-}" ] || rm -rf "$TMP"' EXIT
OUT="$TMP/holds.csv"

# The seven-role dependency chain makes this a long Rope route. The tester
# assist preserves its movement and body-pin geometry.
# shellcheck disable=SC2086
QUINTRA_BOT_EASY=1 QUINTRA_BALANCE_RUNS=2 QUINTRA_BALANCE_CLASSES=4 \
  QUINTRA_BALANCE_TARGET_FRAME=540 \
  QUINTRA_BALANCE_FRAMES=32000 QUINTRA_BALANCE_HOST_TIMEOUT=900 \
  QUINTRA_HOLD_TRACE_DIR="$TMP/traces" TMPDIR="$TMP" QUINTRA_HOLD_ALLOW_MISSING=1 \
  QUINTRA_HOLD_JOBS="${QUINTRA_HOLD_JOBS:-$(nproc)}" \
  bash "$ROOT/scripts/balance_holds.sh" "$ROM" "$OUT" $ROPE_HOLDS >/dev/null

# A missing hold is a loss (QUINTRA_HOLD_ALLOW_MISSING); no hold at all is
# a broken run, never a verdict.
if [ ! -s "$OUT" ]; then
  echo "[vespine-rope] FAIL: no hold wrote a row (is the ROM there? mGBA?)" >&2
  exit 1
fi
mkdir -p "$ROOT/tmp/balance-contracts"
cp "$OUT" "$ROOT/tmp/balance-contracts/vespine-rope-holds.csv"

pass=0
for h in $ROPE_HOLDS; do
  verdict=$(awk -F, -v h="$h" '
    NR == 1 { for (i = 1; i <= NF; ++i) col[$i] = i; next }
    $(col["hold"]) == h {
      found = 1
      if ($(col["seed"]) != 2064128343) { print "drift: fixed controller world drifted"; exit }
      if (and($(col["enemy_mask"]), 512) == 0) { print "miss: Rope not observed"; exit }
      if ($(col["death_source"]) == 9) { print "fail: Rope ended the run"; exit }
      print "ok"; exit
    }
    END { if (!found) print "fail: no row" }' "$OUT")
  if [ "$verdict" = ok ]; then
    obs="$TMP/traces/hold-$h.obs.csv"
    verdict=$(awk -F, '
      NR == 2 { sub(/^# /, ""); for (i = 1; i <= NF; ++i) col[$i] = i; next }
      NR > 2 && !seen && $(col["target_kind"]) == 9 { seen = 1; rope_room = $(col["room"]) }
      NR > 2 && seen && $(col["room"]) != rope_room { escaped = 1 }
      END { print (!seen ? "miss: Rope never targeted" : (escaped ? "ok" : "fail: stayed in the Rope room")) }
    ' "$obs" 2>/dev/null || echo "fail: no observation trace")
  fi
  case $verdict in
    drift*) echo "[vespine-rope] hold $h: $verdict" >&2; exit 1 ;;
    ok) pass=$((pass + 1)) ;;
  esac
  echo "[vespine-rope] hold $h: $verdict" >&2
done
n=$(wc -w <<< "$ROPE_HOLDS")
echo "[vespine-rope] $pass of $n holds met a Rope and got past it (need $ROPE_MIN)" >&2
if [ "$pass" -lt "$ROPE_MIN" ]; then
  echo "[vespine-rope] FAIL: fewer than $ROPE_MIN of $n holds got past a Rope on the route" >&2
  exit 1
fi
echo "[vespine-rope] PASS the Rope route: $pass of $n holds got past a Rope (need $ROPE_MIN)"
