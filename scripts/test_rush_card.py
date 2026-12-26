#!/usr/bin/env python3
"""Boss Rush in-arena title card, live-ROM contract (lane 14).

With the harness's cutscene mute lifted, every rush arena (nine Colossi,
then Hexa Dragmar) opens with a band under the HUD: window rows 1..3 read
"COLOSSUS  k OF 10" (FINAL 10 OF 10), the boss name and its epithet,
and WY slides 136 -> 104 -> 136. While the band shows, the fight is held:
the entity table, the hero and the run clock stand still and the d-pad does
nothing, and no button edge reaches the room. An immediate A cannot skip
it; a later A (or waiting) ends it,
then the hero can move. With the mute on (the harness default) the card
never shows, so test_boss_rush.py and the stage fixtures are unaffected.

Writes 4x before/after screenshots to tmp/rush_card/.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_rush_card.py
"""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ["QUINTRA_KEEP_INTRO"] = "1"    # the harness leaves attract_mute
import test_boss_rush as T                 # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tmp" / "rush_card"
OUT.mkdir(parents=True, exist_ok=True)
TILES_H = (ROOT / "src/render/tiles.h").read_text()

NAMES = ["HARKSTONE", "BRIAR CROWN", "KILN KING", "RIMEWEAVER", "BOGHEART",
         "DUSKHARROW", "SUN GOLEM", "BLOOD HYDRA", "THE UNNAMER",
         "HEXA DRAGMAR"]
EPITHETS = ["IT HEARS YOUR NAME", "COIL OF THE ROOTS", "THE KILN KING",
            "IT BINDS THE THAW", "THE DROWNED PULSE", "SCYTHE AT THE GATE",
            "NOON WITHOUT END", "THREE MOUTHS BLEED", "LORD OF THE VOID",
            "THE SIXTH"]
MUTE, BARK = T.sym("_attract_mute"), T.sym("_bark_state")
VEIL = T.sym("_palette_veil")
SHADOW = T.sym("_palette_bg_shadow")
WY = 0xFF4A
Y_TILE = 250
RS_TIMER = 7          # run_state.run_timer (u16)
PL_X = 9              # player.x (i16)


def tdef(name):
    return int(re.search(rf"#define {name}\s+(\d+)", TILES_H).group(1))


GLYPH = {tdef("HUD_BLANK"): " "}
for n in re.findall(r"#define (?:BGT_AREA|HUD_STATUS)_([A-Z])\s", TILES_H):
    for pre in ("BGT_AREA_", "HUD_STATUS_"):
        try:
            GLYPH.setdefault(tdef(pre + n), n)
        except AttributeError:
            pass
for d in range(10):
    GLYPH[tdef("HUD_DIGIT_0") + d] = str(d)


def win_row(e, y):
    """Window row y as text. Bank-1 Y tile reads as 'Y'."""
    s = ""
    for x in range(20):
        t = e.pb.memory[0, 0x9C00 + y * 32 + x]
        a = e.pb.memory[1, 0x9C00 + y * 32 + x]
        if (a & 0x08) and t == Y_TILE:
            s += "Y"
        elif a & 0x08:
            s += "?"
        else:
            s += GLYPH.get(t, "?")
    return s


def shot(e, name):
    e.pb.screen.image.resize((640, 576), 0).save(OUT / name)


def unmute(e):
    e.m[MUTE] = 0


def ent_bytes(e):
    return bytes(e.m[T.ENT + i] for i in range(T.N_ENT * T.ENT_SIZE))


def timer(e):
    return e.m[T.RS + RS_TIMER] | (e.m[T.RS + RS_TIMER + 1] << 8)


def px(e):
    return e.m[T.PL + PL_X] | (e.m[T.PL + PL_X + 1] << 8)


def fight(e, k):
    tag = f"boss {k}"
    n = e.until(lambda: e.scr() == T.ROOM and e.m[T.IS_BOSS] == 1, 900)
    T.check(n >= 0, f"{tag}: arena loaded")
    # ROOM loads for ~40-60 frames behind the #1029 veil (LCD on, palettes
    # black); count only frames that show the room.
    lit = 0
    for _ in range(200):
        if e.m[BARK] & 0x80:
            break
        lit += (e.m[0xFF40] >> 7) & (e.m[VEIL] == 0)
        e.tick()
    T.check(e.m[BARK] & 0x80 and lit <= 3,
            f"{tag}: card shows on entry ({lit} lit frames before, "
            f"bark_state {e.m[BARK]:#x})")
    n = e.until(lambda: e.m[WY] == 104, 30)
    T.check(n >= 0, f"{tag}: band slid up to WY 104 (WY {e.m[WY]})")
    rows = [win_row(e, y) for y in (1, 2, 3)]
    head = f"COLOSSUS   {k + 1} OF 10" if k < 9 else "FINAL     10 OF 10"
    T.check(rows[0].strip() == head, f"{tag}: row 1 {rows[0].strip()!r}")
    pal = {e.pb.memory[1, 0x9C00 + 32 + x] for x in range(20)}
    # On 7 where the body wears 5 (#1842). The Kiln King's pack comes first.
    want = {7} if k in (0, 3, 4, 6, 7, 9) else {5}
    T.check(pal == want, f"{tag}: row 1 palette {sorted(pal)}")
    colour0 = [e.m[SHADOW + (e.pb.memory[1, 0x9C00 + 32 * y + x] & 7) * 8 + b]
               for y in range(5) for x in range(20) for b in (0, 1)]
    T.check(not any(colour0), f"{tag}: the whole band stands on black")
    T.check(rows[1].strip() == NAMES[k], f"{tag}: name {rows[1].strip()!r}")
    T.check(rows[2].strip() == EPITHETS[k],
            f"{tag}: epithet {rows[2].strip()!r}")
    T.check(len(rows[1]) - len(rows[1].lstrip())
            == (20 - len(NAMES[k])) // 2, f"{tag}: name centred")
    if k == 0:
        base = 0x8000 if e.m[0xFF40] & 0x10 else 0x9000   # ids < 128

        def tile(bank, tid, at):
            return [e.pb.memory[bank, at + tid * 16 + i] for i in range(16)]
        x = tile(0, tdef("HUD_STATUS_X"), base)
        t = tile(0, tdef("BGT_AREA_T"), base)
        y = tile(1, Y_TILE, 0x8000)
        T.check(y == x[:6] + t[6:] and any(y),
                "Y glyph = arms of X over the stem of T, in VRAM bank 1")
    shot(e, f"after_boss{k}.png")
    # Held: d-pad does nothing; entities, hero, run clock stand still.
    ents, x0, t0 = ent_bytes(e), px(e), timer(e)
    e.pb.button_press("right")
    e.tick(70)
    e.pb.button_release("right")
    T.check(ent_bytes(e) == ents, f"{tag}: entities frozen under the card")
    T.check(px(e) == x0, f"{tag}: hero held ({x0} -> {px(e)})")
    T.check(timer(e) == t0, f"{tag}: run clock held ({t0} -> {timer(e)})")
    T.check(e.m[WY] == 104, f"{tag}: still showing after 70 frames")
    if k % 2 == 0:
        n = e.until(lambda: e.m[BARK] == 1, 200)
        T.check(n > 20, f"{tag}: card ends on its own ({n} more frames)")
    else:
        e.tap("a")
        n = e.until(lambda: e.m[BARK] == 1, 24)
        T.check(n >= 0, f"{tag}: A skips the card")
    T.check(e.m[WY] == 136, f"{tag}: HUD back at WY 136")
    # The fight is live again: the hero walks. (Arena openers can land a
    # knockback in these frames, so try both ways.)
    moved = False
    for way in ("left", "right", "left"):
        e.tick(6)
        x0 = px(e)
        e.pb.button_press(way)
        e.tick(20)
        e.pb.button_release(way)
        if px(e) != x0:
            moved = True
            break
    T.check(moved, f"{tag}: hero moves after the card")
    e.tick(30)
    T.check(e.m[BARK] == 1 and e.m[WY] == 136, f"{tag}: card does not repeat")


def guard_check(e):
    """Fight 0 again from a fresh run: an A right at the start cannot skip."""
    e.until(lambda: e.scr() == T.ROOM and e.m[BARK] & 0x80, 900)
    e.tick(4)
    e.tap("a", 3)
    T.check(e.m[BARK] & 0x80 and e.m[WY] != 136,
            f"early A does not skip (bark {e.m[BARK]:#x}, WY {e.m[WY]})")


def main():
    # Fresh run for the early-A guard.
    e = T.Emu()
    unmute(e)
    T.start_rush(e)
    unmute(e)
    guard_check(e)
    e.pb.stop(save=False)

    # Full rush: all ten cards.
    e = T.Emu()
    if T.start_rush(e) is False:
        T.check(False, "rush start")
        return
    for k in range(10):
        unmute(e)
        if k == 9:
            T.check(e.until(lambda: e.scr() == T.ROOM and e.m[T.HEXA_ON], 900)
                    >= 0, "Hexa Dragmar arena")
        fight(e, k)
        if k == 9:
            break
        T.kill_boss(e)
        T.check(e.until(lambda: e.scr() == T.BOSS, 900) >= 0,
                f"boss {k}: intermission")
        e.tick(10)
        unmute(e)
        e.tap("a")
    e.pb.stop(save=False)

    # Harness mute (the default for every other test): no card.
    os.environ.pop("QUINTRA_KEEP_INTRO", None)
    e = T.Emu()
    T.start_rush(e)
    e.m[MUTE] = 1
    e.until(lambda: e.scr() == T.ROOM and e.m[T.IS_BOSS] == 1, 900)
    e.m[MUTE] = 1
    e.tick(40)
    T.check(e.m[BARK] == 1 and e.m[WY] == 136,
            f"muted: no card (bark {e.m[BARK]:#x}, WY {e.m[WY]})")
    e.pb.stop(save=False)


if __name__ == "__main__":
    main()
    print("PASS" if not T.FAIL else f"FAIL ({len(T.FAIL)})")
    sys.exit(1 if T.FAIL else 0)
