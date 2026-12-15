#!/usr/bin/env python3
"""#542: a Sun Lattice guard pack keeps its bodies when it rolls a capped
specialist primary (Hex Walker, cap 3) under a basilisk leader.

The pinned full-campaign Waystone (stage 7, seed 2064128163) rolls an
ordinary Command pack on main. A hook at new_monsters_post_spawn's entry
rewrites that freshly spawned pack into the roster the issue measured,
(primary 36 Hex Walker, leader 42 Sun Basilisk), before the post-spawn caps
and the lattice basilisk conversion run. Before the fix the leader was
killed and the walkers culled to 3, so the room dropped to 3 guards.
"""

import re
import sys
from pathlib import Path

from quintra_topology import dungeon_size, mission_graph
from test_stage_archetypes import generated_room

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()

ENEMY_FACET_RAM, ENEMY_HEX_WALKER = 33, 36
ENEMY_FUSE_HURLER, ENEMY_SUN_BASILISK, ENEMY_NOX_BASILISK = 41, 42, 43
ROSTER_COMMAND = 3
PUZZLE_SUN_LATTICE = 5
AI_ID = 17          # entity_t.ai_data[0]
STRIDE = 28


def addr(name):
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(f"missing ROM symbol {name}")
    return int(match.group(1), 16)


EN, KIND = addr("_entities"), addr("_room_puzzle_kind")
R_KIND, R_PRIMARY, R_SECONDARY = (addr("_room_roster_kind"),
                                  addr("_room_roster_primary"),
                                  addr("_room_roster_secondary"))
POST = addr("_new_monsters_post_spawn")
POST_BANK, POST_ADDR = POST >> 16, POST & 0xFFFF


def hostiles(pb):
    return [i for i in range(32)
            if pb.memory[EN + i * STRIDE] == 2
            and pb.memory[EN + i * STRIDE + 1] & 1]


# Stage 7 (index 6), a seed whose Waystone is a Sun Lattice on a Command
# roster. Re-picked when the slot picker stopped making every late
# Waystone a Sun Lattice (deep-puzzles PR); search_lattice_seeds() below
# finds another if the roster walk moves again.
STAGE, SEED = 6, 2064128169


def main(stage=None, seed=None):
    stage = STAGE if stage is None else stage
    seed = SEED if seed is None else seed
    waystone = mission_graph(dungeon_size(stage), seed, stage)["waystone"]
    seen = {}

    def rewrite(pb):
        # Fire once, on the Waystone's own population pass.
        if seen or pb.memory[R_KIND] != ROSTER_COMMAND:
            return
        primary, leader = pb.memory[R_PRIMARY], pb.memory[R_SECONDARY]
        ids = []
        for i in hostiles(pb):
            p = EN + i * STRIDE + AI_ID
            if pb.memory[p] == primary:
                pb.memory[p] = ENEMY_HEX_WALKER
            elif pb.memory[p] == leader:
                pb.memory[p] = ENEMY_SUN_BASILISK
            ids.append(pb.memory[p])
        pb.memory[R_PRIMARY] = ENEMY_HEX_WALKER
        pb.memory[R_SECONDARY] = ENEMY_SUN_BASILISK
        seen.update(before=len(ids), ids=ids, was=(primary, leader))

    def pre_cross(pb, _addrs):
        pb.hook_register(POST_BANK, POST_ADDR, rewrite, pb)

    def probe(pb, _tiles):
        assert seen, "hook never saw the Waystone's Command pack"
        assert pb.memory[KIND] == PUZZLE_SUN_LATTICE, "Waystone is not a Sun Lattice"
        ids = [pb.memory[EN + i * STRIDE + AI_ID] for i in hostiles(pb)]
        roster = (pb.memory[R_KIND], pb.memory[R_PRIMARY], pb.memory[R_SECONDARY])
        print(f"[lattice-guards] rolled {seen['was']} -> forced (36, 42); "
              f"bodies {seen['before']} {seen['ids']} -> {len(ids)} {ids}; "
              f"roster {list(roster)}")
        assert len(ids) >= seen["before"], (
            f"lattice guard pack lost bodies: {seen['before']} -> {len(ids)} {ids}")
        for eid in ids:
            assert eid not in (ENEMY_SUN_BASILISK, ENEMY_NOX_BASILISK), \
                "a basilisk beam stayed in the light-puzzle room"
            assert not (ENEMY_FACET_RAM <= eid <= ENEMY_FUSE_HURLER), \
                f"capped specialist {eid} stayed in the guard pack"
        assert len(set(ids)) == 1, f"guard pack is not one themed species: {ids}"
        assert roster[1] == ids[0], "roster primary does not name the pack"

    generated_room(stage, seed, local_room=waystone, pre_cross=pre_cross,
                   probe=probe)
    print("[lattice-guards] PASS capped primary + basilisk leader keeps every guard")


if __name__ == "__main__":
    sys.exit(main())
