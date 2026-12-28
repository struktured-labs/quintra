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


# SM83 instruction lengths (#461). Everything not listed is one byte; CB
# prefixes are two.
_LEN2 = set(range(0x06, 0x40, 8)) | {
    0x10, 0x18, 0x20, 0x28, 0x30, 0x38, 0xC6, 0xCE, 0xD6, 0xDE, 0xE6,
    0xEE, 0xF6, 0xFE, 0xE0, 0xF0, 0xE8, 0xF8, 0xCB}
_LEN3 = {0x01, 0x11, 0x21, 0x31, 0x08, 0xC2, 0xC3, 0xCA, 0xD2, 0xDA,
         0xC4, 0xCC, 0xCD, 0xD4, 0xDC, 0xEA, 0xFA}


_INVALID = {0xD3, 0xDB, 0xDD, 0xE3, 0xE4, 0xEB, 0xEC, 0xED, 0xF4, 0xFC, 0xFD}


def _insn_len(op):
    return 3 if op in _LEN3 else 2 if op in _LEN2 else 1


def _symbol_offsets():
    """ROM offsets of every code/data symbol in the linker's .noi."""
    offsets = []
    for name, value in re.findall(r"DEF (\S+) 0x([0-9A-Fa-f]+)", NOI):
        if name.startswith(("l_", "s_", "___bank_", ".")):
            continue
        full = int(value, 16)
        bank, addr = full >> 16, full & 0xFFFF
        if bank == 0 and addr < 0x4000:
            offsets.append(addr)
        elif 0x4000 <= addr < 0x8000:
            offsets.append(bank * 0x4000 + addr - 0x4000)
    return sorted(set(offsets))


def _sprite_tile_ranges():
    """ROM [start, end) of every generated sprite tile table (`_sprite_*`).

    quintra-assets emits these as `const u8` 2bpp tile data, so any byte pair
    can occur: the #567 Vespine powered-up tiles hold `F0 69`. Such a table is
    data, never code, so a match inside one is not a palette read. Each range
    ends at the next symbol in the .noi.
    """
    named = []
    for name, value in re.findall(r"DEF (\S+) 0x([0-9A-Fa-f]+)", NOI):
        if name.startswith(("l_", "s_", "___bank_", ".")):
            continue
        full = int(value, 16)
        bank, addr = full >> 16, full & 0xFFFF
        if 0x4000 <= addr < 0x8000:
            named.append((bank * 0x4000 + addr - 0x4000, name))
    named.sort()
    return [(off, named[k + 1][0] if k + 1 < len(named) else off)
            for k, (off, name) in enumerate(named) if name.startswith("_sprite_")]


def _in_sprite_tiles(index, ranges):
    return any(lo <= index < hi for lo, hi in ranges)


def _decodes_to(rom, index, starts):
    """Decode forward from the nearest symbol in the same bank: True when an
    instruction starts at `index`, False when it is an operand, None when
    there is no symbol to anchor on or the stream runs into data."""
    lo, hi = 0, len(starts)
    while lo < hi:
        mid = (lo + hi) // 2
        if starts[mid] <= index:
            lo = mid + 1
        else:
            hi = mid
    if lo == 0 or starts[lo - 1] // 0x4000 != index // 0x4000:
        return None
    pc = starts[lo - 1]
    while pc < index:
        if rom[pc] in _INVALID:
            # Decoding data (a const table, or code after one whose static
            # function has no .noi symbol): the stream may be out of step.
            return None
        pc += _insn_len(rom[pc])
    return pc == index


def _at_instruction_start(rom, index, starts):
    """A raw byte match can be the operand of another instruction (#461:
    `jp c,0x69F0` holds `F0 69`). Count it only when the instruction stream
    lands on it; when that cannot be told, keep the conservative answer and
    count it rather than miss a real read.
    """
    return _decodes_to(rom, index, starts) is not False


def _in_pointer_table(rom, index):
    """True when the match is one entry of a banked pointer table (#626).

    A const table of little-endian pointers into the same switchable bank
    can hold `F0 6B` (0x6BF0) as data. Count it as a table entry only when
    at least five consecutive words, on the match's alignment, point into
    0x4000-0x7FFF and each steps up by less than 0x100, as a table of nearby
    strings does. Code around a real BCPD/OCPD read does not line up that
    way (checked by planting `3E 80 E0 6A F0 6B` into a function).
    """
    def word(at):
        if at < 0 or at + 1 >= len(rom) or at // 0x4000 != index // 0x4000:
            return None
        value = rom[at] | (rom[at + 1] << 8)
        return value if 0x4000 <= value < 0x8000 else None

    lo = index
    def step(a, b):
        return a is not None and b is not None and 0 < b - a < 0x100

    while step(word(lo - 2), word(lo)):
        lo -= 2
    hi = index
    while step(word(hi), word(hi + 2)):
        hi += 2
    return word(index) is not None and (hi - lo) // 2 + 1 >= 5


def _is_call_operand(rom, index, starts):
    """True when `F0 69`/`F0 6B` is the address of a call (#1814).

    A bank with a function at 0x6BF0 spells `CD F0 6B` at each call. Where a
    const table keeps the decode above out of step, it cannot tell. Count it
    as a call only when the same three bytes are cleanly decoded as one
    somewhere else in the bank.
    """
    if index % 0x4000 == 0 or rom[index - 1] != 0xCD:
        return False
    bank = index // 0x4000 * 0x4000
    call = rom[index - 1:index + 2]
    at = rom.find(call, bank, bank + 0x4000)
    while at >= 0:
        if at != index - 1 and _decodes_to(rom, at, starts):
            return True
        at = rom.find(call, at + 1, bank + 0x4000)
    return False


def _in_return_ladder(rom, index):
    """True when `F0 69`/`F0 6B` is an address a switch returns (#1917).

    `switch (id) { case 1: return "A"; ... }` compiles to a ladder of
    `ld bc,nn; ret`. Behind a string table the decode above is out of step and
    cannot tell. Count it only inside four or more such rungs in a row.
    """
    def rung(at):
        return (at >= 0 and at // 0x4000 == index // 0x4000 and rom[at] == 0x01
                and rom[at + 3] == 0xC9 and 0x40 <= rom[at + 2] < 0x80)

    if not rung(index - 1):
        return False
    lo = hi = index - 1
    while rung(lo - 4):
        lo -= 4
    while rung(hi + 4):
        hi += 4
    return (hi - lo) // 4 + 1 >= 4


def cram_read_sites(rom):
    """(bank, addr-after-instruction) of every palette-data read opcode."""
    pats = (b"\xf0\x69", b"\xf0\x6b", b"\xfa\x69\xff", b"\xfa\x6b\xff")
    starts = _symbol_offsets()
    tiles = _sprite_tile_ranges()
    sites = []
    for pat in pats:
        i = rom.find(pat)
        while i >= 0:
            bank, off = divmod(i, 0x4000)
            addr = off + (0x4000 if bank else 0) + len(pat)
            # 0x104..0x14F is the cartridge header (logo, title, checksums):
            # data, never executed. Its global checksum spelled F0 6B once
            # (#291 slice 5) and read as an OCPD load.
            if (addr < 0x8000 and (addr >= 0x4000 or bank == 0)
                    and not (bank == 0 and 0x104 <= i < 0x150)
                    and not _in_sprite_tiles(i, tiles)
                    and _at_instruction_start(rom, i, starts)
                    and not (pat[0] == 0xF0 and _in_pointer_table(rom, i))
                    and not (pat[0] == 0xF0 and _is_call_operand(rom, i, starts))
                    and not (pat[0] == 0xF0 and _in_return_ladder(rom, i))):
                sites.append((bank, addr, pat.hex()))
            i = rom.find(pat, i + 1)
    return sorted(sites)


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
