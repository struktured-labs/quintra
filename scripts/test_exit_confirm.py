#!/usr/bin/env python3
"""Live-ROM contract (#282): two A presses to leave for a new stage.

Walking onto the village's north gate, or onto a Riftwild gate that leads
into a stage, no longer commits. The hero is held there with the destination
name and "A TWICE" on screen:

  * a single A does not leave (it arms: "A AGAIN");
  * B cancels and steps the hero back, staying put;
  * walking away takes the prompt down;
  * A then A leaves.

Village streets (arrival -> market) and the Riftwild gate back into the
village never prompt.
"""
import os

os.environ["QUINTRA_KEEP_EXIT_CONFIRM"] = "1"   # this test owns the prompt

from quintra_topology import STAGE_BOSS_ROOM, VILLAGE_ROOM  # noqa: E402
from test_will_max import PLAYER, addr, boot, press  # noqa: E402
from quintra_vram import vram  # noqa: E402

RS = addr("_run_state")
TILEMAP = addr("_room_tilemap")
STATE = addr("_exit_confirm_state")
MUTE = addr("_attract_mute")
EXIT_SKIP = 0x02            # ATTRACT_MUTE_EXIT_SKIP (exit_confirm.h)
ENTITIES = addr("_entities")
BG_ORIGIN_X = addr("_room_bg_origin_x")
BG_ORIGIN_Y = addr("_room_bg_origin_y")
IDLE, SHOWN, ARMED = 0, 1, 2
GATE_SCREEN = 34            # a Riftwild dungeon-entrance cell
BGT_PORTAL = 34
BGT_AREA_V = 83             # VERDANT HOLLOW starts with V
BGT_AREA_F = 78             # FROST VAULT starts with F
TOWN_ARRIVAL, TOWN_MARKET = 0, 1


def place(pb, x, y):
    """Teleport the hero and advance one frame.

    A PyBoy frame can end inside room_tick while it holds the hero's old
    position, and its write-back then undoes ours: the hero is left exactly
    where it was (#369). Re-write in that case only, so a real move or room
    change by the game is never fought.
    """
    old = (pb.memory[PLAYER + 9], pb.memory[PLAYER + 11])
    room = pb.memory[RS + 1]
    for _ in range(4):
        for off, value in ((9, x), (10, 0), (11, y), (12, 0)):
            pb.memory[PLAYER + off] = value
        tick(pb, 1)
        now = (pb.memory[PLAYER + 9], pb.memory[PLAYER + 11])
        if now != old or (x, y) == old or pb.memory[RS + 1] != room:
            return
    raise AssertionError(f"hero would not move from {old} to {(x, y)}")


def phase(pb):
    """IDLE / SHOWN / ARMED, without the per-frame TOUCHED bit."""
    return pb.memory[STATE] & 0x03


def tick(pb, n):
    for _ in range(n):
        pb.memory[MUTE] &= ~EXIT_SKIP & 0xFF
        pb.memory[PLAYER + 15] = 60      # i-frames: no stray hit moves us
        pb.tick()


def clear_hostiles(pb):
    for i in range(32):
        e = ENTITIES + i * 28
        if pb.memory[e] in (1, 2):
            pb.memory[e] = pb.memory[e + 1] = 0


def bg_tile(pb, x, y):
    ox, oy = pb.memory[BG_ORIGIN_X], pb.memory[BG_ORIGIN_Y]
    return vram(pb, 0, 0x9800 + ((oy + y) & 31) * 32 + ((ox + x) & 31))


def name_on_screen(pb, first_tile):
    return any(bg_tile(pb, x, 3) == first_tile for x in range(20))


def arm_riftwild_gate(pb, after_stage):
    """Stand in Riftwild on a dungeon-entrance gate after `after_stage`."""
    clear_hostiles(pb)
    pb.memory[RS + 1] = STAGE_BOSS_ROOM[after_stage - 1]
    pb.memory[RS + 11] = after_stage
    pb.memory[RS + 17] = 1
    pb.memory[RS + 18] = GATE_SCREEN
    pb.memory[RS + 19] = 0
    pb.memory[TILEMAP + 8 * 20 + 10] = BGT_PORTAL


def check_riftwild_gate():
    pb = boot(0)
    try:
        arm_riftwild_gate(pb, 1)                 # next: stage 2, Verdant Hollow
        room = pb.memory[RS + 1]
        place(pb, 72, 52)
        tick(pb, 20)
        assert phase(pb) == SHOWN, f"no prompt on the stage gate ({phase(pb)})"
        assert pb.memory[RS + 1] == room, "the gate committed on contact"
        assert name_on_screen(pb, BGT_AREA_V), "the prompt does not name VERDANT HOLLOW"

        press(pb, "a")
        tick(pb, 30)
        assert phase(pb) == ARMED, "the first A did not arm the gate"
        assert pb.memory[RS + 1] == room, "a single A left the region"

        press(pb, "b")
        tick(pb, 30)
        assert phase(pb) == IDLE and pb.memory[RS + 1] == room, (
            "B did not cancel and stay")
        assert not name_on_screen(pb, BGT_AREA_V), "B left the prompt on screen"

        place(pb, 72, 52)
        tick(pb, 10)
        assert phase(pb) == SHOWN, "the gate did not prompt again"
        place(pb, 72, 96)                        # walk away
        tick(pb, 10)
        assert phase(pb) == IDLE and pb.memory[RS + 1] == room, (
            "walking away did not take the prompt down")
        assert not name_on_screen(pb, BGT_AREA_V), "the prompt outlived the hero leaving it"

        place(pb, 72, 52)
        tick(pb, 10)
        press(pb, "a")
        tick(pb, 6)
        press(pb, "a")
        tick(pb, 60)
        assert pb.memory[RS + 1] != room and pb.memory[RS + 17] == 0, (
            "A then A did not take the stage gate")
    finally:
        pb.stop(save=False)


def check_village():
    pb = boot(0)
    try:
        # The Riftwild gate into the village is the safe walk: no prompt.
        arm_riftwild_gate(pb, 3)
        place(pb, 72, 52)
        village = VILLAGE_ROOM[3]
        saw_prompt = False
        for _ in range(240):
            tick(pb, 1)
            saw_prompt |= phase(pb) != IDLE
            if pb.memory[RS + 1] == village:
                break
        assert pb.memory[RS + 1] == village, "could not walk into the village"
        assert not saw_prompt, "the gate into the village prompted"
        tick(pb, 150)
        clear_hostiles(pb)

        # North gate: leaves for stage 4, Frost Vault.
        place(pb, 72, 0)
        tick(pb, 10)
        assert phase(pb) == SHOWN, "no prompt on the village's north gate"
        assert pb.memory[RS + 1] == village, "the north gate committed on contact"
        assert name_on_screen(pb, BGT_AREA_F), "the prompt does not name FROST VAULT"
        press(pb, "a")
        tick(pb, 30)
        assert phase(pb) == ARMED and pb.memory[RS + 1] == village, (
            "a single A left the village")
        press(pb, "b")
        tick(pb, 30)
        assert phase(pb) == IDLE and pb.memory[RS + 1] == village, (
            "B did not keep the hero in the village")

        place(pb, 72, 0)
        tick(pb, 10)
        place(pb, 72, 40)                        # walk away
        tick(pb, 10)
        assert phase(pb) == IDLE and pb.memory[RS + 1] == village

        # Village streets stay free: east is the market.
        place(pb, 144, 60)
        for _ in range(90):
            tick(pb, 1)
            assert phase(pb) == IDLE, "a village street prompted"
        assert pb.memory[RS + 19] == TOWN_MARKET, "east did not reach the market"
        place(pb, 0, 60)
        tick(pb, 90)
        assert pb.memory[RS + 19] == TOWN_ARRIVAL

        place(pb, 72, 0)
        tick(pb, 10)
        press(pb, "a")
        tick(pb, 6)
        press(pb, "a")
        tick(pb, 60)
        assert pb.memory[RS + 1] != village, "A then A did not leave the village"
    finally:
        pb.stop(save=False)


def main():
    check_riftwild_gate()
    check_village()
    print("[exit-confirm] PASS stage gates hold on contact, A arms, B and "
          "walking away stay, A A leaves; village streets and the gate home "
          "never prompt")


if __name__ == "__main__":
    main()
