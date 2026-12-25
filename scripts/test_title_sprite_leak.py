#!/usr/bin/env python3
"""Title OAM must not keep the fight that just killed the player.

GAME OVER hides sprites by clearing the LCDC bit and leaves shadow OAM
alone. The title then enables sprites for its five champions (objects
0..19). Anything still sitting in slots 20..39 is drawn on top of the menu.

On the Crystal Colossus that is both halves of the owner's capture: the
body's bottom row (tiles 52..55, or 140..143 while the refraction pose is
showing) sits on PRESS START, and the boss pellets
that were drawn first (tile 208, plus an impact spark at tile 33) remain
as the stray dots around the logo. A death that only produced one of those
does not prove the title clears the other.

Palette RAM has the same shape of leak. The title reloads BG palettes 0
and 7 and OBJ palettes 1..5, and used to leave the fight in the rest:
dungeon BG 1..4, the crack glow, the HUD's Will and MP colors, plus the
skeleton, Colossus, and orc OBJ palettes. A return to the title must match
a fresh boot's eight BG and eight OBJ palettes exactly, and, once the
pulse lines up, the pixels. The first room after New Game and after
Continue must match a fresh run's palettes too.
"""
import shutil
import tempfile
from pathlib import Path

from pyboy import PyBoy
from quintra_sram import SUSPEND_BANK, sram_read
from test_boss_identity import EN, PL, ROM, addr, enter_boss

SCREEN = addr("_loop_current_screen")

ROOT = Path(__file__).resolve().parent.parent
OAM = 0xFE00
CLASS_BASE = 0
WALK_BASE = 82
STRIDE = 4
SETTLE = 16
OUT = ROOT / "tmp" / "title-sprite-leak"
# The OBJ Colossus body: stage 6's Duskharrow draws its 4x5 bank-1 body
# from tile 40 (the stage-5 Mire Heart's 24-tile grid until Bogheart, #1575). Stage 1 was the 4x4 SPR_BOSS_BIG (40..55) until
# Harkstone (#1445) became a BG-tile stone, and stage 4 the Spider's 6x4
# quad until the Frost Wyrm (#1505) did too. The refraction pose uses
# bank-1 OBJ 128..143.
BODY_LO = 40
BODY_HI = 63
POSE_B_LO = 128
POSE_B_HI = 143
# Boss rooms replace the resident atlas at 208..223 with shot art
# (pellet, orb, seed, bolt, crescent, and the split frames). Ordinary
# bullets are 28/29; the impact spark is 33.
BOSS_SHOT_TILES = set(range(208, 224))
BULLET_TILES = {28, 29, 33}
PROJECTILE_TILES = BOSS_SHOT_TILES | BULLET_TILES


def font_tiles(text):
    return bytes(0 if char == " " else ord(char) - ord("A") + 11 for char in text)


def press(pb, button, held=12, released=6):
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


def wait_screen(pb, screen, limit, label):
    for _ in range(limit):
        pb.tick()
        if pb.memory[SCREEN] == screen:
            return
    raise AssertionError(
        f"{label} never reached screen {screen}; now {pb.memory[SCREEN]}"
    )


def settle_title(pb):
    """Advance a fixed number of frames after the title screen is current.

    Boot and the game-over transition both run title_enter and one
    title_draw inside the frame that first publishes SCREEN_TITLE. The
    same extra frame count then lands on the same palette pulse and
    champion pose, so the framebuffer itself is comparable.
    """
    for _ in range(SETTLE):
        pb.tick()


def oam_bytes(pb, index):
    base = OAM + index * 4
    return tuple(pb.memory[base:base + 4])


def live_tail(pb):
    rows = []
    for index in range(20, 40):
        y, x, tile, prop = oam_bytes(pb, index)
        if y or x:
            rows.append((index, y, x, tile, prop))
    return rows


def is_boss_body(tile):
    return BODY_LO <= tile <= BODY_HI or POSE_B_LO <= tile <= POSE_B_HI


def sprite_kind(tile):
    if is_boss_body(tile):
        return "boss body"
    if tile in PROJECTILE_TILES:
        return "projectile"
    return "other"


def describe_tail(rows):
    return ", ".join(
        f"{index}@y={y} x={x} tile={tile} ({sprite_kind(tile)})"
        for index, y, x, tile, _prop in rows
    )


def assert_title_sprites(pb, label):
    assert pb.memory[SCREEN] == 1, f"{label} left screen {pb.memory[SCREEN]}"
    assert pb.memory[0xFF40] & 0x02, f"{label} left sprites disabled"
    leftovers = []
    for sprite in range(40):
        y, x, tile, _prop = oam_bytes(pb, sprite)
        if not (y or x):
            continue
        kind = sprite_kind(tile)
        if kind != "other" or sprite >= 20:
            leftovers.append(
                f"{sprite}@y={y} x={x} tile={tile} ({kind})"
            )
    assert not leftovers, (
        f"{label} left the fight on the title: " + ", ".join(leftovers)
    )
    for sprite in range(20):
        y, x, tile, _prop = oam_bytes(pb, sprite)
        champion, part = divmod(sprite, 4)
        expected = (
            CLASS_BASE + champion * STRIDE + part,
            WALK_BASE + champion * STRIDE + part,
        )
        assert tile in expected and 16 <= y < 144 and 8 <= x < 168, (
            f"{label} title spirit {sprite} drifted: "
            f"y={y} x={x} tile={tile} expected {expected}"
        )


def frame_bytes(pb):
    # Copy immediately. The ndarray aliases the emulator's framebuffer.
    return pb.screen.ndarray.tobytes()


def read_palettes(pb):
    """All 8 BG palettes, then all 8 OBJ palettes, from CGB palette RAM."""
    bg = bytearray()
    obj = bytearray()
    for index in range(64):
        pb.memory[0xFF68] = index
        bg.append(pb.memory[0xFF69])
        pb.memory[0xFF6A] = index
        obj.append(pb.memory[0xFF6B])
    return bytes(bg), bytes(obj)


def spirit_oam(pb):
    return tuple(oam_bytes(pb, index) for index in range(20))


def palette_diff(kind, expected, actual):
    lines = []
    for slot in range(8):
        exp = expected[slot * 8:(slot + 1) * 8]
        got = actual[slot * 8:(slot + 1) * 8]
        if exp != got:
            lines.append(f"  {kind} {slot}: {exp.hex()} != {got.hex()}")
    return lines


def save_frame(pb, name):
    try:
        from PIL import Image
    except ImportError:
        return
    OUT.mkdir(parents=True, exist_ok=True)
    image = pb.screen.ndarray
    Image.fromarray(image[:, :, :3]).save(OUT / name)


def bg_row(pb, row, col, length):
    return bytes(pb.memory[0x9800 + row * 32 + col:0x9800 + row * 32 + col + length])


def assert_suspend_cleared(pb, label):
    magic = sram_read(pb, SUSPEND_BANK, 0xA000, 2)
    assert magic != b"QS", f"{label} left the suspend save runnable: {magic!r}"


def kill_to_title(pb, label, need_body=False, projectile_tiles=None,
                  checkpoint=False):
    """Kill the hero and return to the title. `checkpoint`: the fall is in a
    live Colossus fight, which keeps the arena-door save (#579), so the
    title offers CONTINUE instead of PRESS START."""
    pb.memory[PL + 2] = 0
    wait_screen(pb, 11, 240, f"{label} game over")
    # Give the banked game-over enter a frame to finish its LCDC write
    # before sampling the OAM the fight left behind. Slots 0..19 are
    # rewritten by the champions, so only 20..39 can still be on screen.
    pb.tick()
    assert pb.memory[0xFF40] & 0x02 == 0, f"{label} game over still showed sprites"
    tail = live_tail(pb)
    assert tail, (
        f"{label} never parked a sprite in OAM 20..39, so this death "
        "cannot prove the title clears the tail"
    )
    if need_body:
        body = [row for row in tail if is_boss_body(row[3])]
        assert body, (
            f"{label} game over left no Colossus body in OAM 20..39 "
            f"({describe_tail(tail)}). That row is the striped remnant "
            "on PRESS START; a shot-only tail does not cover it."
        )
    if projectile_tiles is not None:
        shots = [row for row in tail if row[3] in projectile_tiles]
        assert shots, (
            f"{label} game over left no projectile in OAM 20..39 "
            f"({describe_tail(tail)}). Those are the stray dots around "
            "the title; a body-only tail does not cover them."
        )
    # The death card (death_screen.c) takes START after a key release: the
    # first accepted press skips the skull (from 45 frames), the next leaves
    # the card (40 frames into it). Keep pressing until the title.
    for _ in range(20):
        pb.tick()
    for _ in range(8):
        press(pb, "start")
        if pb.memory[SCREEN] == 1:
            break
        for _ in range(30):
            pb.tick()
            if pb.memory[SCREEN] == 1:
                break
        if pb.memory[SCREEN] == 1:
            break
    wait_screen(pb, 1, 60, f"{label} title")
    settle_title(pb)
    assert_title_sprites(pb, label)
    if checkpoint:
        prompt = bg_row(pb, 11, 4, 14)
        assert prompt == font_tiles("A     CONTINUE"), (
            f"{label} title did not offer the Colossus checkpoint: {list(prompt)}")
        magic = sram_read(pb, SUSPEND_BANK, 0xA000, 2)
        assert magic == b"QS", f"{label} lost the arena-door save: {magic!r}"
        return frame_bytes(pb)
    prompt = bg_row(pb, 12, 4, 12)
    assert prompt == font_tiles("PRESS  START"), (
        f"{label} title still offered continue or dropped the start prompt: "
        f"{list(prompt)}"
    )
    assert_suspend_cleared(pb, label)
    return frame_bytes(pb)


def spawn_hostile_shots(pb, count):
    """Fill the entity table with stationary enemy shots.

    A quiet foyer only uses the first handful of OAM entries, which the
    title spirits overwrite. A full volley is what pushes bullets into
    the slots the old title left untouched.
    """
    pb.memory[PL + 15] = 255
    # Stack the volley on the hero. That cell is in-bounds, so the shots
    # survive the hostile despawn check and still consume distinct objects.
    # The foyer already has residents in the low slots; these shots push
    # the hardware cursor into 20..39, which the old title left untouched.
    px = pb.memory[PL + 9] | (pb.memory[PL + 10] << 8)
    py = pb.memory[PL + 11] | (pb.memory[PL + 12] << 8)
    made = 0
    for i in range(32):
        ep = EN + i * 28
        if pb.memory[ep + 1] & 1:
            continue
        for byte in range(28):
            pb.memory[ep + byte] = 0
        pb.memory[ep] = 1
        pb.memory[ep + 1] = 0x03
        put_fix8(pb, ep + 2, px)
        put_fix8(pb, ep + 6, py)
        pb.memory[ep + 12] = 28  # SPR_BULLET
        pb.memory[ep + 13] = 4
        pb.memory[ep + 14] = 1
        pb.memory[ep + 16] = 255
        pb.memory[ep + 25] = 0x44
        pb.memory[ep + 26] = 1
        made += 1
        if made >= count:
            break
    assert made >= count, f"only spawned {made} hostile shots"
    for _ in range(4):
        pb.tick()


def wait_room_ready(pb, label):
    # SCREEN_ROOM is published before room_enter finishes its banked
    # upload. Wait until the hero sprite is actually on the glass.
    wait_screen(pb, 5, 180, label)
    for _ in range(120):
        pb.tick()
        y, x, _tile, _prop = oam_bytes(pb, 0)
        if (pb.memory[0xFF40] & 0x02) and y and x and pb.memory[PL + 2]:
            return
    raise AssertionError(f"{label} never presented the player sprite")


FRAME = addr("_loop_frame_counter")
# A fixed start frame makes New Game and the fresh-boot reference share a
# seed, and therefore the same foyer cell and room palettes.
PINNED_START_FRAME = 0x0120


def pin_start_frame(pb):
    pb.memory[FRAME] = PINNED_START_FRAME & 0xFF
    pb.memory[FRAME + 1] = PINNED_START_FRAME >> 8


def boot_room(pb):
    for _ in range(240):
        pb.tick()
    press(pb, "start")
    for _ in range(30):
        pb.tick()
    pin_start_frame(pb)
    press(pb, "a")
    wait_room_ready(pb, "fresh room")


def fresh_title_frame():
    pb = PyBoy(str(ROM), window="null", cgb=True)
    wait_screen(pb, 1, 300, "fresh title")
    settle_title(pb)
    assert_title_sprites(pb, "fresh boot")
    bg, obj = read_palettes(pb)
    spirits = spirit_oam(pb)
    image = frame_bytes(pb)
    save_frame(pb, "fresh-title.png")
    pb.stop(save=False)
    return {"frame": image, "bg": bg, "obj": obj, "spirits": spirits}


def align_title(pb, reference, label):
    """Land on the same pulse frame as the fresh boot.

    Color 2 of BG palettes 0 and 7 breathes, and the champions step on
    that same counter. Game over reaches the title partway through a
    different frame, so a fixed settle count is a different pose. One
    90-frame cycle contains exactly one match.
    """
    for _ in range(91):
        bg, _obj = read_palettes(pb)
        if bg[:8] == reference["bg"][:8] and spirit_oam(pb) == reference["spirits"]:
            return
        pb.tick()
    raise AssertionError(
        f"{label} title never reached the fresh boot's palette pulse "
        "and champion pose"
    )


def assert_palette_block(kind, expected, actual, label):
    diff = palette_diff(kind, expected, actual)
    assert not diff, (
        f"{label} {kind} palettes diverged from a fresh boot:\n"
        + "\n".join(diff)
    )


def assert_title_palettes(pb, reference, label):
    align_title(pb, reference, label)
    assert_title_sprites(pb, label)
    bg, obj = read_palettes(pb)
    assert_palette_block("BG", reference["bg"], bg, label)
    assert_palette_block("OBJ", reference["obj"], obj, label)


def assert_title_picture(pb, reference, label):
    assert_title_palettes(pb, reference, label)
    actual = frame_bytes(pb)
    expected = reference["frame"]
    if actual == expected:
        return
    differ = sum(a != b for a, b in zip(actual, expected))
    raise AssertionError(
        f"{label} title pixels diverged from a fresh boot at the same "
        f"animation frame ({differ} bytes)"
    )


# The stage reveal holds the foyer dim for 26 frames. Sampling after it
# pops is what makes New Game and Continue comparable.
ROOM_PALETTE_SETTLE = 40


def room_palettes(pb):
    for _ in range(ROOM_PALETTE_SETTLE):
        pb.tick()
    return read_palettes(pb)


def assert_room_palettes(pb, expected, label):
    bg, obj = room_palettes(pb)
    assert_palette_block("BG", expected[0], bg, label)
    assert_palette_block("OBJ", expected[1], obj, label)


def fresh_room_palettes():
    pb = PyBoy(str(ROM), window="null", cgb=True)
    boot_room(pb)
    colors = room_palettes(pb)
    pb.stop(save=False)
    return colors


def new_game_from_title(pb, label):
    press(pb, "start")
    for _ in range(30):
        pb.tick()
    pin_start_frame(pb)
    press(pb, "a")
    wait_room_ready(pb, label)


def park_colossus_tail(pb):
    """Line the Colossus quad's bottom row up with the title leak (written
    for stage 1's old 4x4 quad; Duskharrow's body reaches 20..35 anyway).

    Game over samples OAM after 99 more draws. The quad is 16 sprites
    from slot 4, so tiles 52..55 stay below that leak unless one of the
    three shots already in the air is rotated in front of the body and
    the other two stay behind it. Phase 3 is that rotation. Setting it
    avoids waiting, which would let the boss fire again and bury the
    pellets under the quad.
    """
    # (35 + 99) >> 1 == 67, and 67 & 31 == 3.
    pb.memory[addr("_entity_anim_counter")] = 35
    pb.memory[PL + 15] = 255


def boss_death(reference, room_reference):
    # Pin the run seed: the Colossus' volley (and so whether pellets are
    # still in OAM 20..39 at the fall) follows the run RNG, which menu-timing
    # changes used to reroll. 181 is beta89's counter at enter_boss's A.
    # #1445/#1505/#1575: Harkstone, the Frost Wyrm and Bogheart are BG-tile
    # bodies with no OBJ body, so the OBJ Colossus this guards is stage 6's
    # Duskharrow, whose rows sit in OAM 20..35.
    pb, _boss = enter_boss(5, keep_open=True, clock=181)
    park_colossus_tail(pb)
    # The owner's title capture is this exact pair: body tiles on the
    # prompt, and boss pellets (tile 208) still queued behind them.
    # A Colossus fall keeps the arena-door save (#579): the title shows the
    # CONTINUE menu, so compare its sprites and palettes, not the picture
    # of the fresh-boot PRESS START title.
    kill_to_title(
        # #1575: Bogheart is BG tiles, so the OBJ Colossus is stage 6's
        # Duskharrow, whose body fills OAM 20..35 at the fall with no pellet
        # behind it; pellets in the tail are crowded_enemy_death's.
        pb, "stage-6 colossus", need_body=True, projectile_tiles=None,
        checkpoint=True,
    )
    assert_title_palettes(pb, reference, "stage-6 colossus")
    save_frame(pb, "colossus-title-after.png")
    # Class select shows sprites too, and it only rewrites objects 0..9.
    # The tail has to already be gone before that screen enables them.
    press(pb, "start")
    wait_screen(pb, 2, 60, "class select")
    for _ in range(8):
        pb.tick()
    leaked = [
        i for i in range(5, 40)
        # 6..9 are its stat icons (#1748); 5 is a win crown, and none here.
        if not 6 <= i <= 9 and (oam_bytes(pb, i)[0] or oam_bytes(pb, i)[1])
    ]
    assert not leaked, f"class select inherited title/fight sprites: {leaked}"
    pin_start_frame(pb)
    press(pb, "a")
    wait_room_ready(pb, "new game after colossus death")
    assert_room_palettes(pb, room_reference, "new game after colossus death")
    pb.stop(save=False)


def crowded_enemy_death(reference, room_reference):
    pb = PyBoy(str(ROM), window="null", cgb=True)
    boot_room(pb)
    spawn_hostile_shots(pb, 16)
    assert any(row[3] == 28 for row in live_tail(pb)), (
        "enemy volley never reached OAM 20..39"
    )
    kill_to_title(pb, "enemy volley", projectile_tiles=BULLET_TILES)
    assert_title_picture(pb, reference, "enemy volley")
    save_frame(pb, "enemy-title-after.png")
    new_game_from_title(pb, "new game after enemy death")
    assert_room_palettes(pb, room_reference, "new game after enemy death")
    pb.stop(save=False)


def continue_then_die(reference, room_reference):
    """A suspended room must resume, and dying there must still clear OAM."""
    with tempfile.TemporaryDirectory(prefix="quintra-title-oam-") as td:
        cart = Path(td) / "quintra.gbc"
        battery = Path(td) / "quintra.sav"
        shutil.copy2(ROM, cart)
        first = PyBoy(str(cart), window="null", cgb=True)
        boot_room(first)
        assert sram_read(first, SUSPEND_BANK, 0xA000, 2) == b"QS", (
            "room entry did not write a suspend save to continue from"
        )
        battery_io = battery.open("w+b")
        first.stop(save=True, ram_file=battery_io)
        battery_io.flush()
        battery_io.seek(0)

        second = PyBoy(str(cart), window="null", cgb=True, ram_file=battery_io)
        wait_screen(second, 1, 300, "continue title")
        settle_title(second)
        assert_title_palettes(second, reference, "continue title")
        assert bg_row(second, 11, 4, 14) == font_tiles("A     CONTINUE"), (
            "suspended run did not offer continue"
        )
        press(second, "a")
        wait_room_ready(second, "continued room")
        assert_room_palettes(second, room_reference, "continue")
        spawn_hostile_shots(second, 16)
        assert any(row[3] == 28 for row in live_tail(second)), (
            "continued room volley never reached OAM 20..39"
        )
        kill_to_title(
            second, "continued run", projectile_tiles=BULLET_TILES
        )
        assert_title_picture(second, reference, "continued run")
        save_frame(second, "continue-title-after.png")
        # A on this title must not walk back into the dead run.
        press(second, "a")
        for _ in range(20):
            second.tick()
        assert second.memory[SCREEN] == 1, "cleared suspend still resumed on A"
        second.stop(save=False)
        battery_io.close()


def main():
    reference = fresh_title_frame()
    room_reference = fresh_room_palettes()
    boss_death(reference, room_reference)
    crowded_enemy_death(reference, room_reference)
    continue_then_die(reference, room_reference)
    print(
        "[title-sprite-leak] PASS stage-6 colossus (body), "
        "enemy volley, and continue-then-death leave only the five "
        "title spirits, with fresh-boot BG and OBJ palettes on the "
        "title and in the first room"
    )


if __name__ == "__main__":
    main()
