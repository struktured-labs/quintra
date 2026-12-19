#!/usr/bin/env python3
"""Pure policy contracts for the controller-only checkpoint trainer."""

from quintra_pyboy_env import ACTION_A, ACTION_B, ACTION_DOWN, ACTION_LEFT, ACTION_UP
from run_pyboy_checkpoints import (
    ACTION_RIGHT, SCREEN_DIALOG, _bfs, _dash, cell_open, controller_action,
    giant_orbit_action, grid_step_action, steps_out_door,
    hostile_firing_action, ordinary_retreat_action, route_to_hostile,
)


def observation(player_x: int, enemy_x: int) -> tuple[dict, dict]:
    obs = {
        "x": player_x,
        "y": 56,
        "tiles": [1] * (20 * 17),
    }
    enemy = {"x": enemy_x, "y": 56}
    return obs, enemy


def main() -> None:
    obs, enemy = observation(40, 80)
    assert hostile_firing_action(obs, enemy, 52) == ACTION_RIGHT, \
        "cardinal in-range target should expose its firing direction"
    assert route_to_hostile(obs, enemy, 52) == 0, \
        "clear in-range firing lane should hold position"
    assert route_to_hostile(obs, enemy, 44) == 0, \
        "short physical weapon should hold inside its real lane"

    obs, enemy = observation(40, 88)
    assert route_to_hostile(obs, enemy, 44) == ACTION_RIGHT, \
        "short physical weapon should close a nominal-but-unhittable gap"

    obs, enemy = observation(16, 112)
    assert hostile_firing_action(obs, enemy, 52) == 0, \
        "out-of-range target must not be reported as fire-ready"
    assert route_to_hostile(obs, enemy, 52) == ACTION_RIGHT, \
        "out-of-range target should still be approached"

    obs, enemy = observation(40, 80)
    enemy["y"] = 80
    assert hostile_firing_action(obs, enemy, 52) == 0, \
        "an off-axis, off-45-degree target is not a firing lane"
    assert route_to_hostile(obs, enemy, 52) != 0, \
        "an off-lane target should trigger alignment movement"

    # Eight-way aim (#202): a target on the 45-degree line is a lane, and
    # the diagonal reach is ~0.7 of the weapon range on each axis.
    obs, enemy = observation(40, 70)
    enemy["y"] = 84
    assert hostile_firing_action(obs, enemy, 52) == ACTION_RIGHT | ACTION_DOWN, \
        "a target on the diagonal should expose the diagonal aim"
    obs, enemy = observation(40, 86)
    enemy["y"] = 100
    assert hostile_firing_action(obs, enemy, 52) == 0, \
        "a diagonal target beyond 0.7 x range must not be fire-ready"

    # A full-height wall removes the direct goal set; the policy must seek a
    # lane rather than falsely reporting that the current pose is fire-ready.
    obs, enemy = observation(40, 80)
    for y in range(17):
        obs["tiles"][y * 20 + 7] = 2
    assert route_to_hostile(obs, enemy, 52) != 0, \
        "covered target should trigger repositioning"

    # Wolfkin's Claw Sword stab reaches ~32 px past the body (#197), so its
    # firing lane is 36 px: stand 30 px off the target.
    obs, enemy = observation(40, 70)
    live = {
        "x": 40, "y": 56, "class_id": 0, "tiles": [1] * (20 * 17),
        "projectiles": [], "hostiles": [{**enemy, "giant": False}],
        "pickups": [], "entered_from": 0xFF,
        "active_charge": 0, "shield_timer": 0, "mp": 0,
    }
    assert controller_action(live, 0) == ACTION_RIGHT | ACTION_A, \
        "first clear-lane beat should face the weak point while attacking"
    assert controller_action(live, 8) == ACTION_A, \
        "later clear-lane beats should turbo fire without advancing"

    live["hostiles"][0]["giant"] = True
    live["x"] = 65
    assert controller_action(live, 7) == ACTION_DOWN, \
        "too-close giant response should orbit instead of firing away"
    # #202: on the body itself (contact damage) the pilot orbits on every
    # beat; the old aimed beat at point-blank range traded hits for hits.
    assert controller_action(live, 9) == ACTION_DOWN, \
        "a hero touching the giant's body should keep orbiting out of it"
    # Clear of the body with a lane open, it holds that lane and fires:
    # an aim tap every 8 frames, neutral turbo A between them (moving with
    # A held would fire along the move instead).
    live["x"] = 40
    assert controller_action(live, 16) == ACTION_RIGHT | ACTION_A, \
        "a giant in lane and clear of its body should get an aimed beat"
    assert controller_action(live, 19) == ACTION_A, \
        "between aim beats the pilot should hold the lane and turbo fire"

    # Direct retreat points left, but the two-cell body is flush with a wall;
    # ordinary contact avoidance must choose the open lower strafe instead of
    # holding a dead direction until the enemy consumes the whole heart bar.
    live["hostiles"][0]["giant"] = False
    live["x"], live["y"] = -2, 40
    live["hostiles"][0]["x"], live["hostiles"][0]["y"] = 12, 40
    assert ordinary_retreat_action(live, live["hostiles"][0]) == ACTION_DOWN, \
        "blocked ordinary retreat should strafe toward open arena space"
    live["x"] = 40
    assert ordinary_retreat_action(live, live["hostiles"][0]) == ACTION_RIGHT, \
        "unblocked ordinary retreat should still move directly away"

    # A room-range champion trapped inside preferred spacing must still take
    # brief, honestly aligned shots. Otherwise a chasing pack can make the
    # audit pilot flee forever while reporting zero player damage.
    live["class_id"] = 3
    live["x"], live["y"] = 40, 56
    live["hostiles"][0]["x"], live["hostiles"][0]["y"] = 80, 56
    assert controller_action(live, 0) == ACTION_RIGHT | ACTION_A, \
        "Picsean close kite lost its aimed firing beat"
    assert controller_action(live, 1) == ACTION_LEFT, \
        "Picsean close kite lost its retreat beat"

    # #814: Sauran's Tail Spike lands about 48 px out. With a room enemy 32 px
    # down an open lane the tank fires; the old 48 px retreat backed it off
    # without firing and left it at 0/18 entry-room clears.
    live["class_id"] = 1
    live["x"], live["y"] = 40, 56
    live["hostiles"][0]["x"], live["hostiles"][0]["y"] = 72, 56
    assert controller_action(live, 0) == ACTION_RIGHT | ACTION_A, \
        "Sauran backed off a room enemy inside its Tail Spike reach"
    # #835: the same for Vespine's Stinger.
    live["class_id"] = 4
    assert controller_action(live, 0) == ACTION_RIGHT | ACTION_A, \
        "Vespine backed off a room enemy inside her Stinger reach"

    live["class_id"] = 0
    live["x"], live["y"] = 40, 32
    live["hostiles"][0]["x"], live["hostiles"][0]["y"] = 80, 56
    assert not controller_action(live, 8) & ACTION_A, \
        "alignment path steps should not masquerade as attacks"

    # #720: a pillar strip one row above the feet row. Feet fit under it, but
    # the body box does not, so the cartridge refuses every pose there. The
    # route must go around it, not hold RIGHT into it forever.
    tiles = [1] * (20 * 17)
    for x in range(4, 12):
        tiles[11 * 20 + x] = 21          # BGT_PILLAR: a full-body blocker
    for x in range(3, 14):
        tiles[14 * 20 + x] = 2           # wall below: no detour underneath
    obs = {"x": 14, "y": 88, "tiles": tiles}
    assert cell_open(tiles, 20, 17, 2, 12), "the start cell is a legal pose"
    assert not cell_open(tiles, 20, 17, 5, 12), \
        "a cell under a full-body blocker is not a legal pose"
    step = route_to_hostile(obs, {"x": 140, "y": 88}, 36)
    assert step != ACTION_RIGHT, \
        "route slid under a pillar strip the body cannot pass (#720)"
    assert step in (ACTION_UP, ACTION_DOWN), \
        f"expected a detour off the blocked row, got {step}"

    # #720: a two-row gap in a pillar column is a real doorway for the 16px
    # hero (feet in the lower row, body in the upper one). It must not read
    # as a wall that splits the room.
    tiles = [1] * (20 * 17)
    for y in range(17):
        if y not in (8, 9):
            tiles[y * 20 + 10] = 21
    assert cell_open(tiles, 20, 17, 9, 9), "the gap pose is legal"
    assert not cell_open(tiles, 20, 17, 9, 8), \
        "a body row on the pillar above the gap is not"
    found, _ = _bfs(tiles, 20, 17, (4, 9), {(14, 9)})
    assert found == (14, 9), "the far side of the gap must be reachable"

    # A pose 4 px off its cell's aligned pose: the aligned pose has a lane,
    # the real one does not. "Already in a firing pose, hold" froze the pilot
    # for good (stage 3 entry, Corvin); it must step onto the lane instead.
    obs = {"x": 46, "y": 68, "tiles": [1] * (20 * 17)}
    enemy = {"x": 80, "y": 56}
    assert not hostile_firing_action(obs, enemy, 36)
    assert route_to_hostile(obs, enemy, 36) == ACTION_UP, \
        "an off-grid pose must step onto its cell's firing lane, not hold"

    # A BFS edge DOWN blocked by a pillar corner 3 px away (stage 1 entry,
    # Wolfkin). Aligning onto the nearer pose (x 110) moved the hero into
    # the next cell, which planned straight back LEFT: a two-cell dither for
    # the rest of the run. The cartridge's corner slide carries the hero
    # round it, so the pilot just holds DOWN.
    tiles = [1] * (20 * 17)
    for row in (11, 12, 13):
        tiles[row * 20 + 15] = 21
    obs = {"x": 107, "y": 72, "tiles": tiles}
    assert grid_step_action(obs, (13, 10), 0, 1) == ACTION_DOWN, \
        "a corner the cartridge slides round must not trigger an alignment step"

    # Mid-fight steps out through a door made two-room shuttles (stage 1 and
    # 3 courts): only a step onto the door frame toward its edge counts.
    tiles = [1] * (20 * 17)
    for row in (8, 9):
        tiles[row * 20 + 19] = 3
    obs = {"x": 145, "y": 56, "tiles": tiles}
    assert steps_out_door(obs, ACTION_RIGHT), "a step onto the east door leaves"
    assert not steps_out_door(obs, ACTION_LEFT), "walking away from a door is fine"
    assert not steps_out_door(obs, ACTION_UP), "walking along a door is fine"
    assert not steps_out_door({"x": 100, "y": 56, "tiles": tiles}, ACTION_RIGHT), \
        "an interior step is not a door exit"
    # Lag and momentum carry a tap 5+ px: at x 136 the next pixel is not
    # on the door yet, but the step still leaves (stage 3 court, Corvin).
    assert steps_out_door({"x": 136, "y": 56, "tiles": tiles}, ACTION_RIGHT), \
        "a step toward the door inside the exit margin leaves"
    # #1388: a hero already on an edge leaves once its body column reaches a
    # door there, so a slide along the edge exits too (stage-1 rune room 12:
    # the fight backed onto the north edge at x 89 and slid west into the
    # door at columns 9-10).
    north = [1] * (20 * 17)
    north[9] = north[10] = 3
    assert steps_out_door({"x": 84, "y": 0, "tiles": north}, ACTION_LEFT), \
        "a slide along the north edge into its door leaves"
    assert not steps_out_door({"x": 84, "y": 0, "tiles": north}, ACTION_RIGHT), \
        "a slide along the edge away from the door stays"
    assert not steps_out_door({"x": 84, "y": 20, "tiles": north}, ACTION_LEFT), \
        "off the edge, a step beside the door is no exit"

    # The pilot's own taps: RIGHT, LEFT, RIGHT inside the cartridge's tap
    # window is an unintended dodge-dash, and from x 110 its lunge reaches
    # the east door mid-fight (balance_rooms stage 3 Corvin left the room
    # 2 of 3 seeds). The re-press is dropped; away from doors it is kept.
    import run_pyboy_checkpoints as pilot
    beats = iter((ACTION_RIGHT, ACTION_LEFT, ACTION_RIGHT) * 2)
    real = pilot._pilot_action
    pilot._pilot_action = lambda obs, elapsed: next(beats)
    try:
        near = {"x": 110, "y": 56, "tiles": tiles, "hostiles": [{"x": 40, "y": 56}]}
        assert [pilot.controller_action(near, t) for t in (0, 2, 4)] == \
            [ACTION_RIGHT, ACTION_LEFT, 0], "a door-bound accidental double tap is dropped"
        far = dict(near, x=60)
        assert [pilot.controller_action(far, t) for t in (0, 2, 4)] == \
            [ACTION_RIGHT, ACTION_LEFT, ACTION_RIGHT], "taps away from doors are untouched"
    finally:
        pilot._pilot_action = real

    # An open dialog takes no room input (#779): the pilot pulses
    # release/A/release/B in 4-frame beats for as long as it stays open,
    # and drops any queued dash so the dash does not fire into the dialog.
    dialog = {"screen": SCREEN_DIALOG, "x": 80, "y": 68, "tiles": [1] * (20 * 17),
              "hostiles": [{"x": 90, "y": 68}], "projectiles": []}
    controller_action(dialog, 0)
    _dash["seq"][:] = [ACTION_RIGHT, 0, ACTION_RIGHT]
    beats = [controller_action(dialog, f) for f in range(4, 68, 4)]
    assert not _dash["seq"], "a queued dash must not survive into a dialog"
    assert beats[:4] == [ACTION_A, 0, ACTION_B, 0], beats
    assert beats.count(ACTION_A) == 4 and beats.count(ACTION_B) == 4, beats
    assert all(b in (0, ACTION_A, ACTION_B) for b in beats), \
        "no movement or chord input while a dialog is open"
    assert [controller_action(dialog, f) for f in range(4, 8)] == [ACTION_A] * 4, \
        "per-frame callers see the same 4-frame beats"

    # #1487: the cart's step test (room_step.c) samples columns x + 2, x + 8
    # and x + 13. With only the edge columns, a one-tile pillar under the
    # body's centre read open: Sauran at x 99 held Up into a column-13
    # pillar for 1,200 frames beside a Fold Star (Void room 213, seed 0x1).
    tiles = [1] * (20 * 17)
    tiles[6 * 20 + 13] = 21                    # pillar, columns 12/14 floor
    room = {"x": 99, "y": 56, "tiles": tiles, "hostiles": [], "projectiles": []}
    assert pilot.pose_open(room, 99, 56), "the hero's own pose is open"
    assert not pilot.pose_open(room, 99, 55), \
        "a pillar under the body's centre column blocks the step up"
    assert pilot.pose_open(room, 89, 55) and pilot.pose_open(room, 110, 55), \
        "a pose clear of the pillar's column stays open"
    tiles[6 * 20 + 13], tiles[8 * 20 + 13] = 1, 2   # wall under the feet centre
    assert not pilot.pose_open(room, 99, 50), \
        "a wall under the feet's centre column blocks the pose"

    # #976: a hazard only at the far end of the routed move (Fold Star
    # tendrils, a Colossus contact box 24 frames out) made standing still
    # win every tie, and the hero froze for 1,000+ frames. With the route's
    # next frames clear, evasion may hold only briefly; a hazard within
    # those frames still holds the hero for as long as it stays.
    pilot.reset_pilot()
    far = {"x": 40, "y": 56, "tiles": [1] * (20 * 17), "hostiles": [],
           "projectiles": [], "hazards": [dict(kind="fold", delay=0,
                                               x0=62, x1=80, y0=60, y1=76)]}
    pads = [pilot.evade_filter(far, ACTION_RIGHT) for _ in range(40)]
    assert pads[0] == 0, "a far hazard still pauses the route at first"
    assert pads[-1] == ACTION_RIGHT, \
        "evasion must not freeze a route whose near frames are clear"
    assert pads.index(ACTION_RIGHT) <= pilot.EVADE_FREEZE_FRAMES + 1, pads
    pilot.reset_pilot()
    near = dict(far, hazards=[dict(kind="fold", delay=0, x0=52, x1=80, y0=60, y1=76)])
    pads = [pilot.evade_filter(near, ACTION_RIGHT) & 0x0F for _ in range(60)]
    assert ACTION_RIGHT not in pads, "a hazard within the next frames keeps holding"
    pilot.reset_pilot()

    # #1483: a Hexa slam warns a 40x40 square centred on the hero's feet.
    # No move leaves it within the evade horizon, so every candidate tied
    # and the hero stood in the middle until it went hot. It must walk the
    # shortest way out instead, whatever the route wanted. The sanctum runs
    # below one room-loop pass a frame, so the horizon covers about 12 px.
    pilot.reset_pilot()
    pilot._pace["rate"] = 0.5
    hero = {"x": 72, "y": 60, "tiles": [1] * (20 * 17), "hostiles": [], "projectiles": []}
    fx, fy = hero["x"] + 8, hero["y"] + 12
    slam = dict(kind="mark", delay=1, x0=fx - 20, x1=fx + 20, y0=fy - 21, y1=fy + 19)
    obs = dict(hero, hazards=[slam])
    for wanted in (0, ACTION_A, ACTION_UP, ACTION_LEFT):
        out = pilot.evade_filter(obs, wanted) & 0x0F
        assert out, f"standing in a warned slam (route {wanted:#x}) must step out, got {out:#x}"
        dx, dy = pilot.pad_delta(out)
        assert pilot.hazard_depth(obs, hero["x"] + dx * 20, hero["y"] + dy * 20) < \
            pilot.hazard_depth(obs, hero["x"], hero["y"]), f"step {out:#x} must head out"
    pilot.reset_pilot()
    pilot._pace["rate"] = 1.0

    print("[controller-policy] PASS cardinal aim + honest approach/retreat"
          " + no routes under full-body blockers + dialogs closed"
          " + evasion holds only for near hazards + walks out of a slam")


if __name__ == "__main__":
    main()
