#!/usr/bin/env python3
"""Live-ROM contract for Rimeweaver's frost limbs (#1904).

Spec: docs/superpowers/specs/2026-12-27-rimeweaver-limbs-phase-two.md
What the limbs do is what comes next, and they are only a picture:
  - no curtain bullet flies before both limbs have stood spread for 28 ticks;
  - one limb driven down is that side's freeze: 48 ticks of warning at least,
    beside his body, never the middle, never both sides, and never without it;
  - on every frame the limb tiles on the map are exactly the limbs he has:
    no ghost after a slide, a lunge, the Pack or the kill, none over a wall;
  - gone from half health on, and he still comes up in Act III.
"""
import re
import sys
from pathlib import Path

from quintra_vram import vram
from test_boss_identity import EN, PL, addr, enter_boss, put16
from test_frost_wyrm import fire

ROOT = Path(__file__).resolve().parent.parent
GEN = (ROOT / "src/game/wyrm_limbs_gen.h").read_text()
HDR = (ROOT / "src/game/wyrm_limbs.h").read_text() + (ROOT / "src/game/frost_wyrm.h").read_text()


def const(name, text=HDR):
    return int(re.search(rf"#define {name} +(\d+)", text).group(1))


CELLS = [int(v, 0) for v in re.findall(
    r"0x[0-9A-F]{2}|\d+", re.search(r"limb_map\[\d+\] = \{(.*?)\};", GEN, re.S).group(1))]
FIRST, COUNT = const("LIMB_TILE0", GEN), const("LIMB_TILES", GEN)
W, H, BODY_W = 3, 5, 10
IDLE, SLAM = const("WM_IDLE"), const("WM_SLAM")
A = {n: addr(f"_{n}") for n in ("wy_mode", "wy_t", "wy_tx", "wy_ty", "wy_limb", "wy_slam", "wy_open",
                                "wy_act", "wy_dead", "bf_kind", "bf_tx", "bf_w", "bf_warn", "bf_painted",
                                "large_boss_index")}
KIT_MARKER = int(re.search(r"#define KIT_MARKER +(0x[0-9A-Fa-f]+)",
                           (ROOT / "src/game/bullet_kit.h").read_text()).group(1), 16)


def shown(pb):
    """{(x, y): tile} of the limb tiles on the room's map."""
    out = {}
    for y in range(16):
        for x in range(32):
            t = vram(pb, 0, 0x9800 + y * 32 + x)
            if FIRST <= t < FIRST + COUNT and vram(pb, 1, 0x9800 + y * 32 + x) & 8:
                out[x, y] = t
    return out


def should(pb):
    m, out = pb.memory, {}
    for side in range(2):
        pose = m[A["wy_limb"] + side]
        if not pose:
            continue
        x0 = m[A["wy_tx"]] + BODY_W if side else m[A["wy_tx"]] - W
        for r in range(H):
            for c in range(W):
                t = CELLS[(pose - 1) * W * H + r * W + (c if side else W - 1 - c)]
                if t != 0xFF:
                    out[x0 + c, m[A["wy_ty"]] + 2 + r] = t
    return out


def curtain(pb):
    m = pb.memory
    return sum(m[EN + i * 28] == 1 and not m[EN + i * 28 + 1] & 0x10
               and m[EN + i * 28 + 17 + 6] == KIT_MARKER for i in range(32))


def play(pb, frames, spots, hp=None, tell=28, warn=48):
    m = pb.memory
    spread = 0
    before = curtain(pb)
    seen = dict(curtains=0, slams=0, sides=set(), poses=set())
    was_slam, patch, bad = 0, None, []
    drift = 0
    for f in range(frames):
        m[PL + 2], m[PL + 15] = max(m[PL + 2], 8), 255
        if f % 20 == 0:
            put16(pb, PL + 9, spots[f // 330 % len(spots)])
            put16(pb, PL + 11, 108)
        if hp:
            m[EN + m[A["large_boss_index"]] * 28 + 14] = hp
        pb.tick()
        limbs = (m[A["wy_limb"]], m[A["wy_limb"] + 1])
        seen["poses"] |= set(limbs)
        # One limb is redrawn a tick, so the map may lag a tick or two; a
        # difference that stays is a ghost.
        drift = drift + 1 if shown(pb) != should(pb) else 0
        if drift > 8:
            sys.exit(f"[rime-limbs] FAIL frame {f}: map and limbs {limbs} differ for {drift} frames, "
                     f"mode {m[A['wy_mode']]} at tile {m[A['wy_tx']]},{m[A['wy_ty']]}: "
                     f"{sorted(set(shown(pb).items()) ^ set(should(pb).items()))[:6]}")
        if any(not 1 <= x <= 26 for x, _ in shown(pb)):
            bad.append(f"frame {f}: a limb over the side wall")
        n = curtain(pb)
        mode = m[A["wy_mode"]]
        if mode == IDLE:
            spread = spread + 1 if 2 in limbs else spread
            if n > before:
                seen["curtains"] += spread < 10_000
                if spread < tell:
                    bad.append(f"frame {f}: a curtain after {spread} ticks of tell")
                spread = 10_000                     # judged once an idle
        else:
            spread = 0
            if n > before:
                bad.append(f"frame {f}: a curtain bullet in mode {mode}")
        before = n
        live = [i for i in range(4) if m[A["bf_kind"] + i]]
        if len(live) > 1:
            bad.append(f"frame {f}: {len(live)} frozen patches at once")
        if live and patch is None:
            patch, side = live[0], m[A["wy_slam"]]
            x, w = m[A["bf_tx"] + patch], m[A["bf_w"] + patch]
            seen["slams"] += 1
            seen["sides"].add(side)
            body = m[A["wy_tx"]]
            if mode != SLAM:
                bad.append(f"frame {f}: the floor freezes in mode {mode}")
            if m[A["bf_warn"] + patch] < warn - 1:
                bad.append(f"frame {f}: a warning of {m[A['bf_warn'] + patch]} ticks")
            if x < 1 or x + w > 27 or (x < body + BODY_W and x + w > body):
                bad.append(f"frame {f}: patch {x}..{x + w - 1} beside a body at {body}")
            if (x > body) != bool(side):
                bad.append(f"frame {f}: side {side} slammed, patch at {x}, body at {body}")
        elif patch is not None and not m[A["bf_kind"] + patch]:
            patch = None
        if mode == SLAM and m[A["wy_t"]] > 14 and limbs[m[A["wy_slam"]]] != 3:
            bad.append(f"frame {f}: slamming with poses {limbs}")
    return seen, bad


def main():
    pb, core = enter_boss(3, keep_open=True)
    m = pb.memory
    seen, bad = play(pb, 4200, (112, 180, 40, 112, 60))
    print(f"[rime-limbs] Act I: {seen}", *bad[:8], sep="\n  ")
    if bad or seen["curtains"] < 5 or seen["slams"] < 2 or not {1, 2, 3} <= seen["poses"]:
        sys.exit("[rime-limbs] FAIL Act I")
    # The Pack's redraw puts them back.
    while m[A["wy_mode"]] != IDLE or m[A["wy_t"]] != 10:
        play(pb, 1, (112,))
    pb.button("start")
    pb.tick(90)
    t = m[A["wy_t"]]
    pb.tick(10)
    assert m[A["wy_t"]] == t, "the Pack did not open"
    pb.button("start")
    for _ in range(120):
        pb.tick()
        if m[A["wy_t"]] != t:
            break
    pb.tick(3)
    if not shown(pb) or shown(pb) != should(pb):
        sys.exit("[rime-limbs] FAIL the Pack left the limbs wrong")
    # Half health: gone, and nothing of them left.
    seen, bad = play(pb, 700, (112,), hp=100)
    if m[A["wy_act"]] < 2 or shown(pb) or m[A["wy_limb"]] or m[A["wy_limb"] + 1]:
        sys.exit(f"[rime-limbs] FAIL act {m[A['wy_act']] + 1} keeps limbs {shown(pb)}")
    pb.stop(save=False)
    # Easy: a longer tell and a longer warning; then the kill with limbs up.
    pb, core = enter_boss(3, keep_open=True, easy=True)
    m = pb.memory
    seen, bad = play(pb, 2600, (112, 180), tell=42, warn=72)
    print(f"[rime-limbs] Easy: {seen}", *bad[:8], sep="\n  ")
    if bad or not seen["curtains"] or not seen["slams"]:
        sys.exit("[rime-limbs] FAIL Easy")
    while m[A["wy_mode"]] != IDLE or m[A["wy_t"]] != 10:
        play(pb, 1, (112,))
    assert shown(pb)
    m[core + 14] = 1

    def open_head(pb):
        if not m[A["wy_dead"]]:
            m[A["wy_mode"]], m[A["wy_t"]], m[A["wy_open"]] = IDLE, 10, 60

    for _ in range(200):
        fire(pb, 1, each=open_head)
        if m[A["wy_dead"]]:
            break
    else:
        sys.exit("[rime-limbs] FAIL he did not fall")
    pb.tick(10)
    if shown(pb):
        sys.exit(f"[rime-limbs] FAIL limbs stand after the kill: {shown(pb)}")
    pb.stop(save=False)
    print("[rime-limbs] PASS each pose brings its own attack, no ghost, no limb in the wall")


if __name__ == "__main__":
    main()
