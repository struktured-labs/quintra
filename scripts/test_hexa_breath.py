#!/usr/bin/env python3
"""Hexa Dragmar's Doom Strike, the Six-fold Breath (#1586).

Spec: docs/superpowers/specs/2026-12-24-hexa-sixfold-breath.md
  * the omen: hatchlings go back into their heads (still owed); no shot, no
    contact and no area attack; every mouth opens; the coil's open loop is calm
    on the real screen (BG palette 4) while the beast glows (palette 5);
  * the loop spares the hero; outside it they drop to one heart, a hero on one
    heart falls, and Easy never kills;
  * the spotlit head takes hits, and felled it shuts its lane: the ground from
    the loop out past that head is safe, and nowhere else (test_hexa_heads.py
    has the open head's look, and the heads that are out);
  * the slowest hero can walk to the loop from every corner;
  * map and palettes are the sanctum's own again after a strike, a strike with
    a shut lane, and a Pack visit in the omen; a kill in the omen ends it;
  * it comes by itself in the second and third phases and with the heart open,
    never in the first, and in Boss Rush too;
  * the pilot sees it (obs["doom"]) and walks in.

Saves tmp/hexa-breath-*.png.
Run: PYTHONPATH=scripts/quintra_sitecustomize \\
     uv run --with pyboy --with pillow python scripts/test_hexa_breath.py
"""
import re
from pathlib import Path

import test_hexa_dragmar as h
import test_pilot_doom as pilot
from quintra_vram import vram
from test_hexa_body_art_and_contrast import EXPORT, MAP_ATTR, bg_pal

ROOT = Path(__file__).resolve().parent.parent
HDR = (ROOT / "src/game/hexa_doom.h").read_text()
ART = (ROOT / "src/render/hexa_sanctum_art.h").read_text()


def const(name):
    return int(re.search(rf"#define {name} (\d+)", HDR).group(1))


def limbs(axis):
    return [int(v) for v in re.search(rf"HEXA31_LIMB_{axis} \{{([^}}]*)\}}", ART).group(1).split(",")]


X0, Y0, SIDE, OMEN = const("HD_X0"), const("HD_Y0"), const("HD_SIDE"), const("HD_OMEN")
HEAD_X, HEAD_Y = limbs("X"), limbs("Y")
FORCE, LANE = h.addr("_hexa_doom_force"), h.addr("_hexa_lane_hp")
COIL = h.addr("_hexa_coil_phase")
CURTAIN = h.addr("_hexa_curtain_force")
DOOM = h.addr("_reach_queue") + 614
HP, IFRAMES, EASY = h.PL + 2, h.PL + 15, h.RS + 26
N = 31
IN_LOOP, OUTSIDE = (18, 17), (22, 26)
SLOWEST = 0.8


def hero_at(pb, cell):
    """Feet on a cell (boss_doom.c hero_tx / hero_ty)."""
    for at, v in ((h.PL + 9, cell[0] * 8 - 4), (h.PL + 11, cell[1] * 8 - 8)):
        pb.memory[at], pb.memory[at + 1] = v & 0xFF, 0


def hostile_shots(pb):
    """The boss's shots: not the hero's, nor the Doom omen's harassment
    (#2083, ai_data[5] == DOOM_HARASS_TAG; test_doom_harass.py judges it)."""
    return [i for i in range(32) if pb.memory[h.EN + i * h.ENTITY] == 1
            and pb.memory[h.EN + i * h.ENTITY + 1] & 1
            and not pb.memory[h.EN + i * h.ENTITY + 1] & PLAYER_SHOT
            and pb.memory[h.EN + i * h.ENTITY + 22] != HARASS_TAG]


HARASS_TAG = int(re.search(r"#define DOOM_HARASS_TAG\s+(0x[0-9A-Fa-f]+)",
                           (ROOT / "src/game/boss_doom_harass.h").read_text()).group(1), 16)


def player_flag():
    m = re.search(r"#define EF_PLAYER_PROJ\s+(0x[0-9A-Fa-f]+|\d+)", (ROOT / "src/game/entity.h").read_text())
    return int(m.group(1), 0)


PLAYER_SHOT = player_flag()


def run(pb, n, cell=None, hp=None):
    for _ in range(n):
        if cell:
            hero_at(pb, cell)
        if hp is None:
            h.hold_safe(pb)
        pb.tick()


def clear_harassment(pb):
    for i in range(32):
        e = h.EN + i * h.ENTITY
        if pb.memory[e] == 1 and pb.memory[e + 22] == HARASS_TAG:
            pb.memory[e] = pb.memory[e + 1] = 0


def begin(pb, cell=IN_LOOP):
    """Force one; it waits for an area attack to burn out."""
    pb.memory[CURTAIN] = 0xFF               # a curtain would end first (#1765)
    pb.memory[FORCE] = 1
    for _ in range(900):
        if pb.memory[DOOM] == 1:
            return
        run(pb, 1, cell)
    raise AssertionError("the Breath never began")


def strike(pb, cell, hp):
    """Hold a cell with `hp` to the strike; the HP it leaves. The omen's
    harassment (#2083) is cleared: this measures the strike alone."""
    for _ in range(900):
        if pb.memory[DOOM] != 1:
            break
        clear_harassment(pb)
        hero_at(pb, cell)
        pb.memory[HP], pb.memory[IFRAMES] = hp, 0
        pb.tick()
    else:
        raise AssertionError("the omen never struck")
    return pb.memory[HP]


def attrs(pb):
    return vram(pb, 1, 0x9800, 0x9C00)


def sanctum_restored(pb, what, heads=True):
    """Once the recovery is over and every head idles, the map is the art's."""
    pb.memory[FORCE] = 0xFF
    for _ in range(400):
        run(pb, 1, OUTSIDE)
        if not pb.memory[DOOM]:
            break
    assert not pb.memory[DOOM], f"{what}: the recovery never ended"
    for _ in range(600):
        run(pb, 1, OUTSIDE)
        if pb.memory[COIL] == 0:
            a = attrs(pb)
            boxes = [(HEAD_X[i] // 8, HEAD_Y[i] // 8) for i in range(6)]
            bad = [(x, y) for y in range(N) for x in range(N)
                   if a[y * 32 + x] != MAP_ATTR[y * N + x]
                   and not any(abs(x - bx) < 6 and abs(y - by) < 6 for bx, by in boxes)]
            if not bad and bg_pal(pb, 5) == EXPORT[5]:
                break
    else:
        raise AssertionError(f"{what}: {len(bad)} cells stay wrong {bad[:6]}, floor {bg_pal(pb, 5)}")
    calm = [i for i in range(N * N) if attrs(pb)[(i // N) * 32 + i % N] & 7 == 4]
    assert not calm, f"{what}: {len(calm)} cells still on palette 4"


def reach():
    """Corner to loop, both axes at once, at the slowest hero's pace."""
    worst = max(max(X0 - 1, N - 2 - (X0 + SIDE - 1)), max(Y0 - 1, N - 2 - (Y0 + SIDE - 1))) * 8
    assert worst <= OMEN * SLOWEST * 0.75, f"the loop is {worst} px away"
    return worst


def walk_in(pb):
    """The live hero walks in from the far corner on the pad alone."""
    begin(pb, (1, 1))
    pb.button_press("right"); pb.button_press("down")
    for f in range(400):
        h.hold_safe(pb)
        pb.tick()
        if pb.memory[DOOM] != 1:
            raise AssertionError("the hero never reached the loop")
        x = (pb.memory[h.PL + 9] + 8 & 0xFF) >> 3
        y = (pb.memory[h.PL + 11] + 12 & 0xFF) >> 3
        if x >= X0 + 1 and y >= Y0 + 1:
            pb.button_release("right"); pb.button_release("down")
            return f
    raise AssertionError("no strike and no arrival")


def main():
    shots = ROOT / "tmp"
    shots.mkdir(exist_ok=True)
    px = reach()
    pb = h.qualified_sanctum()
    m = pb.memory
    try:
        run(pb, 1000, OUTSIDE)
        assert m[DOOM] == 0 and m[h.PHASE] == 0, "a Breath in the first phase"
        m[FORCE] = 0xFF
        h.clear_to_phase(pb, 1)
        run(pb, 260, OUTSIDE)
        # 1. The omen holds everything else and shows the ground.
        owed = m[h.OWED]
        begin(pb, OUTSIDE)
        run(pb, 40, OUTSIDE)
        assert m[h.OWED] == owed == m[h.UNSPAWNED], (
            f"hatchlings: owed {owed} -> {m[h.OWED]}, {m[h.UNSPAWNED]} in the heads")
        a = attrs(pb)
        loop = [(x, y) for y in range(Y0, Y0 + SIDE) for x in range(X0, X0 + SIDE)]
        for x, y in loop:
            # The shut heart is on the body's palette while a head is open (#1818).
            want = 5 if MAP_ATTR[y * N + x] & 7 == 6 else 4
            assert a[y * 32 + x] & 7 == want, f"loop cell {x},{y} on palette {a[y * 32 + x] & 7}"
        out = sum(1 for y in range(N) for x in range(N) if a[y * 32 + x] & 7 == 4 and (x, y) not in loop)
        assert not out, f"{out} calm cells outside the loop"
        calm, floor = bg_pal(pb, 4), bg_pal(pb, 5)
        assert calm[1] >> 10 > calm[1] & 31, f"the loop is not cool: {calm}"
        assert floor[1] & 31 > floor[1] >> 10, f"the beast is not hot: {floor}"
        run(pb, 1, OUTSIDE)
        pb.screen.image.save(shots / "hexa-breath-out.png")
        mouths = 0
        for _ in range(60):
            run(pb, 1, IN_LOOP)
            assert not hostile_shots(pb), "a shot in the omen"
            assert m[COIL] == 0, "an area attack in the omen"
            # One head is out by the second act; the open one is hexa_open.c's.
            mouths = max(mouths, sum(m[h.addr("_reach_queue") + 646 + i] for i in range(6))
                         + (m[h.HEAD_OPEN] < 5) + sum(s == h.OUT for s in h.limb_states(pb)))
        assert mouths == 6, f"only {mouths} of 6 mouths open or out"
        pb.screen.image.save(shots / "hexa-breath-loop.png")
        # 2. The loop spares; the map and colours come back.
        assert strike(pb, IN_LOOP, 5) == 5, f"struck in the loop: {m[HP]}"
        sanctum_restored(pb, "a spared strike")
        # 3. In the open, on a head's own doorstep: one heart. No contact
        # damage on top.
        begin(pb, OUTSIDE)
        assert strike(pb, OUTSIDE, 8) == 2, f"in the open: hp {m[HP]}, want 2"
        sanctum_restored(pb, "a landed strike")
        m[EASY] = 1
        begin(pb, OUTSIDE)
        got = strike(pb, OUTSIDE, 1)
        assert got == 1, f"Easy: hp 1 -> {got}"
        m[EASY] = 0
        sanctum_restored(pb, "an Easy strike")
        # 4. Fell the spotlit head: its side is safe, the others are not.
        for i, there, elsewhere in ((0, (5, 8), (26, 20)), (3, (24, 20), (4, 6))):
            begin(pb, there)
            assert m[h.SPOT] == i, f"spotlight on {m[h.SPOT]}, the hero stands by {i}"
            hp0 = m[LANE]
            hits = 0
            while m[LANE] and hits < 20:
                h.plant_shot(pb, HEAD_X[i] - 4, HEAD_Y[i] - 4, 3)
                run(pb, 3, there)
                hits += 1
            assert 2 <= hits <= 5, f"head {i} ({hp0} HP) fell to {hits} shots"
            run(pb, 30, there)
            if i == 0:
                pb.screen.image.save(shots / "hexa-breath-shut.png")
            tx, ty, w, hh = (m[DOOM + 4 + k] for k in range(4))
            assert tx <= HEAD_X[i] // 8 < tx + w and ty <= HEAD_Y[i] // 8 < ty + hh
            assert tx <= X0 and ty <= Y0 and tx + w >= X0 + SIDE and ty + hh >= Y0 + SIDE
            if i == 0:
                assert strike(pb, there, 5) == 5, "struck beside the shut lane"
            else:
                assert strike(pb, elsewhere, 5) == 2, "safe far from the shut lane"
            sanctum_restored(pb, f"lane {i} shut")
        # 5. The Pack in the omen: the calm and the glow are drawn again.
        begin(pb, IN_LOOP)
        run(pb, 30, IN_LOOP)
        for _ in range(2):
            pb.button("start", 4)
            for _ in range(90):
                pb.tick()
        run(pb, 40, IN_LOOP)
        assert m[DOOM] == 1, "the Pack ended the omen"
        a = attrs(pb)
        assert a[(Y0 + 1) * 32 + X0 + 1] & 7 == 4 and bg_pal(pb, 5) != EXPORT[5], "no omen after the Pack"
        assert bg_pal(pb, 4)[1] >> 10 > bg_pal(pb, 4)[1] & 31, "the loop is not cool after the Pack"
        strike(pb, IN_LOOP, 5)
        sanctum_restored(pb, "a Pack visit")
        # 6. The slowest walk, on the pad.
        frames = walk_in(pb)
        strike(pb, IN_LOOP, 5)
        sanctum_restored(pb, "the walk")
        # 7. By itself in the third phase and with the heart open.
        # Curtains fall between, and must not starve it.
        m[FORCE] = m[CURTAIN] = 0
        came = []
        for phase in (2, 3):
            h.clear_to_phase(pb, phase)
            for f in range(2600):
                run(pb, 1, OUTSIDE)
                if m[DOOM] == 1:
                    came.append(f)
                    break
            else:
                raise AssertionError(f"no Breath in act {phase + 1}")
            if phase == 2:
                strike(pb, IN_LOOP, 5)
                for _ in range(200):
                    run(pb, 1, OUTSIDE)
        # 8. The heart dies in the omen: it ends at once.
        core = h.EN + m[h.HEXA_CORE] * h.ENTITY
        m[core + 14] = 1
        hx, hy = (int(re.search(rf"HEXA31_HEART_{k} (\d+)", ART).group(1)) for k in "XY")
        h.plant_shot(pb, hx - 4, hy - 4)
        run(pb, 6, OUTSIDE)
        assert m[h.addr("_hexa_fall_t")], "the heart did not die"
        assert m[DOOM] == 0, "the omen outlived the heart"
        run(pb, 10, OUTSIDE)
        assert bg_pal(pb, 5) == EXPORT[5], f"the glow outlived the heart: {bg_pal(pb, 5)}"
    finally:
        pb.stop(save=False)
    # 9. Normal kills a hero on one heart; Boss Rush has it; the pilot walks in.
    pb = h.qualified_sanctum()
    m = pb.memory
    try:
        m[h.addr("_rush_state")] = 1
        m[FORCE] = 0xFF
        h.clear_to_phase(pb, 1)
        run(pb, 60, OUTSIDE)
        begin(pb, OUTSIDE)
        env, pad = pilot.env_for(pb), pilot.Pad(pb)
        doom = env.observe()["doom"]
        assert doom and doom["rects"] == [(X0, Y0, SIDE, SIDE)], f"the pilot sees {doom}"
        hero_at(pb, (22, 24))
        hp, feet, rects = pilot.run_omen(env, pad, True, lambda *_: None)
        assert pilot.depth_of(feet, rects) >= 0 and hp == 10, f"the pilot stood on {feet}, hp {hp}"
        for _ in range(120):
            run(pb, 1, OUTSIDE)
        begin(pb, OUTSIDE)
        assert strike(pb, OUTSIDE, 2) == 0, f"one heart outside the loop survived: {m[HP]}"
    finally:
        pb.stop(save=False)
    print(f"[hexa-breath] PASS loop at most {px} px away (walked in {frames} frames of {OMEN}); "
          f"spared / one heart / Easy lives; a felled head opens its side; sanctum restored 7 times; "
          f"came by itself after {came} frames; ends with the heart; Rush; the pilot walks in")


if __name__ == "__main__":
    main()
