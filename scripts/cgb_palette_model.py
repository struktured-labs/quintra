"""Palette RAM as a real CGB would hold it.

A CGB ignores a palette byte written while the LCD draws a line (STAT mode 3);
the index still steps on. PyBoy keeps every byte, so its screenshots and its
palette RAM hide a page that loads colours with the LCD on (#1708). This hooks
the cartridge's palette writers and drops what hardware would drop.

  model = PaletteModel(pyboy, noi_text)   # before the screen under test
  model.lost(slots_bg, slots_obj)         # after: slots that differ
"""
import re

# (first symbol, last symbol or None, bytes past the last, bytes before the
# first, writes that must be found there). Static helpers sit before a
# module's first global and have no symbol of their own. A writer that is not
# hooked reads as lost colours, so a short count stops the test instead.
BG, OBJ = 0x69, 0x6B
WRITERS = [
    ("_palette_bg_load", "_palette_obj_load", 0x80, 0x100, {BG: 2, OBJ: 1}),
    ("_lcd_veil_up", "_lcd_veil_font_min", 0, 0x50, {BG: 3, OBJ: 1}),
    ("_palette_bg_commit_vblank", None, 0x80, 0, {BG: 2}),
    ("_palette_obj_commit_vblank", None, 0x80, 0, {OBJ: 2}),
    ("_hud_lent_floor", None, 0x90, 0, {BG: 2}),
    # Class select's half-bursts are statics just before its VBlank step.
    ("_class_select_vblank_step", None, 0, 0xA0, {BG: 2, OBJ: 2}),
]


class PaletteModel:
    def __init__(self, pb, noi):
        self.pb, self.m = pb, pb.memory
        self.ram = {0x69: [None] * 64, 0x6B: [None] * 64}
        self.dropped = 0
        self.asked = {0x69: set(), 0x6B: set()}   # slots any write aimed at
        self.sites = 0

        def sym(name):
            v = int(re.search(rf"DEF {name} 0x([0-9A-F]+)", noi).group(1), 16)
            return v >> 16, v & 0xFFFF
        self.shadow = {0x69: sym("_palette_bg_shadow")[1],
                       0x6B: sym("_palette_obj_shadow")[1]}
        for first, last, after, before, need in WRITERS:
            bank, lo = sym(first)
            hi = (sym(last)[1] if last else lo) + after
            lo -= before
            found = {BG: 0, OBJ: 0}
            code = [self.m[bank, a] for a in range(lo, hi)]
            for i in range(len(code) - 2):
                # ldh (n), a and ld (nn), a: SDCC emits both.
                if code[i + 1] in self.ram and (code[i] == 0xE0 or (
                        code[i] == 0xEA and code[i + 2] == 0xFF)):
                    pb.hook_register(bank, lo + i, self._write, code[i + 1])
                    self.sites += 1
                    found[code[i + 1]] += 1
            assert all(found[port] >= n for port, n in need.items()), \
                f"cgb_palette_model: writers near {first} moved ({found}, need {need})"

    def _write(self, port):
        m = self.m
        index = m[0xFF00 + port - 1] & 0x3F
        self.asked[port].add(index >> 3)
        if m[0xFF40] & 0x80 and m[0xFF41] & 3 == 3:
            self.dropped += 1
            return
        self.ram[port][index] = self.pb.register_file.A

    def _lost(self, port, slots):
        want = [self.m[self.shadow[port] + i] for i in range(64)]
        return [s for s in slots
                if self.ram[port][s * 8:s * 8 + 8] != want[s * 8:s * 8 + 8]]

    def lost(self, bg=(), obj=()):
        """[("BG", slot), ...] whose hardware colours are not the asked ones."""
        return [("BG", s) for s in self._lost(0x69, bg)] + \
               [("OBJ", s) for s in self._lost(0x6B, obj)]
