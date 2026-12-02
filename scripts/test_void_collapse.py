#!/usr/bin/env python3
"""Live-ROM regression: Void Lord World Collapse has one real safe pocket."""
from test_boss_identity import EN, PL, RS, enter_boss, put16


ENTITY_SIZE = 28
ENT_PROJECTILE = 1
PLAYER_HP_MAX = PL + 1
PLAYER_HP = PL + 2
PLAYER_IFRAMES = PL + 15
PLAYER_SHIELD = PL + 20

# entity_t offsets, retained deliberately by entity.h for emulator tooling.
BOSS_VOLLEY_TIMER = 18
BOSS_COLLAPSE_CHARGING = 21
BOSS_SAFE_SLOT = 22
BOSS_DAMAGE = 26


def clear_projectiles(pb):
    """Keep this test about the scripted blast, not an older bullet."""
    for index in range(32):
        entity = EN + index * ENTITY_SIZE
        if pb.memory[entity] == ENT_PROJECTILE:
            pb.memory[entity] = pb.memory[entity + 1] = 0


def await_boss_max(pb, boss):
    """boss_tick records max HP in ai_data[6] on the boss's first update,
    which lands some frames after enter_boss returns. Reading it earlier
    gives 0."""
    for _ in range(120):
        if pb.memory[boss + 23]:
            return pb.memory[boss + 23]
        pb.tick()
    raise AssertionError("Void Lord never ran its first update")


def resolve_collapse(x, y, safe_slot, easy=False):
    pb, boss = enter_boss(8, keep_open=True)
    clear_projectiles(pb)
    put16(pb, PL + 9, x)
    put16(pb, PL + 11, y)
    pb.memory[PLAYER_HP_MAX] = pb.memory[PLAYER_HP] = 20
    pb.memory[PLAYER_IFRAMES] = 0
    pb.memory[PLAYER_SHIELD] = 0
    pb.memory[RS + 26] = 1 if easy else 0

    # Drive the actual charged branch on the next emulated frame. Slot 4 is
    # intentional: the game must wrap it to the same top-left pocket as 0.
    pb.memory[boss + BOSS_VOLLEY_TIMER] = 0
    pb.memory[boss + BOSS_COLLAPSE_CHARGING] = 1
    pb.memory[boss + BOSS_SAFE_SLOT] = safe_slot
    before = pb.memory[PLAYER_HP]
    # Runtime keeps the stage-authored entity damage for contact/identity but
    # caps repeatable giant shots at the opening three-half-heart lesson.
    blast = min(pb.memory[boss + BOSS_DAMAGE], 3) + 1
    # Boss-entry presentation can own the first frame after the helper gives
    # us the encounter. Wait for the charged branch itself to consume its
    # flag, rather than treating that handoff as a gameplay frame.
    for _ in range(30):
        pb.tick()
        if pb.memory[boss + BOSS_COLLAPSE_CHARGING] == 0:
            break
    after = pb.memory[PLAYER_HP]
    state = (pb.memory[boss + BOSS_VOLLEY_TIMER],
             pb.memory[boss + BOSS_COLLAPSE_CHARGING],
             pb.memory[boss + BOSS_SAFE_SLOT])
    pb.stop(save=False)
    assert state[1] == 0, f"World Collapse did not resolve within 30 frames: {state}"
    return before, after, blast, state


def main():
    safe_before, safe_after, blast, safe_state = resolve_collapse(20, 20, 4)
    unsafe_before, unsafe_after, _, unsafe_state = resolve_collapse(80, 64, 0)
    easy_before, easy_after, _, easy_state = resolve_collapse(80, 64, 0, easy=True)
    assert safe_after == safe_before, (
        f"top-left safe pocket took damage ({safe_before}->{safe_after})"
    )
    assert unsafe_after == unsafe_before - blast, (
        f"World Collapse should hit outside its pocket for {blast}; "
        f"got {unsafe_before}->{unsafe_after}; post-state={unsafe_state}, "
        f"safe-state={safe_state}"
    )
    assert easy_after == easy_before - 1, (
        f"Easy World Collapse should preserve deep testing with one damage; "
        f"got {easy_before}->{easy_after}; post-state={easy_state}"
    )
    # The final boss also recovers one HP on a deliberately slow independent
    # clock. Drive the last beat and prove both the heal and hard max cap.
    pb, boss = enter_boss(8, keep_open=True)
    maximum = await_boss_max(pb, boss)
    pb.memory[boss + 14] = maximum - 2
    pb.memory[boss + 11] = 179
    for _ in range(4):
        pb.tick()
        if pb.memory[boss + 14] == maximum - 1:
            break
    # The CGB runs the game loop in double-speed mode. Depending on where the
    # emulator frame lands, the update immediately after the healing beat can
    # already have advanced the freshly reset counter from 0 to 1. Both are
    # the same six-second gameplay cadence; a larger value means it failed to
    # reset or healed too early.
    assert (pb.memory[boss + 14] == maximum - 1
            and pb.memory[boss + 11] <= 1), (
        "Void Lord did not recover one HP on its 180-beat clock: "
        f"hp={pb.memory[boss + 14]}/{maximum} "
        f"timer={pb.memory[boss + 11]}")
    pb.stop(save=False)

    # Use a fresh encounter for the cap check so a forced near-max heal cannot
    # share an emulator handoff frame with the following synthetic write.
    pb, boss = enter_boss(8, keep_open=True)
    maximum = await_boss_max(pb, boss)
    pb.memory[boss + 14] = maximum
    pb.memory[boss + 11] = 179
    for _ in range(30):
        pb.tick()
        if pb.memory[boss + 11] == 0:
            break
    assert pb.memory[boss + 14] == maximum and pb.memory[boss + 11] == 0, (
        f"Void Lord regeneration exceeded its authored maximum: "
        f"hp={pb.memory[boss + 14]}/{maximum} timer={pb.memory[boss + 11]}")
    pb.stop(save=False)
    print(f"[void-collapse] PASS slot4 wraps to top-left; safe={safe_after}; "
          f"unsafe blast={blast}; easy blast=1; slow regen capped at {maximum}")


if __name__ == "__main__":
    main()
