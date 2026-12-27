#!/usr/bin/env python3
"""What touching each boss costs (#1828).

Holds a hero on every part of every boss for five seconds, with the boss's
shots, floor patches and helpers taken away, and counts the hits and the
half-hearts. One line a part: the cost of each hit and the hits in 5 s, per
hero and DEF, on Normal and Easy.

  uv run --with pyboy python scripts/audit_boss_touch.py [--out x.csv] [--jobs 8]
"""
import argparse
import csv
import io
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parent.parent
HEROES = ("wolfkin", "sauran", "corvin", "picsean", "vespine")
NAMES = ("Harkstone", "Briar Crown", "Kiln King", "Rimeweaver", "Bogheart", "Duskharrow",
         "Sun Golem", "Blood Hydra", "The Unnamer", "Hexa Dragmar")
DEFS = (1, 3, 5, 10)
FRAMES = 300
KEYS = ("up", "right")


def setup(stage, hero, easy):
    from test_boss_identity import EN, RS, addr, enter_boss
    import test_hexa_dragmar as th
    import test_kiln_king as kiln
    parts = [None]
    if stage == 9:
        pb = th.qualified_sanctum()
        pb.memory[addr("_player")] = hero
        pb.memory[RS + 26] = int(easy)
        core = EN + pb.memory[addr("_hexa_core_entity")] * 28
    else:
        pb, core = enter_boss(stage, keep_open=True, clock=777, easy=easy, hero=hero)
    if stage == 2:
        parts = ["pack", "body"]
    return pb, core, parts, kiln


def poses(stage, pb, core, part, A):
    """(x, y, key) to hold the hero at this frame, touching `part`."""
    m = pb.memory
    g = A("_reach_queue") + SCRATCH
    box = [m[g + k] for k in (15, 16, 17, 18)]
    under = (box[0] * 8 + box[2] * 4 - 8, (box[1] + box[3]) * 8 - 8, "up")
    ex, ey = m[core + 3], m[core + 7]
    if stage in (0, 3, 4):
        return under
    if stage == 1:
        if part == "crown":
            return ex - 9, ey + 3, "right"      # walking in: crawled over is free
        t = A("_serpent_tail_x")
        n = m[A("_serpent_tail_count")]
        k = 4
        return m[t + k] + 4 - 11 & 0xFF, m[A("_serpent_tail_y") + k] + 4 - 12 & 0xFF, "right"
    if stage == 2:
        if part == "pack":
            # A still hero is walked over for free (#1823): press down into it.
            return m[A("_cinder_pack_x")], (m[A("_cinder_pack_y")] - 2) & 0xFF, "down"
        return m[A("_kiln_tx")] * 8 + 24, m[A("_kiln_ty")] * 8 + 12, None
    if stage == 6 and part == "body":
        return under
    if stage == 6:
        return m[g], max(0, m[g + 1] - m[g + 2]), None
    if stage == 7 and part == "body":
        return under
    if stage == 7:
        return m[g], m[g + 1], None
    if stage == 9:
        return HEXA[part][0], HEXA[part][1], None
    return ex + 4, ey + 4, None            # Duskharrow, The Unnamer: the core


SCRATCH = None
HEXA = {}


def hexa_points():
    """Where the hero stands on the heart and on the first head."""
    art = (Path(__file__).resolve().parent.parent / "src/render/hexa_sanctum_art.h").read_text()

    def num(name):
        return [int(v) for v in re.search(rf"{name}\s+(.*)", art).group(1).strip("{} ").split(",")]
    x, y = num("HEXA31_LIMB_X"), num("HEXA31_LIMB_Y")
    return {"heart": (num("HEXA31_HEART_X")[0] - 8, num("HEXA31_HEART_Y")[0] - 12),
            "head": (x[0] - 8, y[0] - 12)}


PARTS = {0: ("body",), 1: ("body", "crown"), 2: ("pack", "body"), 3: ("body",), 4: ("body",),
         5: ("body",), 6: ("body", "fist"), 7: ("body", "head"), 8: ("body",), 9: ("heart", "head")}


def job(t, defs=DEFS, before=None, frames=FRAMES):
    """``before(pb)`` runs ahead of every frame (test_boss_touch.py's ward)."""
    stage, hero, easy, rom = t
    if rom:
        os.environ["QUINTRA_TEST_ROM"] = rom
    global SCRATCH, HEXA
    import capture_boss_gallery as gal
    from test_boss_identity import EN, PL, addr, put16
    SCRATCH = gal.SCRATCH_GOLEM_OFFSET
    HEXA = hexa_points()
    pb, core, _, kiln = setup(stage, hero, easy)
    m = pb.memory
    floor = addr("_bf_kind")
    live = addr("_boss_floor_live")
    quiet = addr("_fight_soak_quiet")          # set by a hit cut to nothing
    # A cartridge with the touch table says itself which hits are touches; on
    # an older one a stray shot's hit counts too.
    touches = []
    noi = Path(rom or ROOT / "rom/working/quintra.gbc").with_suffix(".noi").read_text()
    found = re.search(r"^DEF _boss_touch_cost 0x([0-9A-Fa-f]+)", noi, re.M)
    entry = int(found[1], 16) if found else 0
    if entry:
        pb.hook_register(entry >> 16, entry & 0xFFFF, lambda _: touches.append(1), None)
    if stage == 1:
        for _ in range(900):               # the hedge grows out
            m[PL + 15], m[PL + 2] = 60, m[PL + 1]
            pb.tick()
            if m[addr("_serpent_tail_visible")] >= 8:
                break
    rows = []
    for part in PARTS[stage]:
        if stage == 2 and part == "body":
            kiln.fuse(pb, core, (16, 112))
        base = io.BytesIO()
        pb.save_state(base)
        for defense in defs:
            base.seek(0)
            pb.load_state(base)
            hits, costs, last, held, throws, start = 0, [], 0, None, [], None
            for f in range(frames):
                for i in range(32):
                    e = EN + i * 28
                    if m[e] == 1 or (m[e] == 2 and e != core and stage != 9):
                        m[e] = m[e + 1] = 0
                if m[live]:
                    for k in range(4):
                        m[floor + k] = 0
                if m[core] == 2 and m[core + 23]:
                    m[core + 14] = m[core + 23]
                m[PL + DEF] = defense
                m[PL + 2] = hp = m[PL + 1]
                x, y, key = poses(stage, pb, core, part, addr)
                if start is None or f - last > 25 or not hits:
                    put16(pb, PL + 9, x)
                    put16(pb, PL + 11, y)
                    if key:
                        pb.button_press(key)
                if before:
                    before(pb)
                was = m[PL + 15]
                touches.clear()
                at = m[PL + 9], m[PL + 11]
                pb.tick()
                # Safety time without a hit (a body that just landed) is no touch.
                # The Kilnbacks' half heart does not ask the table.
                if m[PL + 15] > was + 5 and (touches if entry and part != "pack"
                                             else m[PL + 2] < hp or m[quiet]):
                    hits += 1
                    start, last = at, f
                    costs.append(hp - m[PL + 2])
                    for k in KEYS:
                        pb.button_release(k)
                    pb.tick(6)
                    throws.append(max(abs(m[PL + 9] - at[0]), abs(m[PL + 11] - at[1])))
            for k in KEYS:
                pb.button_release(k)
            rows.append([NAMES[stage], part, HEROES[hero], "Easy" if easy else "Normal", defense,
                         hits, sum(costs), min(costs, default=0), max(costs, default=0),
                         min(throws, default=0)])
    pb.stop(save=False)
    return rows


DEF = 6


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="tmp/boss-touch.csv")
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--rom", default="")
    ap.add_argument("--stages", type=int, nargs="*", default=list(range(10)))
    ap.add_argument("--heroes", type=int, nargs="*", default=list(range(5)))
    a = ap.parse_args()
    tasks = [(s, h, e, a.rom) for s in a.stages for h in a.heroes for e in (False, True)]
    with open(a.out, "w") as f, ProcessPoolExecutor(a.jobs, max_tasks_per_child=1) as p:
        w = csv.writer(f)
        w.writerow("boss part hero mode def hits lost min max throw".split())
        for t, r in [(t, p.submit(job, t)) for t in tasks]:
            try:
                w.writerows(r.result())
            except Exception as e:           # a missing row is reported, not hidden
                print("NO ROW", t, repr(e)[:200])
            f.flush()


if __name__ == "__main__":
    main()
