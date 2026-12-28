#!/usr/bin/env python3
"""The Unnamer's volleys do not hide an enemy (#1990).

In the QA pass (main 424a911be, Picsean) a Blue Crawler stood in view in the
Unnamer's arena and was not drawn for 47 frames and more. Most of that was the
Tide Vortex's arms (#1965, fixed since); on later main the same replay still
lost the crawler for up to 8 frames at a time, because his volleys took every
cell the slot rotation reached before it. Shots now stop short of the cells
last frame's enemies took, so in a crowded frame a body keeps its cell and a
shot waits its turn.

In the arena: the curtains run, a crawler stands still in view, and harmless
boss shots of four cells each, above the crawler's lines, add to his last
act's curtains to keep the frame over its cells. Over 600 frames the
crawler must show in nearly every frame and never be missing for more than a
hit-flash blink (main before the fix: 406 of 600 frames, 29 in a row
unseen); the frame must really be full, and the planted bullets must still
show in at least half the frames.

  uv run --with pyboy python scripts/test_unnamer_leaves_enemies.py
"""
from test_boss_identity import EN, PL, addr, enter_boss
from test_bullet_kit import hold, put

FORCE = addr("_ub_force")
CRAWLER = (40, 106)            # where the QA pass saw it: in view, off the boss
FRAMES = 600
SHOTS = 10                     # four-cell seeds: 40 cells, more than the pass has
HERO = (104, 104)
SEED = 2                       # BOSS_SHAPE_SEED: a 16x16 boss shot


def plant(m, slot, kind, x, y, tile, shape=0):
    e = EN + slot * 28
    for i in range(28):
        m[e + i] = 0
    m[e], m[e + 1] = kind, 0x07 if kind == 2 else 0x83
    put(m, e + 3, x)
    put(m, e + 7, y)
    m[e + 12], m[e + 13], m[e + 14], m[e + 16] = tile, 2, 60, 200
    m[e + 21] = shape


def oam(m):
    return [tuple(m[0xFE00 + k * 4 + i] for i in range(3)) for k in range(40)]


def main():
    pb, core = enter_boss(8, keep_open=True, clock=777)
    m = pb.memory
    m[FORCE] = 0xFF                            # the curtains alone, no Doom
    hp = max(1, m[core + 23] * 20 // 100)      # the last act: the densest curtains
    used = set()
    for _ in range(90):
        hold(m)
        m[core + 14] = hp
        pb.tick()
        used |= {t for _y, _x, t in oam(m)}
    # Tiles nothing in the fight draws, so a cell is known by its tile alone.
    spare = [t for t in range(16, 124, 4) if not used & set(range(t, t + 4))]
    assert len(spare) >= 2, "no spare tiles"
    foe, shot = spare[0], spare[1]
    free = [i for i in range(32) if not m[EN + i * 28 + 1] & 1 and EN + i * 28 != core]
    assert len(free) > SHOTS, f"only {len(free)} free slots"
    crawler, shots = free[-1], free[:SHOTS]
    frames = shown = full = shots_seen = gap = worst = 0
    for f in range(FRAMES):
        hold(m)
        m[core + 14] = hp                          # the fight goes on
        put(m, PL + 9, HERO[0])
        put(m, PL + 11, HERO[1])
        for k, s in enumerate(shots):
            # Two seeds to a 16-line band, all above the crawler's lines.
            if not m[EN + s * 28 + 1] & 1 or m[EN + s * 28 + 12] == shot:
                plant(m, s, 1, 64 + (k & 1) * 64, 8 + (k >> 1) * 16, shot, SEED)
        plant(m, crawler, 2, *CRAWLER, foe)
        pb.tick()
        cells = oam(m)
        frames += 1
        drawn = sum(shot <= t < shot + 4 and 0 < y < 160 for y, _x, t in cells)
        full += drawn < 4 * len(shots)          # more bullet cells than OAM
        seen = any(t == foe and y == CRAWLER[1] + 16 for y, _x, t in cells)
        shown += seen
        shots_seen += drawn > 0
        gap = 0 if seen else gap + 1
        worst = max(worst, gap)
    pb.stop(save=False)
    print(f"  {frames} frames, {len(shots)} bullets, {full} with some left undrawn: the crawler in {shown}, "
          f"longest unseen {worst} frames, bullets in {shots_seen}")
    assert full >= frames * 3 // 4, f"the frame was crowded in only {full} of {frames}"
    assert worst <= 2, f"the crawler went unseen for {worst} frames in a row"
    assert shown >= frames * 9 // 10, f"the crawler shows in {shown} of {frames} frames"
    # The bullets now share what the bodies leave with his curtains: they
    # blink more (main: 587 of 600 frames), but they still show.
    assert shots_seen >= frames // 2, f"the bullets show in {shots_seen} of {frames}"
    print("[unnamer-leaves-enemies] PASS")


if __name__ == "__main__":
    main()
