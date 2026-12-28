"""Is the screen white, as a real CGB would draw it? (#1902)

PyBoy keeps palette bytes a CGB (and mGBA) drops in STAT mode 3, so a floor
left white by a lost write looks fine in its picture. WhiteWatch follows every
palette write, takes the lost ones back out of PyBoy after each frame, and
then reads the real picture.

  watch = WhiteWatch(pyboy, noi_text)      # any time the LCD state is known
  pyboy.tick(); watch.frame()              # once a frame
  watch.hits                               # [{kind, start, frames, ...}, ...]

Kinds:
  white  over 80% of the picture near white (R, G, B all >= 180), > 30 frames
  floor  BG slot 0 all 0x7FFF (a strike's flash held up), > 16 frames
  slot   a BG slot 0..4 with colours 1..3 all 0x7FFF, > 120 frames
  lcd    the LCD off, > 30 frames (it draws white)
  lost   BG slots 0..4 differ from palette_bg_shadow, veil down, > 120 frames
"""
import re

import numpy as np

from cgb_palette_model import BG, OBJ, PaletteModel

NEAR, SHARE = 180, 0.80
LIMIT = {"white": 30, "floor": 16, "slot": 120, "lcd": 30, "lost": 120}


class Burst(PaletteModel):
    """PaletteModel plus boss_flash.c's burst, which writes through (c)."""

    def __init__(self, pb, noi):
        super().__init__(pb, noi)
        v = int(re.search(r"DEF _boss_flash_start 0x([0-9A-F]+)", noi).group(1), 16)
        bank, hi = v >> 16, v & 0xFFFF
        found = 0
        for a in range(hi - 0x180, hi):
            if self.m[bank, a] == 0xE2:                 # ldh (c), a
                pb.hook_register(bank, a, self._through_c, None)
                found += 1
        assert found == 3, f"boss_flash.c's burst moved ({found} writes)"

    def _through_c(self, _ctx):
        port = self.pb.register_file.C
        if port in self.ram:
            self._write(port)


class WhiteWatch:
    def __init__(self, pb, noi, limits=LIMIT):
        self.pb, self.m, self.limits = pb, pb.memory, limits
        self.model = Burst(pb, noi)
        for port in (BG, OBJ):                          # what is there now
            self.model.ram[port] = self._read(port)
        self.veil = int(re.search(r"DEF _palette_veil 0x([0-9A-F]+)", noi).group(1), 16)
        self.shadow = self.model.shadow[BG]
        self.n, self.run, self.hits, self.fixed = 0, {}, [], 0
        self.share = 0.0

    def _read(self, port):
        m, at = self.m, 0xFF00 + port - 1
        index = m[at]
        out = []
        for i in range(64):
            m[at] = i
            out.append(m[at + 1])
        m[at] = index
        return out

    def _drop(self, port):
        """Take the bytes a CGB would have lost back out of PyBoy."""
        m, at = self.m, 0xFF00 + port - 1
        have, want = self._read(port), self.model.ram[port]
        index = m[at]
        for i in range(64):
            if have[i] != want[i]:
                m[at] = i
                m[at + 1] = want[i]
                self.fixed += 1
        m[at] = index

    def _mark(self, kind, on, **more):
        key = (kind, more.get("slot"))
        if not on:
            r = self.run.pop(key, None)
            if r and r["frames"] > self.limits[kind]:
                self.hits.append(r)
            return
        r = self.run.setdefault(key, dict(kind=kind, start=self.n, frames=0, **more))
        r["frames"] += 1

    def live(self):
        """Runs already past their limit and still going."""
        return [r for r in self.run.values() if r["frames"] > self.limits[r["kind"]]]

    def frame(self):
        m, self.n = self.m, self.n + 1
        if self.model.dropped:
            self.model.dropped = 0
            for port in (BG, OBJ):
                self._drop(port)
        ram = self.model.ram[BG]
        on = bool(m[0xFF40] & 0x80)
        self._mark("lcd", not on)
        px = self.pb.screen.ndarray[:, :, :3]
        self.share = float((px.min(axis=2) >= NEAR).mean()) if on else 1.0
        self._mark("white", self.share > SHARE)
        for s in range(5):
            c = [ram[s * 8 + i * 2] | ram[s * 8 + i * 2 + 1] << 8 for i in range(4)]
            if s == 0:
                self._mark("floor", all(v & 0x7FFF == 0x7FFF for v in c))
            self._mark("slot", all(v & 0x7FFF == 0x7FFF for v in c[1:]), slot=s)
            want = [m[self.shadow + s * 8 + i] for i in range(8)]
            self._mark("lost", on and not m[self.veil] and ram[s * 8:s * 8 + 8] != want, slot=s)

    def done(self):
        for key in list(self.run):
            self._mark(key[0], False, slot=key[1])
        return self.hits
