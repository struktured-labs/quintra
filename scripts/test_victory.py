#!/usr/bin/env python3
"""ROM contract for intro/ending story presentation and persistent records."""
import re
from pathlib import Path

from pyboy import PyBoy
from quintra_sram import META_BANK, SUSPEND_BANK, sram_byte, sram_read, sram_u16
from quintra_topology import (
    STAGE_BOSS_ROOM, STAGE_START, dungeon_entry_cell, dungeon_size,
)

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()


def addr(name):
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(name)
    return int(match.group(1), 16)


def press(pb, button, held=4, released=4):
    """Hold across several cartridge polls, then create a clean release edge."""
    pb.button_press(button)
    for _ in range(held):
        pb.tick()
    pb.button_release(button)
    for _ in range(released):
        pb.tick()


def wait_screen(pb, screen, want, frames=240):
    """Poking the post-kill state changes bosses_beaten, which invalidates the
    memoized dungeon entry cell; its ~45-frame rebuild can land before the
    screen switch, so wait for the screen rather than a fixed frame count."""
    for _ in range(frames):
        if pb.memory[screen] == want:
            return
        pb.tick()


def main():
    rs = addr("_run_state")
    pl = addr("_player")
    en = addr("_entities")
    tm = addr("_room_tilemap")
    screen = addr("_loop_current_screen")
    frame = addr("_loop_frame_counter")
    pb = PyBoy(str(ROM), window="null", cgb=True)

    def wait_for_room():
        previous = None
        stable = 0
        for _ in range(240):
            pb.tick()
            tiles = bytes(pb.memory[tm + i] for i in range(20 * 17))
            lcd_on = bool(pb.memory[0xFF40] & 0x80)
            committed = not any(value & 0x80 for value in tiles)
            stable = stable + 1 if lcd_on and committed and tiles == previous else 0
            previous = tiles
            if stable >= 10:
                return
        raise AssertionError("post-victory room generation did not settle")

    def clear_hostiles():
        for i in range(32):
            entity = en + i * 28
            if pb.memory[entity] == 2:
                pb.memory[entity] = pb.memory[entity + 1] = 0

    def exit_at(x, y, clear=True):
        if clear:
            clear_hostiles()
        source = (pb.memory[rs + 17], pb.memory[rs + 18], pb.memory[rs + 1])
        pb.memory[pl + 9] = x & 0xFF
        pb.memory[pl + 10] = (x >> 8) & 0xFF
        pb.memory[pl + 11] = y & 0xFF
        pb.memory[pl + 12] = (y >> 8) & 0xFF
        transition_frame = None
        for _ in range(240):
            pb.tick()
            current = (pb.memory[rs + 17], pb.memory[rs + 18], pb.memory[rs + 1])
            loop_frame = pb.memory[frame] | (pb.memory[frame + 1] << 8)
            if transition_frame is None and current != source:
                transition_frame = loop_frame
            elif transition_frame is not None and loop_frame != transition_frame:
                return
        raise AssertionError("Riftwild edge transition did not settle")
    for _ in range(60):
        pb.tick()
    title_page_0 = bytes(pb.memory[0x9800:0x9C00])
    for _ in range(180):
        pb.tick()
    title_page_1 = bytes(pb.memory[0x9800:0x9C00])
    assert title_page_0 != title_page_1, "animated title story did not advance"
    press(pb, "start")
    for _ in range(22):
        pb.tick()
    press(pb, "a")
    for _ in range(52):
        pb.tick()

    # The endurance bot proves a controller-only ninth-boss clear. Here we
    # isolate the ending contract by presenting the exact post-kill state to
    # room_tick, then inspect the cartridge's UI and MBC5 SRAM side effects.
    pb.memory[rs + 1] = STAGE_BOSS_ROOM[-1]
    pb.memory[rs + 10] = 1      # victory flag set by combat
    pb.memory[rs + 11] = 9      # BOSSES_TO_WIN
    pb.memory[rs + 12] = 1      # same boss-kill transaction opens descent
    pb.memory[rs + 46] = 2      # final regional Riftwild
    pb.memory[rs + 47] = 0x90   # region ready + third Warden cleared
    wait_screen(pb, screen, 12)
    assert pb.memory[screen] == 12, "victory flag did not enter SCREEN_VICTORY"

    # The ending is a skippable animation followed by results.
    # Compare BG tilemaps rather than palettes so this cannot pass solely from
    # the ambient colour pulse.
    ending_pages = [bytes(pb.memory[0x9800:0x9C00])]
    for _ in range(180):
        pb.tick()
    ending_pages.append(bytes(pb.memory[0x9800:0x9C00]))
    for _ in range(180):
        pb.tick()
    ending_pages.append(bytes(pb.memory[0x9800:0x9C00]))
    for _ in range(180):
        pb.tick()
    ending_pages.append(bytes(pb.memory[0x9800:0x9C00]))
    assert len(set(ending_pages)) == 4, \
        "animated ending did not change its tilemap between beats"
    # The ending is 960 frames (#326), then the ~915-frame credits roll
    # (#1277); A only acts on the results page.
    beat = addr("_victory_ending_beat")
    for _ in range(1500):
        if pb.memory[beat] == 3:
            break
        pb.tick()
    assert pb.memory[beat] == 3, "animated ending never reached results"
    # The beat flips before the results redraw (LCD off); let it land so the
    # A press below is seen as a fresh edge.
    for _ in range(12):
        pb.tick()

    # victory_enter clears the resumable run in SRAM bank 0 and records the
    # win in meta bank 1. Read both through PyBoy's banked view (#550).
    assert sram_byte(pb, SUSPEND_BANK, 0xA000) != ord("Q"), "victory left suspend save valid"
    assert sram_read(pb, META_BANK, 0xA000, 2) == b"QM", \
        "victory did not initialize meta records"
    wins = sram_u16(pb, META_BANK, 0xA007)
    assert wins >= 1, "victory did not persist a win"

    # The third tableau hands over to results on its 180th frame; sampling
    # on that boundary can still be a frame short of the results page.
    beat = addr("_victory_ending_beat")
    for _ in range(60):
        if pb.memory[beat] == 3:
            break
        pb.tick()
    assert pb.memory[beat] == 3, "ending never settled on results"
    press(pb, "a")
    for _ in range(120):
        pb.tick()
        if (pb.memory[rs + 17] == 0
                and pb.memory[rs + 1] == STAGE_BOSS_ROOM[-1] + 1):
            break
    assert pb.memory[screen] == 5, "A did not enter endless descent from results"
    assert pb.memory[rs + 10] == 0, "endless descent left victory flag latched"
    wait_for_room()

    # Dawn's Verge is not dead postgame lore: results reopen the third return
    # of the final regional Riftwild, avoiding a regenerated/clamped boss
    # arena. The final return resumes at 21; its short south-south-east road
    # reaches the currently live regional gate at 34.
    assert pb.memory[rs + 17] == 1 and pb.memory[rs + 18] == 21, (
        "post-victory descent did not reopen Riftwild "
        f"(room={pb.memory[rs + 1]} world={pb.memory[rs + 17]} "
        f"cell={pb.memory[rs + 18]} screen={pb.memory[screen]})"
    )
    exit_at(72, 232, clear=False)
    assert pb.memory[rs + 18] == 27
    exit_at(72, 232, clear=False)
    assert pb.memory[rs + 18] == 33
    exit_at(232, 60, clear=False)
    assert pb.memory[rs + 18] == 34
    # Since #78 every Riftwild arrival lands on the stage's seeded foyer.
    # bosses_beaten 9 clamps the dungeon's size and start to the Void
    # Sanctum, but the maze and foyer mixes keep the raw count, so the live
    # gate opens a reshuffled Void foyer, not room 221 (which would clamp
    # onto the sealed Void arena).
    seed = int.from_bytes(bytes(pb.memory[rs + 2:rs + 6]), "little")
    last = len(STAGE_BOSS_ROOM) - 1
    foyer = STAGE_START[last] + dungeon_entry_cell(
        dungeon_size(last), seed, pb.memory[rs + 11])
    pb.memory[pl + 9] = 72
    pb.memory[pl + 10] = 0
    pb.memory[pl + 11] = 52
    pb.memory[pl + 12] = 0
    for _ in range(240):
        pb.tick()
        if pb.memory[rs + 17] == 0 and pb.memory[rs + 1] == foyer:
            break
    assert pb.memory[rs + 17] == 0 and pb.memory[rs + 1] == foyer, (
        f"post-victory regional Riftwild gate did not reach the Void foyer "
        f"{foyer}: "
        f"world={pb.memory[rs + 17]} cell={pb.memory[rs + 18]} "
        f"room={pb.memory[rs + 1]} screen={pb.memory[screen]} "
        f"region={pb.memory[rs + 46]} flags={pb.memory[rs + 47]:02x} "
        f"gate_tile={pb.memory[tm + 8 * 20 + 10]} "
        f"hp={pb.memory[pl + 2]} "
        f"player=({pb.memory[pl + 9]}, {pb.memory[pl + 11]})"
    )
    pb.stop(save=False)

    # A fresh cartridge session proves the advertised early-skip contract:
    # START advances to results without leaving victory, A cannot accidentally
    # enter endless descent during a tableau, and a second START retires.
    skip = PyBoy(str(ROM), window="null", cgb=True)
    for _ in range(240):
        skip.tick()
    press(skip, "start")
    for _ in range(22):
        skip.tick()
    press(skip, "a")
    for _ in range(52):
        skip.tick()
    skip.memory[rs + 1] = STAGE_BOSS_ROOM[-1]
    skip.memory[rs + 10] = 1
    skip.memory[rs + 11] = 9
    skip.memory[rs + 12] = 1
    wait_screen(skip, screen, 12)
    assert skip.memory[screen] == 12, "skip fixture did not enter victory"
    # START is ignored for the ending's first 20 frames (and victory_enter
    # itself spends a few frames with the LCD off before the ending counts).
    ending_frame = addr("_reach_queue") + 266  # scratch, spawn_reach.h
    for _ in range(120):
        skip.tick()
        if skip.memory[ending_frame] >= 24:
            break
    tableau = bytes(skip.memory[0x9800:0x9C00])
    press(skip, "a")
    assert skip.memory[screen] == 12, "A entered endless descent before results"
    press(skip, "start")
    assert skip.memory[screen] == 12, "START skipped past results to title"
    # #1277: START skips the ending into the credits roll; START again
    # (after the roll's own 20-frame guard) skips the roll to the results.
    beat = addr("_victory_ending_beat")
    for _ in range(120):
        skip.tick()
        if skip.memory[beat] == 5 and skip.memory[ending_frame] >= 24:
            break
    assert skip.memory[beat] == 5, "START did not skip the ending into the credits"
    press(skip, "start")
    assert skip.memory[screen] == 12, "START skipped past results to title"
    for _ in range(30):
        if skip.memory[beat] == 3 and skip.memory[0xFF40] & 0x80:
            break
        skip.tick()
    assert skip.memory[beat] == 3, "START did not skip the credits to the results"
    results = bytes(skip.memory[0x9800:0x9C00])
    assert results != tableau, "START did not advance ending to results"
    press(skip, "start")
    assert skip.memory[screen] == 1, "second START did not retire to title"
    skip.stop(save=False)
    print("[victory] PASS ending + safe skip + endless route to the Void foyer")


if __name__ == "__main__":
    main()
