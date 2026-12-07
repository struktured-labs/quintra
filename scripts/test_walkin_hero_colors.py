#!/usr/bin/env python3
"""The champion keeps its class colours on every frame of the stage walk-in (#424).

The itch web build (WasmBoy) showed the hero walking into Crystal Caverns as
one flat colour. vignette_enter() captured the champion's OBJ 1 colours by
reading OCPD back. Real CGB hardware and PyBoy return palette RAM there;
WasmBoy returns the last byte written to the register instead, so all four
captured colours came back identical and the fade drew a solid silhouette.
The ROM now fades from a WRAM copy (palette_obj1_shadow) and never reads
palette RAM back.

PyBoy reads CRAM like hardware, so this test makes it behave like WasmBoy:
  * static: the cartridge must contain no palette-data read
    (LDH A,(BCPD/OCPD) or LD A,(BCPD/OCPD)),
  * dynamic: every such read that does exist is hooked and answered with
    0xFF, an unreadable palette port, the way the web player answers it.

For each of the five heroes, new game with the real foyer vignette, then on
EVERY walk-in frame where the champion is on screen:
  * OAM: the four hero sprites use OBJ 1, VRAM bank 0, and no BG-over-OBJ
    priority bit,
  * OBJ palette RAM: OBJ 1 is the authored class palette, or that palette
    faded toward black/white by the vignette's own mix() steps; never a flat
    palette (colours 1..3 equal),
  * pixels: every opaque champion pixel outside a BG-priority cell shows the
    OBJ 1 colour its tile index selects, and full-brightness frames show the
    authored class colours themselves (at least two distinct ones).
"""
import io
import os
import re
import sys
from pathlib import Path

os.environ["QUINTRA_KEEP_VIGNETTES"] = "1"
from pyboy import PyBoy  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc"))
NOI = ROM.with_suffix(".noi")
if not NOI.exists():
    NOI = ROOT / "rom/working/quintra.noi"
NOI = NOI.read_text()
CAPTURE_DIR = os.environ.get("QUINTRA_WALKIN_CAPTURE")  # optional PNG dump


def sym(name):
    return int(re.search(rf"DEF {name} 0x([0-9A-F]+)", NOI).group(1), 16)


SCR, PL = sym("_loop_current_screen"), sym("_player")
TITLE, CLASS_SELECT, INTRO, ROOM, VIGNETTE = 1, 2, 4, 5, 6
HEROES = ["Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine"]


def bgr555(r, g, b):
    return (b << 10) | (g << 5) | r


# src/render/class_palettes.c
CLASS_OBJ = (
    (bgr555(0, 0, 0), bgr555(28, 22, 14), bgr555(14, 8, 4), bgr555(30, 28, 20)),
    (bgr555(0, 0, 0), bgr555(10, 24, 8), bgr555(4, 12, 4), bgr555(24, 30, 12)),
    (bgr555(0, 0, 0), bgr555(14, 10, 22), bgr555(6, 4, 12), bgr555(26, 24, 30)),
    (bgr555(0, 0, 0), bgr555(10, 20, 28), bgr555(4, 8, 18), bgr555(20, 30, 30)),
    (bgr555(0, 0, 0), bgr555(30, 26, 6), bgr555(12, 10, 2), bgr555(30, 14, 4)),
)
VIG_BLACK = bgr555(1, 0, 3)     # src/game/vignette.c
VIG_WHITE = bgr555(31, 31, 31)
FAIL = []


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


def rgb(c):
    return c & 31, (c >> 5) & 31, (c >> 10) & 31


def fmt(pal):
    return "[" + " ".join("(%d,%d,%d)" % rgb(c) for c in pal) + "]"


def mix(c, t, k):
    """vignette.c mix(): k = 0..4 steps from c toward t."""
    inv = 4 - k
    r = ((c & 31) * inv + (t & 31) * k) >> 2
    g = (((c >> 5) & 31) * inv + ((t >> 5) & 31) * k) >> 2
    b = (((c >> 10) & 31) * inv + ((t >> 10) & 31) * k) >> 2
    return r | (g << 5) | (b << 10)


def allowed_palettes(base):
    """Every OBJ 1 the vignette may legitimately show: the hero fade step
    (0..3; 4 hides the hero), then the global fade toward black or white."""
    out = set()
    for hk in range(4):
        c = tuple(mix(x, VIG_BLACK, hk) for x in base)
        out.add(c)
        for t in (VIG_BLACK, VIG_WHITE):
            for k in range(1, 5):
                out.add(tuple(mix(x, t, k) for x in c))
    return out


# SM83 instruction lengths (CB-prefixed ops are 2 bytes; the rest are 1).
_OP2 = set(b"\x06\x0e\x16\x1e\x26\x2e\x36\x3e\x10\x18\x20\x28\x30\x38"
           b"\xc6\xce\xd6\xde\xe6\xee\xf6\xfe\xe0\xf0\xe8\xf8\xcb")
_OP3 = set(b"\x01\x11\x21\x31\x08\xc2\xc3\xca\xd2\xda\xc4\xcc\xcd\xd4\xdc\xea\xfa")
# A linear decode from the nearest symbol farther back than this is not trusted.
_DECODE_REACH = 0x1000


def _op_len(op):
    return 3 if op in _OP3 else 2 if op in _OP2 else 1


def _code_starts(noi):
    """ROM offset of every symbol in a ROM bank, sorted (decode anchors)."""
    starts = set()
    for m in re.finditer(r"DEF \S+ 0x([0-9A-Fa-f]+)", noi):
        v = int(m.group(1), 16)
        bank, addr = v >> 16, v & 0xFFFF
        if addr < 0x4000 and bank == 0:
            starts.add(addr)
        elif 0x4000 <= addr < 0x8000 and bank:
            starts.add(bank * 0x4000 + addr - 0x4000)
    return sorted(starts)


def _is_operand(rom, anchors, i):
    """True only when decoding forward from the nearest preceding symbol in
    the same bank steps OVER offset i, i.e. the matched bytes are another
    instruction's operand (#461: `jp c,0x69F0` is DA F0 69). Anything not
    proven an operand stays a site, so the gate never loses a real read."""
    import bisect
    k = bisect.bisect_right(anchors, i) - 1
    if k < 0:
        return False
    pc = anchors[k]
    if pc // 0x4000 != i // 0x4000 or i - pc > _DECODE_REACH:
        return False
    while pc < i:
        pc += _op_len(rom[pc])
    return pc != i


def cram_read_sites(rom, noi=None):
    """(bank, addr-after-instruction) of every palette-data read opcode.

    A byte match counts unless an instruction decode proves it is the
    operand of another instruction (#461)."""
    pats = (b"\xf0\x69", b"\xf0\x6b", b"\xfa\x69\xff", b"\xfa\x6b\xff")
    anchors = _code_starts(NOI if noi is None else noi)
    sites = []
    for pat in pats:
        i = rom.find(pat)
        while i >= 0:
            bank, off = divmod(i, 0x4000)
            addr = off + (0x4000 if bank else 0) + len(pat)
            if (addr < 0x8000 and (addr >= 0x4000 or bank == 0)
                    and not _is_operand(rom, anchors, i)):
                sites.append((bank, addr, pat.hex()))
            i = rom.find(pat, i + 1)
    return sorted(sites)


def scan_self_test():
    """The scan skips operands but still finds real reads (#461)."""
    rom = bytearray(0x8000)
    noi = "DEF _f 0xF4000\nDEF _g 0xF4100\n"
    # bank 1: _f = sub #0x40 ; jp c,0x69F0 ; ldhl sp,#0x0C  (no read)
    rom[0x4000:0x4007] = bytes.fromhex("d640daf069f80c")
    # _g = ld b,#1 ; ldh a,(0x69) ; ld a,(0xFF6B)  (two real reads)
    rom[0x4100:0x4107] = bytes.fromhex("0601f069fa6bff")
    rom = bytes(rom)
    # Bank-1 symbols are 0x01AAAA in a real .noi.
    noi = noi.replace("0xF4000", "0x14000").replace("0xF4100", "0x14100")
    got = cram_read_sites(rom, noi)
    want = [(1, 0x4104, "f069"), (1, 0x4107, "fa6bff")]
    assert got == want, (got, want)
    # No symbol to decode from: stay conservative and flag the bytes.
    assert cram_read_sites(rom, "") == sorted(
        [(1, 0x4005, "f069"), (1, 0x4104, "f069"), (1, 0x4107, "fa6bff")])


class Emu:
    def __init__(self, sites):
        self.pb = PyBoy(str(ROM), window="null", sound_emulated=False, cgb=True,
                        ram_file=io.BytesIO(bytes(32 * 1024)))
        self.m = self.pb.memory
        self.web_reads = 0
        for bank, addr, _ in sites:
            self.pb.hook_register(bank, addr, self._unreadable_cram, None)

    def _unreadable_cram(self, _ctx):
        # The web player's WasmBoy does not read palette RAM back.
        self.pb.register_file.A = 0xFF
        self.web_reads += 1

    def scr(self):
        return self.m[SCR]

    def tick(self, n=1):
        for _ in range(n):
            self.pb.tick()

    def until(self, pred, limit):
        for _ in range(limit):
            if pred():
                return True
            self.tick()
        return pred()

    def tap(self, button):
        self.pb.button_press(button)
        self.tick(3)
        self.pb.button_release(button)
        self.tick(2)

    def oam(self, i):
        b = 0xFE00 + 4 * i
        return self.m[b], self.m[b + 1], self.m[b + 2], self.m[b + 3]

    def obj_pal(self, slot):
        """OBJ palette RAM, read between frames; restores the OCPS index."""
        saved = self.m[0xFF6A]
        out = []
        for i in range(4):
            self.m[0xFF6A] = slot * 8 + i * 2
            lo = self.m[0xFF6B]
            self.m[0xFF6A] = slot * 8 + i * 2 + 1
            out.append((lo | (self.m[0xFF6B] << 8)) & 0x7FFF)
        self.m[0xFF6A] = saved & 0xBF
        return tuple(out)

    def tile_px(self, vbank, tile, x, y):
        a = 0x8000 + 16 * tile + 2 * y
        lo, hi = self.m[vbank, a], self.m[vbank, a + 1]
        bit = 7 - x
        return ((lo >> bit) & 1) | (((hi >> bit) & 1) << 1)

    def bg_priority(self, sx, sy):
        """Screen pixel lies in a BG cell with the BG-over-OBJ attribute."""
        lcdc = self.m[0xFF40]
        base = 0x9C00 if lcdc & 0x08 else 0x9800
        x = (sx + self.m[0xFF43]) & 255
        y = (sy + self.m[0xFF42]) & 255
        return bool(self.m[1, base + (y >> 3) * 32 + (x >> 3)] & 0x80)


def hero_pixels(e, oam, pal, frame):
    """(checked, matched, distinct-colour set, mismatch sample) for the
    opaque champion pixels outside BG-priority cells."""
    checked = matched = 0
    seen = set()
    bad = None
    for y0, x0, tile, attr in oam:
        vbank = (attr >> 3) & 1
        for ty in range(8):
            sy = y0 - 16 + ty
            if not 0 <= sy < 144:
                continue
            for tx in range(8):
                sx = x0 - 8 + tx
                if not 0 <= sx < 160:
                    continue
                px = 7 - tx if attr & 0x20 else tx
                py = 7 - ty if attr & 0x40 else ty
                idx = e.tile_px(vbank, tile, px, py)
                if idx == 0 or e.bg_priority(sx, sy):
                    continue
                checked += 1
                got = tuple(int(v) for v in frame[sy, sx, :3])
                want = to_rgb(pal[idx])
                if got == want:
                    matched += 1
                    seen.add(pal[idx])
                elif bad is None:
                    bad = (sx, sy, idx, got, want)
    return checked, matched, seen, bad


def to_rgb(c):
    """PyBoy 2.7 draws a CGB colour channel as c << 3."""
    r, g, b = rgb(c)
    return r << 3, g << 3, b << 3


def hero(cls, sites):
    name = HEROES[cls]
    want = CLASS_OBJ[cls]
    allowed = allowed_palettes(want)
    e = Emu(sites)
    for _ in range(2400):
        if e.scr() == TITLE:
            break
        if e.scr() == INTRO:
            e.tick(30)
            e.tap("start")
        e.tick()
    check(e.scr() == TITLE, f"{name}: reached the title")
    e.tick(30)
    e.tap("start")
    check(e.until(lambda: e.scr() == CLASS_SELECT, 200), f"{name}: class select")
    e.tick(30)
    for _ in range(cls):
        e.tap("down")
        e.tick(6)
    e.tick(20)
    check(e.obj_pal(1) == want, f"{name}: class select OBJ 1 is the authored palette")

    e.tap("a")
    check(e.until(lambda: e.scr() == VIGNETTE, 120), f"{name}: Crystal Caverns foyer plays")
    visible = full = full_px = 0
    bad_oam, bad_pal, flat, bad_px, thin_full = [], [], [], [], []
    # PyBoy's tick() returns after the frame is drawn; the game then
    # updates OAM and palettes for the NEXT frame in VBlank. So the screen
    # after tick N was drawn from the OAM and OBJ 1 read after tick N-1.
    drawn = None
    for f in range(900):
        e.tick()
        if e.scr() != VIGNETTE:
            break
        if drawn is not None:
            oam, pal = drawn
            checked, matched, seen, bad = hero_pixels(e, oam, pal, e.pb.screen.ndarray)
            if checked and matched != checked:
                bad_px.append((f, matched, checked, bad))
            if pal == want and checked >= 32:
                full += 1
                full_px += matched
                if len(seen) < 2 or not seen <= set(want[1:]):
                    thin_full.append((f, sorted(fmt([c]) for c in seen)))
            if CAPTURE_DIR and f in (60, 90, 110):
                Path(CAPTURE_DIR).mkdir(parents=True, exist_ok=True)
                e.pb.screen.image.save(Path(CAPTURE_DIR) / f"{name.lower()}_f{f:03d}.png")
        drawn = None
        oam = [e.oam(i) for i in range(4)]
        if not any(16 <= o[0] < 160 and 8 <= o[1] < 168 for o in oam):
            continue
        pal = e.obj_pal(1)
        if all(c == pal[0] for c in pal) and pal[1] in (VIG_BLACK, 0):
            # Black hold before the fade-in: nothing to see yet.
            continue
        visible += 1
        drawn = (oam, pal)
        if any(o[3] & 0x07 != 1 or o[3] & 0x08 or o[3] & 0x80 for o in oam):
            bad_oam.append((f, [hex(o[3]) for o in oam]))
        if pal[1] == pal[2] == pal[3]:
            flat.append((f, fmt(pal)))
        if pal not in allowed:
            bad_pal.append((f, fmt(pal)))
    check(visible >= 60, f"{name}: champion on screen for {visible} walk-in frames")
    check(not bad_oam, f"{name}: hero OAM is OBJ 1, VRAM 0, no BG priority on every frame"
          + (f" (first bad {bad_oam[0]}, {len(bad_oam)} frames)" if bad_oam else ""))
    check(not flat, f"{name}: OBJ 1 is never a flat palette"
          + (f" (first {flat[0]}, {len(flat)} frames)" if flat else ""))
    check(not bad_pal, f"{name}: OBJ 1 is the class palette or a vignette fade of it on every frame"
          + (f" (first {bad_pal[0]} vs {fmt(want)}, {len(bad_pal)} frames)" if bad_pal else ""))
    check(not bad_px, f"{name}: every visible champion pixel shows its OBJ 1 colour"
          + (f" (first {bad_px[0]}, {len(bad_px)} frames)" if bad_px else ""))
    check(full >= 30 and not thin_full,
          f"{name}: {full} full-brightness frames ({full_px} px) show authored class colours"
          + (f" (thin: {thin_full[0]})" if thin_full else ""))
    if sites:
        print(f"     {name}: {e.web_reads} palette-RAM read(s) answered the web player's way")
    check(e.until(lambda: e.scr() == ROOM, 300), f"{name}: foyer hands to the first room")
    e.tick(2)
    check(e.obj_pal(1) == want, f"{name}: first room OBJ 1 {fmt(e.obj_pal(1))} is {fmt(want)}")
    e.pb.stop(save=False)


def main():
    scan_self_test()
    rom = ROM.read_bytes()
    sites = cram_read_sites(rom)
    check(not sites, "cartridge never reads palette RAM back (BCPD/OCPD)"
          + (f": {[(b, hex(a - len(p) // 2), p) for b, a, p in sites]}" if sites else ""))
    for cls in range(len(HEROES)):
        hero(cls, sites)
    if FAIL:
        print(f"{len(FAIL)} failure(s)")
        sys.exit(1)
    print("walk-in hero colours OK")


if __name__ == "__main__":
    main()
