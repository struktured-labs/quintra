#!/usr/bin/env python3
"""Live-ROM contract: later stage foyers stay procedural but avoid spike rolls."""
from collections import defaultdict

from pyboy import PyBoy
from quintra_exit_confirm import confirm_exit
from quintra_topology import STAGE_START, dungeon_entry_room
from quintra_vignettes import mute_vignettes

from make_stage_states import normalize_compact_source, symbol_addresses
from test_stage_archetypes import (
    EN, PL, ROM, ROOM_H, ROOM_W, RS, TM, addr, put16,
    wait_for_generated_room,
)


SEEDS = tuple((0xB5297A4D * index + 0xF07E0011) & 0xFFFFFFFF
              for index in range(12))
ENTITY_SIZE = 28
MAX_ENTITIES = 32
ENT_ENEMY = 2
EF_ACTIVE = 0x01
EF_ELITE = 0x20
BGT_PORTAL = 34
REGIONAL_GATE_SCREEN = (8, 21, 34)
SCREEN = addr("_loop_current_screen")
ADDRS = symbol_addresses(ROM)
SCREEN_DIALOG = 10


def boot():
    pb = PyBoy(str(ROM), window="null", cgb=True)
    for _ in range(240):
        pb.tick()
    pb.button("start")
    for _ in range(30):
        pb.tick()
    pb.button("a")
    for _ in range(60):
        pb.tick()
    mute_vignettes(pb, ROM)
    return pb


def sample_foyer(pb, stage, seed):
    target = dungeon_entry_room(stage, seed)
    # A genuine Riftwild gate now places the seeded entry rather than
    # incrementing the previous counter. Stay off the village counters.
    pb.memory[RS + 1] = STAGE_START[stage] - 1
    for offset, byte in enumerate(seed.to_bytes(4, "little")):
        pb.memory[RS + 2 + offset] = byte
    pb.memory[RS + 6] = 0xFF
    pb.memory[RS + 11] = stage
    pb.memory[RS + 12] = 0
    pb.memory[RS + 13] = 0
    pb.memory[RS + 17] = 1
    pb.memory[RS + 18] = REGIONAL_GATE_SCREEN[(stage - 1) % 3]
    # Synthetic stage-entry fixtures represent a completed Riftwild leg.
    pb.memory[RS + 47] = 0x80 | (1 << (2 + ((stage - 1) % 3)))
    for slot in range(MAX_ENTITIES):
        base = EN + slot * ENTITY_SIZE
        pb.memory[base] = pb.memory[base + 1] = 0
    # A prior foyer may be a scrolling field. Shrink to compact geometry
    # so this synthetic portal sits under the champion's feet.
    normalize_compact_source(pb, ADDRS)
    put16(pb, PL + 9, 72)
    put16(pb, PL + 11, 60)
    pb.memory[TM + 9 * ROOM_W + 10] = BGT_PORTAL
    confirm_exit(pb)   # the arch asks before it leaves the Riftwild (#282)
    for _ in range(90):
        pb.tick()
        if pb.memory[RS + 1] == target:
            break
    assert pb.memory[RS + 1] == target, (
        f"could not enter stage {stage + 1} foyer seed={seed:#x}; "
        f"room={pb.memory[RS + 1]} world={pb.memory[RS + 17]} "
        f"screen={pb.memory[RS + 18]} player=({pb.memory[PL + 9]},"
        f"{pb.memory[PL + 11]}) feet={pb.memory[TM + 9 * ROOM_W + 10]}")
    # Large seeded foyers can take ~100 ticks after the room counter
    # flips before the main loop actually enters the arrival card.
    for _ in range(240):
        if pb.memory[SCREEN] == SCREEN_DIALOG:
            break
        pb.tick()
    assert pb.memory[SCREEN] == SCREEN_DIALOG, (
        f"stage {stage + 1} arrived without its skippable intro card")
    for _ in range(30):
        pb.tick()
    pb.button_press("a")
    for _ in range(30):
        pb.tick()
        if pb.memory[SCREEN] != SCREEN_DIALOG:
            break
    pb.button_release("a")
    assert pb.memory[SCREEN] != SCREEN_DIALOG, (
        f"stage {stage + 1} intro card did not dismiss")

    roster = []
    elite_count = 0
    total_hp = 0
    for slot in range(MAX_ENTITIES):
        base = EN + slot * ENTITY_SIZE
        flags = pb.memory[base + 1]
        if pb.memory[base] == ENT_ENEMY and flags & EF_ACTIVE:
            roster.append(pb.memory[base + 17])
            total_hp += pb.memory[base + 14]
            elite_count += bool(flags & EF_ELITE)
    return tuple(sorted(roster)), elite_count, total_hp


def main():
    pb = boot()
    signatures = defaultdict(set)
    counts = []
    max_hp = defaultdict(int)
    try:
        # The opening Crystal room retains its tutorial behavior. Every later
        # stage arrives from Riftwild or a village and owns the foyer contract.
        for stage in range(1, 9):
            for seed in SEEDS:
                roster, elites, total_hp = sample_foyer(pb, stage, seed)
                # Foyers remain the gentler no-elite introduction, but their
                # scrolling footprint now earns the milestone's game-wide
                # population floor instead of preserving the old sparse cap.
                # Start cells now vary, so a foyer may be a tighter corridor
                # than the old upper-left room and spawn a slightly smaller
                # pack. The contract is still a no-elite introduction.
                assert 13 <= len(roster) <= 14, (
                    f"stage {stage + 1} foyer count={len(roster)} roster={roster}")
                assert elites == 0, (
                    f"stage {stage + 1} foyer promoted {elites} elite(s)")
                signatures[stage].add(roster)
                counts.append(len(roster))
                max_hp[stage] = max(max_hp[stage], total_hp)
                if stage == 6 and seed == SEEDS[0]:
                    (ROM.parent.parent.parent / "tmp").mkdir(exist_ok=True)
                    pb.screen.image.save(
                        ROM.parent.parent.parent / "tmp" /
                        "golden-temple-foyer.png")
    finally:
        pb.stop(save=False)

    for stage in range(1, 9):
        assert len(signatures[stage]) >= 6, (
            f"stage {stage + 1} foyer collapsed to "
            f"{len(signatures[stage])}/12 rosters")

    print(
        "[stage-entry-pacing] PASS stages 2-9 procedural foyers "
        f"bodies={min(counts)}-{max(counts)}, elites=0, "
        f"rosters={[len(signatures[s]) for s in range(1, 9)]}/12, "
        f"max_hp={[max_hp[s] for s in range(1, 9)]}"
    )


if __name__ == "__main__":
    main()
