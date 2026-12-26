#!/usr/bin/env python3
"""A sanctuary-side cache always returns, even before boss qualification."""
import re
from pathlib import Path

from make_stage_states import (
    SCREEN_DIALOG, advance_to_sanctuary, boot_to_stage, select_rom_topology,
    symbol_addresses,
)


ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom" / "working" / "quintra.gbc"
BGT_DOOR = 3
BGT_WALL_CRACK = 24
ROOM_W = 20


def put16(pb, address, value):
    pb.memory[address] = value & 0xFF
    pb.memory[address + 1] = (value >> 8) & 0xFF


def press_until(pb, button, frames, predicate):
    pb.button_press(button)
    try:
        for _ in range(frames):
            pb.tick()
            if predicate():
                return True
    finally:
        pb.button_release(button)
        pb.tick()
    return False


def main():
    select_rom_topology(ROM)
    addrs = symbol_addresses(ROM)
    rs, player, tilemap = (addrs[name] for name in (
        "_run_state", "_player", "_room_tilemap"))
    entities = addrs["_entities"]
    noi = ROM.with_suffix(".noi").read_text()
    match = re.search(r"DEF _room_secret_loot_timer 0x([0-9A-Fa-f]+)", noi)
    assert match, "missing secret-loot timer symbol"
    loot_timer = int(match.group(1), 16)
    # Hold Aim (the default) fires along the last 8-way heading, not the
    # facing byte (#28), so a fixture that faces east must also aim east.
    match = re.search(r"DEF _player_aim_dir 0x([0-9A-Fa-f]+)", noi)
    assert match, "missing player_aim_dir symbol"
    aim_dir = int(match.group(1), 16)
    # Stage 4 is the first dungeon after a village and deterministically puts
    # its sanctuary's obvious crack on the east wall for this fixture seed.
    pb, _ram, _ = boot_to_stage(ROM, addrs, 3, "easy", 3)  # Picsean
    sanctuary = advance_to_sanctuary(pb, addrs, 3)
    cracks = [(x, y) for y in range(17) for x in range(ROOM_W)
              if pb.memory[tilemap + y * ROOM_W + x] == BGT_WALL_CRACK]
    assert cracks, "Stage 4 sanctuary no longer exercises its side cache"
    x, y = cracks[0]
    assert x == ROOM_W - 1 and y not in (8, 9), cracks

    # Shoot the actual wall, then cross its actual off-center threshold.
    put16(pb, player + 9, 132)
    put16(pb, player + 11, y * 8 - 4)
    pb.memory[player + 13] = 1  # FACE_E
    pb.memory[aim_dir] = 2      # east in the 8-way heading
    pb.memory[player + 22] = 0  # fire_cooldown (player_state_t offset 22)
    # The first room iteration after the teleport spans several emulator
    # frames, so a 1-frame tap is never polled. Hold A until the shot exists;
    # the fire cooldown keeps it to one shot.
    def shot_live():
        return any(pb.memory[entities + i * 28] == 1
                   and pb.memory[entities + i * 28 + 1] & 1
                   for i in range(32))
    pb.button_press("a")
    for _ in range(30):
        pb.tick()
        if shot_live():
            break
    pb.button_release("a")
    assert shot_live(), "A did not fire at the sanctuary crack"
    for _ in range(30):
        pb.tick()
    assert pb.memory[tilemap + y * ROOM_W + x] == BGT_DOOR
    put16(pb, player + 9, 136)
    put16(pb, player + 11, y * 8 - 8)
    assert press_until(pb, "right", 120, lambda: pb.memory[rs + 13] == 2), \
        "sanctuary crack did not enter the cache overlay"

    # procgen publishes secret_pending=2 near the start of the banked room
    # build. Wait for room_enter to finish spawning and marking the hoard.
    for _ in range(600):
        timer = pb.memory[loot_timer] | pb.memory[loot_timer + 1] << 8
        if timer:
            break
        pb.tick()

    # A vault greets with the Road Echo companion 36 frames after entry, and
    # the hoard clock rightly pauses while that dialog is up. Dismiss any
    # dialog the way a player would.
    screen = addrs["_loop_current_screen"]

    def dismiss_dialogs():
        for _ in range(20):
            if pb.memory[screen] != SCREEN_DIALOG:
                return
            pb.tick(30)
            pb.button_press("a")
            pb.tick(4)
            pb.button_release("a")
            pb.tick(20)
        raise AssertionError("cache dialog did not dismiss")

    dismiss_dialogs()

    # Every hoard piece shares one visible 24-second clock (#1264, was 12). Marking lives on
    # ai_data[7], while the old per-pickup u8 lifespan is disabled.
    timer = pb.memory[loot_timer] | pb.memory[loot_timer + 1] << 8
    marked = []
    for i in range(32):
        ep = entities + i * 28
        if (pb.memory[ep] == 3 and pb.memory[ep + 1] & 1
                and pb.memory[ep + 24] & 0x80):
            marked.append(ep)
            assert pb.memory[ep + 16] == 0, \
                "secret loot retained its invisible individual expiry"
    assert 1320 < timer <= 1440 and len(marked) >= 8, (
        f"cache did not arm one 24-second hoard clock: timer={timer} "
        f"marked={len(marked)} screen={pb.memory[addrs['_loop_current_screen']]} "
        f"secret={pb.memory[rs + 13]} entities="
        f"{[(pb.memory[entities + i * 28], pb.memory[entities + i * 28 + 1], pb.memory[entities + i * 28 + 17], pb.memory[entities + i * 28 + 24]) for i in range(16)]}"
    )
    # A one-second boundary must play the quiet metallic tick on noise CH4.
    # The secret-found melody owns audio briefly, so sample the next complete
    # clock boundary after its lock has retired. The clock drops one a loop
    # pass, and a frame can hold no pass or two (a short pass right after a
    # long one does not wait), so a per-frame read can step over 601 (#1166):
    # stop one or two counts before the boundary instead.
    def near_boundary(t):
        return t % 60 in (1, 2) and t <= 1380

    def shown_second(t):
        return (t + 59) // 60

    for _ in range(240):
        if near_boundary(timer):
            break
        dismiss_dialogs()
        pb.tick()
        timer = pb.memory[loot_timer] | pb.memory[loot_timer + 1] << 8
    assert near_boundary(timer), (
        f"hoard clock never reached a second boundary: timer={timer} "
        f"screen={pb.memory[screen]}")
    # The adjacent boss door growls on CH4 every 180 animation frames
    # (boss_voice: NR42 0x33, NR43 0x19 here), later in the same pass, so a
    # growl that lands on a boundary frame covers that second's tick. Where
    # it lands moves with loop timing (#1145), so try up to three
    # boundaries and skip one a growl covers; a clean one must tick.
    heard = []
    for _ in range(3):
        pb.memory[0xFF22] = 0
        # Step until the room loop actually crosses the boundary, i.e. the
        # shown second changes; a lag frame can leave the clock on the same
        # value for one emulator frame, and from 602 it takes two passes.
        second = shown_second(timer)
        for _ in range(10):
            pb.tick()
            timer = pb.memory[loot_timer] | pb.memory[loot_timer + 1] << 8
            if shown_second(timer) != second:
                break
        # The frame can end between the tick's two writes (NR42, then NR43):
        # give the second one more frame. A missing tick still reads 0.
        if not pb.memory[0xFF22]:
            pb.tick()
        regs = (pb.memory[0xFF22], pb.memory[0xFF21])
        heard.append(regs)
        if regs == (0x24, 0x51) or regs != (0x19, 0x33):
            break
        for _ in range(70):         # to the next boundary
            if timer % 60 in (1, 2):
                break
            pb.tick()
            timer = pb.memory[loot_timer] | pb.memory[loot_timer + 1] << 8
    assert heard[-1] == (0x24, 0x51), \
        f"secret-vault second boundary lacks its quiet tick: CH4 {heard}"

    # Recreate the reported risk: the optional room was found before the
    # stage mission qualified the adjacent boss threshold.
    pb.memory[rs + 23] = pb.memory[rs + 24] = 0  # stage Sigils
    pb.memory[rs + 27] = 0                       # dungeon objectives
    pb.memory[rs + 28] = 0                       # deep switch/Warden

    # The west cache return shares the sanctuary's boss direction. It must
    # bypass that one progression check and restore the parent graph cell.
    put16(pb, player + 9, 0)
    put16(pb, player + 11, 60)
    returned = press_until(
        pb, "left", 180,
        lambda: pb.memory[rs + 13] == 0 and pb.memory[rs + 1] == sanctuary,
    )
    assert returned, (
        "cache return was mistaken for the locked boss entrance: "
        f"room={pb.memory[rs + 1]} secret={pb.memory[rs + 13]}"
    )
    pb.stop(save=False)
    print("[sanctuary-secret] PASS unqualified boss gate cannot trap cache return")


if __name__ == "__main__":
    main()
