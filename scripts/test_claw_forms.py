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
Slice 2: the Pack names the form; the full-heart flick carries it.
Slice 3: the MAX (Whirlwind and Sword Dive) carries it while the Claw Sword
is worn: Rendclaw bleed, Shardclaw +1, a Reapclaw drag that stops short of
the hero, the Dive's colour; a weapon swap drops all of it.
Slice 4: each form pops its own tile (bank-1 OBJ 158, window tile 14),
copied from art already on the cart: Rendclaw the blade's spin trail,
Shardclaw the Bomb Bag shard, Reapclaw the Reaper's scythe. Fangclaw keeps
the shared impact and a blank tile 14.
"""
import re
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


ROOT = Path(__file__).resolve().parent.parent
SPR_FX_IMPACT = 33
SPR_CLAW_POP = 144 + 14
SWORD_PROP = 0x0A


def c_array(name):
    """A tile array's bytes, read from the C source."""
    src = "".join(f.read_text() for f in sorted((ROOT / "src").rglob("*.c")))
    m = re.search(rf"{name}\[\d*\]\s*=\s*\{{(.*?)\}};", src, re.S)
    body = re.sub(r"//.*|/\*.*?\*/", "", m.group(1), flags=re.S)
    return bytes(int(v, 16) for v in re.findall(r"0x[0-9A-Fa-f]+", body))


def pop_art():
    sword = c_array("wolfkin_sword_tiles")
    return {1: sword[14 * 16:15 * 16], 2: sword[11 * 16:12 * 16],
            3: c_array("sprite_bomb_frag"), 4: c_array("sprite_fx_mortal_scythe")}


def fx_tiles(pb):
    """(tile, prop) of every live FX entity."""
    ents = addr("_entities")
    out = set()
    for i in range(32):
        e = ents + i * 28
        if pb.memory[e] == 4 and pb.memory[e + 1] & 1:
            out.add((pb.memory[e + 12], pb.memory[e + 13]))
    return out


def test_form_hit_pop():
    """Slice 4: the form's pop is loaded at tile 14 and a blade hit shows it."""
    art = pop_art()
    assert all(len(t) == 16 for t in art.values()), "pop art not 16 bytes"
    assert len(set(art.values())) == 4, "two forms share a pop tile"
    for cap in (1, 2, 3, 4):
        pb = arena(cap)
        try:
            reload_room(pb)
            vram = bytes(pb.memory[1, 0x8000 + SPR_CLAW_POP * 16 + i] for i in range(16))
            assert vram == art[cap], f"cap {cap}: tile 14 is not the form's pop"
            clear_arena(pb)
            face_east(pb)
            px, py = player_xy(pb)
            foe = spawn_foe(pb, px + 20, py + 4, hp=40)
            seen = set()
            fire_a(pb, direction="right", ticks=2)
            for _ in range(30):
                seen |= fx_tiles(pb)
                pb.tick()
            assert pb.memory[foe + 14] < 40, f"cap {cap}: the stab missed"
            if cap == 1:
                assert (SPR_FX_IMPACT, 2) in seen, f"Fangclaw lost the impact pop: {seen}"
                assert not any(t == SPR_CLAW_POP for t, _ in seen), "Fangclaw drew a form pop"
            else:
                assert (SPR_CLAW_POP, SWORD_PROP) in seen, f"cap {cap}: no form pop {seen}"
                assert (SPR_FX_IMPACT, 2) not in seen, f"cap {cap}: shared impact too"
        finally:
            pb.stop(save=False)
    print("  slice 4: each form pops its own tile; Fangclaw keeps the impact")


def test_waygear_reloads_pop():
    """Slice 4: a Waygear that grows the form rewrites tile 14 at once, with
    no room reload: Titan Glove at cap 1 turns the pop into Rendclaw's."""
    art = pop_art()
    pb = arena(1)
    try:
        vram = lambda: bytes(pb.memory[1, 0x8000 + SPR_CLAW_POP * 16 + i] for i in range(16))
        assert vram() == art[1], "Fangclaw's tile 14 is not blank"
        px, py = player_xy(pb)
        gear = spawn_foe(pb, px + 4, py + 4, hp=1)
        pb.memory[gear] = 3                  # ENT_PICKUP
        pb.memory[gear + 17] = 22            # PICKUP_WAYGEAR
        pb.memory[gear + 18] = 0             # Titan Glove
        for _ in range(240):
            pb.tick()
            if pb.memory[WAYGEAR] & 1:
                break
        assert pb.memory[WAYGEAR] & 1, "the Titan Glove was not collected"
        pb.tick(2)
        assert vram() == art[2], "the form grew but tile 14 kept the old pop"
    finally:
        pb.stop(save=False)
    print("  slice 4: a Waygear that grows the form reloads its pop")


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


def test_rendclaw_heavy_keeps_the_proc():
    """A Rendclaw blade bleeds nothing heavy, so on an elite the random
    on-hit proc runs as for Fangclaw, minus Bleed. It used to skip the proc
    on every Rendclaw hit: 0 statuses in 40 elite stabs (Fangclaw 18), and
    Rendclaw's boss clears fell to 30/72 vs 39-40 for the other forms."""
    status = addr("_enemy_status_kind")
    landed = {}
    for cap in (1, 2):
        pb = arena(cap)
        try:
            px, py = player_xy(pb)
            foe = spawn_foe(pb, px + 20, py + 4, hp=200)
            pb.memory[foe + 1] |= EF_ELITE
            slot = (foe - addr("_entities")) // 28
            kinds = []
            for _ in range(40):
                pb.memory[status + slot] = 0
                pb.memory[foe + 14] = 200
                stab_east(pb, foe, 200)
                kinds.append(pb.memory[status + slot])
                pb.tick(20)
            landed[cap] = [k for k in kinds if k]
        finally:
            pb.stop(save=False)
    assert QSTATUS_BLEED not in landed[2], "Rendclaw bled an elite"
    assert len(landed[2]) * 2 >= len(landed[1]) > 0, (
        f"Rendclaw elite procs {len(landed[2])}/40 vs Fangclaw {len(landed[1])}/40")
    print(f"  Rendclaw on an elite keeps the proc: {len(landed[2])}/40 "
          f"(Fangclaw {len(landed[1])}/40), never Bleed")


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


# ---- Slice 3: the MAX carries the form ------------------------------------
STARTER_WEAPON = PLAYER + 21
RIFT_FLAIL = 20                # items[] index (test_visual_progression.py)
# will_wolfkin.c: pal_wolfkin (Fangclaw, or any MAX after a swap) and the
# form rows reordered dark, mid, bright for the dive crescent.
DIVE_PAL = {
    1: row((0, 0, 0), (9, 5, 14), (24, 8, 31), (31, 23, 31)),
    2: row((0, 0, 0), (12, 2, 3), (30, 7, 7), (31, 24, 22)),
    3: row((0, 0, 0), (12, 12, 9), (27, 27, 22), (31, 31, 31)),
    4: row((0, 0, 0), (7, 4, 2), (19, 11, 5), (29, 21, 11)),
}


def max_arena(cap, weapon=None):
    import test_wolfkin_max_dive_spin as M
    pb = boot(0)
    M.arm(pb, x=72)
    set_cap(pb, cap)
    if weapon is not None:
        pb.memory[STARTER_WEAPON] = weapon
    pb.tick(2)
    return pb, M


def whirl_hits(cap, elite=False, stop=False, weapon=None, frames=48, east=22):
    """Whirlwind on one body `east` px east. Returns (first cut, status
    kind, x moved, x moved by the first cut). With stop=False the body is
    pinned until the first cut (Bleed needs a body with no status); with
    stop=True STOP is held every frame, so only hits move it (MAX hits roll
    Inversion, which would otherwise replace STOP and free its AI)."""
    pb, M = max_arena(cap, weapon)
    status = addr("_enemy_status_kind")
    try:
        x0, y0 = M.pos(pb)
        body = M.crawler(pb, 10, x0 + east, y0 + 4)
        if elite:
            pb.memory[body + 1] |= EF_ELITE
        if not stop:
            pb.memory[status + 10] = 0
        bx = M.ent_x(pb, body)
        M.cast(pb, None)
        first, hp = None, pb.memory[body + 14]
        for _ in range(frames):
            if first is None and not stop:
                M.put_fix8(pb, body + 2, bx)
            if stop:
                pb.memory[status + 10] = M.QSTATUS_STOP
                pb.memory[M.STATUS_TICKS + 10] = 250
            pb.tick()
            if first is None and pb.memory[body + 14] < hp:
                first = hp - pb.memory[body + 14]
                hit_x = M.ent_x(pb, body)
        assert first, f"cap {cap}: whirlwind never cut the body"
        moved = M.ent_x(pb, body) - bx
        kind = pb.memory[status + 10]
        pb.button_release("a")
        pb.tick(8)
        return first, kind, moved, hit_x - bx
    finally:
        pb.stop(save=False)


def test_max_carries_form():
    """Slice 3: Sword Dive and Whirlwind carry the form while the Claw
    Sword is worn; after a weapon swap the MAX stays Fangclaw's."""
    _, kind, _, _ = whirl_hits(2)
    assert kind == QSTATUS_BLEED, f"Rendclaw whirlwind: status {kind}"
    _, kind, _, _ = whirl_hits(2, elite=True)
    assert kind != QSTATUS_BLEED, "Rendclaw whirlwind bled an elite"
    _, kind, _, _ = whirl_hits(2, weapon=RIFT_FLAIL)
    assert kind != QSTATUS_BLEED, "Rendclaw rider on a MAX after a swap"

    plain, _, _, _ = whirl_hits(3)
    elite, _, _, _ = whirl_hits(3, elite=True)
    assert elite == plain + 1, f"Shardclaw whirlwind: elite {elite} vs {plain}"
    # The held weapon sets the MAX's base damage: compare like with like.
    sw_plain, _, _, _ = whirl_hits(3, weapon=RIFT_FLAIL)
    sw_elite, _, _, _ = whirl_hits(3, elite=True, weapon=RIFT_FLAIL)
    assert sw_elite == sw_plain, (
        f"Shardclaw +1 after a swap (elite {sw_elite} vs {sw_plain})")

    _, _, fang, _ = whirl_hits(1, stop=True)
    _, _, reap, _ = whirl_hits(4, stop=True, east=26)
    _, _, reap_swap, _ = whirl_hits(4, stop=True, weapon=RIFT_FLAIL)
    _, _, reap_elite, _ = whirl_hits(4, stop=True, elite=True)
    assert abs(fang) <= 1, f"Fangclaw whirlwind moved the body {fang} px"
    assert reap <= -3, f"Reapclaw whirlwind moved {reap} px, want >= 3 in"
    assert abs(reap_swap) <= 1, f"Reapclaw pull after a swap ({reap_swap})"
    assert abs(reap_elite) <= 1, f"Reapclaw pulled an elite ({reap_elite})"
    # No i-frames in the whirlwind: the drag stops REAP_MAX_NEAR (18) px
    # from his centre (claw_knock.c), so a long hold never hauls a body onto
    # him. The dummy's box centre is 4 px in from its x.
    _, _, reap_long, _ = whirl_hits(4, stop=True, frames=240, east=26)
    centre = 26 + reap_long + 4 - 8
    assert reap_long == reap and 15 <= centre < 18, (
        f"Reapclaw whirlwind drag: {reap} px at 48 frames, {reap_long} px "
        f"at 240, body centre ends {centre} px from his")
    print(f"  MAX: Rendclaw whirlwind bleeds, Shardclaw elite {elite} vs "
          f"{plain}, Reapclaw drags {-reap} px in (Fangclaw {fang}); "
          "a weapon swap drops every rider")


def dive_palette(cap, weapon=None):
    pb, M = max_arena(cap, weapon)
    live = addr("_will_maxfx_live")
    try:
        M.cast(pb, "right")
        pb.button_release("a")
        # The dive colour is up for the frame the art reaches t18. The art
        # counts loop passes, so a pass that ends earlier in its frame can
        # read t17 on that frame and t19 on the next (#1166): every frame
        # around t18 is collected, and the caller looks for its colour there.
        seen = []
        t = addr("_will_maxfx_t")
        for _ in range(60):
            pb.tick()
            if 17 <= pb.memory[t] <= 19:
                assert pb.memory[live], "dive fx ended before t19"
                seen.append(obj_palette(pb, 2))
            if pb.memory[t] > 19:
                break
        assert seen, "dive fx never reached t17-t19"
        return seen
    finally:
        pb.stop(save=False)


def test_dive_palette():
    for cap in (1, 2, 3, 4):
        got = dive_palette(cap)
        assert DIVE_PAL[cap] in got, (
            f"cap {cap}: dive OBJ pal 2 {[g.hex() for g in got]} lacks "
            f"{DIVE_PAL[cap].hex()}")
        others = [DIVE_PAL[c] for c in (1, 2, 3, 4) if c != cap]
        assert not any(o in got for o in others), (
            f"cap {cap}: another cap's dive colour in {[g.hex() for g in got]}")
    got = dive_palette(3, weapon=RIFT_FLAIL)
    assert DIVE_PAL[1] in got and DIVE_PAL[3] not in got, (
        f"dive after a swap is not violet: {[g.hex() for g in got]}")
    print("  MAX: Sword Dive draws violet, crimson, bone, dark brown on caps 1-4")


def main():
    test_form_hit_pop()
    test_waygear_reloads_pop()
    test_max_carries_form()
    test_dive_palette()
    test_palette_rows()
    test_rendclaw_bleed()
    test_rendclaw_heavy_keeps_the_proc()
    test_shardclaw_bonus_and_wall()
    test_reapclaw_pull()
    test_pack_names_form()
    test_flick_carries_form()
    print("[claw-forms] PASS four Claw Sword forms: palette, bleed, shard, reap")


if __name__ == "__main__":
    main()
