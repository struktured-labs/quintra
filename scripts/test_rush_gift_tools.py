#!/usr/bin/env python3
"""Boss Rush gift cards for the Pack tools and the Worldglass relics.

The third (special) card of a Boss Rush draft can be a Rift Bomb, Echo
Chime, Mirror Shard, Blast Seed or Rift Lens (boss_rush.c rush_specials[]).
This replays the first intermission from one save state with different RNG
states (rush_sav_t.rs) until each of the five has been offered, and checks
for each one:

  - the card's name and effect line, and its 16x16 icon: the gift's own
    pickup icon (tiles_items.c sprite_item_icons[21..25]) doubled into OBJ
    tiles 8..11;
  - taking it: Rift Bomb and Echo Chime add two Pack charges, Mirror Shard
    one, and Blast Seed / Rift Lens are carried as relics.

With a Rift Bomb in hand it then opens the Pack in fight 2 and uses one:
the eight bomb shots must appear, and the arena's walls and doors must not
change (a rush arena stays sealed, #876).

  uv run --with pyboy python scripts/test_rush_gift_tools.py
"""
import io
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_boss_rush as tb  # noqa: E402
from test_boss_rush import (BOSS, ENT, ENT_SIZE, IS_BOSS, N_ENT, PL, ROOM,  # noqa: E402
                            ROOT, Emu, check, kill_boss, start_rush, sym)

INVENTORY = 9                    # SCREEN_INVENTORY (the Pack), screen.h
PL_X, PL_Y, PL_INV = 9, 11, 24   # player offsets (as test_bomb_wall.py)
PL_NEW_B = 45                    # waygear_equipped: high nibble = unseen B items
SAV_CURSOR, SAV_OFFER, SAV_RS = 2, 6, 31   # rush_sav_t, SRAM bank 3
TILEMAP = sym("_room_tilemap")
SELECTED_TOOL = sym("_selected_tool")
ROOM_W, ROOM_H = 20, 17
# tiles.h: wall, door, cracked wall, bomb wall, locked door. Only these are
# checked: the Colossus's own body tiles move with it every frame.
SEALS = {2, 3, 24, 71, 126}
ENT_PROJECTILE, EF_ACTIVE, EF_PLAYER_PROJ = 1, 0x01, 0x10
CARD2_TOP = 3 + 4 * 2

GIFTS = {
    40: ("RIFT BOMB", "BURST X2", 2),
    41: ("ECHO CHIME", "HUSH SHOT X2", 2),
    42: ("MIRROR SHARD", "REFLECT ALL", 1),
    43: ("BLAST SEED", "A HIT BURSTS", 0),   # 0 = carried relic
    44: ("RIFT LENS", "3RD A BEAMS", 0),
}


def rom_icons():
    """sprite_item_icons[30][16] from tiles_items.c (8x8 2bpp tiles)."""
    txt = (ROOT / "src/render/tiles_items.c").read_text()
    body = re.search(r"sprite_item_icons\[30\]\[16\] = \{(.*?)\n\};", txt, re.S).group(1)
    b = [int(x, 16) for x in re.findall(r"0x([0-9A-Fa-f]{2})", re.sub(r"//.*", "", body))]
    return [b[i * 16:(i + 1) * 16] for i in range(30)]


def doubled(src):
    """rush_gift.c build_icon(): 8x8 -> TL, TR, BL, BR, each pixel 2x2."""
    def dbl(n):
        r = 0
        for _ in range(4):
            r = (r << 2) | (3 if n & 8 else 0)
            n <<= 1
        return r & 0xFF
    out = []
    for q in range(4):
        rows = src[8:] if q & 2 else src[:8]
        t = []
        for r in range(4):
            lo, hi = rows[r * 2], rows[r * 2 + 1]
            if q & 1:
                lo, hi = lo & 15, hi & 15
            else:
                lo, hi = lo >> 4, hi >> 4
            a, b = dbl(lo), dbl(hi)
            t += [a, b, a, b]
        out += t
    return out


def inventory(e):
    return [e.m[PL + PL_INV + i] for i in range(16)]


def walls(e):
    """Where the arena is sealed: its walls and doors (tile & 0x7F)."""
    t = [e.m[TILEMAP + i] & 0x7F for i in range(ROOM_W * ROOM_H)]
    return [(i, v) for i, v in enumerate(t) if v in SEALS]


def player_shots(e):
    n = 0
    for i in range(N_ENT):
        b = ENT + i * ENT_SIZE
        if (e.m[b] == ENT_PROJECTILE and (e.m[b + 1] & EF_ACTIVE)
                and (e.m[b + 1] & EF_PLAYER_PROJ)):
            n += 1
    return n


def use_bomb(e):
    """Pack page 0, TOOL row: the first tool held is the bomb; A taps it."""
    e.m[PL + PL_NEW_B] = e.m[PL + PL_NEW_B] & 0x0F   # open on the Pack, not B ITEMS
    e.m[SELECTED_TOOL] = 0
    e.tap("start", 5)
    if e.until(lambda: e.scr() == INVENTORY, 120) < 0:
        check(False, "START opens the Pack in a rush fight")
        return False
    e.tick(30)
    e.pb.button_press("a")
    e.tick(4)
    e.pb.button_release("a")
    best = 0
    for _ in range(240):
        best = max(best, player_shots(e))
        if e.scr() == ROOM:
            break
        e.tick()
    if e.scr() != ROOM:
        check(False, "the Pack returns to the fight after A")
        return False
    for _ in range(30):
        best = max(best, player_shots(e))
        e.tick()
    e.bomb_shots = best
    return True


def check_card(e, gid, icons):
    name, effect, _ = GIFTS[gid]
    check(e.shows(CARD2_TOP + 1, 6, name) and e.shows(CARD2_TOP + 2, 6, effect),
          f"{gid}: card reads {name} / {effect} "
          f"(rows {e.row(CARD2_TOP + 1)} {e.row(CARD2_TOP + 2)})")
    art = [e.m[0, 0x8000 + 8 * 16 + k] for k in range(64)]
    want = doubled(icons[21 + gid - 40])
    check(art == want and any(want), f"{gid}: card icon is its pickup icon, doubled")


def take_card(e, gid):
    _, _, charges = GIFTS[gid]
    before = inventory(e)
    e.tap("down")
    e.tap("down")
    e.tick(4)
    check(e.sram_bytes(3, 1, 0xA000 + SAV_CURSOR)[0] == 2, f"{gid}: cursor on card 3")
    e.tap("a")
    if e.until(lambda: e.scr() == ROOM and e.m[IS_BOSS] == 1, 900) < 0:
        check(False, f"{gid}: A takes the gift -> fight 2")
        return False
    after = inventory(e)
    if charges:
        got = after.count(gid) - before.count(gid)
        check(got == charges, f"{gid}: {got} Pack charges added (want {charges})")
    else:
        check(gid not in before and after.count(gid) == 1, f"{gid}: carried as a relic")
    return True


def main():
    icons = rom_icons()
    e = Emu()
    if start_rush(e) is False:
        check(False, "rush start")
        print(f"\n{len(tb.FAIL)} FAILED")
        sys.exit(1)
    e.until(lambda: e.scr() == ROOM and e.m[IS_BOSS] == 1, 900)
    e.tick(30)
    state = io.BytesIO()
    e.pb.save_state(state)
    seen, offered = set(), []
    bombed = False
    rs = 0x2545F491
    for attempt in range(80):
        if len(seen) == len(GIFTS) and bombed:
            break
        state.seek(0)
        e.pb.load_state(state)
        rs ^= (rs << 13) & 0xFFFFFFFF
        rs ^= rs >> 17
        rs ^= (rs << 5) & 0xFFFFFFFF
        for i, b in enumerate(rs.to_bytes(4, "little")):
            e.m[3, 0xA000 + SAV_RS + i] = b
        kill_boss(e)
        if e.until(lambda: e.scr() == BOSS, 400) < 0:
            check(False, f"attempt {attempt}: kill -> intermission")
            break
        e.until(lambda: (e.m[0xFF40] & 0x80) and e.row(3, 1, 1) == [96], 60)
        e.tick(10)
        gid = e.sram_bytes(3, 3, 0xA000 + SAV_OFFER)[2]
        offered.append(gid)
        if gid not in GIFTS or (gid in seen and (gid != 40 or bombed)):
            continue
        if gid not in seen:
            check_card(e, gid, icons)
        seen.add(gid)
        if not take_card(e, gid) or gid != 40 or bombed:
            continue
        # Fight 2 with two Rift Bombs: use one beside the east wall.
        bombed = True
        e.tick(60)
        e.m[PL + PL_X] = 140
        e.m[PL + PL_X + 1] = 0
        e.m[PL + PL_Y] = 64
        e.m[PL + PL_Y + 1] = 0
        e.tick(2)
        sealed = walls(e)
        if use_bomb(e):
            shots = e.bomb_shots
            check(shots >= 8, f"Rift Bomb in a rush arena: {shots} player shots (want 8)")
            check(inventory(e).count(40) == 1, "one Rift Bomb charge left")
            e.tick(10)
            after = walls(e)
            moved = [(i % ROOM_W, i // ROOM_W, v) for (i, v) in sealed if (i, v) not in after]
            check(not moved, f"the bomb leaves the arena's walls and doors alone {moved[:6]}")
    missing = sorted(set(GIFTS) - seen)
    check(not missing, f"every tool and relic card offered (missing {missing}; "
          f"specials seen {sorted(set(offered))})")
    check(bombed, "a Rift Bomb was taken and used in fight 2")
    e.pb.stop(save=False)
    if tb.FAIL:
        # The suite log keeps only the last line: name what failed there.
        print(f"\n{len(tb.FAIL)} FAILED: " + " | ".join(tb.FAIL)[:400])
        sys.exit(1)
    print("\nrush gift tools: all checks passed")


if __name__ == "__main__":
    main()
