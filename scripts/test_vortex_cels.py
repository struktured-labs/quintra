#!/usr/bin/env python3
"""Every cel of Picsean's Tide Vortex, against its rule (#1813).

The layout is hand-written assembly (arms4() in picsean_vortex.c). This works
out the twelve cels of each tick in Python and compares them with the cart's:
three radii, four quarter turns each, spiralling with the radius; a cel shows
at OAM X 1..167 and Y 9..147 and is hidden (Y 0) anywhere else. The vortex is
cast once and its origin then put on the screen, off every side and off two
corners, as a scrolling room does.

  uv run --with pyboy python scripts/test_vortex_cels.py
"""
import io
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from loop_sync import LoopSync  # noqa: E402
from test_picsean_tide_vortex import arm, fire_max  # noqa: E402
from test_will_max import NOI, PLAYER, addr, boot  # noqa: E402

GAME = Path(__file__).resolve().parent.parent / "src/game"
SRC = (GAME / "picsean_vortex.c").read_text()
SEG, TICKS, RADIUS = addr("_seg_oam"), addr("_picsean_vortex_ticks"), addr("_picsean_vortex_radius")
WX, WY = addr("_vortex_wx"), addr("_vortex_wy")
LIFE = 84                       # will_levels.c vx_life at L4
DROP = int(re.search(r"#define SPR_FX_VORTEX_DROP\s+(\w+)",
                     (GAME / "picsean_vortex.h").read_text())[1])
FRAC = (3, 5, 7, 9, 12, 16)
SIN = [int(v) for v in re.findall(
    r"-?\d+", re.search(r"vortex_sin\[64\] = \{(.*?)\};", SRC, re.S)[1])]
FLIPS = (0x02, 0x22, 0x62, 0x42)
# Origins on the screen (the room's camera stands at 0), off each side, and off
# two corners.
ORIGINS = ((80, 72), (4, 4), (156, 130), (-60, 60), (250, 70), (90, -50), (70, 210),
           (-30, -30), (230, 190))


def layout(t, r, cx, cy):
    """The cels of tick t: (y, x, tile, attributes), or None where hidden."""
    out = []
    for j in range(t & 1, 6, 2):
        rho = r * FRAC[j] >> 4
        th = (2 * t + (rho >> 2)) & 63
        cs, sn = SIN[(th + 16) & 63], SIN[th]
        ox = int(math.copysign(rho * abs(cs) >> 6, cs))
        oy = int(math.copysign(rho * abs(sn) >> 6, sn))
        tile = DROP + min(2, (j >> 1) + (2 if t >= 56 else 1 if t >= 28 else 0))
        for (dx, dy), flips in zip(((ox, oy), (-oy, ox), (-ox, -oy), (oy, -ox)), FLIPS):
            x, y = cx + dx, cy + dy
            out.append((y, x, tile, flips) if 1 <= x < 168 and 9 <= y < 148 else None)
    return out


def main():
    assert len(SIN) == 64 and max(SIN) == 64, "the sine table moved"
    pb = boot(3)
    m = pb.memory
    arm(pb)
    fire_max(pb)
    state = io.BytesIO()
    pb.save_state(state)
    sync = LoopSync(pb, NOI)
    ticks = shown = 0
    for at in ORIGINS:
        state.seek(0)
        pb.load_state(state)

        def step(_pb):
            got = [tuple(m[SEG + i + k] for k in range(4)) for i in range(0, 48, 4)]
            seen = m[TICKS], m[RADIUS], [c if c[0] else None for c in got]
            for a, v in ((WX, at[0]), (WY, at[1])):      # for the next tick
                m[a], m[a + 1] = v & 0xFF, v >> 8 & 0xFF
            m[PLAYER + 2] = m[PLAYER + 1]
            return seen

        sync.read(step)
        for _ in range(LIFE):
            left, r, got = sync.read(step)
            if not left:
                break
            t = LIFE - 1 - left
            want = layout(t, r, at[0] + 4, at[1] + 12)
            assert got == want, f"origin {at}, tick {t}, radius {r}:\n  cart {got}\n  rule {want}"
            ticks += 1
            shown += sum(c is not None for c in want)
    pb.stop(save=False)
    assert ticks >= 60 * len(ORIGINS) and shown >= 1500, (ticks, shown)
    print(f"[vortex-cels] PASS {ticks} ticks in {len(ORIGINS)} places, {shown} cels where the rule puts them")


if __name__ == "__main__":
    main()
