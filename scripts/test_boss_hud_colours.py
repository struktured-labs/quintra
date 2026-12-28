#!/usr/bin/env python3
"""The HUD and a boss that wears its palettes keep out of each other's way.

BG palettes 5 (Will lane, notices) and 6 (magic digits) are also the BG-tile
Colossi's body palettes (spec 2026-12-26-hud-lent-palettes.md). In all ten
arenas, with the magic changing and notices of every palette coming up:

  * every HUD cell stands on black, and the magic number on the glass is the
    font's digit in one colour;
  * no HUD colour ever reaches a body's palette;
  * a body's see-through colour is the floor's, also when the floor's light
    changes and in Harkstone's Act IV darkness;
  * nothing is lost on a real CGB (cgb_palette_model.py);
  * the Will lane and the B box come back after a notice, tile for tile, and
    after a MAX's lock, all in one ink;
  * no arena shows a tile the HUD inks (Hexa's coils hold most of the atlas);
  * a hit flash keeps its white while the floor's light changes.

usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
       uv run --with pyboy --with pillow python scripts/test_boss_hud_colours.py
"""
import re
import sys

import capture_roster_sheets as roster
import test_boss_identity as identity
import test_hexa_dragmar as hexa
import test_kiln_king as kiln
from cgb_palette_model import PaletteModel
from test_boss_identity import EN, PL, ROM, addr, enter_boss, put16
from test_will_mastery_hud import FRAME, LEVEL_OFFSET, READY, WILL_OFFSET
from test_will_mastery_hud import SLOW as LOCK

SHADOW, VEIL = addr("_palette_bg_shadow"), addr("_palette_veil")
SCREEN, NOTICE = addr("_loop_current_screen"), addr("_hud_notice_ticks")
DIRTY, PENDING = addr("_palette_bg_dirty"), addr("_palette_bg_pending_commit")
LENT, DARK = addr("_hud_lent"), addr("_hk_dark")
NOI = ROM.with_suffix(".noi").read_text()
NAMES = ("Harkstone", "Briar Crown", "Kiln King", "Rimeweaver", "Bogheart",
         "Duskharrow", "Sun Golem", "Blood Hydra", "The Unnamer", "Hexa")
BODY = {0, 2, 3, 4, 6, 7}            # wear 5 and 6
WANT = [3, 2, 3, 3, 3, 0, 3, 3, 0, 7]    # 4: by her sanctum's lock
# (VRAM bank, tile) the HUD writes: the B box, the Will cells, the digits.
INKED = {(1, 126), (1, 127), (0, 123), (0, 26), (0, 27), (0, 124)}
POISON, SLOW, CURSE = 1, 3, 10
MP_1 = 10 | 14 << 5 | 20 << 10       # colour 1 of both magic palettes
failures = 0


def check(ok, msg):
    global failures
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    failures += not ok


def pal(m, slot):
    a = SHADOW + slot * 8
    return [m[a + i * 2] | m[a + i * 2 + 1] << 8 for i in range(4)]


def native(pb):
    """capture_roster_sheets' native calls on an emulator that is running."""
    e = roster.Emu.__new__(roster.Emu)
    e.pb, e.queue, e.busy, e.results, e.neutral = pb, [], None, [], False
    pb.hook_register(0, roster.HOOK, e._hook, None)
    return e


def digit(m, d):
    return [m[0, 0x9000 + (9 + d) * 16 + y * 2] for y in range(8)]


def glass(pb, col):
    """HUD cell `col` on the glass: bit rows of what is not black, colours."""
    im = pb.screen.image.convert("RGB")
    rows, colours = [], set()
    for y in range(136, 144):
        bits = 0
        for x in range(col * 8, col * 8 + 8):
            p = im.getpixel((x, y))
            lit = sum(p) > 24
            bits = bits << 1 | lit
            if lit:
                colours.add(p)
        rows.append(bits)
    return rows, colours


def lane(m):
    """The six cells a notice covers: attribute and the art under it."""
    out = []
    for x in range(10, 16):
        t, a = m[0, 0x9C00 + x], m[1, 0x9C00 + x]
        out.append((a, bytes(m[a >> 3 & 1, 0x9000 + t * 16 + k] for k in range(16))))
    return out


def arena(stage):
    name = NAMES[stage]
    wrong = []

    class Watched(identity.PyBoy):
        def tick(self, *args, **kwargs):
            out = super().tick(*args, **kwargs)
            m = self.memory
            # A body on 5 and the magic's colours on 6: half of it wears them.
            if m[SCREEN] == 5 and not m[VEIL] and pal(m, 5)[0] and pal(m, 6)[1] == MP_1:
                wrong.append(m[FRAME])
            return out
    if stage == 9:
        pb = hexa.qualified_sanctum()
    else:
        plain, identity.PyBoy = identity.PyBoy, Watched
        pb = enter_boss(stage, keep_open=True)[0]
        identity.PyBoy = plain
        check(not wrong, f"{name}: he comes in wearing his own colours ({len(wrong)} frames)")
    try:
        run(pb, stage, name)
    finally:
        pb.stop(save=False)


def run(pb, stage, name):
    m = pb.memory
    model = PaletteModel(pb, NOI)
    e = native(pb)
    boxes, bad_body, bad_mp, behind, seen = set(), set(), [], 0, set()
    boxed = [0] * 20
    passed = None

    def step(n=1):
        nonlocal behind, passed
        for _ in range(n):
            m[PL + 2] = m[PL + 1]
            m[PL + WILL_OFFSET], m[PL + LEVEL_OFFSET] = 70, 0
            pb.tick()
            if m[SCREEN] != 5 or m[VEIL]:
                continue
            for x in range(20):
                p = m[1, 0x9C00 + x] & 7
                # The frame a boss takes the slot, the HUD has not moved yet.
                boxed[x] = boxed[x] + 1 if pal(m, p)[0] else 0
                if boxed[x] > 1:
                    boxes.add((x, p, m[NOTICE] > 0))
            if m[NOTICE]:
                seen.add(tuple(m[1, 0x9C00 + x] & 7 for x in range(10, 16)))
            if stage in BODY and m[LENT] == 3:
                floor = pal(m, 0)[2]
                off = [s for s in (5, 6) if pal(m, s)[0] != floor]
                # In the game's own passes: a slow one spans three frames.
                behind = behind + (m[FRAME] != passed) if off else 0
                passed = m[FRAME]
                if behind > 2:          # the floor moved, the body follows
                    bad_body.add((tuple(off), hex(floor), hex(pal(m, 5)[0])))
            if m[LENT] & 2 and pal(m, 6)[1] == MP_1:
                bad_body.add("magic colours on the body")

    if stage == 2:                      # his pack fuses into the Kiln King
        boss = next(EN + i * 28 for i in range(32) if m[EN + i * 28] == 2
                    and m[EN + i * 28 + 17] == 1 and m[EN + i * 28 + 20] & 1)
        kiln.fuse(pb, boss, (16, 112))
    step(30)
    check(m[LENT] == WANT[stage], f"{name}: palettes lent {m[LENT]}, want {WANT[stage]}")
    top = m[PL + 3]
    for mp in (0, top - 1, top, 12, 47):
        m[PL + 3] = max(top, mp)
        m[PL + 4] = mp
        e.call("_hud_redraw_mp")
        step(6)
        for col, ch in enumerate(f"{mp:<2}"):
            got, colours = glass(pb, 8 + col)
            want = digit(m, int(ch)) if ch != " " else [0] * 8
            if got != want or len(colours) > 1:
                bad_mp.append((mp, col, got, colours))
    m[PL + 3] = top
    m[PL + 4] = 1
    e.call("_hud_redraw_mp")

    def quiet():
        for _ in range(3000):           # the boss may have an omen to name
            step()
            if not m[NOTICE]:
                break
        step(20)
        return not m[NOTICE]
    quiet()
    before = lane(m)
    check(not bad_mp, f"{name}: the magic number is clean on the glass {bad_mp[:1]}")
    for status in (POISON, SLOW, CURSE):
        e.call("_hud_show_status", (status, 1))
        for _ in range(200):
            step()
            if not m[NOTICE]:
                break
    e.call("_hud_show_mp_full")
    step(40)
    pb.screen.image.save(roster.ROOT / "tmp" / f"boss-hud-{stage}.png")
    check(quiet() and len(seen) >= 1 and lane(m) == before,
          f"{name}: the B box and the Will lane are back after the notices "
          f"{[x + 10 for x, (a, b) in enumerate(zip(lane(m), before)) if a != b]}")
    put16(pb, READY, (m[FRAME] | m[FRAME + 1] << 8) + 60)
    m[LOCK] = 1
    step(20)
    locked = lane(m)
    step(90)
    quiet()
    check(locked[2:] != before[2:] and lane(m) == before,
          f"{name}: the Will lane is all gold again after a MAX's lock")
    digits = {(0, 1), (0, 2)} if m[LENT] & 4 else {(0, 49), (0, 50)} if m[LENT] & 2 else set()
    map_at = 0x9C00 if m[0xFF40] & 8 else 0x9800
    shown = {(m[1, a] >> 3 & 1, m[0, a]) for a in range(map_at, map_at + 1024)
             if stage != 9 or a & 31 < 31 > (a & 1023) >> 5}    # her world is 31 x 31
    check(not shown & (INKED | digits), f"{name}: the room shows no tile the HUD inks "
          f"{sorted(shown & (INKED | digits))}")
    # The floor's light goes down, then up again.
    was = pal(m, 0)
    if stage in BODY:
        for shift in (1, 0):
            for i, c in enumerate(was):
                c = (c >> 1) & 0x3DEF if shift else c
                m[SHADOW + i * 2], m[SHADOW + i * 2 + 1] = c & 255, c >> 8
            m[DIRTY] |= 1
            m[PENDING] = 4
            step(20)
    if stage == 6:
        flash(pb, e, step, name)
    if stage == 0:
        for i in range(32):
            a = EN + i * 28
            if m[a] == 2 and m[a + 17] == 1 and m[a + 20] & 1:
                m[a + 14] = max(2, m[a + 23] // 10)
        for _ in range(900):
            step()
            if m[DARK]:
                break
        step(60)
        check(m[DARK] == 1 and pal(m, 5)[0] == pal(m, 0)[2],
              f"{name}: no box round him in the dark {hex(pal(m, 5)[0])} {hex(pal(m, 0)[2])}")
        pb.screen.image.save(roster.ROOT / "tmp" / "boss-hud-dark.png")
    check(not boxes, f"{name}: every HUD cell stands on black {sorted(boxes)[:4]}")
    check(not bad_body, f"{name}: the body keeps its own colours and the floor's {list(bad_body)[:2]}")
    # Only slots written since the model began to watch.
    lost = model.lost(bg=[s for s in (5, 6, 7) if s in model.asked[0x69]])
    check(not lost, f"{name}: nothing lost on a real CGB {lost or ''}")


def flash(pb, e, step, name):
    """A blow while the floor changes every tick, as under an omen."""
    m = pb.memory
    boss = next(i for i in range(32) if m[EN + i * 28] == 2 and m[EN + i * 28 + 17] == 1
                and m[EN + i * 28 + 20] & 1)
    base = pal(m, 0)[2]
    # One flash is lit for 4 to 7 frames on the glass, by where in the frame it
    # starts and ends: compare four of each kind.
    runs = [0, 0]
    for blow in range(8):
        moving = blow & 1
        m[SHADOW + 4], m[SHADOW + 5] = base & 255, base >> 8
        step(60)
        e.call("_boss_flash_start", (boss, 1), ticks=0)
        for k in range(24):
            if moving:
                c = base ^ (k & 1)
                m[SHADOW + 4], m[SHADOW + 5] = c & 255, c >> 8
            step()
            im = pb.screen.image.convert("RGB").crop((0, 16, 160, 136))
            runs[moving] += sum(min(p) > 240 for p in im.getdata()) > 900
    m[SHADOW + 4], m[SHADOW + 5] = base & 255, base >> 8
    step(20)
    check(runs[0] >= 12 and runs[1] * 4 >= runs[0] * 3,
          f"{name}: a hit flash is as white while the floor changes {runs}")


def wrecks():
    """The Rimeweaver's and Bogheart's wrecks lie in the floor's palette: what
    is see-through in the art is the floor's main shade, 2."""
    for name, header, tiles, runs, cells, art in (
            ("Rimeweaver", "frost_wyrm_tiles_gen.h", "wwreck_tiles", "wwreck_runs",
             "wwreck_map", "wyrm/wreck.txt"),
            ("Bogheart", "bogheart_tiles_gen.h", "bog_tiles_3", "bog_runs_3",
             "bog_map_3", "bog/wreck.txt")):
        text = (roster.ROOT / "src/game" / header).read_text()

        def table(n):
            body = re.search(rf"\b{n}\[[^\]]*\] = \{{(.*?)\}}", text, re.S).group(1)
            return [int(v, 0) for v in body.replace("\n", " ").split(",") if v.strip()]
        run_list, data, vram, at = table(runs), table(tiles), {}, 0
        for first, count in zip(run_list[::2], run_list[1::2]):
            for t in range(first, first + count):
                vram[t], at = data[at:at + 16], at + 16
        rows = (roster.ROOT / "assets" / art).read_text().split()
        rows = [r for r in rows if set(r) <= set(".123")]
        grid, wrong, open_px = table(cells), 0, 0
        for y, row in enumerate(rows):
            for x, c in enumerate(row):
                t = grid[(y >> 3) * (len(row) >> 3) + (x >> 3)]
                if c != "." or t == 0xFF:
                    continue
                lo, hi = vram[t][(y & 7) * 2:(y & 7) * 2 + 2]
                bit = 7 - (x & 7)
                open_px += 1
                wrong += (lo >> bit & 1 | (hi >> bit & 1) << 1) != 2
        check(open_px > 100 and not wrong,
              f"{name}'s wreck: {wrong} of {open_px} see-through pixels are not the floor")


if __name__ == "__main__":
    if not sys.argv[1:]:
        wrecks()
    for s in [int(a) for a in sys.argv[1:]] or range(10):
        arena(s)
    print(f"[boss-hud] FAIL {failures}" if failures else
          "[boss-hud] PASS ten arenas: the HUD on black, the bodies in their own colours")
    sys.exit(bool(failures))
