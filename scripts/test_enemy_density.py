#!/usr/bin/env python3
"""ROM contract: early procedural combat rooms contain real pressure."""

from test_stage_archetypes import EN, addr, generated_room

ENCOUNTER_KIND = addr("_room_encounter_kind")
ENCOUNTER_SKIRMISH = 0


def main():
    counts = []
    first_positions = []
    late_positions = []
    kinds = []

    def count_hostiles(pb, _tiles):
        kinds.append(pb.memory[ENCOUNTER_KIND])
        if kinds[-1] != ENCOUNTER_SKIRMISH:
            return
        enemies = [
            EN + i * 28 for i in range(32)
            if pb.memory[EN + i * 28] == 2
            and pb.memory[EN + i * 28 + 1] & 1
        ]
        count = len(enemies)
        counts.append(count)
        first = enemies[0]
        first_positions.append((
            pb.memory[first + 3] | (pb.memory[first + 4] << 8),
            pb.memory[first + 7] | (pb.memory[first + 8] << 8),
        ))

    # Stage-zero first-visit courts. Only director signature 0 (a baseline
    # skirmish) belongs in this band: signature 1 is a Stage-1 wave whose
    # deliberately halved opening the director suite covers, and trap/hold
    # openings own other bands. Which seeds roll a skirmish drifted as
    # roles became seed-first (#78), so read the cartridge's own encounter
    # kind and keep the first four skirmishes.
    seed = 0xCAFE1234
    while len(counts) < 4 and len(kinds) < 24:
        generated_room(0, seed, probe=count_hostiles)
        seed += 8

    assert len(counts) == 4, f"too few skirmish samples: kinds={kinds}"
    assert min(counts) >= 14 and max(counts) <= 18, (
        f"Normal opening district left the 14-18 pressure band: {counts}"
    )
    assert len(set(first_positions)) >= 2, (
        "baseline skirmish formations collapsed onto one opening: "
        f"{first_positions}"
    )
    def collect_late_positions(pb, _tiles):
        positions = [
            (pb.memory[EN + i * 28 + 3]
             | (pb.memory[EN + i * 28 + 4] << 8),
             pb.memory[EN + i * 28 + 7]
             | (pb.memory[EN + i * 28 + 8] << 8))
            for i in range(32)
            if pb.memory[EN + i * 28] == 2
            and pb.memory[EN + i * 28 + 1] & 1
        ]
        late_positions.append(positions)

    # Void's late-stage bonus can produce 18 bodies. Every one must retain a
    # distinct physical anchor rather than the last two wrapping over a
    # 16-slot formation table. Stage 8 skirmishes measured 14..17 bodies by
    # seed, so take the first seed that actually reaches 16.
    seed = 0xCAFE1234
    for _ in range(8):
        late_positions.clear()
        generated_room(8, seed, probe=collect_late_positions)
        if len(late_positions[0]) >= 16:
            break
        seed += 8
    assert len(late_positions[0]) >= 16, late_positions[0]
    assert len(set(late_positions[0])) == len(late_positions[0]), (
        f"late wide encounter stacked bodies: {late_positions[0]}")

    print(f"[enemy-density] PASS Normal early-room hostiles={counts}; "
          f"baseline openings={first_positions}; late unique="
          f"{len(late_positions[0])}")


if __name__ == "__main__":
    main()
