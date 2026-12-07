"""Sample and poke the game at one fixed point of its own loop (#464).

A PyBoy tick ends wherever the LCD frame ends. When a frame's game logic
runs long (a busy Colossus fight), that point lands at a different place in
the game loop, and a test that pokes then reads between ticks sees half an
update: a torn sprite row, a pool clock read twice, a hit judged a frame
early. A few dozen extra CPU cycles anywhere on the path move the boundary.

LoopSync hooks the entry of audio_tick(), which loop_run() calls once per
iteration after the frame's update and draw and before its VBlank wait.
Callbacks run there, so every read sees one finished game frame and every
poke lands before the next update, whatever the CPU cost of the frame.
"""
import re

SHADOW_OAM = 0xC000


class LoopSync:
    def __init__(self, pb, noi_text):
        m = re.search(r"DEF _audio_tick 0x([0-9A-Fa-f]+)", noi_text)
        if not m:
            raise RuntimeError("ROM has no _audio_tick symbol")
        value = int(m.group(1), 16)
        self.pb = pb
        self.count = 0
        self._each = None
        self._target = 0
        pb.hook_register(value >> 16, value & 0xFFFF, self._hook, None)

    def _hook(self, _ctx):
        self.count += 1
        if self._each is not None and self.count <= self._target:
            self._each(self.pb)

    def run(self, frames, each=None, limit=None):
        """Advance `frames` game-loop iterations, calling each(pb) at the end
        of every one (finished frame on screen-to-be, next update not begun)."""
        self._target = self.count + frames
        self._each = each
        try:
            for _ in range(limit if limit is not None else frames * 4 + 60):
                if self.count >= self._target:
                    return
                self.pb.tick()
            raise AssertionError("game loop stalled (audio_tick not reached)")
        finally:
            self._each = None

    def read(self, fn):
        """fn(pb) evaluated at the end of the next game frame."""
        out = []
        self.run(1, lambda pb: out.append(fn(pb)))
        return out[0]


def shadow_sprite(pb, i):
    """(y, x, tile, prop) of shadow OAM entry i, what the next VBlank shows."""
    return [pb.memory[SHADOW_OAM + i * 4 + k] for k in range(4)]
