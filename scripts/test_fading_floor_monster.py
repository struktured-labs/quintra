#!/usr/bin/env python3
"""Live-ROM contract (#1492): a fading panel never pins a monster.

lane 5's QA soak saw a Shade frozen for 120+ frames on stage 6. A
fading-floor panel dropped to the void under its right-hand corners. Its
step rule refuses any step while a probe point is on the void, even a step
away, so every step was refused until the floor came back. This is #1026
(the hero's version) for monsters.

The fix (tick_fading, stage_event_hazards.c) moves a body the drop would
pin to the nearest clear spot, through its own step rule, or keeps that
panel's plate when no spot within 8 px is clear.

Two bodies are held in the issue's pose beside panel (4, 10) of the stage-6
event room until the panel drops:
  * a Skeleton (ground walker, the hero's six feet samples): right foot
    column on the panel, feet centre one tile west;
  * an Orc (13 px body, four corners plus midpoints): only its bottom-right
    corner on the panel.
After the drop, each body's own probe points must hold no void, and it may
have moved at most 8 px. On the base ROM both bodies are left on the void.
The hero's #1026 edge rule is test_stage_events' fading_edge_probe.
"""
from test_stage_archetypes import generated_room
from test_stage_events import (BGT_VOID, EN, KIND, PHASE, PL, WORLD_W, addr,
                               clear_entities, put16, world_tile)

ENT_ENEMY = 2
ENEMY_SKELETON, ENEMY_ORC = 3, 4
TX, TY = 4, 10          # the first south-row panel, hazard cursor 4


def probe_points(kind, x, y):
    """The points enemy_try_step tests for this body (enemy_ai.c)."""
    if kind == "ground":
        return [(x + dx, y + dy) for dx in (2, 8, 13) for dy in (8, 15)]
    e = 14
    return [(x + 1, y + 1), (x + e, y + 1), (x + 1, y + e), (x + e, y + e),
            (x + 8, y + 1), (x + 8, y + e), (x + 1, y + 8), (x + e, y + 8),
            (x + 8, y + 8)]


BODIES = (
    # slot, enemy id, hitbox, rule, pose
    (20, ENEMY_SKELETON, 0x88, "ground", (TX * 8 - 9, TY * 8 - 8)),
    (21, ENEMY_ORC, 0xDD, "wide", (TX * 8 - 12, TY * 8 - 10)),
)


def place(pb, slot, eid, hitbox, x, y):
    e = EN + slot * 28
    pb.memory[e] = ENT_ENEMY
    put16(pb, e + 3, x)
    put16(pb, e + 7, y)
    pb.memory[e + 14] = 40          # hp: nothing kills it mid-test
    pb.memory[e + 17] = eid
    pb.memory[e + 25] = hitbox


def pos(pb, slot):
    e = EN + slot * 28
    return (pb.memory[e + 3] | (pb.memory[e + 4] << 8),
            pb.memory[e + 7] | (pb.memory[e + 8] << 8))


def body_probe(slot, eid, hitbox, rule, pose):
    def probe(pb, _tiles):
        pb.memory[addr("_run_state") + 26] = 1
        assert pb.memory[KIND] == 4, "seeded Shadow event did not prepare"
        assert pb.memory[WORLD_W] > 160 or TX == 4
        x, y = pose
        if rule == "ground":
            assert (x + 13) // 8 == TX and (x + 8) // 8 == TX - 1
        else:
            assert (x + 14) // 8 == TX and (x + 8) // 8 == TX - 1
            assert (y + 14) // 8 == TY and (y + 8) // 8 == TY - 1
        clear_entities(pb)
        place(pb, slot, eid, hitbox, x, y)
        # The hero waits well east of the panel.
        put16(pb, PL + 9, TX * 8 + 64)
        pb.memory[PL + 2] = 8
        dropped = None
        for _ in range(900):
            pb.tick()
            pb.memory[PL + 2] = 8
            phase = pb.memory[PHASE]
            if phase == 4 or (phase == 3 and world_tile(pb, TX, TY) == BGT_VOID):
                dropped = world_tile(pb, TX, TY) == BGT_VOID
                break
            # Hold the pose through the warning (AI could walk it off). Not
            # in the drop phase: a frame can end between the nudge and the
            # tile write, and re-placing there would undo the nudge.
            if phase < 3:
                place(pb, slot, eid, hitbox, x, y)
        assert dropped is not None, "fading floor never reached its drop"
        for _ in range(4):      # let the drop's VBlank write finish
            pb.tick()
        assert world_tile(pb, TX, TY) == BGT_VOID or not dropped
        bx, by = pos(pb, slot)
        on_void = [(px, py) for px, py in probe_points(rule, bx, by)
                   if world_tile(pb, px // 8, py // 8) == BGT_VOID]
        print(f"[fading-monster] {rule}: pose ({x}, {y}) -> ({bx}, {by}); "
              f"panel {'dropped' if dropped else 'kept its plate'}; "
              f"probe points on the void {on_void}")
        assert not on_void, (
            f"a fading panel pinned the {rule} body at ({bx}, {by}): its "
            f"probe points {on_void} are on the void, so every step is refused")
        assert abs(bx - x) <= 8 and abs(by - y) <= 8, (
            f"the {rule} body moved more than 8 px: ({x}, {y}) -> ({bx}, {by})")
        assert dropped, (
            f"the panel kept its plate beside the {rule} body though open "
            f"floor surrounds it (the nudge found nowhere to go)")
    return probe


def main():
    for body in BODIES:
        generated_room(5, local_room=5, probe=body_probe(*body))
    print("[fading-monster] PASS a dropping panel moves the Skeleton and the "
          "Orc off the void (#1492)")


if __name__ == "__main__":
    main()
