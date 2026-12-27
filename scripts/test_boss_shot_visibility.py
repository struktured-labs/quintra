#!/usr/bin/env python3
"""Live-ROM contract (#1306): a big Colossus body leaves its shots OBJ to draw in.

The hardware has 40 OBJ. A Colossus drawn from many sprites (the huge Hydra's
heads and necks, the tall Duskharrow, the Golem's fists) takes slots before
the generic pass, so the fight's own hostile shots compete for the rest. When
they lose, the OBJ cap skips them that frame and the player dodges something
they cannot see. Measured in #1306: a 4x6 Duskharrow (24 OBJ) left 14.5% of
hostile shot-frames undrawn, and four-segment Hydra necks (24 OBJ) 8.3%.

For each big-body Colossus, in its real Normal fight with the hero held
safe for 900 frames on each of six seeds: every on-screen live hostile projectile counts once a
frame, and it is undrawn when no visible OBJ sits within 10 px of its
screen position. The mean undrawn share must stay within the bound.

One seed is not enough: over twelve, the Hydra leaves either about 2.5% or
about 4.2% undrawn, by the seed, and a few frames' delay moves each by up to a
point. With one seed the old bound of 3.0 was a coin flip.

Nor are six menu clocks six Golem fights: he does not move and his first act
does not read the seed, so all six gave the same 2.9%. Each run now also starts
its count at another point of the fight.
"""
from test_boss_identity import PL, addr, enter_boss

EN = addr("_entities")
CX, CY = addr("_room_camera_x"), addr("_room_camera_y")
FRAMES = 900
CLOCKS = (171, 174, 177, 179, 182, 185)     # menu clocks: six run seeds
# stage index: (name, largest mean undrawn share in percent). Measured on Dec
# 25: Duskharrow 0.9, Golem 0.6, Hydra 3.6 (3.3 before her curtains).
BOUNDS = {5: ("Duskharrow", 3.0), 6: ("Golem", 3.0), 7: ("Hydra", 5.0)}


def undrawn_share(stage, clock, skip):
    pb, _ = enter_boss(stage, keep_open=True, clock=clock)
    shots = undrawn = 0
    for f in range(skip + FRAMES):
        pb.memory[PL + 15] = 255                   # i-frames: the probe lives
        pb.memory[PL + 2] = pb.memory[PL + 1]
        pb.tick()
        if f < skip:
            continue
        cx = pb.memory[CX] | pb.memory[CX + 1] << 8
        cy = pb.memory[CY]
        oam = [(pb.memory[0xFE01 + i * 4], pb.memory[0xFE00 + i * 4])
               for i in range(40) if 0 < pb.memory[0xFE00 + i * 4] < 160]
        for i in range(32):
            e = EN + i * 28
            flags = pb.memory[e + 1]
            if pb.memory[e] != 1 or not flags & 1 or flags & 0x10:
                continue                           # live hostile projectiles only
            x = (pb.memory[e + 3] | pb.memory[e + 4] << 8) - cx + 8
            y = (pb.memory[e + 7] | pb.memory[e + 8] << 8) - cy + 16
            if not (8 <= x < 168 and 16 <= y < 144):
                continue
            shots += 1
            if not any(abs(ox - x) <= 10 and abs(oy - y) <= 10 for ox, oy in oam):
                undrawn += 1
    pb.stop(save=False)
    return shots, undrawn


def main():
    notes, fails = [], []
    for stage, (name, bound) in BOUNDS.items():
        runs = [undrawn_share(stage, clock, 150 * k) for k, clock in enumerate(CLOCKS)]
        each = [100 * undrawn / max(1, shots) for shots, undrawn in runs]
        share = sum(each) / len(each)
        notes.append(f"{name} {share:.1f}% ({min(each):.1f} to {max(each):.1f})")
        if min(shots for shots, _ in runs) < 300:
            fails.append(f"{name}: under 300 shot-frames on a seed; the probe judged too little")
        if share > bound:
            fails.append(f"{name}: {share:.1f}% of hostile shot-frames undrawn (max {bound})")
    if fails:
        raise SystemExit("[boss-shot-visibility] FAIL " + "; ".join(fails))
    print("[boss-shot-visibility] PASS " + ", ".join(notes))


if __name__ == "__main__":
    main()
