#!/usr/bin/env python3
"""Hexa Dragmar's big orbs and her busier tail (#1914).

A minute of each phase, on Normal and Easy, the hero walking a loop round the
sanctum and never hurt:
  * the heads throw 16x16 orbs, in every phase, and only from a head in view
    or a few pixels outside it;
  * the tail's band sweeps in every phase, from the first on;
  * nothing hides: no shot in view goes undrawn for more than HIDDEN frames, at
    most 10 sprites share a line, and the shot caps hold (24, Easy 12).

Saves tmp/hexa-big-*.png.
  PYTHONPATH=scripts/quintra_sitecustomize \\
      uv run --with pyboy --with pillow python scripts/test_hexa_big_shots.py
"""
from collections import Counter
from pathlib import Path

import test_hexa_breath as B
import test_hexa_dragmar as h

ROOT = Path(__file__).resolve().parent.parent
FRAMES = 3600
HIDDEN = 12
KIT, ORB = 0xD1, 6
PATH = [(60, 60), (180, 60), (190, 120), (180, 190), (60, 190), (50, 120)]
AREA, COIL = h.addr("_hexa_area_kind"), h.addr("_hexa_coil_phase")
MIN_ORBS = {False: (5, 3, 2), True: (4, 3, 1)}     # a minute, by phase
MIN_BANDS = {False: (1, 2, 1), True: (1, 2, 1)}


def play(easy):
    pb = h.qualified_sanctum()
    m, fails = pb.memory, []
    m[h.RS + 26] = int(easy)
    m[h.addr("_hexa_doom_force")] = 0xFF
    x, y, at = 150.0, 150.0, 0
    for phase in range(3):
        if phase:
            h.clear_to_phase(pb, phase)
        orbs = bands = line = peak = saved = 0
        was, live, hidden, worst = 0, set(), Counter(), 0
        for _ in range(FRAMES):
            dx, dy = PATH[at][0] - x, PATH[at][1] - y
            if abs(dx) < 3 and abs(dy) < 3:
                at = (at + 1) % len(PATH)
            x += max(-1.2, min(1.2, dx))
            y += max(-1.2, min(1.2, dy))
            for a, v in ((h.PL + 9, int(x)), (h.PL + 11, int(y))):
                m[a], m[a + 1] = v & 255, 0
            h.hold_safe(pb)
            cx, cy = m[h.CAM_X], m[h.CAM_Y]
            pb.tick()
            objs = [(m[0xFE01 + i * 4] - 8, m[0xFE00 + i * 4] - 16) for i in range(40)
                    if 0 < m[0xFE00 + i * 4] < 160]
            line = max(line, max(sum(oy <= r < oy + 8 for _, oy in objs) for r in range(0, 144, 4)))
            peak = max(peak, len(B.hostile_shots(pb)))
            orb_now = set()
            for i in range(32):
                e = h.EN + i * h.ENTITY
                if not (m[e] == 1 and m[e + 1] & 1 and not m[e + 1] & 0x10):
                    hidden.pop(i, None)
                    continue
                sx, sy = m[e + 3] - cx, m[e + 7] - cy
                size = 16 if m[e + 25] == 0xEE else 8
                if m[e + 23] == KIT and m[e + 15] == ORB:
                    orb_now.add(i)
                    if i not in live:
                        orbs += 1
                        if not (-40 <= sx <= 184 and -40 <= sy <= 160):
                            fails.append(f"phase {phase + 1}: an orb from out of view ({sx}, {sy})")
                    elif not saved and 30 < sx < 110 and 20 < sy < 100:
                        pb.screen.image.save(ROOT / "tmp" / f"hexa-big-{'easy' if easy else 'normal'}-{phase + 1}.png")
                        saved = 1
                if not (4 <= sx <= 156 - size and 4 <= sy <= 128 - size) or any(
                        -6 <= ox - sx <= size + 4 and -8 <= oy - sy <= size + 2 for ox, oy in objs):
                    hidden[i] = 0
                else:
                    hidden[i] += 1
                    worst = max(worst, hidden[i])
            live = orb_now
            c = m[COIL]
            bands += c == 1 and was != 1 and m[AREA] == 2
            was = c
        name = f"{'Easy' if easy else 'Normal'} phase {phase + 1}"
        print(f"  {name}: {orbs} orbs, {bands} tail sweeps, at most {peak} shots, "
              f"{line} sprites a line, a shot hidden {worst} frames", flush=True)
        for ok, what in ((orbs >= MIN_ORBS[easy][phase], f"{orbs} orbs"),
                         (bands >= MIN_BANDS[easy][phase], f"{bands} tail sweeps"),
                         (peak <= (12 if easy else 24), f"{peak} shots"),
                         (line <= 10, f"{line} sprites on a line"),
                         (worst <= HIDDEN, f"a shot hidden for {worst} frames")):
            if not ok:
                fails.append(f"{name}: {what}")
    pb.stop(save=False)
    return fails


def main():
    (ROOT / "tmp").mkdir(exist_ok=True)
    fails = play(False) + play(True)
    for f in fails:
        print("FAIL:", f)
    assert not fails, f"{len(fails)} failures"
    print("[hexa-big-shots] PASS")


if __name__ == "__main__":
    main()
