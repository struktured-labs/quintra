#!/usr/bin/env python3
"""The Picsean Victory contract's rule (#1807), without an emulator.

test_picsean_victory_replay.sh plays 24 holds, passes a clear result at once
and plays 24 more for an unclear one. This runs the real script with the
fights, the state check and the replay emulator stood in for, so each path is
seen in a second:
  * a clear win plays no second lot; an unclear one is judged over all 48;
  * a hold that writes no row is a loss, in either lot;
  * a hopeless first lot fails without playing the second;
  * a named hold list (a repro) still needs every hold, and plays no more;
  * the first winner's trace is the one replayed, and the csv CI uploads has
    every row.
And the numbers in the script must beat the old 19 of 24 both ways, at no
lower a rate: a healthy game (HEALTHY) failing by luck, and a game fallen to
70% slipping through.

Run: python3 scripts/test_victory_rule.py
"""
import os
import re
import shutil
import subprocess
import tempfile
from math import comb
from pathlib import Path

from quintra_tmp import tmp_root

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts/test_picsean_victory_replay.sh"
SRC = SCRIPT.read_text()
CLEAR = int(re.search(r"^VICTORY_CLEAR_WINS=(\d+)", SRC, re.M).group(1))
NEED = int(re.search(r"^VICTORY_MIN_WINS=(\d+)", SRC, re.M).group(1))
FIRST, MORE = (int(b) - int(a) + 1 for a, b in re.findall(r"_HOLDS=\"\$\(seq -s ' ' (\d+) (\d+)\)\"", SRC))
HEALTHY = 0.89          # 171 of 192 on two mains, #1807

HOLDS = r"""#!/usr/bin/env bash
# balance_holds.sh's place: lost and missing holds from the environment.
rom=$1 out=$2; shift 2
echo "$*" >> "$PLAYED"
mkdir -p "$QUINTRA_HOLD_TRACE_DIR"
echo "hold,victory,bosses,frames,min_hp,death_source,death_room" > "$out"
rows=0
for h in "$@"; do
  case " $MISSING " in *" $h "*) continue;; esac
  rows=1
  echo x > "$QUINTRA_HOLD_TRACE_DIR/hold-$h.trace"
  case " $LOST " in
    *" $h "*) echo "$h,0,8,20000,0,43,214";;
    *) echo "$h,1,9,35000,2,0,0";;
  esac >> "$out"
done
[ "$rows" = 1 ]
"""
MGBA = r"""#!/usr/bin/env bash
echo "PASS bosses=9 won=1 $(basename "$QUINTRA_REPLAY_TRACE")" > "$QUINTRA_REPLAY_RESULT"
"""


def play(work, lost=(), missing=(), named=None):
    """Run the script; (exit code, holds of each lot, output, csv rows)."""
    if work.exists():
        shutil.rmtree(work)
    (work / "scripts").mkdir(parents=True)
    (work / "tmp/mgba-states-smoke").mkdir(parents=True)
    (work / "tmp/mgba-states-smoke/quintra-stage-09-entry-picsean-easy.ss0").write_text("x")
    shutil.copy(SCRIPT, work / "scripts")
    for name, text in (("balance_holds.sh", HOLDS), ("check_mgba_state_rom.sh", "exit 0\n"), ("mgba", MGBA)):
        (work / "scripts" / name).write_text(text)
        (work / "scripts" / name).chmod(0o755)
    (work / "rom.gbc").write_text("x")
    (work / "rom.noi").write_text("DEF _run_state 0xC000\n")
    env = {k: v for k, v in os.environ.items() if not k.startswith("QUINTRA_")}
    env |= dict(TMPDIR=str(work / "tmp"), PLAYED=str(work / "played"), LOST=" ".join(map(str, lost)),
                MISSING=" ".join(map(str, missing)), QUINTRA_MGBA_BIN=str(work / "scripts/mgba"))
    if named:
        env["QUINTRA_VICTORY_HOLDS"] = named
    r = subprocess.run(["bash", str(work / "scripts" / SCRIPT.name), str(work / "rom.gbc")],
                       env=env, capture_output=True, text=True, timeout=60)
    lots = [len(line.split()) for line in (work / "played").read_text().splitlines()]
    rows = (work / "tmp/balance-contracts/picsean-victory-holds.csv").read_text().splitlines()
    return r.returncode, lots, r.stdout + r.stderr, len(rows) - 1


def at_least(n, k, p):
    return sum(comb(n, i) * p**i * (1 - p)**(n - i) for i in range(max(0, k), n + 1))


def passes(p):
    """The chance this rule passes a game that wins each hold with chance p."""
    total = at_least(FIRST, CLEAR, p)
    for k in range(CLEAR):
        total += comb(FIRST, k) * p**k * (1 - p)**(FIRST - k) * at_least(MORE, NEED - k, p)
    return total


def main():
    old_alarm, old_slip = 1 - at_least(24, 19, HEALTHY), at_least(24, 19, 0.70)
    alarm, slip = 1 - passes(HEALTHY), passes(0.70)
    print(f"  healthy ({HEALTHY:.0%}) fails: {old_alarm:.1%} -> {alarm:.1%}; "
          f"a drop to 70% passes: {old_slip:.1%} -> {slip:.1%}")
    assert alarm < old_alarm / 2 and slip < old_slip, "the rule is not better both ways"
    assert NEED * 24 >= 19 * (FIRST + MORE) and CLEAR * 24 >= 19 * FIRST, "the bar was lowered"

    with tempfile.TemporaryDirectory(prefix="victory-rule-", dir=tmp_root()) as tmp:
        work = Path(tmp) / "sandbox"
        n = FIRST + MORE
        spread = lambda a, k: range(a, a + k)
        cases = [
            ("every hold won", dict(), 0, [FIRST], FIRST),
            ("just clear", dict(lost=spread(3, FIRST - CLEAR)), 0, [FIRST], FIRST),
            ("one short, then enough", dict(lost=[*spread(0, FIRST - CLEAR + 1),
                                                  *spread(FIRST, n - NEED - (FIRST - CLEAR + 1))]),
             0, [FIRST, MORE], n),
            ("one short, then one too few", dict(lost=[*spread(0, FIRST - CLEAR + 1),
                                                       *spread(FIRST, n - NEED - (FIRST - CLEAR))]),
             1, [FIRST, MORE], n),
            ("no rows count as losses", dict(lost=spread(0, FIRST - CLEAR),
                                             missing=[*spread(12, 1), *spread(FIRST, n - NEED)]),
             1, [FIRST, MORE], n - 1 - (n - NEED)),
            ("a second lot with no row at all", dict(lost=spread(0, FIRST - CLEAR + 1), missing=spread(FIRST, MORE)),
             1, [FIRST, MORE], FIRST),
            ("hopeless", dict(lost=spread(0, n - NEED + 1)), 1, [FIRST], FIRST),
            ("the last hope is played", dict(lost=spread(0, n - NEED)), 0, [FIRST, MORE], n),
            ("a named list, all won", dict(named="3 7"), 0, [2], 2),
            ("a named list, one lost", dict(named="3 7", lost=[7]), 1, [2], 2),
        ]
        for name, how, want, lots, rows in cases:
            code, played, out, got = play(work, **how)
            assert (code, played, got) == (want, lots, rows), (
                f"{name}: exit {code}, lots {played}, {got} rows; want {want}, {lots}, {rows}\n{out}")
            assert f" of {sum(lots)} holds won, {sum(lots) - rows} wrote no row" in out, f"{name}: a wrong total\n{out}"
            if not want:
                first = next(h for h in ([3, 7] if how.get("named") else range(n))
                             if h not in [*how.get("lost", ()), *how.get("missing", ())])
                assert f"hold-{first}.trace" in out, f"{name}: hold {first}'s trace was not replayed\n{out}"
            print(f"  {name}: {'pass' if not code else 'fail'}, lots of {played}")
    print("[victory-rule] PASS")


if __name__ == "__main__":
    main()
