#!/usr/bin/env python3
"""ROM-free check of balance_court_floor.sh's verdicts (#1626).

The court floors judge per-hold bot rows. This feeds synthetic rows through
QUINTRA_COURT_ROWS (no mGBA) and pins each verdict at its boundary:

  rate mode   (QUINTRA_COURT_MIN_OK=k): passes with exactly k holds at or
              over QUINTRA_COURT_HOLD_HP, fails with k - 1; ignores the
              median (a bimodal set whose median, 6.5, is under the
              median floor still passes on the count);
  median mode (unset, the Sauran edge floor): median min HP >= 7;
  both        a missing row fails; the guarded enemy must be met on a
              majority; the median live-target stall must be <= 3600;
              a missing column fails; a non-numeric setting exits 2;
              the verdict says the rows were judged, not played.

usage: python3 scripts/test_court_floor_judge.py
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts/balance_court_floor.sh"
sys.path.insert(0, str(ROOT / "scripts"))
from quintra_tmp import tmp_root  # noqa: E402

BIT = 16
HEAD = "hold,seed,min_hp,max_target_stall_frames,max_target_stall_enemy,death_source,enemy_mask"
failures = 0


def rows(hps, stall=500, met=None):
    met = len(hps) if met is None else met
    out = [HEAD]
    for i, hp in enumerate(hps):
        mask = (1 << BIT) if i < met else 0
        out.append(f"{i},1,{hp},{stall},{BIT},0,{mask}")
    return "\n".join(out) + "\n"


def judge(text, holds=None, **env):
    holds = holds if holds is not None else len(text.strip().splitlines()) - 1
    with tempfile.NamedTemporaryFile("w", suffix=".csv", dir=tmp_root(), delete=False) as f:
        f.write(text)
    try:
        # The caller's own QUINTRA_COURT_* exports must not change a case.
        e = {k: v for k, v in os.environ.items() if not k.startswith("QUINTRA_COURT_")}
        e.update(QUINTRA_COURT_ROWS=f.name,
                 QUINTRA_COURT_HOLDS=" ".join(str(h) for h in range(holds)),
                 **{k: str(v) for k, v in env.items()})
        r = subprocess.run(["bash", str(SCRIPT), "unused.gbc", "judge", "vespine", "4", str(BIT)],
                           env=e, capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr
    finally:
        os.unlink(f.name)


def check(name, got, want, out):
    global failures
    ok = got == want
    failures += not ok
    print(("PASS " if ok else "FAIL ") + f"{name}: exit {got} (want {want})"
          + ("" if ok else "\n" + out))


def main():
    rate = dict(QUINTRA_COURT_MIN_OK=4, QUINTRA_COURT_HOLD_HP=2)
    # Rate mode: 4 of 6 at >= 2 HP passes; one hold sits exactly on the floor.
    rc, out = judge(rows([0, 0, 2, 13, 13, 13]), **rate)
    check("rate: exactly k holds at the floor", rc, 0, out)
    rc, out = judge(rows([0, 0, 1, 13, 13, 13]), **rate)
    check("rate: k - 1 holds (one at floor - 1)", rc, 1, out)
    rc, out = judge(rows([0, 0, 0, 0, 13, 13, 13, 13]), QUINTRA_COURT_MIN_OK=4)
    check("rate: bimodal set with median 6.5 passes on the count", rc, 0, out)
    # Median mode (no MIN_OK): the old floor, unchanged.
    rc, out = judge(rows([0, 0, 7, 7, 13, 13]))
    check("median: 7 passes", rc, 0, out)
    rc, out = judge(rows([0, 0, 6, 7, 13, 13]))
    check("median: 6.5 fails", rc, 1, out)
    # Shared checks.
    rc, out = judge(rows([13] * 6), holds=7, **rate)
    check("a hold with no row fails", rc, 1, out)
    rc, out = judge(rows([13] * 6, met=3), **rate)
    check("guarded enemy met on only half", rc, 1, out)
    rc, out = judge(rows([13] * 6, stall=3601), **rate)
    check("median stall over 3600", rc, 1, out)
    rc, out = judge(rows([13] * 6), QUINTRA_COURT_MIN_OK="many")
    check("non-numeric MIN_OK", rc, 2, out)
    rc, out = judge(rows([13] * 6).replace("min_hp", "hp_min"), **rate)
    check("no min_hp column", rc, 1, out)
    rc, out = judge(rows([13] * 6), **rate)
    check("judged rows pass", rc, 0, out)
    verdict = [line for line in out.splitlines() if " PASS " in line]
    check("the PASS line says no mGBA ran", bool(verdict) and "no mGBA run" in verdict[0], True, out)
    print(f"test_court_floor_judge: {'PASS' if not failures else 'FAIL'} ({failures} failure(s))")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
