#!/usr/bin/env python3
"""The Rift Index's 3 by 3 grid (#1815, src/game/rift_index.c), by controller.

- LEFT and RIGHT go one cell sideways, on through the rows and round from
  stage 9 to 1; UP and DOWN one row, round in their column. All four from
  every cell, and the stage A then takes is the one that is lit.
- A held direction moves once, a bouncing contact once, two presses twice.
- On the glass: each portrait is its picture in its own colours, the chosen
  cell bright in a gold frame, the other eight dimmed, stage and Colossus
  named. A real CGB would hold the same colours (cgb_palette_model.py).
- A move changes the two cells and the text, and no frame of it goes blank.
- 36 sprites, at most 10 a line.
- Closed with B the title is the title again, tiles, attributes, colours and
  heroes; A opens Choose Your Vessel as START does; and the first room after
  a visit has the tiles it has without one.
- gen_rift_index.py's output is current.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with pyboy --with pillow python scripts/test_rift_index.py
"""
import io
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pyboy import PyBoy  # noqa: E402
from cgb_palette_model import PaletteModel  # noqa: E402
from test_title_stage_warp import (BLANK_SRAM, CLASS_SELECT, CODE, NOI, ROM, ROOM, boot,  # noqa: E402
                                   index_up, press, symbol, ticks, until)

ROOT = Path(__file__).resolve().parent.parent
NAMES = ("CRYSTAL CAVERNS", "VERDANT HOLLOW", "EMBER DEPTHS", "FROST VAULT", "TOXIC MIRE",
         "SHADOW KEEP", "GOLDEN TEMPLE", "BLOODMOON", "VOID SANCTUM")
BOSSES = ("HARKSTONE", "BRIAR CROWN", "KILN KING", "RIMEWEAVER", "BOGHEART", "DUSKHARROW",
          "SUN GOLEM", "BLOOD HYDRA", "THE UNNAMER")
STEP = {"right": lambda s: (s + 1) % 9, "left": lambda s: (s - 1) % 9,
        "down": lambda s: (s + 3) % 9, "up": lambda s: (s - 3) % 9}
WARP, BG_SHADOW, OBJ_SHADOW = (symbol(n) for n in (
    "title_stage_warp", "palette_bg_shadow", "palette_obj_shadow"))
GOLD, BANK1 = 7, 8
SPRITES = {0: 1, 5: 2, 8: 3}                    # stage: OBJ palette
FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        FAILS.append(what)


def art():
    """Tiles and colours out of the generated C."""
    src = (ROOT / "src/render/rift_index_art.c").read_text()
    tiles, pals = src.split("rift_tiles[9]")[1].split("rift_pal[9]")
    pals = pals.split("rift_line_tiles")[0]
    t = [int(v, 16) for v in re.findall(r"0x([0-9A-F]{2})\b", tiles)]
    p = [int(v, 16) for v in re.findall(r"0x([0-9A-F]{4})\b", pals)]
    assert len(t) == 9 * 192 and len(p) == 72, (len(t), len(p))
    return [t[i * 192:i * 192 + 192] for i in range(9)], \
        [[p[i * 8 + k * 4:i * 8 + k * 4 + 4] for k in (0, 1)] for i in range(9)]


def cell(s):
    return 3 + s % 3 * 5, 1 + s // 3 * 4


def attr(m, x, y):
    return m[1, 0x9800 + y * 32 + x]


def text(m, y):
    font = " 0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    return "".join(font[t] if t < 37 else "?" for t in
                   (m[0, 0x9800 + y * 32 + x] for x in range(20))).strip()


def lit(m):
    """The cells whose whole frame is gold, but for the heading in the top line."""
    out = []
    for s in range(9):
        x, y = cell(s)
        edge = [(x + i, y + j) for i in range(4) for j in (-1, 3)] + \
               [(x + i, y + j) for i in (-1, 4) for j in range(3)]
        if all(attr(m, *e) == GOLD | BANK1 for e in edge if e[1] or not 5 <= e[0] < 15):
            out.append(s)
    return out


def open_index():
    pb = boot()
    for b in CODE:
        press(pb, b)
    for _ in range(90):
        if index_up(pb):
            break
        pb.tick()
    assert index_up(pb), "the code did not open the index"
    ticks(pb, 8)
    return pb


def go(pb, s):
    while lit(pb.memory) != [s]:
        press(pb, "right", 8)


def steps():
    pb = open_index()
    m, wrong = pb.memory, []
    check(lit(m) == [0], f"it opens on stage 1 (lit: {lit(m)})")
    for s in range(9):
        for key, want in STEP.items():
            go(pb, s)
            press(pb, key, 8)
            if lit(m) != [want(s)] or text(m, 13) != NAMES[want(s)]:
                wrong.append((s + 1, key, [v + 1 for v in lit(m)]))
    check(not wrong, f"one press, one cell: four directions from nine cells {wrong or ''}")
    for key in STEP:
        go(pb, 4)
        pb.button_press(key)
        ticks(pb, 180)
        pb.button_release(key)
        ticks(pb, 8)
        check(lit(m) == [STEP[key](4)], f"{key.upper()} held for three seconds moves once")
        go(pb, 4)
        for down in (1, 0, 1):                  # the contact opens for a frame
            (pb.button_press if down else pb.button_release)(key)
            ticks(pb, 1)
        ticks(pb, 8)
        pb.button_release(key)
        ticks(pb, 8)
        check(lit(m) == [STEP[key](4)], f"{key.upper()} bouncing as it goes down moves once")
        go(pb, 4)
        pb.button_press(key)
        ticks(pb, 10)
        for down in (0, 1, 0, 1, 0):            # and as it comes up
            (pb.button_press if down else pb.button_release)(key)
            ticks(pb, 1)
        ticks(pb, 8)
        check(lit(m) == [STEP[key](4)], f"{key.upper()} bouncing as it comes up moves once")
    go(pb, 4)
    press(pb, "right", 8)
    press(pb, "right", 8)
    check(lit(m) == [6], "two presses move twice")
    lost = []
    for wait in (254, 255, 256, 257, 258, 259, 512):     # a u8 frame count wraps
        at = lit(m)[0]
        ticks(pb, wait)
        press(pb, "right", 8)
        if lit(m) != [STEP["right"](at)]:
            lost.append(wait)
    check(not lost, f"a press after any pause moves {lost or ''}")
    pb.stop(save=False)


def chooses():
    """Straight to A, from the first cell: also reads the old page's steps."""
    got = {}
    for key, want in STEP.items():
        pb = open_index()
        press(pb, key, 8)
        press(pb, "a", 4)
        until(pb, CLASS_SELECT, 90)
        got[key] = (pb.memory[WARP] + 1, want(0) + 1)
        pb.stop(save=False)
    check(all(a == b for a, b in got.values()), f"the lit stage is the one A takes: {got}")


def glass():
    tiles, pals = art()
    pb = boot()
    model = PaletteModel(pb, NOI.read_text())
    for b in CODE:
        press(pb, b)
    ticks(pb, 60)
    m, wrong, most, line = pb.memory, [], 0, 0
    for s in range(9):
        go(pb, s)
        ticks(pb, 12)                           # the VBlank heal's passes
        model.lost()
        lost = model.lost(bg=range(8), obj=(1, 2, 3))
        if lost:
            wrong.append((s + 1, "a real CGB lost", lost))
        if (text(m, 13), text(m, 14)) != (NAMES[s], BOSSES[s]):
            wrong.append((s + 1, text(m, 13), text(m, 14)))
        for k in range(9):
            x, y = cell(k)
            shown, slots = [], set()
            for i in range(12):
                if k in SPRITES:
                    e = [e for e in range(40) if m[0xFE00 + e * 4] == (y + i // 4) * 8 + 16
                         and m[0xFE01 + e * 4] == (x + i % 4) * 8 + 8]
                    if len(e) != 1:
                        wrong.append((k + 1, "sprites", e))
                        break
                    at, slot = 0x8000 + m[0xFE02 + e[0] * 4] * 16, m[0xFE03 + e[0] * 4]
                    shown += m[0, at:at + 16]
                else:
                    slot = attr(m, x + i % 4, y + i // 4)
                    at = 0x9000 + m[0, 0x9800 + (y + i // 4) * 32 + x + i % 4] * 16
                    shown += m[slot >> 3 & 1, at:at + 16]
                slots.add(slot & 7)
            base = OBJ_SHADOW if k in SPRITES else BG_SHADOW
            slot = min(slots)
            has = [m[base + slot * 8 + c * 2] | m[base + slot * 8 + c * 2 + 1] << 8 for c in range(4)]
            if shown != tiles[k] or len(slots) != 1 or has != pals[k][k == s]:
                wrong.append((k + 1, "picture", shown == tiles[k], slots, has))
        ys = [m[0xFE00 + e * 4] for e in range(40) if 0 < m[0xFE00 + e * 4] < 160]
        most = max(most, len(ys))
        line = max(line, max(sum(v <= r + 16 < v + 8 for v in ys) for r in range(144)))
    check(not wrong, f"nine portraits, names, colours, each stage lit in turn {wrong[:3] or ''}")
    check(most == 36 and line <= 10, f"{most} sprites, {line} on a line at most")
    pb.stop(save=False)


def moves():
    pb = open_index()
    ticks(pb, 20)
    outside, dark, before = 0, 0, None
    for key in ("right", "down", "left", "up", "left", "down"):
        ticks(pb, 6)
        a = lit(pb.memory)[0]
        before = pb.screen.image.convert("RGB").copy()
        b = STEP[key](a)
        pb.button(key)
        for _ in range(8):
            pb.tick()
            now = pb.screen.image.convert("RGB")
            dark += sum(sum(p) > 60 for p in now.getdata()) < 4000
            for y in range(0, 144):
                for x in range(0, 160, 2):
                    if now.getpixel((x, y)) != before.getpixel((x, y)):
                        near = any(cell(c)[0] * 8 - 8 <= x < cell(c)[0] * 8 + 40
                                   and cell(c)[1] * 8 - 8 <= y < cell(c)[1] * 8 + 32 for c in (a, b))
                        outside += not (near or 104 <= y < 120)
    check(not outside, f"a move changes its two cells and two lines ({outside} pixels elsewhere)")
    check(not dark, f"no blank frame in a move ({dark})")
    pb.stop(save=False)


def page(m, model):
    """What a page looks like, but for the title's moving parts."""
    keep = [(x, y) for y in range(18) if y not in (8, 9) for x in range(20)]
    return ([m[0, 0x9800 + y * 32 + x] for x, y in keep], [attr(m, x, y) for x, y in keep],
            [m[BG_SHADOW + s * 8 + c] for s in range(1, 7) for c in range(8)],
            list(model.ram[0x6B][8:48]),        # what the hardware holds
            [m[0xFE03 + i * 4] for i in range(20)], [m[0xFE00 + i * 4] for i in range(20, 40)],
            m[0, 0x8000:0x8140], m[0, 0x8000 + 82 * 16:0x8000 + 102 * 16], m[0, 0x9000:0x9250])


def exits():
    # From power-on: the model must see the title's own colours go in.
    pb = PyBoy(str(ROM), window="null", cgb=True, ram_file=io.BytesIO(BLANK_SRAM))
    model = PaletteModel(pb, NOI.read_text())
    ticks(pb, 300)
    want = page(pb.memory, model)
    for turn in (1, 2):
        for b in CODE:
            press(pb, b)
        ticks(pb, 60)
        assert index_up(pb), "no index"
        press(pb, "down", 8)
        press(pb, "b", 60)
        got = page(pb.memory, model)
        bad = [n for n, a, b in zip(("tiles", "attributes", "BG colours", "OBJ colours", "props",
                                     "parked sprites", "heroes", "steps", "font"), got, want) if a != b]
        check(not bad and not model.lost(bg=range(1, 7), obj=range(1, 6)),
              f"B, time {turn}: the title is back {bad or ''}{model.lost(bg=range(1, 7), obj=range(1, 6)) or ''}")
    pb.stop(save=False)

    def shot(visit, rooms):
        pb = boot()
        if visit:
            for b in CODE:
                press(pb, b)
            ticks(pb, 60)
            press(pb, "right", 8)
            press(pb, "left", 8)
        if visit == "b":
            press(pb, "b", 60)
        press(pb, "a" if visit == "a" else "start", 8)
        until(pb, CLASS_SELECT, 90)
        ticks(pb, 60)
        m = pb.memory
        seen = pb.screen.image.convert("RGB").tobytes()
        cells = [attr(m, x, y) for y in range(18) for x in range(20)]
        if not rooms:
            pb.stop(save=False)
            return seen, cells
        at = symbol("loop_frame_counter")
        m[at], m[at + 1] = 9, 3                 # one seed for both
        press(pb, "a", 4)
        until(pb, ROOM)
        ticks(pb, 200)
        # Every tile it shows, by place: floor, window and sprites.
        out = {}
        for base in (0x9800, 0x9C00):
            for i in range(0x400):
                t, a = m[0, base + i], m[1, base + i]
                at = 0x8000 + t * 16 + (0x1000 if t < 128 else 0)
                out[f"{base + i:04X}"] = (t, a, bytes(m[a >> 3 & 1, at:at + 16]))
        for i in range(40):
            y, x, t, a = (m[0xFE00 + i * 4 + k] for k in range(4))
            if 0 < y < 160 and 0 < x < 168:
                out[f"sprite {i}"] = (t, a, bytes(m[a >> 3 & 1, 0x8000 + t * 16:0x8010 + t * 16]))
        pb.stop(save=False)
        return out
    plain = shot(None, False)
    check(shot("a", False) == plain, "A opens Choose Your Vessel as START does, pixel for pixel")
    a, b = shot(None, True), shot("b", True)
    odd = [k for k in a if a[k] != b.get(k)]
    check(len(a) > 2048 and not odd,
          f"the first room shows the same tiles after a visit ({len(a)} looked at, {len(odd)} differ {odd[:6]})")


def main():
    gen = subprocess.run([sys.executable, str(ROOT / "scripts/gen_rift_index.py"), "--check"])
    check(gen.returncode == 0, "rift_index_art.c is current")
    chooses()
    steps()
    glass()
    moves()
    exits()
    print(f"[rift-index] FAIL {len(FAILS)}" if FAILS else
          "[rift-index] PASS one press one cell, nine portraits, clean on a real CGB, clean exits")
    return bool(FAILS)


if __name__ == "__main__":
    sys.exit(main())
