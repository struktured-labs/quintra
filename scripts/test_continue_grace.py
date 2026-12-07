#!/usr/bin/env python3
"""A title Continue holds the resumed room still for 1.5 s (#472).

New Game plays the walk-in vignette, so the player is oriented when control
arrives. Continue drops them straight into the suspended room, and the
stage-1 foyer's Hornet swarm used to reach an idle hero about two seconds
after the room appeared. The title now arms `room_continue_hold`
(ROOM_CONTINUE_HOLD_FRAMES); enemy_update returns early while it drains.

For Vespine (the issue's hero) and Wolfkin:
  * start a run, let the stage-1 foyer write the suspend record,
  * check a New Game never arms the hold,
  * cold boot that battery and CONTINUE from the power-on title,
  * while the hold drains (1.5 s of live room frames) no enemy moves,
  * an idle hero loses no HP during the hold plus 20 frames,
  * the hold drains: enemies move again by +200 frames.
"""
import io
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pyboy import PyBoy  # noqa: E402
from make_stage_states import new_emulator, symbol_addresses  # noqa: E402
from quintra_vignettes import mute_after_class_select  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc")).resolve()
TITLE, ROOM = 1, 5
ENT_ENEMY, EF_ACTIVE, ENTITY_SIZE = 2, 0x01, 28
HEROES = {0: "Wolfkin", 4: "Vespine"}
ROOM_CONTINUE_HOLD = 90   # src/game/room.h ROOM_CONTINUE_HOLD_FRAMES
# The hold, plus the swarm's travel from a standstill: nothing can reach an
# idle hero before this many live room frames.
SAFE_FRAMES = ROOM_CONTINUE_HOLD + 20
FAIL = []


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


def until(pb, pred, limit):
    for _ in range(limit):
        if pred():
            return True
        pb.tick()
    return pred()


def battery(pb):
    m = pb.memory
    m[0x0000] = 0x0A
    m[0x4000] = 0
    data = bytes(m[0xA000:0xC000])
    m[0x0000] = 0
    return data


def enemies(pb, a):
    """(slot, x, y) of every live enemy body."""
    m, out = pb.memory, []
    for i in range(32):
        base = a["_entities"] + i * ENTITY_SIZE
        if m[base] == ENT_ENEMY and m[base + 1] & EF_ACTIVE:
            x = m[base + 3] | (m[base + 4] << 8)
            y = m[base + 7] | (m[base + 8] << 8)
            out.append((i, x, y))
    return out


def run(cls, a):
    name = HEROES[cls]
    scr = a["_loop_current_screen"]
    hold = a["_room_continue_hold"]

    pb, _ = new_emulator(ROM)
    try:
        pb.tick(240)
        pb.button("start")
        pb.tick(30)
        for _ in range(cls):
            pb.button("down")
            pb.tick(8)
        pb.button_press("a")
        pb.tick(6)
        pb.button_release("a")
        mute_after_class_select(pb, ROM, settle=0)
        check(until(pb, lambda: pb.memory[scr] == ROOM, 900), f"{name}: New Game reaches the foyer")
        check(pb.memory[hold] == 0, f"{name}: New Game does not arm the Continue hold")
        # The suspend record lands a beat after the room appears.
        until(pb, lambda: battery(pb)[:2] == b"QS", 300)
        save = battery(pb)
        check(save[:2] == b"QS", f"{name}: foyer entry wrote a suspend record")
    finally:
        pb.stop(save=False)

    resume(name, save, a, control=False)
    if cls == 0:
        resume(name, save, a, control=True)


def resume(name, save, a, control):
    """Cold boot the battery, CONTINUE, and watch the first room seconds.

    control=True zeroes the hold as the room goes live: the old behaviour,
    which must show enemies moving in the same window (the test can see it).
    """
    scr = a["_loop_current_screen"]
    hold = a["_room_continue_hold"]
    hp = a["_player"] + 2
    tag = f"{name} (control, no hold)" if control else name
    pb = PyBoy(str(ROM), window="null", sound_emulated=False, cgb=True,
               ram_file=io.BytesIO(save + bytes(len(save) * 3)))
    try:
        check(until(pb, lambda: pb.memory[scr] == TITLE, 2400), f"{tag}: cold boot reaches the title")
        pb.tick(90)
        pb.button_press("a")
        pb.tick(3)
        pb.button_release("a")
        check(until(pb, lambda: pb.memory[scr] == ROOM, 600), f"{tag}: CONTINUE enters the room")
        check(pb.memory[hold] == ROOM_CONTINUE_HOLD,
              f"{tag}: Continue armed the hold ({pb.memory[hold]} frames)")
        # The hold drains from the first live room frame, after room_enter
        # has populated and settled the entity table.
        check(until(pb, lambda: pb.memory[hold] == ROOM_CONTINUE_HOLD - 1, 240),
              f"{tag}: the room tick starts draining the hold")
        if control:
            pb.memory[hold] = 0
        start = enemies(pb, a)
        hp0 = pb.memory[hp]
        check(len(start) > 0, f"{tag}: the foyer has {len(start)} live enemies")
        moved_early, lost, first_hit = [], 0, None
        for f in range(200):
            pb.tick()
            if f < ROOM_CONTINUE_HOLD - 2:
                now = dict((s, (x, y)) for s, x, y in enemies(pb, a))
                moved_early += [s for s, x, y in start if s in now and now[s] != (x, y)]
            if pb.memory[hp] < hp0 and first_hit is None:
                first_hit = f
            if f < SAFE_FRAMES and pb.memory[hp] < hp0:
                lost = max(lost, hp0 - pb.memory[hp])
        if control:
            check(len(set(moved_early)) > 0, f"{tag}: without the hold enemies move "
                                             f"in the same window ({len(set(moved_early))} moved)")
            return
        check(not moved_early, f"{tag}: no enemy moved while the hold lasted "
                               f"(moved: {sorted(set(moved_early))})")
        check(lost == 0, f"{tag}: idle hero lost no HP in the first {SAFE_FRAMES} "
                         f"live frames (lost {lost}; first hit at +{first_hit})")
        check(pb.memory[hold] == 0, f"{tag}: the hold has drained")
        end = dict((s, (x, y)) for s, x, y in enemies(pb, a))
        moved = [s for s, x, y in start if s in end and end[s] != (x, y)]
        check(len(moved) > 0, f"{tag}: enemies move again after the hold ({len(moved)} moved)")
    finally:
        pb.stop(save=False)


def main():
    a = symbol_addresses(ROM)
    m = re.search(r"DEF _room_continue_hold 0x([0-9A-Fa-f]+)",
                  ROM.with_suffix(".noi").read_text())
    if not m:
        sys.exit("missing ROM symbol _room_continue_hold")
    a["_room_continue_hold"] = int(m.group(1), 16)
    for cls in HEROES:
        run(cls, a)
    if FAIL:
        print(f"{len(FAIL)} failure(s)")
        sys.exit(1)
    print("continue grace OK")


if __name__ == "__main__":
    main()
