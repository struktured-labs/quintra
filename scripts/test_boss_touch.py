#!/usr/bin/env python3
"""Touching a boss's body costs what the table says (#1828).

"The bosses' body damage should hit way harder" (Carmelo): a touch was half a
hit, cut again by DEF and the stage's share, and Rimeweaver, Bogheart and the
Sun Golem's torso had no touch at all. Five seconds held on Duskharrow cost
nothing.

audit_boss_touch.py's poses, on every boss's every part:
 - Normal, DEF 10, the two heroes with the smallest share of a hit: each touch
   costs at least the table (boss_touch.c): two hearts on every boss (#1997),
   the Kilnbacks half that. It throws the hero at least 8 px. Never twice inside the safety time.
 - Easy: exactly one heart, with 180 i-frames.
 - A ward blocks it all.
 - Moved clear for half a touch: a hero Briar's crown crawls over (#1997).
   Free, and moved clear: one at the Kiln King's open door, one still safe
   inside his brick.
 - The bosses drawn as sprites and the solid bodies do not hurt at the empty
   corners of their boxes.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with pyboy python scripts/test_boss_touch.py
"""
import io
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit_boss_touch as audit  # noqa: E402
from boss_touch_table import EASY, NORMAL, touch_cost, touch_iframes  # noqa: E402

# Parts that hurt only while they strike.
STRIKES = {(6, "fist"), (7, "head")}
# Half a touch: the Kilnbacks (#1828). The pack throws nobody. The Sun Golem's
# shut body costs the full price since #1997.
PACK, GOLEM_BODY = (2, "pack"), (6, "body")
GRAZES = {PACK}
# Briar's crown: half a touch crawled over, the whole one walked into (#1997).
CROWN = (1, "crown")
CORVIN, WOLFKIN = 2, 0
BOSSES_BEATEN = 11                    # in run_state_t


def ward(pb):
    from test_boss_identity import PL
    pb.memory[PL + 20] = 60


def held(t, frames=audit.FRAMES):
    stage, hero, easy, warded = t
    rows = audit.job((stage, hero, easy, ""), defs=(1 if easy else 10,),
                     before=ward if warded else None, frames=frames)
    return [(r[1], r[5], r[7], r[8], r[9]) for r in rows]


def corners(stage):
    """Hits taken standing at each empty corner of the body's box."""
    from test_boss_identity import EN, PL, addr, enter_boss, put16
    import capture_boss_gallery as gal
    pb, core = enter_boss(stage, keep_open=True, clock=777)
    m = pb.memory
    if stage in (3, 4, 6):
        g = addr("_reach_queue") + gal.SCRATCH_GOLEM_OFFSET
        x, y, w, h = (m[g + k] * 8 for k in (15, 16, 17, 18))
        # Feet box x+2..x+13, y+8..y+15, one px off the box, by its lower corners.
        # The Golem's feet: rows 6 and 7 fill columns 1 to 6.
        spots = [(x - 12, y + h - 8), (x + w - 4, y + h - 8)]
    else:
        x, y = m[core + 3], m[core + 7]
        spots = [(x - 12, y - 14), (x + 28, y - 14)]
    base = io.BytesIO()
    pb.save_state(base)
    got = []
    for sx, sy in spots:
        base.seek(0)
        pb.load_state(base)
        for i in range(32):
            e = EN + i * 28
            if e != core and m[e] in (1, 2):
                m[e] = m[e + 1] = 0
        m[PL + 1] = m[PL + 2] = 14
        for _ in range(3):
            m[PL + 15] = m[PL + 20] = 0
            put16(pb, PL + 9, sx)
            put16(pb, PL + 11, sy)
            pb.tick()
        got.append(14 - m[PL + 2])
    pb.stop(save=False)
    return got


def pilot_keeps_off():
    """The pilot's steps stop short of a shut body that moves, and at the edge
    of one that stays put: it is struck from there (test_pilot_boss_reach)."""
    from run_pyboy_checkpoints import (ACTION_A, ACTION_RIGHT, ACTION_LEFT,
                                       SHUT_BODY_STAB, SHUT_BODY_WALK,
                                       SOLID_BODY_STEP, off_shut_body)
    for kind, act, room in (("harkstone", 0, SHUT_BODY_WALK), ("body", 0, SHUT_BODY_WALK),
                            ("harkstone", ACTION_A, SHUT_BODY_STAB),
                            ("body", ACTION_A, SHUT_BODY_STAB),
                            ("solid", 0, SOLID_BODY_STEP)):
        box = {"kind": kind, "x0": 100, "x1": 160, "y0": 40, "y1": 100, "delay": 0}
        obs = {"x": 100 - 8 - room, "y": 60, "class_id": 0, "hazards": [box]}
        right, left = ACTION_RIGHT | act, ACTION_LEFT | act
        assert off_shut_body(obs, right) == act, f"{kind}: a step into it"
        assert off_shut_body({**obs, "x": obs["x"] - 1}, right) == right, f"{kind}: a step short"
        assert off_shut_body(obs, left) == left, f"{kind}: a step away"
        assert off_shut_body({**obs, "hazards": []}, right) == right, "open"


def free(stage, x, y, setup=None, safe=0):
    """A hero who does not walk, put at (x, y) from the body: (HP lost, px moved)."""
    from test_boss_identity import PL, addr, enter_boss, put16
    import test_kiln_king as kiln
    pb, core = enter_boss(stage, keep_open=True, clock=777, hero=WOLFKIN)
    m = pb.memory
    if stage == 2:
        kiln.fuse(pb, core, (16, 112))
        kiln.force(pb, kiln.KM_CRACKED, 0)
        bx, by = m[addr("_kiln_tx")] * 8, m[addr("_kiln_ty")] * 8
    else:
        for _ in range(60):                 # past the 48 armed ticks
            m[PL + 15] = 30
            m[addr("_br_bloom")] = 0
            pb.tick()
        bx, by = m[core + 3], m[core + 7]
    if setup is not None:
        m[addr("_kiln_door")] = setup
    m[PL + 15], m[PL + 20], m[PL + 2] = safe, 0, m[PL + 1]
    put16(pb, PL + 9, bx + x)
    put16(pb, PL + 11, by + y)
    pb.tick(4)
    got = m[PL + 1] - m[PL + 2], max(abs(m[PL + 9] - bx - x), abs(m[PL + 11] - by - y))
    pb.stop(save=False)
    return got


def walked_over():
    """A hero pays for walking in, not for being walked over; an open body is
    free, and nobody is left inside the Kiln King's brick."""
    for what, args, cost in (("Briar's crown over a still hero", (1, 8, 8), max(1, NORMAL[1] // 2)),   # #1997: a graze
                             ("the Kiln King's open door", (2, 24, 24, 1), 0),
                             ("a safe hero inside the Kiln King", (2, 24, 24, 0, 60), 0)):
        lost, moved = free(*args)
        print(f"  {what}: costs {lost}, moved {moved} px")
        assert lost == cost and moved >= 8, (what, lost, moved)


def descent(pb):
    """The descent's Briar: eleven Colossi in, her own price again."""
    from test_boss_identity import addr
    pb.memory[addr("_run_state") + BOSSES_BEATEN] = 10


def descent_briar():
    rows = audit.job((1, WOLFKIN, False, ""), defs=(10,), before=descent)
    print("  Briar in the descent:", [(r[1], r[5], r[7], r[8]) for r in rows])
    # The crown also grazes a hero it crawls over (#1997): half a touch at the
    # least, the whole one for walking in.
    assert all(r[5] and r[7] >= 1 and r[8] >= NORMAL[1] for r in rows), rows


def descent_golem():
    """Past the ninth Colossus his body is a full heart again."""
    from test_boss_identity import addr

    def down(pb):
        pb.memory[addr("_run_state") + BOSSES_BEATEN] = 15
    rows = [r for r in audit.job((6, WOLFKIN, False, ""), defs=(10,), before=down)
            if (6, r[1]) == GOLEM_BODY]
    print("  Sun Golem in the descent:", [(r[1], r[5], r[7], r[8]) for r in rows])
    assert rows and all(r[5] and r[7] >= NORMAL[6] for r in rows), rows


def main():
    pilot_keeps_off()
    walked_over()
    descent_briar()
    descent_golem()
    # #1997: one and a half hearts on the sweeping bodies (Harkstone, Briar, the
    # Kiln King), two on the rest, one on Easy; all above #1828's heart.
    assert set(EASY) == {2} and NORMAL == [3, 3, 3] + [4] * 7, (NORMAL, EASY)
    bad, struck = [], set()
    with ProcessPoolExecutor(4, max_tasks_per_child=1) as pool:
        runs = [(s, h, e, w) for s in range(10)
                for h, e, w in ((CORVIN, False, False), (WOLFKIN, False, False),
                                (CORVIN, True, False), (WOLFKIN, False, True))]
        for (s, h, e, w), f in [(t, pool.submit(held, t)) for t in runs]:
            seen = f.result()
            # A body that hurts only now and then can miss a 5 s window by a
            # frame (the Kiln King on Easy did, on a cart whose timing moved
            # by one). Look three times as long before calling it harmless.
            quiet = {r[0] for r in seen if not w and not r[1] and (s, r[0]) not in STRIKES}
            if quiet:
                longer = pool.submit(held, (s, h, e, w), audit.FRAMES * 3).result()
                seen = [b if b[0] in quiet else a for a, b in zip(seen, longer)]
            for part, hits, low, high, thrown in seen:
                frames = audit.FRAMES * (3 if part in quiet else 1)
                who = f"{audit.NAMES[s]} {part}, {audit.HEROES[h]}, {'Easy' if e else 'Normal'}"
                want = touch_cost(s, e)
                graze = (s, part) in GRAZES
                if w:
                    print(f"  {who}, warded: {hits} hits")
                    if hits:
                        bad.append(f"{who}: {hits} hits through the ward")
                    continue
                print(f"  {who}: {hits} touches in {frames // 60} s, {low}-{high} each (table {want}), "
                      f"thrown {thrown} px")
                if (s, part) in STRIKES:             # a strike comes in its own time
                    struck.add((s, part)) if hits else None
                if not hits:
                    if (s, part) not in STRIKES:
                        bad.append(f"{who}: never hurt")
                    continue
                if graze and high > max(1, want // 2):
                    bad.append(f"{who}: cost {high}, not half a touch")
                if low < (max(1, want // 2) if graze or (s, part) == CROWN else want):
                    bad.append(f"{who}: a touch cost {low}, table {want}")
                if e and high > want:
                    bad.append(f"{who}: a touch cost {high} on Easy, table {want}")
                if thrown < 8 and (s, part) not in (PACK, (2, "body")):
                    bad.append(f"{who}: thrown {thrown} px")
                if hits > frames // touch_iframes(e) + 1:
                    bad.append(f"{who}: {hits} touches in {frames} frames")
        for s, f in [(s, pool.submit(corners, s)) for s in (3, 4, 5, 6, 8)]:
            got = f.result()
            print(f"  {audit.NAMES[s]}: the empty corners cost {got}")
            if any(got):
                bad.append(f"{audit.NAMES[s]}: an empty corner hurt {got}")
        # Five seconds can pass between two strikes: twenty of other heroes'.
        for s, part in STRIKES - struck:
            if any(r[0] == part and r[1] for h in (1, 3, 4)
                   for r in pool.submit(held, (s, h, False, False), 1200).result()):
                struck.add((s, part))
    bad += [f"{audit.NAMES[s]}'s {part} never struck" for s, part in STRIKES - struck]
    assert not bad, "\n".join(bad)
    print("[boss-touch] PASS")


if __name__ == "__main__":
    main()
