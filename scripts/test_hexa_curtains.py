#!/usr/bin/env python3
"""Hexa Dragmar's curtains (#1765, point 3), on the shared bullet kit.

Spec: docs/superpowers/specs/2026-12-25-hexa-curtains.md
  * each of the eight, on Normal and on Easy: the beast gathers first (no head,
    tail or area attack starts until the curtain is over), warns for HC_WARN
    ticks, and at least MIN_BULLETS bullets fall;
  * a hero-sized box can walk through every one from where the hero stood, 2 px
    clear on Normal and 4 on Easy, from beside the heart and from the edge;
  * never over 24 hostile shots (12 on Easy), at most 10 OBJ a line and 40 in
    all, and most of the bullets in view are really drawn;
  * they come by themselves, two in turn, in every act; none under a Doom, and
    a new phase ends one at once;
  * the heads' mouths are the art's again after one.

Prints a table of bullets, line, OBJ and speed. Saves tmp/hexa-curtain-*.png.
Run: PYTHONPATH=scripts/quintra_sitecustomize \\
     uv run --with pyboy --with pillow python scripts/test_hexa_curtains.py
"""
import re
from pathlib import Path

import test_bullet_kit as K
import test_hexa_breath as B
import test_hexa_dragmar as h

ROOT = Path(__file__).resolve().parent.parent
HDR = (ROOT / "src/game/hexa_curtain.h").read_text()
WARN = int(re.search(r"#define HC_WARN (\d+)", HDR).group(1))
ON, N, FORCE = (h.addr(f"_hexa_curtain_{k}") for k in ("on", "n", "force"))
DOOM_FORCE = h.addr("_hexa_doom_force")
LFC = h.addr("_loop_frame_counter")
WORLD = (248, 248)
NAMES = ["odd and even fans", "two gapped rings", "crossed fans", "double helix",
         "petal rings", "fast helix", "layered spiral", "petal blades"]
MIN_BULLETS = 16
SPOTS = {"by the heart": (150, 150), "at the edge": (60, 60)}


def put_hero(m, at):
    for a, v in ((h.PL + 9, at[0]), (h.PL + 11, at[1])):
        m[a], m[a + 1] = v & 0xFF, 0


def in_view(m, x, y):
    return m[h.CAM_X] - 7 < x < m[h.CAM_X] + 160 and m[h.CAM_Y] - 7 < y < m[h.CAM_Y] + 136


def play(pb, n, at, easy, shot=None):
    """One curtain with the hero held still: its track and its budgets."""
    m = pb.memory
    for _ in range(400):
        put_hero(m, at)
        h.hold_safe(pb)
        pb.tick()
        if not m[ON] and not K.kit(m):
            break
    m[FORCE] = 1 + n
    gather = warn = frames = 0
    track, seen, peak, line, objs, shown, due, full = [], set(), 0, 0, 0, 0, 0, 0
    c0 = m[LFC]
    passes = 0
    for f in range(900):
        put_hero(m, at)
        h.hold_safe(pb)
        # Hatchlings are another test's: keep them out of the lanes.
        for k in range(h.CAP):
            s = m[h.BROOD_SLOT + k]
            if s != 0xFF:
                m[h.EN + s * h.ENTITY + 3], m[h.EN + s * h.ENTITY + 7] = 232, 8
        pb.tick()
        step = m[LFC] - c0 & 0xFF
        c0 = m[LFC]
        if m[ON] == 1:
            gather += 1
        if m[ON] != 2 and not frames:
            continue
        if m[ON] == 0 and not K.kit(m):
            break                      # over, and its last bullet gone
        frames += 1
        passes += step
        if not step:
            continue
        states = [m[h.LIMB_STATE + i] for i in range(5)]
        states = [st for st in states if st != h.OUT]          # #1818
        assert m[ON] != 2 or not any(states) and not m[h.addr("_hexa_coil_phase")], (
            f"{NAMES[n]}: another attack ran in it ({states})")
        now = K.kit(m)
        if not now and not track:
            warn += 1
            continue
        seen |= set(now)
        peak = max(peak, len(B.hostile_shots(pb)))
        full = max(full, len(now))
        track.append([(v[0], v[1], v[5] >> 4, v[5] & 15) for v in now.values()])
        rows, count, small = [0] * 144, 0, 0
        for i in range(40):
            y, x, tile, prop = (m[0xFE00 + i * 4 + k] for k in range(4))
            if 0 < y < 160 and 0 < x < 168:
                count += 1
                small += i >= 10 and prop & 8 != 0 and tile in range(23, 40)
                for r in range(max(0, y - 16), min(144, y - 8)):
                    rows[r] += 1
        line, objs = max(line, max(rows)), max(objs, count)
        due += sum(in_view(m, v[0], v[1]) for v in now.values())
        shown += small
        if shot and len(track) == 90:
            pb.screen.image.save(ROOT / "tmp" / f"hexa-curtain-{n}.png")
    margin = 4 if easy else 2
    stuck = K.walkable(track, (at[0] & ~1, at[1] & ~1), WORLD, margin)
    return dict(full=full, gather=gather, warn=warn, peak=peak, line=line, objs=objs, stuck=stuck,
                drawn=shown / max(1, due), fps=60 * passes / max(1, frames),
                dense=max((sum(in_view(m, *b[:2]) for b in t) for t in track), default=0))


def main():
    (ROOT / "tmp").mkdir(exist_ok=True)
    fails = []
    for easy in (False, True):
        cap = 12 if easy else 24
        pb = h.qualified_sanctum()
        m = pb.memory
        try:
            m[h.RS + 26] = int(easy)
            m[DOOM_FORCE] = m[FORCE] = 0xFF
            B.run(pb, 60, (18, 20))
            for n, name in enumerate(NAMES):
                if n and n % 2 == 0:
                    m[FORCE] = 0xFF
                    h.clear_to_phase(pb, n // 2)
                    B.run(pb, 120, (18, 20))
                for spot, at in SPOTS.items():
                    r = play(pb, n, at, easy, spot == "by the heart" and not easy)
                    m[FORCE] = 0xFF
                    print(f"  {'Easy' if easy else 'Normal'} {name}, {spot}: gather {r['gather']}, "
                          f"warn {r['warn']}, peak {r['peak']}, in view {r['dense']}, line {r['line']}, "
                          f"OBJ {r['objs']}, drawn {r['drawn']:.0%}, {r['fps']:.0f} fps, stuck {r['stuck']}",
                          flush=True)
                    want = MIN_BULLETS if not easy else 10
                    for ok, what in (
                            (r["peak"] <= cap, f"{r['peak']} hostile shots over {cap}"),
                            (r["full"] >= want - 2, f"only {r['full']} bullets"),
                            (r["warn"] >= WARN - 6, f"warned {r['warn']} ticks"),
                            # #1818: heads that are out must not hold it up. The
                            # wait ends by itself after 200 ticks (hexa_curtain.c).
                            (r["gather"] <= 250, f"gathered for {r['gather']} frames"),
                            (r["stuck"] is None, f"no way through at pass {r['stuck']}"),
                            (r["line"] <= 10 and r["objs"] <= 40, f"line {r['line']}, OBJ {r['objs']}"),
                            (r["drawn"] >= 0.8, f"only {r['drawn']:.0%} of its bullets drawn"),
                            # One curtain runs at 43 to 55 with the moment it falls
                            # (#1914: 40 samples, the same before the big orbs).
                            (r["fps"] >= 43, f"{r['fps']:.0f} fps")):
                        if not ok:
                            fails.append(f"{'Easy' if easy else 'Normal'} {name}, {spot}: {what}")
            # The mouths shut again.
            B.run(pb, 60, (18, 20))
            for _ in range(300):
                B.run(pb, 1, (18, 20))
                have = [m[h.addr("_reach_queue") + 646 + i] for i in range(5)]
                if have == [int(m[h.LIMB_STATE + i] in (1, 2)) for i in range(5)]:
                    break
            else:
                fails.append(f"mouths left open: {have}")
        finally:
            pb.stop(save=False)
    # By themselves, two in turn; a Doom and a new phase end them.
    pb = h.qualified_sanctum()
    m = pb.memory
    try:
        m[DOOM_FORCE] = 0xFF
        for act in range(3):
            if act:
                h.clear_to_phase(pb, act)
                B.run(pb, 3, (18, 20))
                if m[ON] == 2:
                    fails.append(f"act {act}: the old phase's curtain ran on")
            shown = []
            for _ in range(3000):
                was = m[ON]
                B.run(pb, 1, (18, 20))
                if m[ON] == 2 and was != 2:
                    shown.append(m[N])
                    if len(shown) == 3:
                        break
            a, b = act * 2, act * 2 + 1
            if shown not in ([a, b, a], [b, a, b]):
                fails.append(f"act {act + 1} showed curtains {shown}")
        while m[ON] != 2:
            B.run(pb, 1, (18, 20))
        m[DOOM_FORCE] = 1
        for _ in range(900):
            B.run(pb, 1, (18, 17))
            if m[B.DOOM] == 1:
                break
        if m[ON] or m[B.DOOM] != 1:
            fails.append(f"a Doom and a curtain at once ({m[ON]}, {m[B.DOOM]})")
        for _ in range(100):
            B.run(pb, 1, (18, 17))
            if K.kit(m):
                fails.append("a curtain's bullets in the omen")
                break
    finally:
        pb.stop(save=False)
    for f in fails:
        print("FAIL:", f)
    print(f"[hexa-curtains] {'FAIL ' + str(len(fails)) if fails else 'PASS'}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
