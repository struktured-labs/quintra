#!/usr/bin/env python3
"""The Kiln King's armour is readable, and never silently ignores a hit.

Carmelo's Vespine death in Ember Depths once felt like the boss "absorbed
hits near the end" (Cinder Rex, #248). The Kiln King (#1480) keeps the
contract: a player shot that lands on the kiln always does something a
player can see or hear. A stationary shot is placed on every 4 px point of
the 64x48 body in three states, and each point must end one of four ways:

  * damage (the open door, or any brick in a backdraft: HP drops),
  * a choke (a smoking chimney: it chokes),
  * a clink (brick: the shot is taken with a spark; the armour clink
    sounds too unless it is cooling, test_cinder_hit_feedback pins it),
  * a pass (the shot lives on: only over the brick line, where a shot
    flies past the cold chimneys, or outside the drawn body).

A shot taken with no HP lost, no choke and no clink is a silent absorb,
and fails the test.
"""
from test_boss_identity import enter_boss
from test_kiln_king import (
    CHIM, DOOR, KC_CHOKED, KC_COLD, KC_SMOKE, KM_BACKDRAFT, KM_CRACKED, KM_STOKE, box, force,
    fuse, run, shot_at,
)
from test_cinder_hit_feedback import SPARKS

STEP = 4


def outcome(pb, boss, x, y, hero, state):
    """One shot at (x, y), the kiln held in `state` around it."""
    pb.memory[SPARKS] = 0            # it saturates at 255
    hp0, sp0 = pb.memory[boss + 14], 0
    ch0 = [pb.memory[CHIM + k] for k in range(3)]
    e = shot_at(pb, x, y)
    run(pb, boss, 4, hero)
    live = pb.memory[e] == 1 and (pb.memory[e + 1] & 0x11) == 0x11
    pb.memory[e] = pb.memory[e + 1] = 0
    ch1 = [pb.memory[CHIM + k] for k in range(3)]
    if pb.memory[boss + 14] < hp0:
        kind = "damage"
    elif ch1 != ch0:
        kind = "choke"
    elif pb.memory[SPARKS] > sp0:
        kind = "clink"
    elif live:
        kind = "pass"
    else:
        kind = "silent"
    pb.memory[boss + 14] = hp0
    state()
    run(pb, boss, 4, hero)
    return kind


def main():
    pb, boss = enter_boss(2, keep_open=True)
    hero = (16, 120)
    try:
        fuse(pb, boss, hero)
        bx, by = box(pb)

        def shut():
            force(pb, KM_CRACKED, 0)
            pb.memory[DOOR] = 0
            for k in range(3):
                pb.memory[CHIM + k] = KC_COLD

        def opened():
            force(pb, KM_STOKE, 40)          # past the tell: door open
            pb.memory[DOOR] = 1
            for k in range(3):
                pb.memory[CHIM + k] = KC_COLD

        def backdraft():
            force(pb, KM_BACKDRAFT, 2)
            pb.memory[DOOR] = 1
            for k in range(3):
                pb.memory[CHIM + k] = KC_CHOKED

        def smoking():
            shut()
            pb.memory[CHIM + 1] = KC_SMOKE

        totals = {}
        for name, state in (("shut", shut), ("open", opened), ("smoking", smoking),
                            ("backdraft", backdraft)):
            state()
            run(pb, boss, 4, hero)
            kinds = {}
            silent = []
            for y in range(by + 2, by + 46, STEP):
                for x in range(bx + 2, bx + 62, STEP):
                    k = outcome(pb, boss, x, y, hero, state)
                    kinds[k] = kinds.get(k, 0) + 1
                    if k == "silent":
                        silent.append((x - bx, y - by))
                    if k == "pass":
                        # A pass only over the brick line or off the body.
                        assert y < by + 12 or x < bx + 4 or x >= bx + 60 \
                            or (name in ("open", "backdraft")
                                and bx + 22 <= x < bx + 42 and y >= by + 24), \
                            f"{name}: a shot passed through brick at {(x - bx, y - by)}"
            print(f"  {name}: {kinds}")
            assert not silent, f"{name}: silent absorbs at {silent[:8]}"
            totals[name] = kinds
        assert totals["open"].get("damage", 0) >= 6, "the open door took few hits"
        assert totals["smoking"].get("choke", 0) >= 1, "the smoking chimney never choked"
        assert totals["shut"].get("clink", 0) >= 60, "the shut kiln clinked too little"
        # A backdraft softens the whole brick: no clink anywhere on it.
        assert not totals["backdraft"].get("clink"), (
            f"backdraft brick still clinked: {totals['backdraft']}")
        assert totals["backdraft"].get("damage", 0) >= 100, (
            f"backdraft brick took too few hits: {totals['backdraft']}")
    finally:
        pb.stop(save=False)
    print("PASS test_cinder_absorb")


if __name__ == "__main__":
    main()
