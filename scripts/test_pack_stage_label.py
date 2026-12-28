#!/usr/bin/env python3
"""Live-ROM regression (#317): the Pack names the stage the hero stands in.

bosses_beaten rises on the Colossus's killing blow, so a Pack that reads it
raw jumps to the next stage while the hero is still inside the cleared arena.
The Pack must lag exactly like room_stage(): the cleared arena still reads
Sk, the Riftwild reads RIFTWILD, and the next dungeon reads Sk+1. The dungeon
law follows from column 8; outdoors the row holds nothing else (#1900).
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quintra_topology import STAGE_BOSS_ROOM, STAGE_START  # noqa: E402
from quintra_harkstone import keep_open  # noqa: E402
from test_boss_identity import (  # noqa: E402
    EN, PL, RS, TM, SCREEN, ROOM_W, enter_boss, put16,
)
from make_stage_states import riftwild_gate_screen  # noqa: E402

SCREEN_ROOM, SCREEN_INVENTORY, SCREEN_DIALOG = 5, 9, 10
ENTITY_SIZE = 28
ENT_PROJECTILE, ENT_ENEMY = 1, 2
BGT_DOOR, BGT_PORTAL = 3, 34
ROOM_COUNTER, VICTORY, BOSSES, WORLD_MODE, WORLD_SCREEN, FLAGS = (
    1, 10, 11, 17, 18, 47)
NAMES = ("CRYSTAL CAVERNS", "VERDANT HOLLOW", "EMBER DEPTHS", "FROST VAULT",
         "TOXIC MIRE", "SHADOW KEEP", "GOLDEN TEMPLE", "BLOODMOON",
         "VOID SANCTUM")
SHOTS = os.environ.get("QUINTRA_PACK_STAGE_SHOTS")


def font_tiles(text):
    # font_min: blank=0, digits 0..9 = 1..10, A..Z = 11..36.
    out = []
    for char in text:
        if "A" <= char <= "Z":
            out.append(11 + ord(char) - ord("A"))
        elif "0" <= char <= "9":
            out.append(1 + ord(char) - ord("0"))
        else:
            out.append(0)
    return out


def bg(pb, y, x, width):
    return [pb.memory[0x9800 + y * 32 + x + i] for i in range(width)]


def keep_alive(pb, frames):
    for _ in range(frames):
        pb.memory[PL + 2] = pb.memory[PL + 1]
        pb.memory[PL + 15] = 120
        pb.tick()


def pack_label(pb, where, label, name, shot=None):
    """Open the Pack, check the location line and name row, then close it."""
    for _ in range(8):
        pb.button("start")
        keep_alive(pb, 20)
        if pb.memory[SCREEN] == SCREEN_INVENTORY:
            break
    assert pb.memory[SCREEN] == SCREEN_INVENTORY, f"{where}: Pack did not open"
    keep_alive(pb, 10)
    # Outdoors the name has the whole row; in a dungeon the law has the rest.
    width = 4 if label[1].isdigit() else 15
    got = bg(pb, 2, 4, width)
    want = font_tiles(label.ljust(width))
    assert got == want, f"{where}: location expected {label!r}, got {got}"
    got = bg(pb, 3, 1, 17)
    want = font_tiles(name.ljust(17))
    assert got == want, f"{where}: stage name expected {name!r}, got {got}"
    if shot and SHOTS:
        out = Path(SHOTS)
        out.mkdir(parents=True, exist_ok=True)
        image = pb.screen.image
        image.resize((image.width * 4, image.height * 4), 0).save(out / shot)
    for _ in range(8):
        pb.button("b")
        keep_alive(pb, 20)
        if pb.memory[SCREEN] == SCREEN_ROOM:
            break
    assert pb.memory[SCREEN] == SCREEN_ROOM, f"{where}: Pack did not close"


def kill_boss(pb, boss):
    """One lethal player shot, as in test_boss_rewards."""
    pb.memory[boss + 14] = 1
    golem = pb.memory[boss + 19] == 6     # ai_data[2]: the Sun Golem (#1583)
    if golem:
        # 1 HP is its Act IV, whose change adds phase HP back: let the act
        # settle, then 1 HP again; its stone takes a third, so hit for 3.
        keep_alive(pb, 8)
        pb.memory[boss + 14] = 1
    shot = next(EN + i * ENTITY_SIZE for i in range(32)
                if EN + i * ENTITY_SIZE != boss
                and not pb.memory[EN + i * ENTITY_SIZE + 1] & 1)
    pb.memory[shot] = ENT_PROJECTILE
    pb.memory[shot + 1] = 0x13            # active | alive | player-owned
    pb.memory[shot + 3] = pb.memory[boss + 3]
    pb.memory[shot + 7] = pb.memory[boss + 7]
    pb.memory[shot + 10] = pb.memory[shot + 11] = 0
    pb.memory[shot + 14] = 1
    pb.memory[shot + 16] = 90
    pb.memory[shot + 25] = 0x77
    pb.memory[shot + 26] = 3 if golem else 1
    put16(pb, PL + 9, 144)
    put16(pb, PL + 11, 112)
    keep_alive(pb, 20)


def clear_hostiles(pb):
    for i in range(32):
        entity = EN + i * ENTITY_SIZE
        if pb.memory[entity] == ENT_ENEMY:
            pb.memory[entity] = pb.memory[entity + 1] = 0


def leave_arena(pb, stage):
    """Cross the cleared arena's real south exit into the Riftwild."""
    pb.memory[TM + 16 * ROOM_W + 9] = BGT_DOOR
    pb.memory[TM + 16 * ROOM_W + 10] = BGT_DOOR
    put16(pb, PL + 9, 72)
    put16(pb, PL + 11, 120)
    for _ in range(240):
        keep_alive(pb, 1)
        if pb.memory[RS + WORLD_MODE]:
            break
    assert pb.memory[RS + WORLD_MODE] == 1, (
        f"stage {stage + 1}: cleared arena exit did not reach the Riftwild "
        f"(room={pb.memory[RS + ROOM_COUNTER]})")
    keep_alive(pb, 150)
    for _ in range(4):                    # a region card may greet the hero
        if pb.memory[SCREEN] == SCREEN_ROOM:
            break
        pb.button("a")
        keep_alive(pb, 40)
    assert pb.memory[SCREEN] == SCREEN_ROOM, pb.memory[SCREEN]


def enter_next_dungeon(pb, stage):
    """Take the regional gate into zero-based `stage`, as boot_to_stage does."""
    pb.memory[RS + WORLD_SCREEN] = riftwild_gate_screen(stage)
    step = 0 if stage == 0 else (stage - 1) % 3
    pb.memory[RS + FLAGS] = 0x80 | (1 << (2 + step))   # Warden already down
    clear_hostiles(pb)
    put16(pb, PL + 9, 72)
    put16(pb, PL + 11, 60)
    pb.memory[TM + 9 * ROOM_W + 10] = BGT_PORTAL
    for _ in range(120):
        keep_alive(pb, 1)
        if not pb.memory[RS + WORLD_MODE]:
            break
    room = pb.memory[RS + ROOM_COUNTER]
    assert not pb.memory[RS + WORLD_MODE] \
        and STAGE_START[stage] <= room <= STAGE_BOSS_ROOM[stage], (
            f"gate did not enter stage {stage + 1}: room={room} "
            f"world={pb.memory[RS + WORLD_MODE]}")
    for _ in range(180):
        if pb.memory[SCREEN] == SCREEN_DIALOG:
            break
        pb.tick()
    for _ in range(6):                    # dismiss the stage entry card
        if pb.memory[SCREEN] == SCREEN_ROOM:
            break
        pb.button("a")
        keep_alive(pb, 40)
    assert pb.memory[SCREEN] == SCREEN_ROOM, pb.memory[SCREEN]
    keep_alive(pb, 60)
    clear_hostiles(pb)


def cleared_arena(stage):
    """Kill the stage Colossus; return the emulator still inside its arena."""
    pb, boss = enter_boss(stage, keep_open=True)
    keep_open(pb, stage)                  # Harkstone's core (#1445)
    keep_alive(pb, 30)
    assert pb.memory[RS + BOSSES] == stage
    pack_label(pb, f"stage {stage + 1} live arena",
               f"S{stage + 1}", NAMES[stage])
    kill_boss(pb, boss)
    assert pb.memory[RS + BOSSES] == stage + 1, (
        f"stage {stage + 1} Colossus did not die: "
        f"bosses_beaten={pb.memory[RS + BOSSES]} hp={pb.memory[boss + 14]}")
    assert pb.memory[RS + ROOM_COUNTER] == STAGE_BOSS_ROOM[stage]
    return pb


def main():
    # Stage 7 is the reported case; stage 1 guards the first increment.
    for stage in (0, 6):
        pb = cleared_arena(stage)
        try:
            keep_alive(pb, 90)            # death burst and reward drops
            pack_label(pb, f"stage {stage + 1} cleared arena",
                       f"S{stage + 1}", NAMES[stage],
                       shot=f"pack-cleared-stage-{stage + 1}.png")
            assert pb.memory[RS + BOSSES] == stage + 1, "Pack changed progress"
            leave_arena(pb, stage)
            # Regional name row is unchanged by this fix (next stage's name).
            pack_label(pb, f"Riftwild after stage {stage + 1}",
                       "RIFTWILD", NAMES[stage + 1])
            enter_next_dungeon(pb, stage + 1)
            pack_label(pb, f"stage {stage + 2} dungeon",
                       f"S{stage + 2}", NAMES[stage + 1],
                       shot=f"pack-next-stage-{stage + 2}.png")
        finally:
            pb.stop(save=False)

    # Stage 9: the killing blow latches victory, and the ending takes the
    # hero out of the arena within a few frames, so the real kill never
    # leaves a Pack to read. Present the post-kill counters without that
    # latch (as test_victory presents its own post-kill state) to prove the
    # label neither wraps to CRYSTAL CAVERNS nor underflows.
    pb, boss = enter_boss(8, keep_open=True)
    try:
        keep_alive(pb, 30)
        pb.memory[boss] = pb.memory[boss + 1] = 0
        pb.memory[RS + BOSSES] = 9
        assert pb.memory[RS + ROOM_COUNTER] == STAGE_BOSS_ROOM[8]
        assert not pb.memory[RS + VICTORY]
        pack_label(pb, "stage 9 cleared arena", "S9", NAMES[8],
                   shot="pack-cleared-stage-9.png")
        # The descent after a win counts on: two digits, still a gap before
        # the law.
        pb.memory[RS + ROOM_COUNTER] = STAGE_START[0]
        pack_label(pb, "the descent", "S10", NAMES[0])
    finally:
        pb.stop(save=False)
    print("[pack-stage-label] PASS cleared arena keeps its stage; "
          "next dungeon advances")


if __name__ == "__main__":
    main()
