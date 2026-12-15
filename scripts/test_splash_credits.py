#!/usr/bin/env python3
"""#1277: the struktured labs splash at power-on, and the ending credits roll.

Splash (QUINTRA_KEEP_INTRO=1, so the harness does not mute the intro):
  * boot: SCREEN_INTRO opens on the splash. splash_t (borrowed scratch,
    reach_queue + 265) counts 1..120 with the LCD on and the struktured labs
    wordmark (#1286) drawn: its 16x6 tile map at SPLASH_WM_X/Y, every other
    visible cell blank, its tile data in VRAM bank 0, attributes palette 0
    (splash_wordmark_gen.c); then it reads 0xFF and the lore intro starts;
  * skip: A at splash frame 40 ends the splash on that frame; the intro
    still plays (the press does not also skip the intro);
  * START at the splash goes to the title, as START in the intro does;
  * muted boot (attract_mute set at main(), as the PyBoy shim does): the
    splash never starts (splash_t stays 0) and the title comes up.
Credits (the post-kill state poked as in test_ending.py):
  * the Void Lord ending runs out, then the credits roll (beat 5): QUINTRA
    first, STRUKTURED LABS, CARMELO PICCIONE, GBDK-2020 AND SDCC, WASMBOY,
    and it settles on THANKS FOR PLAYING!, then the results page (beat 3),
    and START there reaches the title;
  * START inside the 20-frame guard does not skip the roll; after it, START
    goes to the results;
  * the Hexa coda also rolls the credits.

Screenshots go to evidence/splash-credits/.

    uv run --with "pyboy==2.7.0" --with pillow \\
        python scripts/test_splash_credits.py
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

os.environ["QUINTRA_KEEP_INTRO"] = "1"
from pyboy import PyBoy  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_ending as TE  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc"))
NOI = ROM.with_suffix(".noi").read_text()
EVIDENCE = ROOT / "evidence" / "splash-credits"


def sym(name):
    return int(re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI).group(1), 16)


SCREEN, TRACK, MUTE = sym("_loop_current_screen"), sym("_music_track_id"), sym("_attract_mute")
SPLASH_T = sym("_reach_queue") + 265
TITLE, INTRO, VICTORY = 1, 4, 12
SPLASH_FRAMES, SPLASH_DONE = 120, 0xFF
BEAT_CREDITS, BEAT_RESULTS = 5, 3
FAIL: list[str] = []


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


def save(pb, name):
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    pb.screen.image.save(EVIDENCE / f"{name}.png")


def decode(tile):
    """font_min at tiles 0..36; text_glyph's '-' and '!' at 44 and 47."""
    if tile == 44:
        return "-"
    if tile == 47:
        return "!"
    return TE.decode(tile)


def view_row(pb, r):
    """Screen row r (0..17) of the scrolled BG, as text."""
    ring = ((pb.memory[0xFF42] >> 3) + r) & 31
    base = TE.bg_base(pb) + ring * 32
    return "".join(decode(pb.memory[0, base + x]) for x in range(20)).strip()


def wordmark_arrays():
    """splash_wm_tiles / splash_wm_map and the map origin, from the sources."""
    src = (ROOT / "src/game/splash_wordmark_gen.c").read_text()
    def arr(name):
        body = re.search(rf"{name}\[[^]]*\] = \{{(.*?)\}};", src, re.S).group(1)
        return [int(v, 0) for v in re.findall(r"0x[0-9A-Fa-f]+|\d+", body)]
    hdr = (ROOT / "src/game/splash.h").read_text()
    x = int(re.search(r"#define SPLASH_WM_X\s+(\d+)", hdr).group(1))
    y = int(re.search(r"#define SPLASH_WM_Y\s+(\d+)", hdr).group(1))
    return bytes(arr("splash_wm_tiles")), arr("splash_wm_map"), x, y


def wordmark_faults(pb):
    """Ways the splash's BG differs from the generated wordmark (empty: none)."""
    tiles, tmap, x0, y0 = wordmark_arrays()
    m, out = pb.memory, []
    lcdc = m[0xFF40]
    base = 0x9C00 if lcdc & 0x08 else 0x9800
    for y in range(18):
        for x in range(20):
            got, attr = m[0, base + y * 32 + x], m[1, base + y * 32 + x]
            inside = x0 <= x < x0 + 16 and y0 <= y < y0 + 6
            want = tmap[(y - y0) * 16 + (x - x0)] if inside else 0
            if got != want:
                out.append(f"cell ({x},{y}) tile {got}, want {want}")
            if attr != 0:
                out.append(f"cell ({x},{y}) attr {attr:#04x}, want 0")
    for i in range(len(tiles) // 16):
        addr = (0x8000 + i * 16) if lcdc & 0x10 else (0x9000 + i * 16)
        if bytes(m[0, addr + k] for k in range(16)) != tiles[i * 16:(i + 1) * 16]:
            out.append(f"tile {i} data differs from splash_wm_tiles")
    return out


def tap(pb, button):
    pb.button_press(button)
    pb.tick()
    pb.button_release(button)
    pb.tick()


def boot_arm():
    print("[splash] power-on shows the splash, then the lore intro")
    pb = PyBoy(str(ROM), window="null", sound_emulated=False, cgb=True)
    try:
        seen, lcd_on, art_faults, first_intro_track = [], 0, ["never sampled"], None
        for f in range(1200):
            pb.tick()
            t = pb.memory[SPLASH_T]
            if pb.memory[SCREEN] == INTRO and 1 <= t <= SPLASH_FRAMES:
                seen.append(t)
                lcd_on += bool(pb.memory[0xFF40] & 0x80)
                if t == 60:
                    save(pb, "01-splash")
                    art_faults = wordmark_faults(pb)
            if t == SPLASH_DONE:
                break
        check(pb.memory[SCREEN] == INTRO, f"the splash runs on SCREEN_INTRO ({pb.memory[SCREEN]})")
        check(len(seen) >= SPLASH_FRAMES - 2 and seen == sorted(seen),
              f"splash_t counts 1..{SPLASH_FRAMES} ({len(seen)} frames, {seen[:2]}..{seen[-2:]})")
        check(lcd_on >= len(seen) - 2, f"the LCD is on while the splash shows ({lcd_on}/{len(seen)})")
        check(not art_faults, "the wordmark's map, tiles and attributes are on the BG at splash "
              f"frame 60 ({len(art_faults)} faults: {art_faults[:3]})")
        check(pb.memory[SPLASH_T] == SPLASH_DONE, "splash_t reads 0xFF once it ends")
        pb.tick(30)
        first_intro_track = pb.memory[TRACK]
        check(pb.memory[SCREEN] == INTRO and first_intro_track != 0,
              f"the lore intro plays after the splash (track {first_intro_track})")
        tap(pb, "a")
        for _ in range(120):
            pb.tick()
            if pb.memory[SCREEN] == TITLE:
                break
        check(pb.memory[SCREEN] == TITLE, "A in the intro still reaches the title")
    finally:
        pb.stop(save=False)


def skip_arm():
    print("[splash] A skips the splash only")
    pb = PyBoy(str(ROM), window="null", sound_emulated=False, cgb=True)
    try:
        for _ in range(600):
            pb.tick()
            if pb.memory[SPLASH_T] == 40:
                break
        check(pb.memory[SPLASH_T] == 40, "fixture: the splash reached frame 40")
        pb.button_press("a")
        for _ in range(3):
            pb.tick()
        pb.button_release("a")
        check(pb.memory[SPLASH_T] == SPLASH_DONE, f"A ended the splash (splash_t {pb.memory[SPLASH_T]})")
        pb.tick(40)
        check(pb.memory[SCREEN] == INTRO, f"the intro still plays after the skip (screen {pb.memory[SCREEN]})")
    finally:
        pb.stop(save=False)


def start_arm():
    print("[splash] START at the splash goes to the title")
    pb = PyBoy(str(ROM), window="null", sound_emulated=False, cgb=True)
    try:
        for _ in range(600):
            pb.tick()
            if pb.memory[SPLASH_T] == 30:
                break
        check(pb.memory[SPLASH_T] == 30, "fixture: the splash reached frame 30")
        tap(pb, "start")
        for _ in range(60):
            if pb.memory[SCREEN] == TITLE:
                break
            pb.tick()
        check(pb.memory[SCREEN] == TITLE, f"START at the splash reaches the title ({pb.memory[SCREEN]})")
    finally:
        pb.stop(save=False)


def muted_arm():
    print("[splash] a muted boot never shows the splash")
    pb = PyBoy(str(ROM), window="null", sound_emulated=False, cgb=True)
    try:
        # Set attract_mute at main()'s entry, after crt0 cleared WRAM, as
        # the PyBoy shim does for every muted test.
        try:
            pb.hook_deregister(0, sym("_main"))   # the shim's own main() hook
        except ValueError:
            pass
        pb.hook_register(0, sym("_main"),
                         lambda ctx: pb.memory.__setitem__(MUTE, pb.memory[MUTE] | 1), None)
        title_at, max_t = None, 0
        for f in range(900):
            pb.tick()
            t = pb.memory[SPLASH_T]
            if t != SPLASH_DONE:
                max_t = max(max_t, t)
            if pb.memory[SCREEN] == TITLE:
                title_at = f
                break
        check(title_at is not None, f"the muted boot reaches the title (frame {title_at})")
        check(max_t == 0, f"the splash never started (max splash_t {max_t})")
    finally:
        pb.stop(save=False)


def credits_arm(cart, hexa=False):
    label = "Hexa coda" if hexa else "Void Lord"
    print(f"[credits] {label}: ending, credits roll, results, title")
    pb = cart.boot_room()
    try:
        if hexa:
            cart.offer_victory(pb, bosses=10, hexa=True)
        else:
            cart.offer_victory(pb)
        beat0 = pb.memory[cart.beat]
        for _ in range(1200):
            pb.tick()
            if pb.memory[cart.beat] == BEAT_CREDITS:
                break
        check(pb.memory[cart.beat] == BEAT_CREDITS,
              f"{label}: the ending ({beat0}) hands to the credits (beat {pb.memory[cart.beat]})")
        rows, frames, mid_saved, junk, attrs = set(), 0, False, [], 0
        while pb.memory[cart.beat] == BEAT_CREDITS and frames < 1400:
            pb.tick()
            frames += 1
            for r in range(18):
                txt = view_row(pb, r)
                if txt:
                    rows.add(txt)
                if "#" in txt and len(junk) < 3:
                    junk.append((frames, r, txt))
            if frames % 64 == 1:
                base = TE.bg_base(pb)
                attrs = max(attrs, sum(1 for i in range(32 * 32)
                                       if i % 32 < 20 and pb.memory[1, base + i]))
            if not hexa and not mid_saved and "CARMELO PICCIONE" in rows:
                save(pb, "03-credits-mid")
                mid_saved = True
            if "THANKS FOR PLAYING!" in rows and frames % 30 == 0 and not hexa:
                save(pb, "04-thanks")
        check(not junk, f"{label}: every roll cell is a glyph or blank ({junk})")
        check(attrs == 0, f"{label}: the whole ring has palette-0 bank-0 attributes ({attrs} set)")
        for want in ("QUINTRA", "STRUKTURED LABS", "CARMELO PICCIONE",
                     "GBDK-2020 AND SDCC", "WASMBOY", "THANKS FOR PLAYING!"):
            check(want in rows, f"{label}: the roll shows {want!r}")
        check(pb.memory[cart.beat] == BEAT_RESULTS,
              f"{label}: the roll ends on the results page after {frames} frames")
        TE.assert_results(pb, cart, f"{label} after credits", via_credits=False)
        check(pb.memory[0xFF42] == 0, f"{label}: the results page is not scrolled (SCY {pb.memory[0xFF42]})")
        tap(pb, "start")
        pb.tick(4)
        check(pb.memory[cart.screen] == TITLE, f"{label}: START on the results reaches the title")
    finally:
        pb.stop(save=False)


def credits_skip_arm(cart):
    print("[credits] START: guarded, then skips to the results")
    pb = cart.boot_room()
    try:
        cart.offer_victory(pb)
        TE.run_to(pb, cart, TE.GUARD)
        tap(pb, "start")                       # skips the ending
        for _ in range(30):                    # credits_start: LCD off a few frames
            if pb.memory[cart.beat] != 0:
                break
            pb.tick()
        check(pb.memory[cart.beat] == BEAT_CREDITS, f"START skips the ending into the credits ({pb.memory[cart.beat]})")
        tap(pb, "start")                       # inside the roll's guard
        check(pb.memory[cart.beat] == BEAT_CREDITS, "START inside the 20-frame guard does not skip the roll")
        pb.tick(30)
        tap(pb, "start")
        pb.tick(2)
        check(pb.memory[cart.beat] == BEAT_RESULTS, f"START after the guard skips to the results ({pb.memory[cart.beat]})")
    finally:
        pb.stop(save=False)


def main() -> int:
    boot_arm()
    skip_arm()
    start_arm()
    muted_arm()
    # The credits arms boot like every muted test (the shim reads this per
    # frame), so test_ending.py's boot route applies unchanged.
    os.environ["QUINTRA_KEEP_INTRO"] = "0"
    cart = TE.Cart(ROM)
    credits_arm(cart)
    credits_arm(cart, hexa=True)
    credits_skip_arm(cart)
    if FAIL:
        print(f"[splash-credits] FAIL {len(FAIL)}: " + "; ".join(FAIL))
        return 1
    print("[splash-credits] PASS splash then intro; ending, credits, results, title")
    return 0


if __name__ == "__main__":
    sys.exit(main())
