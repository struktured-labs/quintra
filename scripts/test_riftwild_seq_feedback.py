#!/usr/bin/env python3
"""The Riftwild Sequence pads say how the count is going (#2092).

On the live ROM, at region 0's Sequence secret (three flagstone pads under
one, two and three flowers, stepped in count order):
- each correct pad plays a rising note with a sparkle: C5 for the first,
  E5 for the second (sfx_play_step), and the third the clear sting that
  starts on G5, with the secret's reward;
- a stepped pad's flowers glint gold (BGPAL_DOOR) while the count runs;
- a wrong pad refuses (SFX_REFUSE) and puts every glint out, but pad one's
  when it restarts the count;
- the pads keep their tiles: only the palette changes.

QUINTRA_SEQ_SHOTS=dir saves pictures.

Run: uv run --with pyboy python scripts/test_riftwild_seq_feedback.py
"""
import os
import re
from pathlib import Path

from pyboy import PyBoy

import test_riftwild_secrets as S
from quintra_sfx_hooks import ROOT, listen, sfx_id
from quintra_vram import vram
from test_riftwild_dens import ROM, addr, calm, feet_on, tick, wide_tile

ORIGIN_X, ORIGIN_Y = addr("_room_bg_origin_x"), addr("_room_bg_origin_y")
SHOTS = os.environ.get("QUINTRA_SEQ_SHOTS")


def shot(pb, name):
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        pb.screen.image.save(Path(SHOTS) / f"{name}.png")


def palette(name):
    text = (ROOT / "src/render/tiles.h").read_text()
    return int(re.search(rf"#define BGPAL_{name}\s+(\d+)", text).group(1))


DOOR = palette("DOOR")


def attr(pb, x, y):
    bx = (pb.memory[ORIGIN_X] + x) & 31
    by = (pb.memory[ORIGIN_Y] + y) & 31
    return vram(pb, 1, 0x9800 + by * 32 + bx) & 7


def main():
    pb = PyBoy(str(ROM), window="null", cgb=True)
    S.enter(pb)
    found = S.survey(pb, 0)
    field, info = next((f, i) for f, i in sorted(found.items()) if i[1] == S.SEQ)
    i, _kind, ax, ay = info
    S.settle(pb, field)
    heard = listen(pb, addr)
    refuse, clear = sfx_id("SFX_REFUSE"), sfx_id("SFX_CLEAR")
    pads = {}
    for x in (1, 3, 5):
        n = sum(wide_tile(pb, ax + x, ay + y) != wide_tile(pb, ax, ay) for y in (2, 3, 4))
        pads[n] = x
    assert sorted(pads) == [1, 2, 3], f"pad flowers {pads}"
    tiles = [wide_tile(pb, ax + x, ay + y) for x in range(7) for y in range(7)]

    def glints():
        """The pads whose flowers all glint gold."""
        return {n for n, x in pads.items()
                if all(attr(pb, ax + x, ay + 4 - y) == DOOR for y in range(n))}

    def step(n):
        calm(pb)
        feet_on(pb, ax + pads[n], ay + 6); tick(pb, 4)
        done = len(heard)
        feet_on(pb, ax + pads[n], ay + 5); tick(pb, 6)
        got = heard[done:]
        feet_on(pb, ax + pads[n], ay + 6); tick(pb, 4)
        return got

    assert glints() == set(), "a pad glints before any step"
    got = step(1)
    assert ("step", None) in got and [d for t, d in got if t == "rune"] == [0], \
        f"pad one did not play C5 with the sparkle: {got}"
    assert glints() == {1}, f"pad one does not glint alone: {glints()}"
    shot(pb, "one-pad-lit")
    got = step(3)                                  # wrong: the count was one
    assert ("sfx", refuse) in got and not [t for t, _ in got if t in ("rune", "step")], \
        f"a wrong pad did not refuse plainly: {got}"
    assert glints() == set(), f"a wrong pad left glints lit: {glints()}"
    got = step(1) + step(2)
    assert [d for t, d in got if t == "rune"] == [0, 2] and got.count(("step", None)) == 2, \
        f"pads one and two did not rise C5, E5: {got}"
    assert glints() == {1, 2}, f"two pads stepped, glints {glints()}"
    shot(pb, "two-pads-lit")
    got = step(1)                                  # wrong, but restarts the count
    assert ("sfx", refuse) in got, f"stepping pad one again did not refuse: {got}"
    assert glints() == {1}, f"a restart should leave pad one lit: {glints()}"
    assert not S.claimed(pb, i), "a wrong order opened the secret"
    got = step(2) + step(3)
    assert [d for t, d in got if t == "rune"] == [2] and ("sfx", clear) in got, \
        f"pads two and three did not play E5 then the sting: {got}"
    assert S.claimed(pb, i), "the right order did not open the secret"
    assert [wide_tile(pb, ax + x, ay + y) for x in range(7) for y in range(7)] == tiles, \
        "the pads changed their tiles, not only their palette"
    pb.stop(save=False)
    print(f"[riftwild-seq] PASS field {field}: C5, E5, then the sting; gold glints; "
          "a wrong pad refuses and puts them out")


if __name__ == "__main__":
    main()
