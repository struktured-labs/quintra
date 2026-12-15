#!/usr/bin/env python3
"""Live-ROM contract for the late Warden rooms built from the Bellwarden."""
import re
from pathlib import Path

from quintra_topology import STAGE_START, dungeon_size, mission_graph
from test_stage_archetypes import generated_room

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()

ROOM_W = 20
ENTITY_SIZE = 28
ENT_ENEMY = 2
ENT_PROJECTILE = 1
ENT_PICKUP = 3
ENEMY_STONE_SENTINEL = 1
ENEMY_DREAD_BELL = 20
ENEMY_RIFT_WARDEN = 21
SPR_DREAD_BELL = 125
ENEMY_AUX_BELLWARDEN = 0xB1
LATE_MB_TAG = 0x10
EF_ACTIVE_ALIVE = 0x03
EF_PLAYER_PROJ = 0x10
PICKUP_WEAPON = 5


def addr(name):
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(f"missing symbol {name}")
    return int(match.group(1), 16)


RS, PL, EN, TM, SCREEN = map(addr, (
    "_run_state", "_player", "_entities", "_room_tilemap",
    "_loop_current_screen",
))
SCREEN_ROOM, SCREEN_DIALOG = 5, 10


def put16(pb, address, value):
    pb.memory[address] = value & 0xFF
    pb.memory[address + 1] = (value >> 8) & 0xFF


def boot_to_miniboss(stage, role="warden"):
    """Generate one real authored miniboss in its seeded mission cell.

    Since #78 the Riftwild gate lands on the seeded foyer instead of
    incrementing the room counter, so it can no longer be aimed at an
    arbitrary role cell. Enter the stage through the live gate, then cross
    the real maze edge into the role cell (shared archetype harness).
    """
    local = mission_graph(dungeon_size(stage), 0xCAFE1234, stage)[role]
    pb = generated_room(stage, 0xCAFE1234, local_room=local,
                        keep_running=True)
    assert pb.memory[RS + 1] == STAGE_START[stage] + local, (
        f"could not generate stage {stage} miniboss; "
        f"got room={pb.memory[RS + 1]}")
    assert pb.memory[SCREEN] == SCREEN_ROOM, "miniboss room is not live"
    pb.tick(60)
    return pb


def enemies(pb):
    return [EN + i * ENTITY_SIZE for i in range(32)
            if pb.memory[EN + i * ENTITY_SIZE] == ENT_ENEMY
            and pb.memory[EN + i * ENTITY_SIZE + 1] & 1]


def main():
    # Earlier stages retain their varied, large Sentinel miniboss identity.
    early = boot_to_miniboss(5)
    early_ids = [early.memory[e + 17] for e in enemies(early)]
    assert ENEMY_STONE_SENTINEL in early_ids, (
        f"stage-5 Sentinel miniboss disappeared: {early_ids}")
    early.stop(save=False)

    # #1282: stages 7-9 still generate the Bellwarden and its Rift Warden
    # escort, but the Bell is converted on room entry into that stage's
    # 32x32 late Warden (test_late_minibosses.py owns its patterns, reward
    # and seals). The escort, and the Bellwarden as the Riftwild field
    # guard (test_riftwild_guard_spawn.py), are unchanged.
    for stage in (6, 7, 8):
        for role in ("warden", "deep_warden"):
            pb = boot_to_miniboss(stage, role)
            combatants = enemies(pb)
            ids = [pb.memory[e + 17] for e in combatants]
            bells = [e for e in combatants
                     if pb.memory[e + 17] == ENEMY_DREAD_BELL
                     and pb.memory[e + 19] == ENEMY_AUX_BELLWARDEN]
            assert not bells, f"stage {stage} {role} kept its Bellwarden: {ids}"
            late = [e for e in combatants
                    if pb.memory[e + 17] == ENEMY_STONE_SENTINEL
                    and pb.memory[e + 19] == LATE_MB_TAG | (stage - 5)]
            assert len(late) == 1, (
                f"stage {stage} {role} lacks its late Warden: "
                f"{[(pb.memory[e + 17], hex(pb.memory[e + 19])) for e in combatants]}")
            assert pb.memory[late[0] + 12] != SPR_DREAD_BELL, (
                "the late Warden still draws the Bell")
            wardens = [e for e in combatants
                       if pb.memory[e + 17] == ENEMY_RIFT_WARDEN]
            assert len(wardens) == 1, (
                f"stage {stage} {role} lacks its Rift Warden escort: {ids}")
            assert pb.memory[wardens[0] + 14] == 16, (
                f"stage {stage} Warden HP drifted")
            assert 0 < pb.memory[wardens[0] + 18] <= 92, "Warden lost fan cadence"
            pb.stop(save=False)

    print("[bellwarden] PASS Sentinel early; stages 7-9 convert the Bellwarden "
          "to their late Warden in both Warden cells, Rift Warden escort kept")


if __name__ == "__main__":
    main()
