#!/usr/bin/env python3
"""Live-ROM contract: restraint charges Will and every A weapon owns a MAX."""

import re
import os
from pathlib import Path

from pyboy import PyBoy
from room_reveal import wait_room_shown  # noqa: E402
from quintra_vignettes import mute_vignettes, reach_title
from quintra_vram import vram


ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get('QUINTRA_TEST_ROM', ROOT / "rom/working/quintra.gbc"))
NOI = ROM.with_suffix(".noi").read_text()
WILL_OFFSET = 42
LEVEL_OFFSET = 48
# Max-Will mastery (player.maxwill_level / maxwill_xp, spec 2026-11-21).
MAXWILL_OFFSET = 49
MAXWILL_XP_OFFSET = 50      # u16 little-endian
WILL_MAX = 90
ENTITY_SIZE = 28


def addr(name):
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(f"missing symbol {name}")
    return int(match.group(1), 16)


PLAYER, ENTITIES, SCREEN, TILEMAP, LARGE, WORLD_W, WORLD_H, CAMERA_X, CAMERA_Y = map(
    addr, ("_player", "_entities", "_loop_current_screen", "_room_tilemap",
           "_procgen_current_room_is_large", "_room_world_width",
           "_room_world_height", "_room_camera_x", "_room_camera_y")
)
SHOT_SX, SHOT_SY, SHOT_RIGHT, SHOT_BOTTOM = map(
    addr, ("_shot_sx", "_shot_sy", "_shot_right", "_shot_bottom")
)
SHOT_SX_B, SHOT_SY_B, SHOT_RIGHT_B, SHOT_BOTTOM_B, SHOT_BOX_WIDE = map(
    addr, ("_shot_sx_b", "_shot_sy_b", "_shot_right_b", "_shot_bottom_b",
           "_shot_box_wide")
)


def press(pb, button, held=4, released=4):
    pb.button_press(button)
    pb.tick(held)
    pb.button_release(button)
    pb.tick(released)


def put16(pb, address, value):
    pb.memory[address] = value & 0xFF
    pb.memory[address + 1] = (value >> 8) & 0xFF


def boot(class_id, clock=None, maxwill=4):
    """Boot into the first room as class_id. clock, when given, pins
    loop_frame_counter at the class-select A, which seeds the run: tests can
    then judge a chosen dungeon instead of whatever menu timing gives.

    A run starts at max-Will L1. maxwill (default 4) seeds the cap so the
    MAX contracts judge the full shipped art; None keeps the run's own."""
    pb = PyBoy(str(ROM), window="null", cgb=True)
    reach_title(pb, ROM)
    press(pb, "start")
    pb.tick(30)
    for _ in range(class_id):
        press(pb, "down", held=3, released=3)
    if clock is not None:
        counter = addr("_loop_frame_counter")
        pb.memory[counter] = clock & 0xFF
        pb.memory[counter + 1] = (clock >> 8) & 0xFF
    press(pb, "a")
    muted = [False]

    def mute(pb):
        if not muted[0] and pb.memory[SCREEN] in (3, 5, 6):
            mute_vignettes(pb, ROM)
            # From the first frame, so no Will is banked on the L1 clock.
            if maxwill is not None:
                pb.memory[PLAYER + MAXWILL_OFFSET] = maxwill
            muted[0] = True
    # The old 90-tick wait: 26 frames after the room showed (#1071).
    wait_room_shown(pb, after=26, each=mute)
    assert pb.memory[SCREEN] == 5 and pb.memory[PLAYER] == class_id
    mute_vignettes(pb, ROM)
    if maxwill is not None:
        pb.memory[PLAYER + MAXWILL_OFFSET] = maxwill
        put16(pb, PLAYER + MAXWILL_XP_OFFSET, 0)
    return pb


def clear_arena(pb):
    for i in range(32 * ENTITY_SIZE):
        pb.memory[ENTITIES + i] = 0
    # Seeded foyers can be large scrolling rooms. Knockback and MAX geometry
    # tests need a compact, obstacle-free court, not the live start cell.
    pb.memory[LARGE] = 0
    pb.memory[WORLD_W] = 20 * 8
    pb.memory[WORLD_H] = 17 * 8
    pb.memory[CAMERA_X] = pb.memory[CAMERA_Y] = 0
    pb.memory[0xFF43] = pb.memory[0xFF42] = 0
    for i in range(20 * 17):
        pb.memory[TILEMAP + i] = 1
    put16(pb, PLAYER + 9, 80)
    put16(pb, PLAYER + 11, 72)
    pb.memory[PLAYER + 22] = 0
    # The flat court has no law switch: drop the real room's (#1092).
    pb.memory[addr("_law_switch_x")] = 0xFF
    reset_shot_box(pb)


def reset_shot_box(pb):
    """Discard the last resolved stroke's hurtbox (combat_reset_shot_box)."""
    # A resolved stroke leaves its hurtbox in WRAM. Mid-test arena wipes
    # must discard it: a PyBoy tick can resume after combat_load_shot_box
    # and chip a newly planted body (impact at 0,0, dmg 0 becoming 1).
    # Look up every symbol: the empty box uses I16_MIN on right/bottom so
    # (right <= x) is true for every i16 body, including those at x < 0.
    put16(pb, SHOT_SX, 0)
    put16(pb, SHOT_SY, 0)
    put16(pb, SHOT_RIGHT, 0x8000)
    put16(pb, SHOT_BOTTOM, 0x8000)
    pb.memory[SHOT_SX_B] = 0
    pb.memory[SHOT_SY_B] = 0
    pb.memory[SHOT_RIGHT_B] = 0
    pb.memory[SHOT_BOTTOM_B] = 0
    pb.memory[SHOT_BOX_WIDE] = 0


def player_shots(pb):
    return [ENTITIES + i * ENTITY_SIZE for i in range(32)
            if pb.memory[ENTITIES + i * ENTITY_SIZE] == 1
            and (pb.memory[ENTITIES + i * ENTITY_SIZE + 1] & 0x10)]


def dive_blade(pb, shots):
    """Full-Will MAX blade segments: FANG aux, parented, SWORD_MAX_BLADE."""
    return [s for s in shots if pb.memory[s + 23] == 0xF1
            and (pb.memory[s + 24] & 0x60) == 0x20]


def fire_right(pb):
    # Picsean's play-side recast lock is 360 frames; fixture tests poke
    # a full Will bar and expect the MAX to fire on this press.
    try:
        pb.memory[addr("_picsean_vortex_slow_charge")] = 0
    except RuntimeError:
        pass
    pb.button_press("right")
    pb.button_press("a")
    # Multi-lane MAX arts can cross several VBlanks on real 4 MHz hardware.
    # Wait for the room transaction to commit instead of assuming five host
    # frames always encompass an eight-projectile banked volley.
    for _ in range(40):
        pb.tick()
        if pb.memory[PLAYER + WILL_OFFSET] == 0:
            break
    pb.button_release("a")
    pb.button_release("right")
    # MAX input is processed in the weapon half of room_tick; body dash and
    # projectile motion begin on subsequent room ticks.
    pb.tick(4)


def main():
    # Minimum simultaneous hitbox counts distinguish the five authored MAX
    # geometries without pinning harmless animation/velocity tuning.
    # Picsean's MAX is the Tide Vortex: one inert damage carrier drives the
    # spiral alongside the normal aimed weapon shot.
    # Sauran, Corvin and Vespine use the same carrier model since max-Will v2
    # (2026-11-17 spec); their art is palette washes and direct OAM.
    expected = (3, 1, 1, 2, 1)
    for class_id, minimum in enumerate(expected):
        pb = boot(class_id)
        clear_arena(pb)

        # Real idle room frames—not a memory fill—must charge and clamp Will.
        pb.memory[PLAYER + WILL_OFFSET] = 0
        pb.memory[PLAYER + 7] = 5
        pb.tick(WILL_MAX * 2 + 24)
        assert pb.memory[PLAYER + WILL_OFFSET] == WILL_MAX, (
            f"class {class_id} Will did not charge/clamp")
        assert pb.memory[PLAYER + LEVEL_OFFSET] == 1

        # A room director may have legitimately repopulated the arena during
        # the three-second idle sample. Free those unrelated slots before the
        # simultaneous-hitbox geometry assertion.
        clear_arena(pb)
        before_x = pb.memory[PLAYER + 9] | (pb.memory[PLAYER + 10] << 8)
        fire_right(pb)
        shots = player_shots(pb)
        assert len(shots) >= minimum, (
            f"class {class_id} MAX has {len(shots)} hitboxes, expected {minimum}")
        assert pb.memory[PLAYER + WILL_OFFSET] < 8, (
            f"class {class_id} MAX did not spend Will")
        if class_id == 0:
            # Right+A is the Sword Dive (#438): he flies out along the aim.
            # CGB double-speed means one PyBoy tick is only a half-frame.
            pb.tick(16)
            after_x = pb.memory[PLAYER + 9] | (pb.memory[PLAYER + 10] << 8)
            assert after_x > before_x + 6, "Sword Dive did not fly out"
            # Three physical claw lanes, the Will wave's crescent (OBJ tiles
            # 200..203; 2026-11-12 Will wave spec) and the dive's own
            # parented stab blade.
            claws = [s for s in shots if pb.memory[s + 12] == 122]
            waves = [s for s in shots if 200 <= pb.memory[s + 12] <= 203]
            blade = dive_blade(pb, shots)
            assert len(claws) >= 3, "Moonfang MAX stopped being a physical cleave"
            assert len(waves) == 3, "Moonfang MAX lost its Will wave"
            assert len(blade) == 4, f"Sword Dive blade has {len(blade)} pieces"
            assert len(claws) + len(waves) + len(blade) == len(shots), (
                "Moonfang MAX spawned an unexpected shot")
        elif class_id in (1, 2, 4):
            assert len(shots) == 1 and pb.memory[shots[0] + 23] == 0xF0, (
                f"class {class_id} v2 MAX lost its damage carrier")
            assert pb.memory[addr("_will_maxfx_live")] == class_id + 1, (
                f"class {class_id} v2 MAX art did not start")
        elif class_id == 3:
            # Tide Vortex: one carrier (PROJ_AUX_VORTEX) and a live spiral
            # that grants no ward; it is offense, Undertow stays the guard.
            assert len(shots) == 2 and sum(pb.memory[s + 23] == 0xF0 for s in shots) == 1, (
                "Tide Vortex needs one carrier and one aimed shot")
            assert pb.memory[addr("_picsean_vortex_ticks")] > 0, (
                "Tide Vortex did not start")
            assert pb.memory[PLAYER + 15] == 0, (
                "Tide Vortex granted defensive invulnerability")
            assert pb.memory[PLAYER + 20] == 0, (
                "Tide Vortex duplicated Undertow's shield")

        # An ordinary primary attack spends partial Will. This is what makes
        # restraint a combat choice instead of another automatic cooldown.
        if class_id == 0:
            # The Sword Dive keeps A sheathed until he lands (#438).
            mode = addr("_wolfkin_max_mode")
            for _ in range(300):
                if not pb.memory[mode]:
                    break
                pb.tick()
            pb.tick(60)
        clear_arena(pb)
        pb.memory[PLAYER + WILL_OFFSET] = 45
        fire_right(pb)
        assert pb.memory[PLAYER + WILL_OFFSET] < 8, (
            f"class {class_id} ordinary A preserved partial Will")
        pb.stop(save=False)

    # Since #319 a ward pays Will once at cast (a tier-1 cast clears the
    # partial bar), and Will still pauses while the ward is live: no safe
    # MAX bought from inside a shield. It resumes when the ward ends.
    ward_ticks = addr("_magic_ward_ticks")
    for class_id, label in ((1, "Stoneskin"), (3, "Cure"), (0, "Flame Ward")):
        pb = boot(class_id)
        clear_arena(pb)
        pb.memory[PLAYER + 4] = pb.memory[PLAYER + 3]
        pb.memory[PLAYER + 2] = max(1, pb.memory[PLAYER + 1] - 2)
        pb.memory[PLAYER + 20] = 0
        pb.memory[PLAYER + WILL_OFFSET] = 60
        pb.button_press("b")
        for _ in range(30):
            pb.tick()
        pb.button_release("b")
        pb.tick(4)
        live = pb.memory[ward_ticks]
        after_b = pb.memory[PLAYER + WILL_OFFSET]
        assert after_b <= 4, f"{label} kept the partial Will bar: {after_b}"
        if live:
            pb.tick(20)
            assert pb.memory[PLAYER + WILL_OFFSET] == after_b, (
                f"{label} charged Will while its ward was live")
            while pb.memory[ward_ticks] > 0:
                pb.tick()
        pb.tick(8)
        assert pb.memory[PLAYER + WILL_OFFSET] > after_b, (
            f"Will did not resume after {label}")
        pb.stop(save=False)

    # Will owns a purple spirit palette, distinct from red hearts/boss HP and
    # blue MP. A stored tier recolours it for MAX readiness: pink for the first (#1740).
    pb = boot(0)
    pb.memory[PLAYER + WILL_OFFSET] = 45
    pb.memory[PLAYER + LEVEL_OFFSET] = 0
    pb.tick(16)
    assert tuple(vram(pb, 1, 0x9C00 + 12, 0x9C00 + 16)) == (5,) * 4, \
        "Will bar did not select its independent purple WINDOW palette"
    colors = set(pb.screen.image.crop((96, 136, 128, 144)).getdata())
    assert (192, 64, 248, 255) in colors, \
        f"partial Will bar is not purple: {colors}"
    pb.memory[PLAYER + WILL_OFFSET] = WILL_MAX
    pb.memory[PLAYER + LEVEL_OFFSET] = 1
    pb.tick(16)
    colors = set(pb.screen.image.crop((96, 136, 128, 144)).getdata())
    assert (248, 80, 200, 255) in colors, \
        f"full Will bar lacks its pink MAX cue: {colors}"
    pb.stop(save=False)

    # Found A weapons still change ordinary fire, but the champion MAX
    # stays bound to the hero. Equipping the Flail or Spear as Wolfkin
    # must not steal Moonfang Rush.
    pb = boot(0)
    # Counted as they are thrown: the second dive starts near a wall, and a
    # wave that has met it is gone before the shots are looked at below.
    thrown = []
    after_wave = addr("_will_maxfx_begin")           # will.c: right after the wave
    pb.hook_register(after_wave >> 16, after_wave & 0xFFFF, lambda _: thrown.append(sum(
        200 <= pb.memory[s + 12] <= 203 and pb.memory[s + 1] & 1 for s in player_shots(pb))), None)
    for weapon in (20, 21):
        thrown.clear()
        clear_arena(pb)
        pb.memory[PLAYER + 21] = weapon
        pb.memory[PLAYER + WILL_OFFSET] = WILL_MAX
        pb.memory[PLAYER + LEVEL_OFFSET] = 1
        try:
            pb.memory[addr("_picsean_vortex_slow_charge")] = 0
        except RuntimeError:
            pass
        before_x = pb.memory[PLAYER + 9] | (pb.memory[PLAYER + 10] << 8)
        fire_right(pb)
        shots = player_shots(pb)
        assert pb.memory[addr("_will_maxfx_live")] == 1, (
            f"weapon {weapon} stole Wolfkin's Moonfang MAX")
        claws = [s for s in shots if pb.memory[s + 12] == 122]
        pb.tick(16)
        after_x = pb.memory[PLAYER + 9] | (pb.memory[PLAYER + 10] << 8)
        assert after_x > before_x + 6, (
            f"weapon {weapon} dropped the Sword Dive")
        assert len(dive_blade(pb, shots)) == 4, (
            f"weapon {weapon} dropped the dive blade")
        assert len(claws) >= 3, f"weapon {weapon} dropped Moonfang claws"
        assert thrown == [3], f"weapon {weapon} dropped the Will wave: {thrown} pieces"
    pb.stop(save=False)
    print("[will-max] PASS five champions keep restraint MAX arts after weapon swaps")


if __name__ == "__main__":
    main()
