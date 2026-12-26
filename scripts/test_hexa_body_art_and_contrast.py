#!/usr/bin/env python3
"""Hexa Dragmar body art (#1300 step 4): palettes, coil flash, heart, crow.

The 31x31 sanctum (render/hexa_bg.c) owns BG palettes 1..6 while it is up
(palette_bg_lock): nothing else may recolour the beast. This test reads the
export (render/hexa_sanctum_art.c) and checks palette RAM against it:

  palettes  BG 1..3 (limb colours) and 5 (body) are the
            exported colours on entry, and 1..3 and 5 never change over 600
            frames of fight (the stage and HUD reloads are locked out)
  coil      BG 4 is the body colours while no wave is up, flashes between
            the body and the hot colours through a warning, and is the hot
            colours while a wave is lit
  heart     shut it is the body's stone and warms up by phase (#1765;
            test_hexa_readable.py has the open heart)
  crow      the crow head (Corvin) is drawn in the yellow palette 3, so its
            pale face and beak read against the violet body
  contrast  the hostile shots (OBJ 3, 4) stand off the body's colours

  uv run --with pyboy python scripts/test_hexa_body_art_and_contrast.py
"""
import re
import sys
from pathlib import Path

from test_hexa_dragmar import (PHASE, addr, clear_to_phase, hold_safe,  # noqa: E402
                               qualified_sanctum)

ROOT = Path(__file__).resolve().parent.parent
ART = (ROOT / "src/render/hexa_sanctum_art.c").read_text()
N = 31
COIL_OFF, COIL_WARN, COIL_HOT = 0, 1, 2
CROW = (120, 28)   # HEXA31_LIMB_X/Y for cart limb 2


def array(name):
    body = re.search(rf"\b{name}\[\d+\] = \{{([^}}]*)\}}", ART).group(1)
    return [int(v, 0) for v in body.replace("\n", " ").split(",") if v.strip()]


PALS = array("hexa31_palettes")
EXPORT = {1: PALS[0:4], 2: PALS[4:8], 3: PALS[8:12], "hot": PALS[12:16],
          5: PALS[16:20], 6: PALS[20:24]}
MAP_ATTR = array("hexa31_attr")


def y_of(color):
    return 0.299 * (color & 31) + 0.587 * ((color >> 5) & 31) + 0.114 * ((color >> 10) & 31)


def bg_pal(pb, slot):
    out = []
    for i in range(4):
        pb.memory[0xFF68] = slot * 8 + i * 2
        lo = pb.memory[0xFF69]
        pb.memory[0xFF68] = slot * 8 + i * 2 + 1
        out.append(lo | (pb.memory[0xFF69] << 8))
    return out


def obj_pal(pb, slot):
    out = []
    for i in range(4):
        pb.memory[0xFF6A] = slot * 8 + i * 2
        lo = pb.memory[0xFF6B]
        pb.memory[0xFF6A] = slot * 8 + i * 2 + 1
        out.append(lo | (pb.memory[0xFF6B] << 8))
    return out


def main():
    pb = qualified_sanctum()
    fails = []

    def check(ok, msg):
        if not ok:
            fails.append(msg)

    try:
        coil = addr("_hexa_coil_phase")
        for slot, own in ((1, 1), (2, 2), (3, 3), (5, 5), (6, 5)):     # the shut heart: the body's
            got = bg_pal(pb, slot)
            check(got == EXPORT[own], f"entry: BG {slot} {got} != export {EXPORT[own]}")
        entry = {s: bg_pal(pb, s) for s in (0, 1, 2, 3, 5)}

        # Fight: the locked slots hold, and BG 4 follows the coil state.
        drift, seen = set(), {COIL_OFF: set(), COIL_WARN: set(), COIL_HOT: set()}
        hot_frames = hot_ok = 0
        frames = []
        for f in range(600):
            hold_safe(pb)
            pb.tick()
            for s, want in entry.items():
                if bg_pal(pb, s) != want:
                    drift.add(s)
            frames.append((pb.memory[coil], tuple(bg_pal(pb, 4))))
        body, hot = tuple(EXPORT[5]), tuple(EXPORT["hot"])
        # The load for the next state starts before the state byte changes and
        # writes one colour per HBlank, so the frame on either side of a change
        # can be read half loaded. Every other frame is judged, so a load that
        # is wrong or late by one more frame still fails.
        states = [st for st, _ in frames]
        for i in range(1, len(frames) - 1):
            st, p4 = frames[i]
            if st != COIL_WARN and not states[i - 1] == st == states[i + 1]:
                continue
            seen[st].add(p4)
            if st == COIL_HOT:
                hot_frames += 1
                hot_ok += p4 == hot
        print(f"fight: drifted slots {sorted(drift)}; BG 4 off {len(seen[COIL_OFF])} "
              f"warn {len(seen[COIL_WARN])} hot {len(seen[COIL_HOT])} distinct; "
              f"hot frames {hot_ok}/{hot_frames} hot-coloured")
        check(not drift, f"fight: BG slots {sorted(drift)} were recoloured")
        check(seen[COIL_OFF] <= {body, hot} and body in seen[COIL_OFF],
              "coil: BG 4 is not the body colours with no wave up")
        # The flash writes one colour per HBlank (hexa_bg.c flash_load), so a
        # sample can land mid-write: each colour must still be the body's or
        # the hot one's, and both whole palettes must show.
        torn_ok = all(all(c in (body[i], hot[i]) for i, c in enumerate(p))
                      for p in seen[COIL_WARN])
        check(torn_ok and {body, hot} <= seen[COIL_WARN],
              f"coil: the warning did not flash body/hot ({len(seen[COIL_WARN])} palettes)")
        check(hot_frames >= 60 and hot_ok == hot_frames,
              f"coil: lit wave hot-coloured on {hot_ok}/{hot_frames} frames")

        # Heart: warmer in the last phase than on entry, not yet its own.
        # #1300 step 4: the phase advances when the broods are cleared.
        clear_to_phase(pb, 2)
        for _ in range(4):
            hold_safe(pb)
            pb.tick()
        # The hit that ended the phase flashes her white for a few passes
        # (boss_flash.c): read the palette once it is over.
        flash = addr("_boss_flash_t")
        for _ in range(60):
            if not pb.memory[flash]:
                break
            hold_safe(pb)
            pb.tick()
        check(not pb.memory[flash], "heart: the hit flash never ended")
        heart = bg_pal(pb, 6)
        print(f"heart: phase {pb.memory[PHASE]}, BG 6 {[hex(c) for c in heart]}")
        check(pb.memory[PHASE] == 2 and heart != EXPORT[6]
              and all(b & 31 <= h & 31 <= o & 31 for b, h, o in zip(EXPORT[5], heart, EXPORT[6]))
              and heart[2] & 31 > EXPORT[5][2] & 31,
              f"heart: phase {pb.memory[PHASE]} colours {heart}")

        # Crow: the cells of the crow head's box use the yellow palette 3.
        # Read VRAM with the crow shown idle: its poses repaint part of the
        # head (hexa_bg.c; pose_have at reach_queue + 646, the limb being
        # rewritten at + 659).
        rq = addr("_reach_queue")
        for _ in range(600):
            if pb.memory[rq + 646 + 2] == 0 and pb.memory[rq + 659] != 2:
                break
            hold_safe(pb)
            pb.tick()
        cx, cy = CROW[0] // 8, CROW[1] // 8
        box = [(x, y) for y in range(cy - 2, cy + 2) for x in range(cx - 2, cx + 2)]
        yellow = sum(1 for (x, y) in box if MAP_ATTR[y * N + x] & 7 == 3)
        vram = sum(1 for (x, y) in box if pb.memory[1, 0x9800 + y * 32 + x] & 7 == 3)
        print(f"crow: {yellow} of {len(box)} head cells yellow in the export, {vram} in VRAM")
        check(yellow >= 6 and vram >= 6, f"crow: only {yellow}/{vram} yellow head cells")

        # Contrast: the shots' brightest colour against the body's mid tones.
        body_y = [y_of(c) for c in EXPORT[5]]
        shot3 = y_of(obj_pal(pb, 3)[3])
        shot4 = y_of(obj_pal(pb, 4)[3])
        print(f"contrast: body Y {[round(v, 1) for v in body_y]}, "
              f"shot Y {shot3:.1f} {shot4:.1f}")
        check(shot3 - body_y[2] >= 19.0 and shot4 - body_y[2] >= 19.0,
              f"contrast: shots {shot3:.1f}/{shot4:.1f} vs body mid {body_y[2]:.1f}")
    finally:
        pb.stop(save=False)
    for f in fails:
        print("FAIL:", f)
    print("[hexa-art] PASS" if not fails else f"[hexa-art] FAIL ({len(fails)})")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
