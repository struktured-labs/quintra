#!/usr/bin/env python3
"""Claw Sword forms (#210, spec 2026-12-10-claw-sword-forms.md, first slice).

The form follows WILL_LEVEL_CAP (1 + Titan Glove, Tide Raft, Rift Hook
owned): Fangclaw, Rendclaw, Shardclaw, Reapclaw. Contracts, all through real
stabs and spins on a live ROM:
  * OBJ palette 2 is the form's row after a room reload (steel, crimson,
    bone, dark brown);
  * Rendclaw bleeds an ordinary body but never an elite;
  * Shardclaw hits an elite for exactly one more than an ordinary body,
    and its stab opens an amber cracked wall that Fangclaw's does not;
  * Reapclaw's spin drags an ordinary body in, while its stab and
    Fangclaw's spin still push out.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_will_max import PLAYER, TILEMAP, boot, clear_arena, addr  # noqa: E402
from test_wolfkin_longsword import (  # noqa: E402
    drop_hp, face_east, fang_segs, fire_a, get16, player_xy, signed16,
    spawn_foe,
)

WAYGEAR = PLAYER + 44          # player.waygear_owned (bits 0-2 raise the cap)
LCK = PLAYER + 8
EF_ELITE = 0x20
QSTATUS_BLEED = 9
BGT_WALL_CRACK = 24
SCREEN_ROOM, SCREEN_INVENTORY = 5, 9
CAP_BITS = {1: 0x00, 2: 0x01, 3: 0x03, 4: 0x07}


def bgr(r, g, b):
    v = r | (g << 5) | (b << 10)
    return [v & 0xFF, v >> 8]


def row(*cols):
    out = []
    for c in cols:
        out += bgr(*c)
    return bytes(out)


# src/render/class_palettes.c weapon_obj_palettes rows 1, 8, 9, 10.
FORM_PAL = {
    1: row((0, 0, 0), (24, 26, 29), (8, 10, 14), (31, 31, 31)),
    2: row((0, 0, 0), (30, 7, 7), (12, 2, 3), (31, 24, 22)),
    3: row((0, 0, 0), (27, 27, 22), (12, 12, 9), (31, 31, 31)),
    4: row((0, 0, 0), (19, 11, 5), (7, 4, 2), (29, 21, 11)),
}


def obj_palette(pb, slot):
    out = []
    for i in range(8):
        pb.memory[0xFF6A] = slot * 8 + i
        out.append(pb.memory[0xFF6B])
    return bytes(out)


def set_cap(pb, cap):
    pb.memory[WAYGEAR] = (pb.memory[WAYGEAR] & 0xF8) | CAP_BITS[cap]


def reload_room(pb):
    """START opens the Pack, B closes it: the room resume reloads the
    hero's look (room_refresh_player_appearance)."""
    screen = addr("_loop_current_screen")
    pb.tick(60)                   # let the room settle before START
    pb.button_press("start"); pb.tick(4); pb.button_release("start")
    for _ in range(90):
        pb.tick()
        if pb.memory[screen] == SCREEN_INVENTORY:
            break
    assert pb.memory[screen] == SCREEN_INVENTORY, "Pack did not open"
    pb.tick(10)
    pb.button_press("b"); pb.tick(4); pb.button_release("b")
    for _ in range(120):
        pb.tick()
        if pb.memory[screen] == SCREEN_ROOM:
            break
    assert pb.memory[screen] == SCREEN_ROOM, "Pack did not close"
    pb.tick(20)


def arena(cap):
    pb = boot(0)
    clear_arena(pb)
    drop_hp(pb, full=False)       # no full-heart beam
    pb.memory[LCK] = 0            # no crits: damage is exact
    set_cap(pb, cap)
    face_east(pb)
    return pb


def stab_east(pb, foe, hp):
    """Stab a foe standing east; returns the HP it lost."""
    hold = addr("_room_continue_hold")
    fire_a(pb, direction="right", ticks=2)
    for _ in range(30):
        pb.memory[hold] = 200
        pb.tick()
        if pb.memory[foe + 14] < hp:
            break
    return hp - pb.memory[foe + 14]


def decode(tile):
    if tile == 0:
        return " "
    if 1 <= tile <= 10:
        return chr(ord("0") + tile - 1)
    if 11 <= tile <= 36:
        return chr(ord("A") + tile - 11)
    return "#"


def screen_rows(pb):
    base = 0x9C00 if pb.memory[0xFF40] & 0x08 else 0x9800
    return ["".join(decode(pb.memory[0, base + r * 32 + x]) for x in range(20))
            for r in range(18)]


PACK_TIP = {1: "FANGCLAW STAB MAX", 2: "RENDCLAW BLEEDS",
            3: "SHARDCLAW CRACKS", 4: "REAPCLAW DRAGS IN"}


def test_pack_names_form():
    """Slice 2: the Pack page's weapon tip names the current form."""
    screen = addr("_loop_current_screen")
    pb = boot(0)
    try:
        for cap in (1, 2, 3, 4):
            set_cap(pb, cap)
            pb.tick(60)
            pb.button_press("start"); pb.tick(4); pb.button_release("start")
            for _ in range(90):
                pb.tick()
                if pb.memory[screen] == SCREEN_INVENTORY:
                    break
            pb.tick(20)
            rows = screen_rows(pb)
            assert any(PACK_TIP[cap] in r for r in rows), (
                f"cap {cap}: Pack does not show {PACK_TIP[cap]!r}: {rows}")
            others = [t for c, t in PACK_TIP.items() if c != cap]
            assert not any(t in r for r in rows for t in others)
            pb.button_press("b"); pb.tick(4); pb.button_release("b")
            for _ in range(120):
                pb.tick()
                if pb.memory[screen] == SCREEN_ROOM:
                    break
            pb.tick(10)
    finally:
        pb.stop(save=False)
    print("  Pack: names Fangclaw, Rendclaw, Shardclaw, Reapclaw")


def beam_hit(cap, elite=False):
    """Full hearts: a stab throws the flick (sword beam). A foe 60 px east is
    past the blade's 32 px reach, so only the beam can hit it. Returns
    (hp lost, status kind)."""
    hold = addr("_room_continue_hold")
    status = addr("_enemy_status_kind")
    pb = arena(cap)
    try:
        drop_hp(pb, full=True)
        px, py = player_xy(pb)
        foe = spawn_foe(pb, px + 60, py + 4, hp=40)
        if elite:
            pb.memory[foe + 1] |= EF_ELITE
        slot = (foe - addr("_entities")) // 28
        fire_a(pb, direction="right", ticks=2)
        for _ in range(60):
            pb.memory[hold] = 200
            pb.memory[foe + 3] = (px + 60) & 0xFF
            pb.memory[foe + 4] = (px + 60) >> 8
            pb.tick()
            if pb.memory[foe + 14] < 40:
                break
        return 40 - pb.memory[foe + 14], pb.memory[status + slot]
    finally:
        pb.stop(save=False)


def test_flick_carries_form():
    """Slice 2: the full-heart flick carries Rendclaw's bleed and
    Shardclaw's +1 (its pal 2 colour already follows the form)."""
    lost, kind = beam_hit(1)
    assert lost > 0, "the flick missed"
    lost2, kind2 = beam_hit(2)
    assert lost2 > 0 and kind2 == QSTATUS_BLEED, (
        f"Rendclaw flick: lost {lost2}, status {kind2}")
    plain, _ = beam_hit(3)
    elite, _ = beam_hit(3, elite=True)
    assert elite == plain + 1, f"Shardclaw flick: elite {elite} vs {plain}"
    print(f"  flick: Rendclaw bleeds; Shardclaw elite {elite} vs {plain}")


def test_palette_rows():
    pb = boot(0)
    try:
        for cap in (1, 2, 3, 4):
            set_cap(pb, cap)
            reload_room(pb)
            got = obj_palette(pb, 2)
            assert got == FORM_PAL[cap], (
                f"cap {cap}: OBJ palette 2 {got.hex()} != {FORM_PAL[cap].hex()}")
    finally:
        pb.stop(save=False)
    print("  palette: steel, crimson, bone, dark brown on caps 1-4")


def test_rendclaw_bleed():
    status = addr("_enemy_status_kind")
    for elite in (False, True):
        pb = arena(2)
        try:
            px, py = player_xy(pb)
            foe = spawn_foe(pb, px + 20, py + 4, hp=40)
            if elite:
                pb.memory[foe + 1] |= EF_ELITE
            slot = (foe - addr("_entities")) // 28
            lost = stab_east(pb, foe, 40)
            assert lost > 0, "Rendclaw stab missed"
            kind = pb.memory[status + slot]
            if elite:
                assert kind != QSTATUS_BLEED, "Rendclaw bled an elite"
            else:
                assert kind == QSTATUS_BLEED, f"no Bleed after a Rendclaw hit ({kind})"
        finally:
            pb.stop(save=False)
    print("  Rendclaw: bleeds an ordinary body, never an elite")


def test_shardclaw_bonus_and_wall():
    lost = {}
    for elite in (False, True):
        pb = arena(3)
        try:
            px, py = player_xy(pb)
            foe = spawn_foe(pb, px + 20, py + 4, hp=40)
            if elite:
                pb.memory[foe + 1] |= EF_ELITE
            lost[elite] = stab_east(pb, foe, 40)
        finally:
            pb.stop(save=False)
    assert lost[False] > 0 and lost[True] == lost[False] + 1, (
        f"Shardclaw: ordinary lost {lost[False]}, elite lost {lost[True]}")
    opened = {}
    for cap in (1, 3):
        pb = arena(cap)
        try:
            px, py = player_xy(pb)
            tx, ty = (px + 16) // 8, (py + 8) // 8
            pb.memory[TILEMAP + ty * 20 + tx] = BGT_WALL_CRACK
            fire_a(pb, direction="right", ticks=2)
            pb.tick(12)
            opened[cap] = pb.memory[TILEMAP + ty * 20 + tx] != BGT_WALL_CRACK
        finally:
            pb.stop(save=False)
    assert opened[3], "Shardclaw stab did not open the cracked wall"
    assert not opened[1], "Fangclaw stab opened a cracked wall"
    print(f"  Shardclaw: elite takes {lost[True]} vs {lost[False]}; "
          "opens cracked walls (Fangclaw does not)")


def spin_push(cap, stab=False):
    """x displacement of an ordinary body 28 px east after one spin (or
    stab) hit: positive is pushed away, negative is dragged in."""
    hold = addr("_room_continue_hold")
    pb = arena(cap)
    try:
        px, py = player_xy(pb)
        foe = spawn_foe(pb, px + 8 + 28 - 4, py + 8 - 4, hp=40)
        x0, y0 = get16(pb, foe + 3), get16(pb, foe + 7)
        pb.memory[PLAYER + 22] = 0
        if stab:
            pb.button_press("right")
        pb.button_press("a")
        hit = False
        for f in range(120):
            if f == 2:
                pb.button_release("a")
                if stab:
                    pb.button_release("right")
            pb.memory[hold] = 200
            if not hit:
                pb.memory[foe + 3] = x0 & 0xFF
                pb.memory[foe + 4] = x0 >> 8
                pb.memory[foe + 7] = y0 & 0xFF
                pb.memory[foe + 8] = y0 >> 8
            pb.tick()
            if pb.memory[foe + 14] < 40:
                hit = True
            if f > 4 and not fang_segs(pb):
                break
        pb.memory[hold] = 200
        pb.tick(2)
        assert hit, f"cap {cap} {'stab' if stab else 'spin'} missed"
        return signed16(get16(pb, foe + 3)) - x0
    finally:
        pb.stop(save=False)


def test_reapclaw_pull():
    fang = spin_push(1)
    reap = spin_push(4)
    reap_stab = spin_push(4, stab=True)
    assert fang >= 3, f"Fangclaw spin pushed {fang} px, want >= 3 out"
    assert reap <= -3, f"Reapclaw spin moved {reap} px, want >= 3 in"
    assert reap_stab >= 3, f"Reapclaw stab moved {reap_stab} px, want >= 3 out"
    print(f"  Reapclaw: spin drags {-reap} px in; its stab pushes {reap_stab}, "
          f"Fangclaw's spin {fang}")


def main():
    test_palette_rows()
    test_rendclaw_bleed()
    test_shardclaw_bonus_and_wall()
    test_reapclaw_pull()
    test_pack_names_form()
    test_flick_carries_form()
    print("[claw-forms] PASS four Claw Sword forms: palette, bleed, shard, reap")


if __name__ == "__main__":
    main()
