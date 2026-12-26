#!/usr/bin/env python3
"""The Kiln King (#1480) on the live ROM: body, door, chimneys, acts, wreck.

1. At 3/4 HP the Kilnback pack fuses: the 8x6 kiln stands in the BG map
   (VRAM bank-1 tiles, palettes 5 and 6), every cell the generated map's,
   door shut, chimneys cold; the bank-1 tile data is the standing set's.
2. The shut door is armour: a shot on it is taken, no HP lost. A shot over
   a cold chimney flies on. Stoke opens the door (its cells show the open
   art); the sill under it then lets a shot from the front through, and a
   shot on the door hurts.
3. A shot into a smoking chimney chokes it; the third choke is a backdraft:
   the door blows open.
4. A lurch steps one tile toward the champion and puts the floor back
   under the column it left; it never steps onto the champion.
5. Act III ramps the kiln to white heat and pours lava channels (pools
   that warn first); Act IV swaps in the cracked kiln (tiles and map), and
   a charge that meets the wall cracks it open.
6. Defeated, it leaves the wreck (the wreck set's map), which survives the
   Pack opening and closing (the room redraw).

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_kiln_king.py
"""
import re
from pathlib import Path

from boss_touch_table import touch_cost
from test_boss_identity import addr, enter_boss, put16, EN, PL
from quintra_vram import vram

ROOT = Path(__file__).resolve().parent.parent
GEN = (ROOT / "src/game/kiln_tiles_gen.h").read_text()


def table(name):
    m = re.search(r"static const u8 %s\[\d+\] = \{([^}]*)\}" % name, GEN)
    return [int(v, 0) for v in m.group(1).replace("\n", " ").split(",") if v.strip()]


ON, DEAD = addr("_kiln_on"), addr("_kiln_dead")
TX, TY = addr("_kiln_tx"), addr("_kiln_ty")
MODE, T = addr("_kiln_mode"), addr("_kiln_t")
DOOR, CHIM, HEAT = addr("_kiln_door"), addr("_kiln_chim"), addr("_kiln_heat")
ACT = addr("_boss_act")
FIRE_TTL, FIRE_DELAY = addr("_cinder_fire_ttl"), addr("_cinder_fire_delay")
SCREEN = addr("_loop_current_screen")
ORIGIN_X, ORIGIN_Y = addr("_room_bg_origin_x"), addr("_room_bg_origin_y")
VEIL = addr("_palette_veil")
KM_IDLE, KM_STOKE, KM_BACKDRAFT, KM_LURCH, KM_CHARGE, KM_CRACKED = range(6)
KC_COLD, KC_PUFF, KC_SMOKE, KC_CHOKED = range(4)


def run(pb, boss, frames, hero=None, calm=True):
    """Tick, keeping the champion alive and (calm) still and unhurt."""
    for _ in range(frames):
        pb.memory[PL + 2] = pb.memory[PL + 1]
        if hero:
            put16(pb, PL + 9, hero[0])
            put16(pb, PL + 11, hero[1])
        if calm:
            pb.memory[PL + 15] = 60                 # i-frames
            for i in range(32):                     # no hostile shots
                e = EN + i * 28
                if e != boss and pb.memory[e] == 1 and not pb.memory[e + 1] & 0x10:
                    pb.memory[e] = pb.memory[e + 1] = 0
        pb.tick()


def shot_at(pb, px, py):
    """A stationary player shot whose hit point is pixel (px, py)."""
    for i in range(32):
        e = EN + i * 28
        if pb.memory[e] == 0:
            break
    else:
        raise AssertionError("no free entity slot")
    for k in range(28):
        pb.memory[e + k] = 0
    pb.memory[e] = 1                  # ENT_PROJECTILE
    pb.memory[e + 1] = 0x11           # EF_ACTIVE | EF_PLAYER_PROJ
    put16(pb, e + 3, px - 3)          # hitbox 0x77: centre +3, +3
    put16(pb, e + 7, py - 3)
    pb.memory[e + 12] = 33
    pb.memory[e + 13] = 2
    pb.memory[e + 14] = 1
    pb.memory[e + 16] = 60
    pb.memory[e + 25] = 0x77
    pb.memory[e + 26] = 4
    return e


def fire(pb, boss, px, py, frames=8, hero=None):
    e = shot_at(pb, px, py)
    run(pb, boss, frames, hero)
    # Still this player shot (a freed slot may be reused by a hostile one).
    alive = pb.memory[e] == 1 and (pb.memory[e + 1] & 0x11) == 0x11
    pb.memory[e] = pb.memory[e + 1] = 0
    return bool(alive)


def map_addr(pb, x, y):
    """room.h ROOM_BG_MAP_X/Y: the BG map cell of room cell (x, y)."""
    ox, oy = pb.memory[ORIGIN_X], pb.memory[ORIGIN_Y]
    return 0x9800 + ((oy + y) & 31) * 32 + ((ox + x) & 31)


def cells(pb):
    """(tile, attr) of the kiln's 48 BG map cells, read without VBK writes."""
    tx, ty = pb.memory[TX], pb.memory[TY]
    out = []
    for i in range(48):
        a = map_addr(pb, tx + (i & 7), ty + (i >> 3))
        out.append((vram(pb, 0, a, a + 1)[0], vram(pb, 1, a, a + 1)[0]))
    return out


def expect(kset, door=False, chim=(KC_COLD,) * 3):
    """The tiles kiln.c cell_tile() shows; None where the floor shows."""
    m = table(f"{kset}_map")
    tiles = [None if t == 0xFF else t for t in m]
    if kset != "kwreck" and not door:
        for c, t in zip(table(f"{kset}_door_cells"), table(f"{kset}_door_shut")):
            tiles[c] = t
    if kset == "kiln":
        for k, s in enumerate(chim):
            for j in (0, 1):
                i = 1 + k * 2 + j
                if s == KC_SMOKE:
                    tiles[i] = table("kiln_smoke")[k * 2 + j]
                elif s == KC_CHOKED:
                    tiles[i] = table("kiln_choke")[k * 2 + j]
    return tiles


def check_body(pb, kset, label, door=False):
    """The 48 cells against the generated map, with the live door and
    chimney states (a puffing chimney may show either frame)."""
    chim = [pb.memory[CHIM + k] for k in range(3)]
    want = expect(kset, door, [KC_COLD if c == KC_PUFF else c for c in chim])
    alt = expect(kset, door, [KC_SMOKE if c == KC_PUFF else c for c in chim])
    got = cells(pb)
    door_cells = set(table(f"{kset}_door_cells")) if kset != "kwreck" else set()
    bad = []
    for i, ((t, a), w) in enumerate(zip(got, want)):
        if w is None:
            if a & 0x08 and t in want:
                bad.append((i, t, a, "floor"))
            continue
        pal = 6 if i in door_cells else 5
        if t not in (w, alt[i]) or a & 0x0F != 0x08 | pal:
            bad.append((i, t, hex(a), w))
    assert not bad, f"{label}: kiln cells wrong {bad[:6]} ({len(bad)} of 48)"
    # The tile data in VRAM bank 1 is this set's (its first tile at id 72).
    base = 0x8000 if pb.memory[0xFF40] & 0x10 else 0x9000   # LCDC bit 4
    data = vram(pb, 1, base + 72 * 16, base + 73 * 16)
    assert list(data) == table(f"{kset}_tiles")[:16], f"{label}: bank-1 tile 72 is not {kset}'s"
    print(f"  {label}: 48 cells and tile data OK")


def box(pb):
    return pb.memory[TX] * 8, pb.memory[TY] * 8


def force(pb, mode, t=0):
    pb.memory[MODE] = mode
    pb.memory[T] = t


def fuse(pb, boss, hero):
    mx = pb.memory[boss + 23]
    pb.memory[boss + 14] = mx - (mx >> 2)
    for _ in range(600):
        run(pb, boss, 1, hero)
        if pb.memory[ON]:
            break
    assert pb.memory[ON], "the pack never fused into the kiln"
    run(pb, boss, 2, hero)


def main():
    pb, boss = enter_boss(2, keep_open=True)
    hero = (16, 112)
    try:
        # ---- 1
        fuse(pb, boss, hero)
        force(pb, KM_IDLE, 1)
        for k in range(3):
            pb.memory[CHIM + k] = KC_COLD
        pb.memory[addr("_kiln_chim_t")] = 0
        run(pb, boss, 2, hero)
        # Hold the idle cycle off Stoke and lurch: idle_t is static, so
        # park the kiln in a mode it leaves only by test.
        force(pb, KM_CRACKED, 0)
        pb.memory[DOOR] = 0
        run(pb, boss, 1, hero)
        print("1. fused at", box(pb))
        bx, by = box(pb)

        # ---- 2 (door shut: CRACKED mode with the door down until the test)
        force(pb, KM_CRACKED, 0)      # cracked_tick: the door stays as it is
        pb.memory[DOOR] = 0
        hp = pb.memory[boss + 14]
        assert not fire(pb, boss, bx + 32, by + 32, hero=hero), "a shot on the shut door lived"
        assert not fire(pb, boss, bx + 31, by + 44, hero=hero), "a shot on the shut door's sill lived"
        assert pb.memory[boss + 14] == hp, "a shot on the shut door did damage"
        assert fire(pb, boss, bx + 4, by + 6, hero=hero), "a shot over the brick line, clear of the chimneys, was taken"
        print("2. shut door is armour; shots fly over the cold chimney line")

        # Stoke: the door opens at the end of its tell.
        force(pb, KM_STOKE, 0)
        for _ in range(80):
            run(pb, boss, 1, hero)
            if pb.memory[DOOR]:
                break
        assert pb.memory[DOOR], "Stoke never opened the door"
        check_body(pb, "kiln", "door open", door=True)
        # The sill under the open door lets a shot from the front through
        # (once it clinked there, and only point-blank shots ever hit).
        assert fire(pb, boss, bx + 31, by + 44, frames=3, hero=hero), \
            "the open door's sill stopped a shot"
        hp = pb.memory[boss + 14]
        fire(pb, boss, bx + 31, by + 31, frames=12, hero=hero)
        assert pb.memory[boss + 14] < hp, "a shot on the open door did no damage"
        print(f"   open door hit: HP {hp} -> {pb.memory[boss + 14]}")
        for _ in range(200):
            run(pb, boss, 1, hero)
            if not pb.memory[DOOR]:
                break
        assert not pb.memory[DOOR], "Stoke never shut the door"

        # ---- 3 choke all three: the last one is a backdraft.
        force(pb, KM_IDLE, 1)
        pb.memory[CHIM + 0], pb.memory[CHIM + 1], pb.memory[CHIM + 2] = KC_SMOKE, KC_CHOKED, KC_CHOKED
        run(pb, boss, 1, hero)
        assert not fire(pb, boss, bx + 15, by + 6, frames=6, hero=hero), "the smoking chimney let a shot through"
        assert pb.memory[MODE] == KM_BACKDRAFT, f"three choked chimneys did not backdraft (mode {pb.memory[MODE]})"
        run(pb, boss, 4, hero)
        assert pb.memory[DOOR], "the backdraft did not open the door"
        # The staggered kiln's brick is soft: a shot into its side hurts.
        hp0 = pb.memory[boss + 14]
        assert not fire(pb, boss, bx + 6, by + 20, frames=6, hero=hero), "the soft brick let a shot through"
        assert pb.memory[boss + 14] < hp0, "a backdraft side-brick hit did no damage"
        print(f"3. choke -> backdraft opens the door; side brick soft (HP {hp0} -> {pb.memory[boss + 14]})")
        force(pb, KM_CRACKED, 200)                  # ends: door shuts, idle
        run(pb, boss, 4, hero)

        # ---- 4 lurch toward a champion due east, then the floor behind it.
        force(pb, KM_CRACKED, 0)
        run(pb, boss, 1, hero)
        tx0, ty0 = pb.memory[TX], pb.memory[TY]
        if tx0 >= 18:
            raise AssertionError("fixture: the kiln is at the east wall")
        east = (min(210, (tx0 + 8) * 8 + 40), ty0 * 8 + 16)
        force(pb, KM_LURCH, 0)
        for _ in range(40):
            run(pb, boss, 1, east)
            if pb.memory[TX] != tx0:
                break
        assert pb.memory[TX] == tx0 + 1 and pb.memory[TY] == ty0, \
            f"the lurch did not step east: {tx0},{ty0} -> {pb.memory[TX]},{pb.memory[TY]}"
        force(pb, KM_CRACKED, 0)
        run(pb, boss, 2, east)
        kiln_ids = set(table("kiln_map")) | set(table("kiln_door_shut")) | set(table("kiln_smoke")) | set(table("kiln_choke"))
        col = [map_addr(pb, tx0, ty0 + y) for y in range(6)]
        left = [vram(pb, 1, a, a + 1)[0] for a in col]
        lt = [vram(pb, 0, a, a + 1)[0] for a in col]
        stale = [(t, a) for t, a in zip(lt, left) if a & 0x08 and t in kiln_ids]
        assert not stale, f"the column the kiln left still shows kiln cells {stale}"
        print("4. lurch east; the floor is back behind it")
        # Never onto the champion: a hero just east of the body stops it.
        tx1 = pb.memory[TX]
        # Centre at x+66: clear of the hurt box (x+4..x+60) now, inside it
        # one step east.
        snug = (tx1 * 8 + 58, pb.memory[TY] * 8 + 20)
        force(pb, KM_LURCH, 0)
        run(pb, boss, 30, snug)
        assert pb.memory[TX] == tx1, "the lurch stepped onto the champion"
        print("   the lurch holds when the champion is in the way")

        # A burned champion is pushed out of the brick: one hit, not a burn
        # every time the i-frames lapse.
        force(pb, KM_CRACKED, 0)
        bx, by = box(pb)
        hp0 = pb.memory[PL + 2] = pb.memory[PL + 1]
        put16(pb, PL + 9, bx + 30 - 8)
        put16(pb, PL + 11, by + 34 - 12)
        pb.memory[PL + 15] = 0
        burned = False
        for _ in range(40):
            force(pb, KM_CRACKED, 0)
            pb.tick()
            if pb.memory[PL + 15]:          # the #661 soak may make it 0 HP
                burned = True
                break
        for _ in range(4):
            force(pb, KM_CRACKED, 0)
            pb.tick()
        cx = (pb.memory[PL + 9] | pb.memory[PL + 10] << 8) + 8
        cy = (pb.memory[PL + 11] | pb.memory[PL + 12] << 8) + 12
        inside = bx + 4 <= cx < bx + 60 and by + 12 <= cy < by + 46
        assert burned and hp0 - pb.memory[PL + 2] == touch_cost(2), (
            f"contact: burned={burned}, took {hp0 - pb.memory[PL + 2]}")
        assert not inside, f"the burned champion stayed in the brick at {(cx - bx, cy - by)}"
        print(f"   contact burns once and pushes the champion out to {(cx - bx, cy - by)}")

        # ---- 5 Act III: heat ramp, channels.
        mx = pb.memory[boss + 23]
        pb.memory[boss + 14] = mx >> 1
        force(pb, KM_IDLE, 0)
        seen_heat, warned = 0, 0
        for _ in range(200):
            run(pb, boss, 1, hero)
            seen_heat = max(seen_heat, pb.memory[HEAT])
            warned = max(warned, sum(1 for i in range(8)
                                     if pb.memory[FIRE_TTL + i] and pb.memory[FIRE_DELAY + i] >= 30))
            if pb.memory[MODE] != KM_IDLE:
                force(pb, KM_IDLE, pb.memory[T])
        assert pb.memory[ACT] == 2, f"act {pb.memory[ACT]} at half HP"
        assert seen_heat == 4, f"Act III never reached white heat ({seen_heat})"
        assert warned >= 3, f"Act III poured {warned} warned channel pools"
        print(f"5. Act III: white heat, {warned} channel pools warned")
        # A slag bomb at the champion's feet by the kiln's foot lands on its
        # bottom row; when it burns out, the brick comes back, not the floor.
        F_TX, F_TY, F_SZ = addr("_cinder_fire_tx"), addr("_cinder_fire_ty"), addr("_cinder_fire_size")
        bx, by = box(pb)
        feet = (bx + 30 - 8, by + 47 - 12)
        kiln_ids = set(table("kiln_map")) | set(table("kiln_door_shut")) \
            | set(table("kiln_smoke")) | set(table("kiln_choke"))
        on_body = False
        for _ in range(400):
            run(pb, boss, 1, feet)
            if pb.memory[MODE] != KM_IDLE:
                force(pb, KM_IDLE, pb.memory[T])
            tx, ty = pb.memory[TX], pb.memory[TY]
            live = [i for i in range(8) if pb.memory[FIRE_TTL + i]]
            for i in live:
                fx, fy, sz = pb.memory[F_TX + i], pb.memory[F_TY + i], pb.memory[F_SZ + i]
                if fx < tx + 8 and fx + sz > tx and fy < ty + 6 and fy + sz > ty:
                    on_body = True
            if on_body and not live:
                break
        assert on_body, "no slag bomb landed on the kiln's foot"
        assert not any(pb.memory[FIRE_TTL + i] for i in range(8)), "the pools never burned out"
        kmap = table("kiln_map")
        holes = []
        for i, (t, a) in enumerate(cells(pb)):
            if kmap[i] != 0xFF and not (a & 0x08 and t in kiln_ids):
                holes.append((i & 7, i >> 3, t, a))
        assert not holes, f"a burnt-out pool left floor in the kiln's body: {holes}"
        print("   a slag bomb on the kiln's foot burns out back to brick")
        # Act IV: the cracked set, then a charge into the east wall.
        pb.memory[boss + 14] = mx >> 2
        for _ in range(80):
            run(pb, boss, 1, hero)
            if pb.memory[ACT] == 3 and pb.memory[boss + 5] == 0:
                break
        run(pb, boss, 4, hero)
        force(pb, KM_CRACKED, 0)
        pb.memory[DOOR] = 0
        run(pb, boss, 2, hero)
        check_body(pb, "kcrack", "Act IV cracked")
        far_east = (212, pb.memory[TY] * 8 + 20)
        force(pb, KM_CHARGE, 0)
        cracked = False
        for _ in range(200):
            run(pb, boss, 1, far_east)
            if pb.memory[MODE] == KM_CRACKED and pb.memory[DOOR]:
                cracked = True
                break
            if pb.memory[MODE] == KM_IDLE:
                break
        assert cracked, f"the charge did not crack on the wall (mode {pb.memory[MODE]}, tx {pb.memory[TX]})"
        assert pb.memory[TX] == 18, f"the charge stopped at tx {pb.memory[TX]}"
        print("   Act IV: cracked kiln; the charge cracks open on the east wall")

        # ---- 6 the wreck, then the Pack.
        pb.memory[boss + 14] = 1
        bx, by = box(pb)
        for _ in range(4):
            fire(pb, boss, bx + 31, by + 35, frames=10, hero=hero)
            if pb.memory[DEAD]:
                break
        run(pb, boss, 30, hero)
        assert pb.memory[DEAD] and not pb.memory[ON], "no wreck after the kill"
        check_body(pb, "kwreck", "wreck")
        pb.button("start")
        for _ in range(180):
            pb.tick()
            if pb.memory[SCREEN] == 9:
                break
        assert pb.memory[SCREEN] == 9, "the Pack did not open"
        pb.tick(30)
        pb.button("b")
        for _ in range(180):
            pb.tick()
            if pb.memory[SCREEN] == 5:
                break
        assert pb.memory[SCREEN] == 5, "the Pack did not close"
        # LCD on is not the room shown (#1029): wait for the veil to lift.
        for _ in range(300):
            pb.tick()
            if pb.memory[VEIL] == 0:
                break
        assert pb.memory[VEIL] == 0, "the room never came back from the Pack"
        pb.tick(10)
        check_body(pb, "kwreck", "wreck after the Pack")
        print("6. wreck stands, and survives the Pack")
    finally:
        pb.stop(save=False)
    print("PASS test_kiln_king")


if __name__ == "__main__":
    main()
