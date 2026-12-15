#!/usr/bin/env python3
"""Live-ROM contract (#1306): a big Colossus body leaves its shots OBJ to draw in.

The hardware has 40 OBJ. A Colossus drawn from many sprites (the huge Hydra's
heads and necks, the tall Duskharrow, the Golem's fists) takes slots before
the generic pass, so the fight's own hostile shots compete for the rest. When
they lose, the OBJ cap skips them that frame and the player dodges something
they cannot see. Measured in #1306: a 4x6 Duskharrow (24 OBJ) left 14.5% of
hostile shot-frames undrawn, and four-segment Hydra necks (24 OBJ) 8.3%.

For each big-body Colossus, in its real Normal fight with the hero held
safe for 900 frames: every on-screen live hostile projectile counts once a
frame, and it is undrawn when no visible OBJ sits within 10 px of its
screen position. The undrawn share must stay within the bound.
"""
from test_boss_identity import PL, addr, enter_boss

EN = addr("_entities")
CX, CY = addr("_room_camera_x"), addr("_room_camera_y")
FRAMES = 900
# stage index: (name, largest undrawn share in percent). Measured on the
# change: Duskharrow 1.7, Golem 0.4, Hydra 1.1; main had 0.0 for the 32x32
# Duskharrow and 4.8 for the 48x32 Hydra.
BOUNDS = {5: ("Duskharrow", 3.0), 6: ("Golem", 3.0), 7: ("Hydra", 3.0)}


def undrawn_share(stage):
    pb, _ = enter_boss(stage, keep_open=True)
    shots = undrawn = 0
    for _ in range(FRAMES):
        pb.memory[PL + 15] = 255                   # i-frames: the probe lives
        pb.memory[PL + 2] = pb.memory[PL + 1]
        pb.tick()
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
        shots, undrawn = undrawn_share(stage)
        share = 100 * undrawn / max(1, shots)
        notes.append(f"{name} {undrawn}/{shots} ({share:.1f}%)")
        if shots < 300:
            fails.append(f"{name}: only {shots} shot-frames; the probe judged too little")
        if share > bound:
            fails.append(f"{name}: {share:.1f}% of hostile shot-frames undrawn (max {bound})")
    if fails:
        raise SystemExit("[boss-shot-visibility] FAIL " + "; ".join(fails))
    print("[boss-shot-visibility] PASS " + ", ".join(notes))


if __name__ == "__main__":
    main()
