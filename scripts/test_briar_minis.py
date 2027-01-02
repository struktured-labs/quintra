#!/usr/bin/env python3
"""Little Briar snakes (#2061), on the live ROM.

Briar Crown's snakelets each trail MINI_SEGS thorn beads that move the way
her neck does:

1. Every snakelet grows its beads, each within reach of the one before it,
   and no more snakelets or beads are alive than the cap (three snakes of
   three OBJ on Normal).
2. The gap follows the dart: a wind-up draws the beads in to MINI_GAP_COIL,
   the dash pulls them out to MINI_GAP_MAX in the thin tile, and after it
   they close up to MINI_GAP_REST again.
3. A bead is no body: it bites nothing, and it goes when its snake does.
4. While her mouth is open (the wreath's lines and slots) the beads lapse and
   the heads go on; once she shuts, they come back from the coil.
5. OBJs: never more than 40, or 10 on one line, over a sample of the fight.

usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
       uv run --with pyboy python scripts/test_briar_minis.py
"""
from test_boss_identity import addr, EN
from test_briar_acts import Fight
from test_briar_snake import SNAKELET, obj_load

BEAD = (142, 143)
COIL, REST, MAX, SEGS, CAP = 2, 4, 7, 2, 3
LEAD = 4
HEAD, GAP, BLOOM = addr("_mini_head"), addr("_mini_gap"), addr("_br_bloom")


def g16(m, a):
    v = m[a] | m[a + 1] << 8
    return v - 0x10000 if v & 0x8000 else v


def heads(m):
    return [i for i in range(32) if m[EN + i * 28] == 2 and m[EN + i * 28 + 1] & 1
            and m[EN + i * 28 + 12] == SNAKELET]


def beads(m):
    return [i for i in range(32) if m[EN + i * 28] == 4 and m[EN + i * 28 + 1] & 1
            and m[EN + i * 28 + 12] in BEAD]


def pos(m, i):
    e = EN + i * 28
    return g16(m, e + 3), g16(m, e + 7)


def chain(m, k):
    """A snake's head and beads, in order, as the ROM keeps them."""
    h = m[HEAD + k]
    seg = addr("_mini_seg") + k * SEGS
    return h, [m[seg + s] for s in range(SEGS)]


def linked(m, k, gap):
    """Each bead within gap of the one before it. The chain moves every other
    tick and the head every tick, so the head may lead its first bead by up
    to LEAD more: two ticks of a dart's 2-px steps."""
    h, segs = chain(m, k)
    x, y = pos(m, h)
    reach = gap + LEAD
    for s in segs:
        assert s < 32 and s in beads(m), f"snake {k}: bead slot {s} is not a bead"
        bx, by = pos(m, s)
        assert abs(bx - x) <= reach and abs(by - y) <= reach, \
            f"snake {k}: bead at {(bx, by)} is {(bx - x, by - y)} from the one before (gap {gap})"
        x, y, reach = bx, by, gap
    return segs


def main():
    f = Fight()
    pb, m = f.pb, f.pb.memory
    worst = (0, 0)
    most = 0
    for _ in range(1800):
        f.tick()
        n, line = obj_load(pb)
        worst = max(worst[0], n), max(worst[1], line)
        hs = heads(m)
        most = max(most, len(hs))
        assert len(hs) <= CAP and len(beads(m)) <= CAP * SEGS, \
            f"{len(hs)} snakelets and {len(beads(m))} beads, cap {CAP} and {CAP * SEGS}"
        if len(hs) >= 2 and len(beads(m)) >= 2 * SEGS:
            break
    hs = heads(m)
    assert hs, "no snakelet hatched"
    assert len(beads(m)) >= len(hs) * SEGS, \
        f"{len(hs)} snakelets trail only {len(beads(m))} beads, wanted {SEGS} each"
    snakes = [k for k in range(CAP) if m[HEAD + k] in hs]
    assert len(snakes) == len(hs), f"heads {hs}, the ROM tracks {[m[HEAD + k] for k in range(CAP)]}"
    for k in snakes:
        linked(m, k, MAX)

    # 2. The gap follows the dart. Hold one snake's mode; the others go on.
    k = snakes[0]
    h = m[HEAD + k]
    e = EN + h * 28

    def hold(mode, want, frames=40):
        for _ in range(frames):
            if m[e] != 2 or m[e + 12] != SNAKELET:
                raise AssertionError(f"snake {k} died while held in mode {mode}")
            m[e + 19], m[e + 20] = mode, 40       # the charger's mode and its timer
            m[e + 14] = 8                          # no stray hit ends the check
            m[BLOOM] = 0                           # she stays shut (part 4)
            f.tick()
            if m[GAP + k] == want:
                return
        raise AssertionError(f"mode {mode}: gap {m[GAP + k]}, wanted {want}")

    hold(1, COIL)
    segs = linked(m, k, COIL)
    assert all(m[EN + s * 28 + 12] == BEAD[0] for s in segs), "a coiled bead drew the thin tile"
    hold(2, MAX)
    f.tick(2)
    segs = linked(m, k, MAX)
    assert all(m[EN + s * 28 + 12] == BEAD[1] for s in segs), "a pulled-out bead drew the round tile"
    hold(0, REST)
    f.tick(2)
    linked(m, k, REST)

    # 4. While her mouth is open the beads lapse and the heads go on; once
    # she shuts they open out again from the coil.
    heads_then = heads(m)
    for _ in range(30):
        m[BLOOM] = 60
        f.tick()
    assert not beads(m), f"beads {beads(m)} still out while she is open"
    assert heads(m), "the heads went with the beads"
    assert all(m[GAP + j] == COIL for j in range(CAP)), "an open mouth did not coil them"
    for _ in range(60):
        m[BLOOM] = 0
        f.tick()
        if len(beads(m)) >= SEGS:
            break
    assert len(beads(m)) >= SEGS, f"no beads came back after she shut ({len(beads(m))})"
    assert m[e] == 2 and m[e + 12] == SNAKELET, f"snake {k} died: {heads_then} to {heads(m)}"

    # 3. No body: a bead is an effect (no collision), with no hitbox and no
    # damage, and it goes when its snake does.
    segs = chain(m, k)[1]
    for s in segs:
        b = EN + s * 28
        assert m[b] == 4 and m[b + 25] == 0 and m[b + 26] == 0, \
            f"bead {s}: type {m[b]}, hitbox {m[b + 25]}, damage {m[b + 26]}"
    m[e] = m[e + 1] = 0                            # the head gone at once
    f.tick(10)
    left = [b for b in beads(m) if b in segs]
    assert not left, f"snake {k}'s beads {left} outlived it"

    assert worst[0] <= 40 and worst[1] <= 10, f"OBJs {worst}"
    pb.stop(save=False)
    print(f"[briar-minis] PASS {most} snakes of {SEGS} beads each, gaps {COIL}/{REST}/{MAX} "
          f"on wind-up, rest and dash, beads harmless, lapsed while she is open and gone with their snake, "
          f"OBJs {worst[0]}, line {worst[1]}")


if __name__ == "__main__":
    main()
