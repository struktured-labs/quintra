#!/usr/bin/env python3
"""#769: a short (6x6) chaser that reaches an idle hero must touch the hurtbox.

chaser_tick used to home on the hero's top-left corner. The hurtbox is
player.y + 9..15, so a 6-tall body parked on the corner (y..y+6) never
overlapped it: the Gloam Leech never latched and a Skeleton dealt no contact
damage while sitting on the hero. Each body starts level with an idle hero,
14 px to its left, on a cleared floor.
"""
import re
from pathlib import Path

from pyboy import PyBoy

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()
ENEMIES_H = (ROOT / "src/generated/enemies.h").read_text()


def addr(name):
    m = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not m:
        raise RuntimeError(f"missing symbol {name}")
    return int(m.group(1), 16)


def enemy_id(name):
    return int(re.search(rf"#define {name}\s+(\d+)", ENEMIES_H).group(1))


PL, EN, TM = map(addr, ("_player", "_entities", "_room_tilemap"))
P_HP, P_X, P_Y, P_IFRAMES = 2, 9, 11, 15
E_FLAGS, E_X, E_Y, E_HP, E_ID, E_ATTACHED, E_HITBOX = 1, 2, 6, 14, 17, 23, 25
HERO = (72, 72)
FRAMES = 600


def put_fix8(pb, address, pixels):
    raw = pixels << 8
    for i in range(4):
        pb.memory[address + i] = (raw >> (i * 8)) & 0xFF


def put16(pb, address, value):
    pb.memory[address] = value & 0xFF
    pb.memory[address + 1] = (value >> 8) & 0xFF


def boot():
    pb = PyBoy(str(ROM), window="null", cgb=True)
    for _ in range(240):
        pb.tick()
    pb.button("start")
    for _ in range(30):
        pb.tick()
    pb.button("a")  # Wolfkin
    for _ in range(120):
        pb.tick()
    return pb


def stage(pb, content_id):
    for i in range(32 * 28):
        pb.memory[EN + i] = 0
    for i in range(20 * 17):
        pb.memory[TM + i] = 1  # clear floor
    put16(pb, PL + P_X, HERO[0])
    put16(pb, PL + P_Y, HERO[1])
    pb.memory[PL + P_IFRAMES] = 0
    e = EN
    pb.memory[e] = 2          # ENT_ENEMY
    pb.memory[e + E_FLAGS] = 7
    put_fix8(pb, e + E_X, HERO[0] - 14)
    put_fix8(pb, e + E_Y, HERO[1])
    pb.memory[e + E_HP] = 50
    pb.memory[e + E_ID] = content_id
    pb.memory[e + E_HITBOX] = 0x66
    return e


def run(name, content_id, done):
    pb = boot()
    try:
        e = stage(pb, content_id)
        hp0 = pb.memory[PL + P_HP]
        for f in range(FRAMES):
            pb.tick()
            # Keep the hero idle where the fixture put it.
            put16(pb, PL + P_X, HERO[0])
            put16(pb, PL + P_Y, HERO[1])
            if done(pb, e, hp0):
                ex, ey = pb.memory[e + E_X + 1], pb.memory[e + E_Y + 1]
                print(f"[chaser-hurtbox] {name}: reached the hurtbox at frame {f} ({ex},{ey})")
                return True
        ex, ey = pb.memory[e + E_X + 1], pb.memory[e + E_Y + 1]
        print(f"[chaser-hurtbox] FAIL {name}: parked at ({ex},{ey}) for {FRAMES} frames, "
              f"hero at {HERO}, attached={pb.memory[e + E_ATTACHED]}, "
              f"hp {hp0}->{pb.memory[PL + P_HP]}")
        return False
    finally:
        pb.stop(save=False)


def main():
    ok = run("Gloam Leech latches", enemy_id("ENEMY_GLOAM_LEECH"),
             lambda pb, e, hp0: pb.memory[e + E_ATTACHED] == 1)
    ok &= run("Skeleton contact damage", enemy_id("ENEMY_SKELETON"),
              lambda pb, e, hp0: pb.memory[PL + P_HP] < hp0)
    # The third short (6x6) chaser #787 names (#769 audit).
    ok &= run("Hornet contact damage", enemy_id("ENEMY_HORNET"),
              lambda pb, e, hp0: pb.memory[PL + P_HP] < hp0)
    if not ok:
        raise SystemExit(1)
    print("[chaser-hurtbox] PASS short chasers reach the hurtbox of an idle hero")


if __name__ == "__main__":
    main()
