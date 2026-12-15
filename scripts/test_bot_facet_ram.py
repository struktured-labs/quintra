#!/usr/bin/env python3
"""The balance bot's Facet Ram policy matches the cart (#203 seed 2).

Seed 2 (run 2, seed 2064128723) killed Wolfkin in a stage-1 Facet Ram
room. The bot took the right idea, attack from the rear rune, and lost two
ways:

* It held A from a 46-54px gap. A held stab roots Wolfkin, and from the
  rear the stab lands only at a 24-40px gap, so it swung at air while the
  Ram walked to the wall.
* From the Ram's front it routed straight to the rear lane, through the
  Ram's body. At a wall the rear lane was clamped into the wall, so the
  same straight route ended the run on two contact hits.

Part 1 pins the cart side with PyBoy: Wolfkin and a Ram both held in
place, the Ram's facing locked. A rear stab at the bot's
FACET_RAM_MELEE_GAP lands, one at 52px does not, and the armored front
rejects it. Part 2 runs the bot's own facet_ram_keys under lupa, with
stub routing: it does not swing out of reach or point-blank, attacks
inside the gate, goes round the Ram instead of through it, and leaves
the rear lane before the Ram's rear shot.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

BOT = (ROOT / "scripts/quintra_balance_bot.lua").read_text()
KEY_A, KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN = 0x01, 0x10, 0x20, 0x40, 0x80
ENEMY_FACET_RAM = 33
GOAL_TAG = 0x1000  # stub body_goal_step returns GOAL_TAG; goal lands in globals


def melee_gap() -> int:
    m = re.search(r'QUINTRA_BOT_RAM_MELEE_GAP"\) or ""\) or (\d+)', BOT)
    assert m, "FACET_RAM_MELEE_GAP default not found in the bot"
    return int(m.group(1))


def min_gap() -> int:
    m = re.search(r"^FACET_RAM_MIN_GAP = (\d+)", BOT, re.M)
    assert m, "FACET_RAM_MIN_GAP not found in the bot"
    return int(m.group(1))


# ---------------------------------------------------------------- cart side
def rear_stab_damage(gap: int, facing: int, frames: int = 72) -> int:
    """Wolfkin holds A+LEFT at a Ram `gap` px to its west, both pinned."""
    import test_wolfkin_longsword as t
    st, timer = t.ent_off("state"), t.ent_off("timer")
    pb = t.boot(0)
    try:
        t.clear_arena(pb)
        t.drop_hp(pb, full=False)   # no beam: blade only
        px, py = t.player_xy(pb)
        ram = t.spawn_foe(pb, px - gap, py + 2, hp=60, eid=ENEMY_FACET_RAM)
        spots = t.pin_spots(pb, [ram])
        pb.memory[t.PLAYER + 22] = 0
        pb.button_press("left")
        pb.button_press("a")
        for _ in range(frames):
            pb.memory[ram + st] = facing      # 6 = west: hero is behind it
            pb.memory[ram + timer] = 200      # no re-roll of the facing
            pb.memory[ram + 18] = 200         # ai_data[1]: hold its rear shot
            t.put16(pb, t.PLAYER + 9, px)
            t.put16(pb, t.PLAYER + 11, py)
            t.tick_pinned(pb, 1, [ram], spots)
        pb.button_release("a")
        pb.button_release("left")
        return 60 - pb.memory[ram + 14]
    finally:
        pb.stop(save=False)


def test_cart_rear_reach_matches_gate():
    for gap in (min_gap(), melee_gap()):
        assert rear_stab_damage(gap, facing=6) > 0, (
            f"rear stab at the bot's {gap}px gate edge no longer lands")
    # 48px is the blade's reach edge: whether it lands there depends on the
    # boot's frame phase (main 2f0ee39c: 0/0/0/9 damage at +0..3 ticks), so
    # a one-tick timing shift flipped this control (#1306). 52px misses at
    # every phase on main and on #1306; the gate (36px) lands at every one.
    assert rear_stab_damage(52, facing=6) == 0, (
        "rear stab now lands at 52px: widen FACET_RAM_MELEE_GAP")
    assert rear_stab_damage(40, facing=2) == 0, "front armor took a stab"


# -------------------------------------------------------------- policy side
def policy():
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute(f"""
        KEY_A, KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN = {KEY_A}, {KEY_RIGHT}, {KEY_LEFT}, {KEY_UP}, {KEY_DOWN}
        QUINTRA_ARENA_W, QUINTRA_ARENA_H = 160, 136
        -- One-tile wall ring: cells are body cells (2x2 tiles), as in the bot.
        function body_walkable(cx, cy)
            return cx >= 2 and cy >= 2 and cx <= 19 and cy <= 16
        end
        function projectile_lane_clear() return true end
        function body_goal_step(px, py, gx, gy)
            goal_x, goal_y = gx, gy
            return {GOAL_TAG}
        end
    """)
    a = BOT.index("FACET_RAM_MELEE_GAP = ")
    lua.execute(BOT[a:BOT.index("while frames < LIMIT do", a)])
    return lua


def keys_for(lua, px, py, ram_x, ram_y, facing, style="claw", clock=200):
    target = lua.table_from({"x": ram_x, "y": ram_y, "state": facing,
                             "clock": clock})
    g = lua.globals()
    g.goal_x = g.goal_y = None
    k = g.facet_ram_keys(px, py, ram_x - px, ram_y - py, target, style)
    return k, g.goal_x, g.goal_y


def test_policy_out_of_reach_walks_in():
    lua = policy()
    # Seed 2 frames 6589-6645: Ram faces west at the wall, hero 46px east.
    k, gx, _ = keys_for(lua, 54, 37, 8, 38, 6)
    assert k == GOAL_TAG, f"swung from 46px (keys {k:#x})"
    assert gx == 8 + 24, f"did not walk to the rear lane (goal x {gx})"


def test_policy_inside_gate_attacks():
    lua = policy()
    k, _, _ = keys_for(lua, 8 + melee_gap(), 37, 8, 38, 6)
    assert k == KEY_A + KEY_LEFT, f"no rear stab inside the gate (keys {k:#x})"


def test_policy_wall_rear_never_crosses_body():
    lua = policy()
    # Seed 2 frame 6656: Ram at the west wall turns east, toward the hero.
    k, gx, gy = keys_for(lua, 54, 35, 8, 38, 2)
    assert k == GOAL_TAG
    assert gx > 8 + 16, f"routed past the Ram's body to x {gx}"
    assert abs(gy - 38) >= 16, f"standoff on the Ram's facing row (y {gy})"


def test_policy_open_rear_goes_round():
    lua = policy()
    # Ram mid-room facing the hero (seed-2 frames 7605-8005): step off its
    # line first, never straight through it to the open rear lane...
    k, gx, gy = keys_for(lua, 120, 70, 70, 70, 2)
    assert k == GOAL_TAG and (gx, gy) == (120, 70 + 32), (gx, gy)
    # ...then along that flank line until past its body (cutting the corner
    # crossed a Ram walking at the hero: run 4's room-0 deaths)...
    k, gx, gy = keys_for(lua, 120, 102, 70, 70, 2)
    assert k == GOAL_TAG and (gx, gy) == (70 - 24, 70 + 32), (gx, gy)
    # ...and once behind it, in to the rear lane.
    k, gx, gy = keys_for(lua, 50, 102, 70, 70, 2)
    assert k == GOAL_TAG and (gx, gy) == (70 - 24, 70), (gx, gy)


def test_policy_point_blank_backs_out():
    lua = policy()
    # Behind the Ram but 9px off: the stab would spawn past the body.
    k, gx, _ = keys_for(lua, 8 + 9, 37, 8, 38, 6)
    assert k == GOAL_TAG and gx == 8 + 24, f"swung point-blank (keys {k:#x}, goal {gx})"


def test_policy_ranged_close_rear_backs_off():
    lua = policy()
    # Weekly seed 1 room 8 (#203): Corvin 10-16px behind a Ram held
    # Right+A / Down+A and walked into its body. Back off to the rear spot.
    for gap in (10, 16):
        for style in ("ranged", "lunge"):
            k, gx, _ = keys_for(lua, 8 + gap, 38, 8, 38, 6, style=style)
            assert k == GOAL_TAG and gx == 8 + 24, (
                f"{style} fired from {gap}px into the body (keys {k:#x})")
    # From the rear spot itself it fires.
    k, _, _ = keys_for(lua, 8 + 24, 38, 8, 38, 6, style="ranged")
    assert k == KEY_A + KEY_LEFT, f"ranged did not fire from 24px (keys {k:#x})"


def test_policy_barely_behind_goes_round():
    lua = policy()
    # Weekly seed 1 room 8 (#203): a Ram walking east at y 110, Picsean
    # 4px "behind" it and 26px above. Stepping down onto its row walked into
    # the body; take the flank line until clear of it instead.
    k, gx, gy = keys_for(lua, 70, 84, 74, 110, 2, style="ranged")
    assert k == GOAL_TAG and gy != 110, f"stepped onto the Ram's row (goal {gx},{gy})"
    assert abs(gy - 110) >= 24, f"not on a flank line (goal y {gy})"
    # Once clear of the body, in to the rear lane.
    k, gx, gy = keys_for(lua, 50, 78, 74, 110, 2, style="ranged")
    assert k == GOAL_TAG and (gx, gy) == (74 - 24, 110), (gx, gy)


def test_policy_leaves_rear_lane_before_the_shot():
    lua = policy()
    # Inside the gate, but the Ram's rear shot is 10 frames out (its
    # ai_data[1] countdown): step off the lane instead of standing in it.
    k, gx, gy = keys_for(lua, 8 + melee_gap(), 37, 8, 38, 6, clock=10)
    assert k == GOAL_TAG, f"stood in the rear lane on the shot beat (keys {k:#x})"
    assert abs(gy - 38) >= 24, f"did not leave the lane (goal y {gy})"
    # Same spot once the shot has gone: strike.
    k, _, _ = keys_for(lua, 8 + melee_gap(), 37, 8, 38, 6, clock=110)
    assert k == KEY_A + KEY_LEFT


def lane_guard(lua, px, py, bodies, skip=None, spike_below_y=None):
    """facet_ram_lane_away over a fake entity table: bodies = [(kind, x, y,
    facing, clock)], one per slot from 0. ``spike_below_y``: every pose with
    y >= it stands on a spike."""
    mem = {}
    en = 0xC100
    for i, (kind, x, y, facing, clock) in enumerate(bodies):
        p = en + i * 28
        mem.update({p: 2, p + 1: 1, p + 3: x, p + 7: y, p + 15: facing,
                    p + 17: kind, p + 18: clock})
    g = lua.globals()
    g.EN = en
    lua.execute("function can_step() return true end")
    g.spike_y = spike_below_y if spike_below_y is not None else 10000
    lua.execute("function body_on_spike(x, y) return y >= spike_y end")
    g.emu = lua.table_from({"read8": lambda _self, a: mem.get(a, 0)})
    return g.facet_ram_lane_away(px, py, skip)


def test_escort_ram_lane_guard():
    lua = policy()
    reaper = (34, 120, 30, 0, 0)
    # Hunt room (#203): an escort Ram facing west at (60,80) is 10 frames
    # from its rear shot; the hero fights the Reaper 3px off its rear lane.
    k = lane_guard(lua, 100, 83, [reaper, (33, 60, 80, 6, 10)])
    assert k == KEY_DOWN, f"stayed in the escort Ram's rear lane (keys {k})"
    # Shot not due yet, or hero in front of it, or well off the lane: clear.
    assert lane_guard(lua, 100, 83, [reaper, (33, 60, 80, 6, 80)]) is None
    assert lane_guard(lua, 30, 83, [reaper, (33, 60, 80, 6, 10)]) is None
    assert lane_guard(lua, 100, 100, [reaper, (33, 60, 80, 6, 10)]) is None
    # The targeted Ram is facet_ram_keys' job, not the guard's.
    assert lane_guard(lua, 100, 83, [reaper, (33, 60, 80, 6, 10)], skip=1) is None
    # No live Reaper: an ordinary Ram room keeps main's behaviour.
    assert lane_guard(lua, 100, 83, [(33, 60, 80, 6, 10)]) is None
    # A Ram facing north at (60,40): its rear lane runs south along x.
    assert lane_guard(lua, 55, 90, [reaper, (33, 60, 40, 0, 5)]) == KEY_LEFT
    # #945: the step out of the lane lands on a spike (Mire room 97). The
    # hazard sanitizer strips it, and the guard re-picked it every frame:
    # 6000+ frames frozen holding A. Take the other side instead.
    k = lane_guard(lua, 100, 83, [reaper, (33, 60, 80, 6, 10)], spike_below_y=84)
    assert k == KEY_UP, f"guard stepped onto the spike (keys {k})"
    # Both sides spiked: no step (the fight goes on) rather than a frozen one.
    assert lane_guard(lua, 100, 83, [reaper, (33, 60, 80, 6, 10)],
                      spike_below_y=0) is None


def main():
    for fn in (test_policy_out_of_reach_walks_in, test_policy_inside_gate_attacks,
               test_escort_ram_lane_guard,
               test_policy_wall_rear_never_crosses_body,
               test_policy_open_rear_goes_round, test_policy_point_blank_backs_out,
               test_policy_leaves_rear_lane_before_the_shot,
               test_policy_ranged_close_rear_backs_off,
               test_policy_barely_behind_goes_round,
               test_cart_rear_reach_matches_gate):
        fn()
        print(f"  ok {fn.__name__}")
    print("[bot-facet-ram] PASS rear gate matches cart reach; wall rear never crosses the body")


if __name__ == "__main__":
    main()
