#!/usr/bin/env python3
"""No Harkstone hit is unavoidable (#1468; spec §10), on the live ROM.

quintra_harkstone_oracle searches with the emulator: every 4 frames it
replays candidate plans (stand, walks, dodge-dashes, firing throughout) and
keeps one under which the hero loses no HP. Each act (I..IV) is held for
LANDINGS landings:

  - chasing the live stone (the fans, ring, Echo, Ripple, Lance, Choir),
  - waiting in the next well's footprint (the crush), and
  - waiting beside it, in the way of the Ripple (Acts II and IV),

the oracle takes no hit, and it met real threats on the way (at least one
crush and one Ripple were dodged). The control plays the same goals with no
search and is hit, so the hazards do reach a hero who does not react. A
second control strikes on one fixed game frame wherever the hero stands: the
search must report that hit, so a longer HORIZON cannot hide a real one.

usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
       uv run --with pyboy python scripts/test_harkstone_oracle.py
"""
import quintra_harkstone_oracle as hko
from test_boss_identity import PL, addr, enter_boss

LANDINGS = 8
MORE = 4        # further starts at most, while too little has been met
ENOUGH = 3      # crushes and Ripples dodged


def audit(bait, blind, start=0, acts=range(4)):
    hko.BAIT[0] = bait
    pb, boss = enter_boss(0, keep_open=True)
    for _ in range(start * 37):          # another start: another fight
        pb.memory[PL + 15] = 60
        pb.tick()
    o = hko.Oracle(pb, boss)
    log = []
    for act in acts:
        hko.run_act(o, act, LANDINGS, log, blind)
    pb.stop(save=False)
    return log


class Strike:
    """The emulator, plus one point of damage on game frame `at`. The frame
    counter is in the save state, so every simulated plan meets it too."""

    def __init__(self, pb, at):
        self._pb, self._at, self._clock = pb, at, addr("_loop_frame_counter")

    def __getattr__(self, name):
        return getattr(self._pb, name)

    def _now(self):
        m = self._pb.memory
        return m[self._clock] | m[self._clock + 1] << 8

    def tick(self, *args):
        # A frame can advance the counter by 0 or 2: strike on the crossing.
        due = (self._now() - self._at) & 0x8000
        alive = self._pb.tick(*args)
        if due and not (self._now() - self._at) & 0x8000:
            self._pb.memory[PL + 2] -= 1
        return alive


def unavoidable_control():
    hko.BAIT[0] = False
    pb, boss = enter_boss(0, keep_open=True)
    clock = addr("_loop_frame_counter")
    at = ((pb.memory[clock] | pb.memory[clock + 1] << 8) + 90) & 0xFFFF
    o = hko.Oracle(Strike(pb, at), boss)
    plans, log = hko.PLANS, []
    hko.PLANS = plans[:3]        # no plan escapes: do not try all 17 x 17
    try:
        hko.run_act(o, 0, 2, log)
    finally:
        hko.PLANS = plans
        pb.stop(save=False)
    hits = log[0]["hits"]
    assert log[0]["frames"] > 120, f"the act ended before the strike: {log[0]}"
    assert len(hits) == 1 and not hits[0]["judged_safe"], (
        f"an unavoidable strike was not reported: {hits}")


def main():
    unavoidable_control()
    report, met = [], {}

    def searched(name, log):
        for a in log:
            assert a["landings"] == LANDINGS, f"{name} act {a['act']}: {a['landings']} landings"
            assert a["boss_act"] == a["act"], f"{name}: held act {a['act']} read {a['boss_act']}"
            assert not a["hits"], f"{name} act {a['act']}: the oracle was hit {a['hits']}"
            for k, v in a["threats_avoided"].items():
                met[k] = met.get(k, 0) + v

    for bait in (False, True):
        name = "bait" if bait else "chase"
        searched(name, audit(bait, False))
        # Whether 32 landings happen to hit a hero who does not look is luck.
        for start in range(1 + MORE):
            control = sum(len(a["hits"]) for a in audit(bait, True, start))
            if control:
                break
        assert control > 0, f"{name}: the control was never hit, so the audit proves nothing"
        report.append(f"{name} 0 hits (control {control})")
    # Whether a Ripple reaches those two is luck: this one stands in its way.
    # No landing of any start may hit.
    few = lambda: [k for k in ("crush", "ripple") if met.get(k, 0) < ENOUGH]
    for start in range(1 + MORE):
        searched(f"ripple bait, start {start}", audit(2, False, start, (1, 3)))
        if not few():
            break
    assert not few(), f"too few of {few()} in {1 + MORE} starts; threats met: {met}"
    print("[harkstone-oracle] PASS an unavoidable strike is reported; none in Acts I-IV: "
          + "; ".join(report) + f"; dodged {dict(sorted(met.items()))}")


if __name__ == "__main__":
    main()
