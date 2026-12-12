#!/usr/bin/env python3
"""Melee cut list oracle (#925): the cached list answers exactly as the live
32-slot walk it replaced.

combat_next_cut_candidate(i, k) now walks the sweep's cut list
(src/game/combat_cut.c). At every call this hooks the leaf's entry and its
return, and recomputes the old leaf on the live WRAM: the next slot >= start
that the cutting shot i may act on (an active on-screen enemy or active
hostile shot that overlaps the shot box, exact signed SHOT_MISSES, or the
giant/Hexa body), where start is the slot after row k-1 (0 for k = 0). The
slot the list returns must be that slot, call for call. Since every
decision matches, the sweep acts on the same bodies in the same order as
the old walk.

It drives the busiest melee it can: every hero's max-Will art over eight
foes, #763's Hornet ring (A taps, real hits, list rebuilds after each), and
every Colossus arena with Wolfkin's A held to a tap rhythm (giant/Hexa
bodies, parries of hostile shots).

    PYTHONPATH=scripts/quintra_sitecustomize uv run --with pyboy \\
        python scripts/test_cut_list_oracle.py [rom] [--all]
"""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ROOT = Path(__file__).resolve().parent.parent
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
if ARGS:
    os.environ["QUINTRA_TEST_ROM"] = os.path.abspath(ARGS[0])
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc"))
NOI = ROM.with_suffix(".noi")

import perf_survey as ps                       # noqa: E402  (reads the env)
import test_boss_identity as tbi               # noqa: E402
import test_will_max as twm                    # noqa: E402

SYM = {}
for line in NOI.read_text().splitlines():
    m = re.match(r"DEF (\S+) 0x([0-9A-Fa-f]+)$", line)
    if m:
        SYM[m.group(1)] = int(m.group(2), 16)
LEAF = SYM["_combat_next_cut_candidate"]
ROWS = SYM["_reach_queue"] + 364
E = SYM["_entities"]
A = {n: SYM["_" + n] for n in ("shot_sx", "shot_sy", "shot_right", "shot_bottom",
                                "large_boss_index", "hexa_boss_active",
                                "hexa_core_entity")}


def s16(m, a):
    v = m[a] | (m[a + 1] << 8)
    return v - 0x10000 if v & 0x8000 else v


def old_leaf(m, start, skip):
    """The pre-#925 cut_next_hit, on live memory."""
    sx, sy = s16(m, A["shot_sx"]), s16(m, A["shot_sy"])
    sr, sb = s16(m, A["shot_right"]), s16(m, A["shot_bottom"])
    for j in range(start, 32):
        p = E + j * 28
        t, f = m[p], m[p + 1]
        if not f & 1 or j == skip:
            continue
        if t == 2:
            if not f & 4:
                continue
            if j == m[A["large_boss_index"]] or (
                    m[A["hexa_boss_active"]] and j == m[A["hexa_core_entity"]]):
                return j
        elif t == 1:
            if f & 0x10:
                continue
        else:
            continue
        x, y, hb = s16(m, p + 3), s16(m, p + 7), m[p + 25]
        if sr <= x or x + (hb >> 4) <= sx or sb <= y or y + (hb & 15) <= sy:
            continue
        return j
    return 0xFF


class Oracle:
    def __init__(self, pb):
        self.pb = pb
        self.pending = None
        self.calls = self.hits = self.rebuilt = 0
        self.bad = []
        self.ret_sites = set()
        pb.hook_register(LEAF >> 16, LEAF & 0xFFFF, self.entry, None)

    def entry(self, _):
        m, sp = self.pb.memory, self.pb.register_file.SP
        i, k = m[sp + 6], m[sp + 7]
        start = 0 if k == 0 else m[ROWS + (k - 1) * 6] + 1
        self.pending = (sp, i, k, start, old_leaf(m, start, i))
        ret = m[sp] | (m[sp + 1] << 8)
        if ret not in self.ret_sites:
            self.ret_sites.add(ret)
            self.pb.hook_register(0, ret, self.leave, None)

    def leave(self, _):
        if self.pending is None or self.pb.register_file.SP != self.pending[0] + 2:
            return
        sp, i, k, start, want = self.pending
        self.pending = None
        r = self.pb.register_file.A
        got = 0xFF if r == 0xFF else self.pb.memory[ROWS + r * 6]
        self.calls += 1
        self.hits += got != 0xFF
        if got != want and len(self.bad) < 8:
            self.bad.append(f"i={i} k={k} start={start}: list {got}, live walk {want}")


ORACLES = []
_boot = ps.boot


def boot(*a, **kw):
    pb = _boot(*a, **kw)
    ORACLES.append(Oracle(pb))
    return pb


ps.boot = twm.boot = boot
_PyBoy = tbi.PyBoy


def pyboy(*a, **kw):
    pb = _PyBoy(*a, **kw)
    ORACLES.append(Oracle(pb))
    return pb


tbi.PyBoy = pyboy


def run_claw(cid, frames=300):
    import profile_calls
    pb, _, step = profile_calls.scenario_claw(cid)
    for _ in range(frames):
        step(pb)
        pb.tick()
    pb.stop(save=False)


def run_boss(stage, frames=480):
    pb, boss = tbi.enter_boss(stage, keep_open=True, clock=ps.BOSS_CLOCK)
    ps.put16(pb, ps.PLAYER + 9, 72)
    ps.put16(pb, ps.PLAYER + 11, 104)
    for f in range(frames):
        ps.keep_alive(pb)
        pb.memory[ps.PLAYER + 15] = 120         # i-frames: the fight goes on
        if f % 6 == 0:
            pb.button_press("a")
        elif f % 6 == 2:
            pb.button_release("a")
        pb.tick()
    pb.stop(save=False)


def main():
    # The heroes and arenas whose melee cuts: the others make no cut calls
    # (measured: Corvin, Picsean and the other max-Will arts 0). --all runs
    # every hero and every arena.
    full = "--all" in sys.argv
    heroes = range(5) if full else (0,)
    rings = range(5) if full else (0, 1, 4)
    arenas = range(9) if full else (3, 6, 7)
    cases = [(f"max-Will {ps.HEROES[c]}", ps.sc_maxwill(c)) for c in heroes]
    cases += [(f"claw ring {ps.HEROES[c]}", lambda c=c: run_claw(c)) for c in rings]
    cases += [(f"boss S{s + 1} Wolfkin A", lambda s=s: run_boss(s)) for s in arenas]
    total = bad = 0
    for name, fn in cases:
        n0 = len(ORACLES)
        fn()
        o = [x for x in ORACLES[n0:]]
        calls = sum(x.calls for x in o)
        hits = sum(x.hits for x in o)
        errs = [e for x in o for e in x.bad]
        total += calls
        bad += len(errs)
        print(f"[cut-oracle] {name:26s} calls {calls:6d}  candidates {hits:5d}"
              f"  {'OK' if not errs else 'MISMATCH'}", flush=True)
        for e in errs:
            print("    " + e)
    if bad or total < 3000:
        print(f"[cut-oracle] FAIL ({bad} mismatches, {total} calls)")
        return 1
    print(f"[cut-oracle] PASS {total} cut calls match the live walk")
    return 0


if __name__ == "__main__":
    sys.exit(main())
