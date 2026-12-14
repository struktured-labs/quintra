#!/usr/bin/env python3
"""#1028: no scanline through the Colossus body carries more than 10 OBJs.

The hardware draws the first 10 OBJs on a line and drops the rest. In the
stage-4 spider fight the 6-wide body rows plus the hero, shots and boss
bolts reached 14 OBJs on a line, so the same high OAM slots vanished every
frame. oam_cap.c (bank 40) now hides the lowest-priority OBJs on a crowded
line, rotating each frame, with the hero's OAM 0..3 and the body never
hidden. Since #1145 the every-line pass does this for the body rows too
(#1028's own row walk is gone), so the control turns that pass off.

The fight is played twice from the same save, with the same inputs:

  capped    the ROM as built;
  uncapped  the same run with _oam_cap_lines_off = 1 (the pass off). This
            is the control: it must show body lines over 10, or the fight
            never crowded and the capped pass proves nothing.

Asserts on the capped run, reading hardware OAM (0xFE00) every frame:
  * no line crossing the body's rows holds more than 10 OBJs;
  * the cap engaged (_oam_cap_hidden > 0 on some frames);
  * the hero's slots 0..3 are never hidden;
  * flicker is shared: no slot stays hidden for more than MAX_RUN frames;
  * no meaningful lag: game-loop frames are within LAG_TOLERANCE of the
    uncapped run.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow python scripts/test_oam_line_cap.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_boss_identity import enter_boss, PL, addr  # noqa: E402

FRAMES = 1500
MAX_RUN = 20            # emulator frames a slot may stay hidden in a row (~12 builds;
                        # a slot the rotation never reaches stays hidden for hundreds)
# Capped loop frames >= 92% of uncapped. The control has had no cap at all
# since #1145 (before, it still ran the any-line pass when a build fit).
# Measured on this fight: main's cap (row walk + budget-gated line pass)
# 1039 / 1085 = -4.2%; #1145's every-build line pass 1021 / 1082 = -5.6%,
# 1.7% below main's capped run. grokbot accepted ~5% in the most crowded
# fights (#1145); 8% leaves room for the run-to-run spread.
LAG_TOLERANCE = 0.08
PATTERN = ["left", "up", "right", "down"]


def fight(capped):
    pb, _boss = enter_boss(3, keep_open=True)
    mem = pb.memory
    base_a, y_a, rows_a = (addr(n) for n in (
        "_large_boss_oam_base", "_large_boss_oam_y", "_large_boss_oam_rows"))
    hidden_a, hid_y_a = addr("_oam_cap_hidden"), addr("_oam_cap_hid_y")
    loop_a = addr("_loop_frame_counter")
    if not capped:
        mem[addr("_oam_cap_lines_off")] = 1
    start = mem[loop_a] | mem[loop_a + 1] << 8
    res = {"body_over": 0, "worst_body": 0, "worst_any": 0, "engaged": 0,
           "hero_hidden": 0, "max_run": 0, "frames": FRAMES}
    run = [0] * 40
    for f in range(FRAMES):
        mem[PL + 15] = 60                    # i-frames: the hero stays alive
        mem[PL + 2] = mem[PL + 1]
        if f % 90 == 0:
            for b in PATTERN:
                pb.button_release(b)
            pb.button_press(PATTERN[(f // 90) % 4])
        if f % 12 == 0:
            pb.button_press("a")
        elif f % 12 == 4:
            pb.button_release("a")
        pb.tick()

        tall = 16 if mem[0xFF40] & 0x04 else 8
        count = [0] * 144
        for i in range(40):
            y = mem[0xFE00 + i * 4]
            if y == 0 or y >= 160:
                continue
            for ly in range(max(0, y - 16), min(144, y - 16 + tall)):
                count[ly] += 1
        res["worst_any"] = max(res["worst_any"], max(count))
        top = mem[y_a] - 16
        body = range(max(0, top), min(144, top + 8 * mem[rows_a]))
        if len(body):
            m = max(count[ly] for ly in body)
            res["worst_body"] = max(res["worst_body"], m)
            if m > 10:
                res["body_over"] += 1
        if capped:
            if mem[hidden_a]:
                res["engaged"] += 1
            for i in range(40):
                if mem[hid_y_a + i]:
                    if i < 4:
                        res["hero_hidden"] += 1
                    run[i] += 1
                    res["max_run"] = max(res["max_run"], run[i])
                else:
                    run[i] = 0
    res["loops"] = ((mem[loop_a] | mem[loop_a + 1] << 8) - start) & 0xFFFF
    res["base"] = mem[base_a]
    pb.stop(save=False)
    return res


def main():
    off = fight(capped=False)
    on = fight(capped=True)
    for name, r in (("uncapped", off), ("capped", on)):
        print(f"[oam-cap] {name}: body lines over 10 on {r['body_over']}/"
              f"{r['frames']} frames, worst body line {r['worst_body']}, worst "
              f"any line {r['worst_any']}, loop frames {r['loops']}")
    print(f"[oam-cap] capped: engaged {on['engaged']} frames, longest hide "
          f"{on['max_run']} frames, hero hidden {on['hero_hidden']}")
    fails = []
    if off["body_over"] == 0:
        fails.append("CONTROL: the uncapped fight never put more than 10 OBJs "
                     "on a body line; the scenario no longer crowds")
    if on["body_over"]:
        fails.append(f"{on['body_over']} frames had a body line over 10 "
                     f"(worst {on['worst_body']})")
    if on["engaged"] == 0:
        fails.append("the cap never hid an OBJ")
    if on["hero_hidden"]:
        fails.append(f"hero OAM 0..3 hidden on {on['hero_hidden']} frames")
    if on["max_run"] > MAX_RUN:
        fails.append(f"a slot stayed hidden {on['max_run']} frames in a row "
                     f"(limit {MAX_RUN}): the rotation is not sharing")
    if on["loops"] < off["loops"] * (1 - LAG_TOLERANCE):
        fails.append(f"lag: {on['loops']} loop frames capped vs "
                     f"{off['loops']} uncapped")
    for f in fails:
        print("FAIL:", f)
    if fails:
        sys.exit(1)
    print("PASS: test_oam_line_cap")


if __name__ == "__main__":
    main()
