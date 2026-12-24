#!/usr/bin/env python3
"""Briar Crown (#1726) headless captures: a real fight, act by act.

The hero is parked (or walked by a tiny script) with HP held, and the crown's
HP is set for each act. Writes <out>/act<N>.gif, a contact sheet per act and
trace.csv (frame, state, act, visible, wither, growth, crown x/y, bloom, OBJs,
the worst scanline).

usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts uv run \\
           --with pyboy==2.7.0 --with pillow python scripts/capture_briar_crown.py \\
           [--rom ROM] [--out DIR] [--frames N] [--acts 0 1 2 3] [--easy]
"""
import argparse
import csv
import os
import sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--rom", default=None)
ap.add_argument("--out", type=Path, default=Path("tmp/briar-capture"))
ap.add_argument("--frames", type=int, default=1500)
ap.add_argument("--acts", type=int, nargs="+", default=[0, 1, 2, 3])
ap.add_argument("--easy", action="store_true")
ap.add_argument("--walk", action="store_true", help="the hero paces, not parked")
ap.add_argument("--no-gif", action="store_true")
args = ap.parse_args()
if args.rom:
    os.environ["QUINTRA_TEST_ROM"] = str(Path(args.rom).resolve())

import test_boss_identity as bi  # noqa: E402

if args.rom:
    bi.ROM = Path(args.rom).resolve()
from test_boss_identity import addr, enter_boss, EN, PL  # noqa: E402

A = {n: addr("_" + n) for n in (
    "serpent_tail_visible", "br_wither", "br_bloom", "boss_act", "br_burn_seg",
    "entity_anim_counter")}


def obj_load(pb):
    """(OBJs on screen, the most on one line) from OAM, 8x8 mode."""
    rows = [0] * 144
    n = 0
    for i in range(40):
        y = pb.memory[0xFE00 + i * 4] - 16
        x = pb.memory[0xFE01 + i * 4]
        if -8 < y < 144 and 0 < x < 168:
            n += 1
            for r in range(max(0, y), min(144, y + 8)):
                rows[r] += 1
    return n, max(rows)


def main():
    args.out.mkdir(parents=True, exist_ok=True)
    pb, boss = enter_boss(1, keep_open=True, easy=args.easy)
    top = pb.memory[boss + 23]
    rows, peak = [], (0, 0)
    pad = ["right", "up", "left", "down"]
    for act in args.acts:
        hp = {0: top, 1: top * 3 // 4 - 1, 2: top // 2 - 1, 3: top // 4 - 1}[act]
        pics = []
        last = pb.memory[A["entity_anim_counter"]]
        loops = 0
        for f in range(args.frames):
            pb.memory[boss + 14] = hp
            pb.memory[PL + 2] = pb.memory[PL + 1]
            if args.walk and f % 40 == 0:
                for b in pad:
                    pb.button_release(b)
                pb.button_press(pad[(f // 40) % 4])
            pb.tick(1, render=True, sound=False)
            now = pb.memory[A["entity_anim_counter"]]
            loops += (now - last) & 255
            last = now
            n, line = obj_load(pb)
            peak = (max(peak[0], n), max(peak[1], line))
            m = pb.memory
            rows.append([act, f, m[boss + 15], m[A["boss_act"]], m[A["serpent_tail_visible"]],
                         m[A["br_wither"]], m[boss + 21], m[boss + 3], m[boss + 7],
                         m[A["br_bloom"]], n, line])
            if not args.no_gif and f % 3 == 0:
                pics.append(pb.screen.image.convert("RGB").copy())
        if pics:
            pics[0].save(args.out / f"act{act + 1}.gif", save_all=True,
                         append_images=pics[1:], duration=50, loop=0)
            from PIL import Image
            pick = pics[:: max(1, len(pics) // 20)][:20]
            sheet = Image.new("RGB", (160 * 5, 144 * 4))
            for i, p in enumerate(pick):
                sheet.paste(p, ((i % 5) * 160, (i // 5) * 144))
            sheet.save(args.out / f"act{act + 1}.png")
        print(f"act {act + 1}: {loops}/{args.frames} game loops")
    with open(args.out / "trace.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow("act frame state boss_act visible wither growth x y bloom objs line".split())
        w.writerows(rows)
    pb.stop(save=False)
    print(f"peak {peak[0]} OBJs, {peak[1]} on one line (hardware shows 40 / 10)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
