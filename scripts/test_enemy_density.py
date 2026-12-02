#!/usr/bin/env python3
"""ROM contract: early procedural combat rooms contain real pressure."""

from test_stage_archetypes import EN, addr, generated_room

ENCOUNTER_KIND = addr("_room_encounter_kind")
ENCOUNTER_SKIRMISH = 0


def main():
    counts = []
    first_positions = []
    late_positions = []

    def count_hostiles(pb, _tiles):
        # Only a baseline skirmish belongs in this band (see below).
        if pb.memory[ENCOUNTER_KIND] != ENCOUNTER_SKIRMISH:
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

    # Stage-zero local room four is an ordinary first-visit court. Select only
    # director signature 0 here so this remains the baseline-skirmish density
    # contract. Signature 1 is now an additional Stage-1 wave encounter (its
    # deliberately halved opening and second formation are covered by the
    # director suite), while trap/hold openings likewise own different bands.
    # generated_room picks the seed's ordinary wide court (no mission, puzzle
    # or service role). Its directive is also seed-driven, so keep stepping
    # through seeds until four baseline skirmishes have been sampled.
    for step in range(16):
        generated_room(0, 0xCAFE1234 + 8 * step, probe=count_hostiles)
        if len(counts) == 4:
            break

    assert len(counts) == 4, (
        f"only {len(counts)} baseline skirmishes in 16 seeds: {counts}")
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
    # 16-slot formation table.
    # The late band is 14..18 on Normal (seed roll), so step seeds until a
    # court exercises the 16+ body case the formation table must not wrap.
    for step in range(16):
        generated_room(8, 0xCAFE1234 + 8 * step, probe=collect_late_positions)
        if len(late_positions[-1]) >= 16:
            break
    assert len(late_positions[-1]) >= 16, (
        f"no 16+ body Void court in 16 seeds: "
        f"{[len(p) for p in late_positions]}")
    assert len(set(late_positions[-1])) == len(late_positions[-1]), (
        f"late wide encounter stacked bodies: {late_positions[-1]}")

    print(f"[enemy-density] PASS Normal early-room hostiles={counts}; "
          f"baseline openings={first_positions}; late unique="
          f"{len(late_positions[-1])}")


if __name__ == "__main__":
    main()
