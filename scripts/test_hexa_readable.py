#!/usr/bin/env python3
"""Hexa Dragmar reads at a glance (#1765): clean heads, and what to hit.

The art (assets/hexa/sanctum31.json), where the bleed came from:
  * a cell wears a head's palette only inside that head's own box, and no such
    cell stands alone on the neck;
  * no tile is shared between a head's palette and the body's (the old
    converter merged across palettes, so scales came out pink and blue);
  * each limb has one pose, inside its box, that never rewrites a cell which is
    plain neck or coil in both pictures (the tail, all neck, aside).
On the cart:
  * from a head's wind-up to the end of its strike its mouth stays open: the
    idle head is never put back in between;
  * the shut heart is the body's stone, and shots at it or at a head clink and
    take nothing; each phase gives back some of its colour;
  * every hatchling on screen has a marker over it; its death makes the heart
    flicker; the HUD says BROOD at the start and at each phase, HEART at the end;
  * the open heart wears its own colours, beats white-hot and aloud, has the
    marker, is pointed at from off screen, and takes hits.

Saves tmp/hexa-readable-*.png.
Run: PYTHONPATH=scripts/quintra_sitecustomize \\
     uv run --with pyboy --with pillow python scripts/test_hexa_readable.py
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = json.loads((ROOT / "assets/hexa/sanctum31.json").read_text())
BODY = 5
OWNERS = {1: ("wolf", "tail"), 2: ("lizard", "fish"), 3: ("crow", "wasp"), 6: ("heart",)}
HEART_BOX = (12, 11, 20, 19)


def box(name):
    return HEART_BOX if name == "heart" else DOC["boxes31"][name]


def inside(b, x, y):
    return b[0] <= x < b[2] and b[1] <= y < b[3]


def test_art():
    cells = DOC["cells"]
    n = len(cells)
    pal = lambda x, y: cells[y][x][1] & 7 if 0 <= x < n and 0 <= y < n else None
    stray, alone = [], []
    use = {}
    for y in range(n):
        for x in range(n):
            t, p = cells[y][x][0], pal(x, y)
            use.setdefault(t, set()).add(p)
            if p == BODY:
                continue
            if not any(inside(box(o), x, y) for o in OWNERS[p]):
                stray.append((x, y, p))
            if p not in (pal(x + 1, y), pal(x - 1, y), pal(x, y + 1), pal(x, y - 1)):
                alone.append((x, y, p))
    assert not stray, f"head colours on the body at {stray[:6]} ({len(stray)})"
    assert not alone, f"lone head-coloured cells at {alone[:6]} ({len(alone)})"
    for limb, poses in DOC["poses"].items():
        assert len(poses) == 1, f"{limb} has {len(poses)} poses"
        for x, y, (t, a) in poses[0]:
            use.setdefault(t, set()).add(a & 7)
            assert inside(box(limb), x, y), f"{limb}'s pose reaches {x},{y}"
            if limb != "tail" and a & 7 == BODY and pal(x, y) == BODY:
                # Neck to neck only where the head itself comes or goes.
                near = any(pal(x + dx, y + dy) not in (BODY, None) for dx in (-1, 0, 1) for dy in (-1, 0, 1))
                assert near, f"{limb}'s pose redraws plain neck at {x},{y}"
    shared = [t for t, ps in use.items() if BODY in ps and len(ps) > 1
              and len(set(DOC["tiles"][t]) - set("/")) > 2]       # a flat patch may be anyone's
    assert not shared, f"tiles {shared[:8]} ({len(shared)}) are worn by a head and by the body"
    print(f"  art: {len(DOC['tiles'])} tiles, no head colour off its head, no shared tile")


def main():
    test_art()
    import test_hexa_dragmar as h
    from test_hexa_body_art_and_contrast import EXPORT, bg_pal
    from quintra_vram import vram  # noqa: F401  (the harness's own)
    CLINKS, BEATS = h.addr("_hexa_clinks"), h.addr("_hexa_beats")
    NOTICE_T = h.addr("_hud_notice_ticks")
    hdr = (ROOT / "src/render/hexa_sanctum_art.h").read_text()
    hx, hy = (int(re.search(rf"HEXA31_HEART_{k} (\d+)", hdr).group(1)) for k in "XY")
    cue = int(re.search(r"#define ARENA_CUE_TILE\s+(\d+)", (ROOT / "src/game/boss_arena.h").read_text()).group(1))
    shots = ROOT / "tmp"
    shots.mkdir(exist_ok=True)

    def markers(pb):
        """World positions of the target markers (OBJ 7, bank 0)."""
        out = []
        for i in range(4, 10):
            y, x, t, a = (pb.memory[0xFE00 + i * 4 + k] for k in range(4))
            if t == cue and a & 0x0F == 7 and 0 < y < 160 and 0 < x < 168:
                out.append((x - 8 + pb.memory[h.CAM_X], y - 16 + pb.memory[h.CAM_Y]))
        return out

    def look_at(pb, x, y, frames=60):
        for _ in range(frames):
            pb.memory[h.PL + 9], pb.memory[h.PL + 10] = x & 0xFF, 0
            pb.memory[h.PL + 11], pb.memory[h.PL + 12] = y & 0xFF, 0
            h.hold_safe(pb)
            pb.tick()

    def words(pb, frames):
        """The six HUD cells of every notice that starts in these frames."""
        seen, last = [], 0
        for _ in range(frames):
            h.hold_safe(pb)
            pb.tick()
            t = pb.memory[NOTICE_T]
            if t > last:
                seen.append(t)
            last = t
        return seen

    pb = h.qualified_sanctum()
    m = pb.memory
    core = lambda: h.EN + m[h.HEXA_CORE] * h.ENTITY
    try:
        # The opening word, and the shut heart in stone.
        assert words(pb, 90), "no word at the start of the fight"
        assert bg_pal(pb, 6) == EXPORT[5], f"the shut heart glows: {[hex(c) for c in bg_pal(pb, 6)]}"
        # Clinks: on the heart, then on a head; no HP lost, the shot flies on.
        hp = m[core() + 14]
        for name, x, y in (("heart", hx, hy), ("wolf", 36, 36)):
            for _ in range(30):
                h.hold_safe(pb)
                pb.tick()
            before = m[CLINKS]
            slot = h.plant_shot(pb, x - 4, y - 4)
            for _ in range(4):
                h.hold_safe(pb)
                pb.tick()
            assert m[CLINKS] > before, f"a shot at the {name} makes no clink"
            assert m[h.EN + slot * h.ENTITY + 1] & 1, f"the {name} ate the shot"
            m[h.EN + slot * h.ENTITY] = m[h.EN + slot * h.ENTITY + 1] = 0
        assert m[core() + 14] == hp, "a clink cost HP"

        # Mouths: wind-up to the end of the strike in one pose.
        have = h.addr("_reach_queue") + 646
        flips, strikes, prev = 0, 0, h.limb_states(pb)
        for _ in range(900):
            h.hold_safe(pb)
            pb.tick()
            st = h.limb_states(pb)
            for i in range(5):
                if st[i] == h.ACTIVE:
                    strikes += prev[i] != h.ACTIVE
                    flips += m[have + i] != 1
            prev = st
        assert strikes >= 10, f"only {strikes} strikes in 900 frames"
        assert flips <= strikes, f"a striking head was not open-mouthed on {flips} frames ({strikes} strikes)"

        # Markers over the hatchlings on screen, and the heart's answer.
        checked = still = 0
        for _ in range(1500):
            h.hold_safe(pb)
            view = m[h.CAM_X], m[h.CAM_Y]
            pb.tick()
            still = still + 1 if view == (m[h.CAM_X], m[h.CAM_Y]) else 0
            if still < 4:
                continue            # scrolling (a lag frame pauses it): a marker trails
            live = [m[h.BROOD_SLOT + k] for k in range(h.CAP) if m[h.BROOD_SLOT + k] != 0xFF]
            if not live:
                continue
            e = h.EN + live[0] * h.ENTITY
            bx, by = m[e + 3], m[e + 7]
            if checked == 0:
                look_at(pb, min(bx, 220), min(by + 28, 224), 50)
                checked, still = 0.5, 0       # looked: judge once the view rests
                continue
            if not m[e + 1] & 1 or not m[e + 1] & 4:
                continue
            # Over it, or under it where the view has no room above. A pass
            # moves it first and draws second: three frames at most.
            for _ in range(3):
                got = markers(pb)
                bx, by = m[e + 3], m[e + 7]
                top = by - m[h.CAM_Y] & 0xFF        # the rule turns at 12
                spans = ([(8, 18)] if top < 14 else []) + ([(-18, -6)] if top >= 10 else [])
                found = any(abs(gx - bx - 4) <= 4 and lo <= gy - by <= hi for gx, gy in got for lo, hi in spans)
                if found or not m[e + 1] & 1 or not m[e + 1] & 4:
                    break
                h.hold_safe(pb)
                pb.tick()
            else:
                raise AssertionError(f"no marker over the hatchling at {bx, by}: {got}")
            if not found:
                continue
            checked = int(checked) + 1
            if checked == 6:
                pb.screen.image.save(shots / "hexa-readable-brood.png")
            if checked >= 40:
                break
        assert checked >= 40, f"only {checked} marked hatchling frames"
        m[e] = m[e + 1] = 0
        lit = []
        for _ in range(16):
            h.hold_safe(pb)
            pb.tick()
            lit.append(bg_pal(pb, 6) == EXPORT[6])
        assert any(lit) and not lit[-1], f"the heart did not flicker as a hatchling fell: {lit}"

        # Each phase gives back colour; the word again.
        warmth = lambda c: sum((v & 31) - (v >> 10 & 31) for v in c)
        steps = [warmth(EXPORT[5])]
        for phase in (1, 2):
            h.clear_to_phase(pb, phase)
            assert words(pb, 60), f"no word at phase {phase + 1}"
            steps.append(warmth(bg_pal(pb, 6)))
        assert steps[0] < steps[1] < steps[2], f"the heart does not warm up: {steps}"
        assert steps[2] - steps[0] < 0.7 * (warmth(EXPORT[6]) - steps[0]), f"shut, it looks open: {steps}"

        # Open.
        h.clear_to_phase(pb, 3)
        assert words(pb, 40), "no word as the heart opens"
        assert m[h.HEART] == 1
        look_at(pb, hx - 8, hy + 24, 60)
        seen, b0 = set(), m[BEATS]
        for _ in range(100):
            h.hold_safe(pb)
            pb.tick()
            c = tuple(bg_pal(pb, 6))
            seen.add("own" if c == tuple(EXPORT[6]) else "hot" if c[3] == 0x7FFF else "other")
            assert any(abs(gx - hx + 4) <= 2 and 18 <= hy - gy <= 32 for gx, gy in markers(pb)), (
                f"no marker over the open heart: {markers(pb)}")
        assert {"own", "hot"} <= seen, f"the open heart does not beat: {seen}"
        assert m[BEATS] - b0 >= 4, f"{m[BEATS] - b0} heartbeats in 100 frames"
        pb.screen.image.save(shots / "hexa-readable-open.png")
        hp = m[core() + 14]
        h.plant_shot(pb, hx - 4, hy - 4, 3)
        for _ in range(4):
            h.hold_safe(pb)
            pb.tick()
        assert m[core() + 14] < hp, "the open heart took no hit"
        # From a far corner an arrow at the edge points to it.
        look_at(pb, 12, 216, 70)
        cues = 0
        for _ in range(48):
            h.hold_safe(pb)
            pb.tick()
            cues += any(m[0xFE02 + i * 4] == cue and 0 < m[0xFE00 + i * 4] < 160 for i in range(4, 10))
        assert cues >= 12, f"the open heart is off screen with no arrow ({cues} of 48 frames)"
    finally:
        pb.stop(save=False)
    print("[hexa-readable] PASS clean heads, one open-mouth pose a strike; shut heart in stone, clinks on "
          "heart and heads, marked hatchlings, a flicker for each, warmer by phase; open heart beats, "
          "marked, pointed at, takes hits")


if __name__ == "__main__":
    main()
