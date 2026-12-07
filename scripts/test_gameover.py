#!/usr/bin/env python3
"""ROM contract: real combat death is permanent across a cartridge restart."""
import re
import shutil
import tempfile
from pathlib import Path

from pyboy import PyBoy

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()


def font_tiles(text):
    return bytes(0 if char == " " else ord(char) - ord("A") + 11
                 for char in text)


def addr(name):
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(f"missing symbol {name}")
    return int(match.group(1), 16)


RS, PL, EN, SCREEN, TRACK, DEATH_TIMER = map(
    addr,
    ("_run_state", "_player", "_entities", "_loop_current_screen",
     "_music_track_id", "_death_timer"),
)
DS_PHASE = addr("_death_screen_phase")

# death_screen.c: hand-drawn card tiles live in VRAM bank 1 from 0x40;
# the 2x score digits follow the 14 frame/panel tiles.
DS_BG_BASE = 0x40
DS_DIGIT_TOP = DS_BG_BASE + 14
DS_DIGIT_BOT = DS_BG_BASE + 24


def press(pb, button, held=4, released=4):
    pb.button_press(button)
    for _ in range(held):
        pb.tick()
    pb.button_release(button)
    for _ in range(released):
        pb.tick()


def put_fix8(pb, address, pixels):
    raw = pixels << 8
    for i in range(4):
        pb.memory[address + i] = (raw >> (i * 8)) & 0xFF


def put16(pb, address, value):
    pb.memory[address] = value & 0xFF
    pb.memory[address + 1] = (value >> 8) & 0xFF


def boot_fresh_run(pb):
    for _ in range(240):
        pb.tick()
    press(pb, "start")
    for _ in range(30):
        pb.tick()
    press(pb, "a")
    for _ in range(80):
        pb.tick()
    assert pb.memory[SCREEN] == 5, "fresh cartridge did not enter SCREEN_ROOM"


def main():
    with tempfile.TemporaryDirectory(prefix="quintra-death-") as td:
        cart = Path(td) / "quintra.gbc"
        battery = Path(td) / "quintra.sav"
        shutil.copy2(ROM, cart)

        first = PyBoy(str(cart), window="null", cgb=True)
        boot_fresh_run(first)

        # room_enter must already have made a valid suspend before the fatal hit.
        first.memory[0x0000] = 0x0A
        first.memory[0x4000] = 0
        assert bytes(first.memory[0xA000:0xA002]) == b"QS", \
            "fresh room has no suspend record to invalidate"
        first.memory[0x0000] = 0

        # Distinct values make the game-over/meta assertions authoritative.
        put16(first, RS + 14, 4321)
        put16(first, RS + 6, 123)
        first.memory[RS + 16] = 7
        first.memory[PL + 2] = 1
        first.memory[PL + 15] = 0

        # Deliver a fatal hostile projectile through combat_resolve(), then let
        # the cartridge play its complete 50-frame death beat into GAMEOVER.
        px = first.memory[PL + 9] | (first.memory[PL + 10] << 8)
        py = first.memory[PL + 11] | (first.memory[PL + 12] << 8)
        projectile = next(
            EN + i * 28 for i in range(32) if not (first.memory[EN + i * 28 + 1] & 1)
        )
        for i in range(28):
            first.memory[projectile + i] = 0
        first.memory[projectile] = 1       # ENT_PROJECTILE
        first.memory[projectile + 1] = 3   # active + alive, hostile
        # Aim at the 6x6 center-of-mass hurtbox. The hero's head may legally
        # overhang a wall, so top-left injection can despawn against cover.
        put_fix8(first, projectile + 2, px + 5)
        put_fix8(first, projectile + 6, py + 9)
        first.memory[projectile + 14] = 1
        first.memory[projectile + 16] = 20
        first.memory[projectile + 25] = 0x77
        first.memory[projectile + 26] = 4

        saw_fall = False
        for _ in range(180):
            # A legal warm transition may inherit either VRAM bank. Hold the
            # selector on attributes so Game Over must choose tile bank 0
            # before loading its font and drawing, as Pocket hardware requires.
            first.memory[0xFF4F] = 1
            first.tick()
            if not saw_fall and first.memory[DEATH_TIMER]:
                # Permadeath is decided on the frame of the fall, not 50
                # frames later on the card: a power-off during the beat must
                # neither resume the run nor leave the death uncounted.
                saw_fall = True
                first.memory[0x0000] = 0x0A
                first.memory[0x4000] = 0
                assert first.memory[0xA000] != ord("Q"), \
                    "suspend save still valid during the death beat"
                first.memory[0x4000] = 1
                runs_at_fall = first.memory[0xA005] | (first.memory[0xA006] << 8)
                first.memory[0x4000] = 0
                first.memory[0x0000] = 0
                assert runs_at_fall == 1, "death not counted at the fall"
            if first.memory[SCREEN] == 11:
                break
        assert saw_fall, "never observed the death beat"
        assert first.memory[SCREEN] == 11, (
            f"fatal combat never entered SCREEN_GAMEOVER: screen={first.memory[SCREEN]} "
            f"hp={first.memory[PL + 2]} projectile="
            f"{first.memory[projectile]}/{first.memory[projectile + 1]} "
            f"player={px},{py} shot={first.memory[projectile + 3]},"
            f"{first.memory[projectile + 7]}"
        )
        # The dispatcher publishes the new screen id immediately before its
        # banked enter() finishes drawing, recording SRAM, and starting audio.
        # Phase 0: the chibi skull pops up from below (SCY rise), loaded
        # whole into BG VRAM bank 1. An early A press cannot skip it.
        for _ in range(4):
            first.tick()
        assert first.memory[DS_PHASE] == 0, "death did not open on the skull"
        press(first, "a", held=2, released=2)
        assert first.memory[DS_PHASE] == 0, "an early A press skipped the skull"
        for _ in range(30):
            first.tick()
        assert first.memory[0xFF42] in (0, 1, 255), \
            f"skull did not settle: SCY={first.memory[0xFF42]}"
        assert first.memory[DS_PHASE] == 0
        enter_frames = 0
        for enter_frames in range(1, 361):
            first.tick()
            if first.memory[TRACK] == 20:
                break
        assert first.memory[PL + 2] == 0, "game-over did not preserve empty HP"
        assert first.memory[TRACK] == 20, (
            f"game-over did not request track 20: track={first.memory[TRACK]}"
        )
        # Unskipped, the skull hands over to the card on its own (~3.5 s).
        assert enter_frames <= 260, \
            f"skull never handed over to the card: {enter_frames} frames"
        assert first.memory[DS_PHASE] == 1, "card phase not reached"
        # The death card: every visible cell has an intended palette. Text
        # rows carry their own palette and the card art lives in VRAM bank 1,
        # so no stale dungeon attribute byte can tint the score.
        bg_map = 0x9C00 if (first.memory[0xFF40] & 0x08) else 0x9800

        def row_tiles(y, x, n):
            first.memory[0xFF4F] = 0
            return bytes(first.memory[bg_map + y * 32 + x:bg_map + y * 32 + x + n])

        def row_attrs(y, x, n):
            first.memory[0xFF4F] = 1
            out = bytes(first.memory[bg_map + y * 32 + x:bg_map + y * 32 + x + n])
            first.memory[0xFF4F] = 0
            return out

        header = font_tiles("THE SPARK RETURNS")
        assert row_tiles(1, 1, len(header)) == header, "death card header missing"
        assert row_attrs(1, 1, len(header)) == bytes(len(header)), \
            "death card header has a stale palette"
        # Score 4321 as five 2-tile-tall digits in bank 1, gold palette 2.
        digits = [0, 4, 3, 2, 1]
        assert row_tiles(4, 11, 5) == bytes(DS_DIGIT_TOP + d for d in digits), \
            f"big score top row wrong: {list(row_tiles(4, 11, 5))}"
        assert row_tiles(5, 11, 5) == bytes(DS_DIGIT_BOT + d for d in digits), \
            "big score bottom row wrong"
        assert row_attrs(4, 11, 5) == bytes([0x08 | 2] * 5), \
            "big score not in bank-1 gold"
        # First death on a fresh cart is a new best: ribbon on row 6.
        ribbon = font_tiles(" NEW BEST ")
        assert row_tiles(6, 9, len(ribbon)) == ribbon, "NEW BEST ribbon missing"
        assert row_attrs(6, 9, len(ribbon)) == bytes([3] * len(ribbon))
        # A hard Normal death teaches Easy mode where the player needs it.
        easy_hint = font_tiles("PICK EASY AT HERO")
        assert row_tiles(15, 1, len(easy_hint)) == easy_hint, (
            f"Normal death card omitted the Easy hint: {list(row_tiles(15, 1, 17))}"
        )
        # The hero is the real class sprite at 2x: 16 OBJs from bank 1.
        oam = bytes(first.memory[0xFE00:0xFE00 + 16 * 4])
        for i in range(16):
            y, x, tile, attr = oam[i * 4:i * 4 + 4]
            assert tile == i and attr & 0x0F == 0x09 and 0 < y < 160, \
                f"hero OBJ {i} wrong: y={y} x={x} tile={tile} attr={attr:#x}"
        # The doubled tiles must not be blank (they come from the class atlas).
        first.memory[0xFF4F] = 1
        hero_bytes = bytes(first.memory[0x8000:0x8100])
        first.memory[0xFF4F] = 0
        assert any(hero_bytes), "2x hero tiles are blank"

        # Input guard: a fresh A edge in the first frames must not skip the
        # card (the old screen left on any A, so a mashed attack skipped it).
        press(first, "a", held=2, released=2)
        assert first.memory[SCREEN] == 11, "an early A press skipped the card"
        for _ in range(60):
            first.tick()
        assert first.memory[SCREEN] == 11, "death card left without input"

        first.memory[0x0000] = 0x0A
        first.memory[0x4000] = 0
        assert first.memory[0xA000] != ord("Q"), "death left suspend magic valid"
        first.memory[0x4000] = 1
        assert bytes(first.memory[0xA000:0xA002]) == b"QM", \
            "death did not initialize meta records"
        best = first.memory[0xA003] | (first.memory[0xA004] << 8)
        runs = first.memory[0xA005] | (first.memory[0xA006] << 8)
        wins = first.memory[0xA007] | (first.memory[0xA008] << 8)
        assert (best, runs, wins) == (4321, 1, 0), \
            f"death meta drifted: best/runs/wins={(best, runs, wins)}"
        first.memory[0x0000] = 0

        # Exercise the real in-process restart before the separate cold-boot
        # proof. The title, audio master, and title score must recover without
        # relying on emulator power-on register defaults.
        press(first, "start")
        for _ in range(30):
            first.tick()
        assert first.memory[SCREEN] == 1, "warm death restart missed title"
        warm_title = font_tiles("QUINTRA")
        assert bytes(first.memory[
            0x9800 + 4 * 32 + 6:0x9800 + 4 * 32 + 6 + len(warm_title)
        ]) == warm_title, "warm death restart produced a black title"
        assert first.memory[TRACK] == 18, "warm death restart missed title music"
        assert first.memory[0xFF26] & 0x80, "warm death restart disabled audio"

        battery_io = battery.open("w+b")
        first.stop(save=True, ram_file=battery_io)
        battery_io.flush()

        # A true restart must retain records but offer no CONTINUE action.
        battery_io.seek(0)
        second = PyBoy(str(cart), window="null", cgb=True, ram_file=battery_io)
        for _ in range(240):
            second.tick()
        assert second.memory[SCREEN] == 1, "cold boot did not reach title"
        press(second, "a")
        assert second.memory[SCREEN] == 1, "dead run resumed after power cycle"

        second.memory[0x0000] = 0x0A
        second.memory[0x4000] = 1
        persisted_runs = second.memory[0xA005] | (second.memory[0xA006] << 8)
        assert persisted_runs == 1, "death record did not survive power cycle"
        second.memory[0x0000] = 0

        press(second, "start")
        for _ in range(30):
            second.tick()
        # Erase one hero and one enemy tile in bank 0, then deliberately leave
        # VBK on bank 1 while choosing the hero. Room entry must restore bank 0
        # before its atlas uploads or Pocket renders those actors black.
        second.memory[0xFF4F] = 0
        for address in (*range(0x8000, 0x8040), *range(0x8140, 0x8150)):
            second.memory[address] = 0
        second.memory[0xFF4F] = 1
        press(second, "a")
        for _ in range(80):
            second.tick()
        assert second.memory[SCREEN] == 5, "could not start clean run after death"
        second.memory[0xFF4F] = 0
        assert any(second.memory[0x8000:0x8040]), \
            "room loaded the hero atlas into CGB VRAM bank 1"
        assert any(second.memory[0x8140:0x8150]), \
            "room loaded the enemy atlas into CGB VRAM bank 1"
        second.memory[0x0000] = 0x0A
        second.memory[0x4000] = 0
        assert bytes(second.memory[0xA000:0xA002]) == b"QS", \
            "replacement run did not create a fresh suspend"
        second.memory[0x0000] = 0
        second.stop(save=False)
        battery_io.close()

    print(
        f"[gameover] PASS fatal combat + {enter_frames}f entry + "
        "permadeath power cycle + clean restart"
    )


if __name__ == "__main__":
    main()
