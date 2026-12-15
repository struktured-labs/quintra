#!/usr/bin/env python3
"""Headless contracts for the animated ending (#326).

  uv run --with pyboy==2.7.0 --with pillow python scripts/test_ending.py [--baseline OLD.gbc]

* The Void Lord ending runs 960 frames, the Hexa coda 480, with no lag frame
  (ending_frame advances exactly once per emulated frame), then the results.
* It is animated: champions walk in, the Rift shrinks tile by tile, the sky
  ramps to dawn, the sun rises, sparks orbit.
* START is ignored for the first 20 frames and skips from then on.
* Hexa Dragmar gate: a ready clear shows the sixth spark and DRAGMAR AWAITS;
  a missing gate names only the missing pieces.
* Results come back clean: palette-0 attributes, sprites hidden.
* No frame puts more than ten objects on one scanline, hidden behind the
  hills or not (#1225): the sun's rows below the horizon are parked, and
  the outer champions stand and hop below every drawn sun row. The sun
  still rises: all nine tiles are up once it has cleared the hills.
* The beat line never tears (#1182): no frame shows a line that neither the
  frame before nor the frame after shows.
* With --baseline (a ROM built without the ending), every tile Riftwild shows
  after A descends, inside the ending's VRAM ranges, matches the baseline:
  the scene's tiles never leak into play. (Unreferenced slots are content
  scratch reloaded by their owners, as the font's 0..48 always were.)
Golden PNGs per beat go to evidence/ending/.
"""
import argparse
import re
from pathlib import Path

from pyboy import PyBoy

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
EVIDENCE = ROOT / "evidence" / "ending"

SCREEN_TITLE = 1
SCREEN_ROOM = 5
SCREEN_VICTORY = 12
RUN_REAPER = 1 << 2
RUN_HEXA = 1 << 4
COMPANION_DISCOVERED = 0x80
VOID_FRAMES = 960
HEXA_FRAMES = 480
GUARD = 20
BEAT_RESULTS, BEAT_CREDITS = 3, 5   # #1277: ending -> credits -> results

OAM_SPARK, OAM_SIXTH, OAM_STAR, OAM_SUN = 20, 25, 26, 27


class Cart:
    def __init__(self, rom):
        self.rom = Path(rom)
        noi = self.rom.with_suffix(".noi").read_text()

        def addr(name, optional=False):
            m = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", noi)
            if not m:
                if optional:
                    return None
                raise RuntimeError(f"{name} missing from {self.rom.name}.noi")
            return int(m.group(1), 16)

        self.rs = addr("_run_state")
        self.screen = addr("_loop_current_screen")
        self.beat = addr("_victory_ending_beat")
        # ending_frame lives in borrowed scratch: reach_queue bytes 266..267.
        self.frame = addr("_reach_queue") + 266

    def boot_room(self):
        pb = PyBoy(str(self.rom), window="null", cgb=True)
        pb.tick(240)
        press(pb, "start")
        pb.tick(20)
        press(pb, "a")
        for _ in range(180):
            pb.tick()
            if pb.memory[self.screen] == SCREEN_ROOM:
                pb.tick(20)
                return pb
        raise AssertionError("boot did not reach a room")

    def offer_victory(self, pb, reaper=False, companion=False, bosses=9, hexa=False):
        """Poke the post-kill state; return as soon as SCREEN_VICTORY is up."""
        rs = self.rs
        pb.memory[rs + 10] = 1
        pb.memory[rs + 11] = bosses
        pb.memory[rs + 12] = 1
        if reaper:
            pb.memory[rs + 27] |= RUN_REAPER
        if hexa:
            pb.memory[rs + 27] |= RUN_HEXA
        if companion:
            pb.memory[rs + 51] |= COMPANION_DISCOVERED
        for _ in range(180):
            pb.tick()
            if pb.memory[self.screen] == SCREEN_VICTORY:
                # The screen id flips before victory_enter has run (SRAM
                # clear, then a redraw with the LCD off). The ending's own
                # frame counter is the reliable "it is playing" signal; the
                # results-only path (endless descent) never starts it.
                if not self.frame:          # baseline ROM: text cards
                    pb.tick(30)
                    return
                for _ in range(120):
                    if pb.memory[self.beat] == 3 and pb.memory[0xFF40] & 0x80:
                        return
                    if self.frame and self.ef(pb) >= 6:
                        return
                    pb.tick()
                raise AssertionError("victory never redrew the screen")
        raise AssertionError(f"victory did not open (screen={pb.memory[self.screen]})")

    def ef(self, pb):
        return pb.memory[self.frame] | (pb.memory[self.frame + 1] << 8)


def press(pb, button, held=4, released=4):
    pb.button_press(button)
    pb.tick(held)
    pb.button_release(button)
    pb.tick(released)


# font_min: space, 0-9, A-Z at tiles 0..36.
ENDING_BLANK = 49   # the scene's plain sky/ground tile


def decode(tile):
    if tile in (0, ENDING_BLANK):
        return " "
    if 1 <= tile <= 10:
        return chr(ord("0") + tile - 1)
    if 11 <= tile <= 36:
        return chr(ord("A") + tile - 11)
    return "#"


def bg_base(pb):
    return 0x9C00 if pb.memory[0xFF40] & 0x08 else 0x9800


def row_text(pb, row):
    base = bg_base(pb) + row * 32
    return "".join(decode(pb.memory[0, base + x]) for x in range(20)).strip()


def oam(pb, i):
    y, x = pb.memory[0xFE00 + i * 4], pb.memory[0xFE00 + i * 4 + 1]
    return x - 8, y - 16


def visible(pb, i):
    x, y = oam(pb, i)
    return -8 < x < 160 and -16 < y < 144


def sky_rgb(pb):
    """Mean RGB of the sky rows (pixels 16..47), as the screen shows them.

    Read from the rendered frame, never through BCPS/BCPD: register reads
    of palette RAM are banned in these tests, and a BCPS write would also
    move the cartridge's own palette pointer.
    """
    img = pb.screen.image.convert("RGB")
    px = [img.getpixel((x, y)) for y in range(16, 48, 2) for x in range(0, 160, 2)]
    return tuple(sum(p[c] for p in px) // len(px) for c in range(3))


def magenta_pixels(pb):
    """Screen pixels in the injected heal's magenta, BGR555(31, 0, 31)."""
    img = pb.screen.image.convert("RGB")
    return sum(1 for y in range(144) for x in range(160)
               if (lambda p: p[0] > 200 and p[1] < 60 and p[2] > 200)(img.getpixel((x, y))))


def save(pb, name):
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    pb.screen.image.save(EVIDENCE / f"{name}.png")


def run_to(pb, cart, target):
    """Tick until ending_frame == target; assert no lag on the way."""
    start_f = cart.ef(pb)
    ticks = 0
    while cart.ef(pb) < target:
        pb.tick()
        ticks += 1
        assert ticks < 2000, "ending stalled"
    gained = cart.ef(pb) - start_f
    assert gained == ticks, f"lag: {ticks} frames emulated, ending advanced {gained}"


def text_mask(pb):
    """The beat line's cream glyph pixels, screen rows 8..15."""
    img = pb.screen.image.convert("RGB")
    return bytes(1 if (lambda p: p[0] > 200 and p[1] > 190 and p[2] < 200)(img.getpixel((x, y)))
                 else 0 for y in range(8, 16) for x in range(160))


def test_beat_line_clean(cart):
    """#1182: ending_step's palette ramp could push the beat line's write
    past VBlank, and the LCD drew a half-old, half-new line for a frame at
    every beat change."""
    pb = cart.boot_room()
    try:
        cart.offer_victory(pb)
        assert pb.memory[cart.beat] == 0, "Void Lord ending did not start"
        masks = []
        while cart.ef(pb) < VOID_FRAMES - 2:
            pb.tick()
            masks.append((cart.ef(pb), text_mask(pb)))
        torn = [f for (f, m), (_, a), (_, b) in zip(masks[1:-1], masks, masks[2:])
                if m != a and m != b]
        changes = sum(1 for (_, a), (_, b) in zip(masks, masks[1:]) if a != b)
        assert changes >= 5, f"the beat line changed only {changes} times"
        assert not torn, f"the beat line tore on ending frames {torn}"
        print(f"[ending] PASS beat line never tears ({changes} clean changes "
              f"in {len(masks)} frames)")
    finally:
        pb.stop(save=False)


def skip_credits(pb, cart, label):
    """#1277: an ending hands to the credits roll; START (after its guard)
    skips the roll to the results page. test_splash_credits.py plays it."""
    for _ in range(30):                 # credits_start runs with the LCD off
        if pb.memory[cart.beat] == BEAT_CREDITS:
            break
        pb.tick()
    assert pb.memory[cart.beat] == BEAT_CREDITS, \
        f"{label}: the ending did not hand to the credits ({pb.memory[cart.beat]})"
    while cart.ef(pb) < GUARD:
        pb.tick()
    press(pb, "start", held=2, released=2)


def assert_results(pb, cart, label, via_credits=True):
    if via_credits:
        skip_credits(pb, cart, label)
    # show_results() marks the beat first, then redraws with the LCD off.
    pb.tick(8)
    for _ in range(30):
        if pb.memory[0xFF40] & 0x80:
            break
        pb.tick()
    pb.tick(2)
    assert pb.memory[cart.beat] == 3, f"{label}: not on results ({pb.memory[cart.beat]})"
    assert row_text(pb, 2) == "VICTORY#", f"{label}: results row 2 = {row_text(pb, 2)!r}"
    base = bg_base(pb)
    stale = [(x, y) for y in range(18) for x in range(20)
             if pb.memory[1, base + y * 32 + x]]
    assert not stale, f"{label}: {len(stale)} non-zero attributes on results, {stale[:5]}"
    assert not (pb.memory[0xFF40] & 0x02), f"{label}: sprites still shown on results"


def test_void_ending_not_ready(cart):
    pb = cart.boot_room()
    try:
        cart.offer_victory(pb)
        assert pb.memory[cart.beat] == 0, "Void Lord ending did not start"
        f0 = cart.ef(pb)
        assert f0 < GUARD - 8, f"fixture entered too late (frame {f0})"
        # START inside the guard is ignored.
        press(pb, "start", held=2, released=2)
        assert pb.memory[cart.beat] == 0 and cart.ef(pb) < GUARD, \
            "START inside the 20-frame guard skipped the ending"
        assert row_text(pb, 1) == "NINE COLOSSI FALL"
        # #740: START SKIPS sits on the bottom row 17, off the top edge.
        assert row_text(pb, 17).replace("#", " ").strip() == "START SKIPS", row_text(pb, 17)
        assert "START" not in row_text(pb, 0), f"row 0 still crowded: {row_text(pb, 0)!r}"
        run_to(pb, cart, 60)
        save(pb, "01-approach")
        x, y = oam(pb, 8)                 # middle champion, top-left part
        assert visible(pb, 8) and y > 92, f"middle champion not walking in ({x},{y})"
        night = sky_rgb(pb)
        rift0 = bytes(pb.memory[0, bg_base(pb) + 2 * 32 + 9 + r * 32] for r in range(9))
        run_to(pb, cart, 300)
        save(pb, "02-sparks")
        assert row_text(pb, 1) == "FIVE SPARKS RISE"
        assert all(visible(pb, OAM_SPARK + i) for i in range(5)), "sparks not up"
        assert oam(pb, 8)[1] == 92, f"middle champion not at its mark {oam(pb, 8)}"
        run_to(pb, cart, 450)
        save(pb, "03-bind")
        rift3 = bytes(pb.memory[0, bg_base(pb) + 2 * 32 + 9 + r * 32] for r in range(9))
        assert rift3 != rift0, "the Rift did not shrink"
        run_to(pb, cart, 580)
        save(pb, "04-seal")
        assert row_text(pb, 1) == "EVERY NAME REMAINS"
        assert visible(pb, OAM_STAR), "no seal star"
        assert not visible(pb, OAM_SIXTH), "sixth spark shown without the gate"
        run_to(pb, cart, 720)
        save(pb, "05-sunrise")
        assert row_text(pb, 15) == "THE SIXTH SPARK"
        assert row_text(pb, 16) == "STILL SLEEPS"
        assert visible(pb, OAM_SUN), "sun not rising"
        run_to(pb, cart, 900)
        save(pb, "06-regroup")
        assert row_text(pb, 1) == "QUINTRA ENDURES"
        assert row_text(pb, 15) == "SECRETS HIDE ECHOES", row_text(pb, 15)
        assert row_text(pb, 16) == "SLAY A STAGE REAPER", row_text(pb, 16)
        dawn = sky_rgb(pb)
        assert sum(dawn) > sum(night) + 60, f"sky never turned to dawn: {night} -> {dawn}"
        xs = [oam(pb, i * 4)[0] for i in range(5)]
        assert xs == [40, 56, 72, 88, 104], f"no regroup line {xs}"
        run_to(pb, cart, VOID_FRAMES - 1)
        assert pb.memory[cart.beat] == 0
        pb.tick()
        assert_results(pb, cart, "Void Lord")
        save(pb, "07-results")
        # Punctuation is drawn from scratch tiles, outside font_min.
        assert row_text(pb, 15).replace("#", " ").split() == ["START", "END", "A", "DESCEND"], \
            row_text(pb, 15)
        print("[ending] PASS Void Lord ending: 960 frames, no lag, unlock hints")
    finally:
        pb.stop(save=False)


def test_void_ending_ready(cart):
    pb = cart.boot_room()
    try:
        cart.offer_victory(pb, reaper=True, companion=True)
        run_to(pb, cart, 700)
        assert visible(pb, OAM_SIXTH), "ready clear did not show the sixth spark"
        assert row_text(pb, 16) == "STIRS BELOW"
        save(pb, "h0-ready-sixth-spark")
        run_to(pb, cart, 850)
        assert row_text(pb, 15) == "DRAGMAR AWAITS"
        assert row_text(pb, 16) == ""
        print("[ending] PASS ready clear: sixth spark + DRAGMAR AWAITS")
    finally:
        pb.stop(save=False)


def test_void_ending_partial(cart):
    pb = cart.boot_room()
    try:
        cart.offer_victory(pb, companion=True)
        run_to(pb, cart, 850)
        assert row_text(pb, 15) == "SLAY A STAGE REAPER", row_text(pb, 15)
        assert row_text(pb, 16) == ""
        print("[ending] PASS echo found: only the Reaper hint")
    finally:
        pb.stop(save=False)


def test_skips(cart):
    for at in (GUARD, 500, VOID_FRAMES - 4):
        pb = cart.boot_room()
        try:
            cart.offer_victory(pb)
            run_to(pb, cart, at)
            pb.button_press("start")
            pb.tick()
            pb.button_release("start")
            pb.tick(2)
            # credits_start keeps the LCD off a few frames: the beat flips to
            # the credits once it returns, well before the ending would end.
            for _ in range(12):
                if pb.memory[cart.beat] == BEAT_CREDITS:
                    break
                pb.tick()
            assert pb.memory[cart.beat] == BEAT_CREDITS and cart.ef(pb) < 4, \
                f"START at {at} did not skip into the credits (beat {pb.memory[cart.beat]})"
            assert pb.memory[cart.screen] == SCREEN_VICTORY
            assert_results(pb, cart, f"skip@{at}")
            press(pb, "start")
            assert pb.memory[cart.screen] == SCREEN_TITLE, "second START did not end"
        finally:
            pb.stop(save=False)
    print("[ending] PASS START skips from 20, 500, 956 (to the credits, then results); second START ends")


def test_hexa_coda(cart):
    pb = cart.boot_room()
    try:
        cart.offer_victory(pb, bosses=10, hexa=True)
        assert pb.memory[cart.beat] == 4, f"Hexa coda did not start ({pb.memory[cart.beat]})"
        assert row_text(pb, 1) == "SIX SPARKS UNBOUND"
        assert visible(pb, OAM_SUN), "coda opens without the sun"
        run_to(pb, cart, 120)
        save(pb, "h1-hexa-sixth-spark")
        assert visible(pb, OAM_SIXTH)
        run_to(pb, cart, 400)
        save(pb, "h2-hexa-six-sparks")
        assert row_text(pb, 15) == "DRAGMAR FALLS"
        assert all(visible(pb, OAM_SPARK + i) for i in range(5)) and visible(pb, OAM_SIXTH)
        run_to(pb, cart, HEXA_FRAMES - 1)
        pb.tick()
        assert_results(pb, cart, "Hexa coda")
        print("[ending] PASS Hexa coda: 480 frames, six sparks, clean results")
    finally:
        pb.stop(save=False)


def test_room_heal_disarmed(cart):
    """A palette heal armed during the kill must not repaint the sky."""
    noi = cart.rom.with_suffix(".noi").read_text()
    sym = lambda n: int(re.search(rf"DEF {n} 0x([0-9A-Fa-f]+)", noi).group(1), 16)
    shadow, dirty, pending = (sym("_palette_bg_shadow"), sym("_palette_bg_dirty"),
                              sym("_palette_bg_pending_commit"))
    pb = cart.boot_room()
    try:
        rs = cart.rs
        pb.memory[rs + 10] = 1
        pb.memory[rs + 11] = 9
        pb.memory[rs + 12] = 1
        for _ in range(180):
            pb.tick()
            if pb.memory[cart.screen] == SCREEN_VICTORY:
                break
        # victory_enter has not drawn yet: queue a heal of slots 1-4 with
        # magenta, as a Will flash in the kill's last frames would.
        for slot in range(1, 5):
            for c in range(4):
                pb.memory[shadow + slot * 8 + c * 2] = 0x1F
                pb.memory[shadow + slot * 8 + c * 2 + 1] = 0x7C
        pb.memory[dirty] = 0x1E
        pb.memory[pending] = 4
        for _ in range(120):
            pb.tick()
            if cart.ef(pb) >= 30:
                break
        # The injected heal was magenta; the night ramp has none.
        bad = magenta_pixels(pb)
        assert bad == 0, f"a queued room heal repainted {bad} pixels magenta"
        print("[ending] PASS a queued room palette heal cannot repaint the sky")
    finally:
        pb.stop(save=False)


def line_counts(pb):
    """Objects on each screen line, every OAM entry on screen, in OAM order.

    The CGB draws only the first ten objects of a line. No exemption for a
    sun tile behind the hills (#1225): the ground under them is BG colour 0,
    so a sun drawn there showed, and the limit dropped a visible row.
    """
    objs = []
    for i in range(40):
        y, x = pb.memory[0xFE00 + i * 4], pb.memory[0xFE00 + i * 4 + 1]
        if 0 < y < 160 and 0 < x < 168:
            objs.append((i, y - 16))
    return [[i for i, y in objs if y <= ly < y + 8] for ly in range(144)]


def test_scanline_budget(cart):
    for label, kw, frames in (("void", {}, VOID_FRAMES),
                              ("ready", dict(reaper=True, companion=True), VOID_FRAMES),
                              ("hexa", dict(bosses=10, hexa=True), HEXA_FRAMES)):
        pb = cart.boot_room()
        worst, sun_whole, sun_from = (0, 0, 0), 0, None
        # The sun reaches SUN_HIGH_Y at frame 758 of the Void ending and the
        # coda opens on it: from then on all nine tiles must show.
        whole_from = 0 if label == "hexa" else 758
        try:
            cart.offer_victory(pb, **kw)
            while 0 < cart.ef(pb) < frames - 1:
                f = cart.ef(pb)
                for ly, on in enumerate(line_counts(pb)):
                    if len(on) > worst[0]:
                        worst = (len(on), f, ly)
                    assert len(on) <= 10, (f"{label} frame {f}: line {ly} has {len(on)} objects, "
                                           f"the CGB drops {on[10:]}")
                whole = all(visible(pb, OAM_SUN + t) for t in range(9))
                assert whole or f < whole_from, f"{label} frame {f}: the sun is not whole"
                sun_whole += whole
                if sun_from is None and any(visible(pb, OAM_SUN + t) for t in range(9)):
                    sun_from = f
                pb.tick()
        finally:
            pb.stop(save=False)
        assert sun_from is not None and (label == "hexa" or sun_from <= 631), \
            f"{label}: the sun first shows at frame {sun_from}"
        print(f"[ending] {label}: worst line {worst[0]} objects (frame {worst[1]}, line {worst[2]}); "
              f"sun up from frame {sun_from}, whole on {sun_whole} frames")
    print("[ending] PASS never more than 10 objects on a line (CGB limit), whole ending")


def referenced_tiles(pb):
    """(vram_bank, tile index) for every BG/window cell and every live object."""
    bg = set()
    for base in (0x9800, 0x9C00):
        for i in range(32 * 32):
            tile = pb.memory[0, base + i]
            bg.add(((pb.memory[1, base + i] >> 3) & 1, tile))
    obj = set()
    for i in range(40):
        y, x, tile, prop = (pb.memory[0xFE00 + i * 4 + k] for k in range(4))
        if 0 < y < 160 and 0 < x < 168:
            obj.add(((prop >> 3) & 1, tile))
    return bg, obj


def tile_data(pb, bank, addr):
    return bytes(pb.memory[bank, addr + k] for k in range(16))


def descend_vram(cart, play_ending):
    """Riftwild after A on the results page: the tiles it shows, as data."""
    pb = cart.boot_room()
    try:
        cart.offer_victory(pb)
        if play_ending:
            run_to(pb, cart, VOID_FRAMES - 1)
            pb.tick()
        else:
            pb.tick(GUARD + 4)
            press(pb, "start")
        skip_credits(pb, cart, "descend")
        pb.tick(12)
        assert pb.memory[cart.beat] == 3
        press(pb, "a")
        for _ in range(200):
            pb.tick()
            if pb.memory[cart.screen] == SCREEN_ROOM:
                break
        assert pb.memory[cart.screen] == SCREEN_ROOM, "A did not descend"
        pb.tick(120)
        bg, obj = referenced_tiles(pb)
        lo, hi = 49, 124
        bg_data = {t: tile_data(pb, 0, 0x9000 + t * 16)
                   for (bank, t) in bg if bank == 0 and lo <= t < hi}
        obj_data = {t: tile_data(pb, 1, 0x8000 + t * 16)
                    for (bank, t) in obj if bank == 1 and 40 <= t <= 50}
        return bg_data, obj_data
    finally:
        pb.stop(save=False)


def test_vram_restored(cart, baseline):
    new_bg, new_obj = descend_vram(cart, play_ending=True)
    old_bg, old_obj = descend_vram(baseline, play_ending=False)
    assert set(new_bg) == set(old_bg), \
        f"descent references different tiles: {sorted(set(new_bg) ^ set(old_bg))}"
    bad_bg = [t for t in new_bg if new_bg[t] != old_bg[t]]
    bad_obj = [t for t in new_obj if new_obj[t] != old_obj.get(t)]
    assert not bad_bg, f"Riftwild shows ending BG tiles: {sorted(bad_bg)}"
    assert not bad_obj, f"Riftwild objects show ending OBJ tiles: {sorted(bad_obj)}"
    print(f"[ending] PASS descent shows no ending art ({len(new_bg)} BG tiles "
          f"in 49..123 and {len(new_obj)} bank-1 objects match the baseline)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", help="ROM built without the ending (with its .noi)")
    args = ap.parse_args()
    cart = Cart(ROM)
    test_void_ending_not_ready(cart)
    test_beat_line_clean(cart)
    test_void_ending_ready(cart)
    test_void_ending_partial(cart)
    test_skips(cart)
    test_hexa_coda(cart)
    test_scanline_budget(cart)
    test_room_heal_disarmed(cart)
    if args.baseline:
        test_vram_restored(cart, Cart(args.baseline))
    print("[ending] PASS all contracts")


if __name__ == "__main__":
    main()
