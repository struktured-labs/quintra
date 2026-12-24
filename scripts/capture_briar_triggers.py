#!/usr/bin/env python3
"""Briar Crown's three openings as film strips (#1726), headless.

bud: three hits on a ripe bud; creep: an ice shot lights the hedge; snag: a
marked lunge crashes into its own coil. Writes <out>/<name>.gif and a strip.

usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts uv run \\
           --with pyboy==2.7.0 --with pillow \\
           python scripts/capture_briar_triggers.py [OUT]
"""
import sys
from pathlib import Path

from PIL import Image

from test_boss_identity import enter_boss
from test_briar_acts import Fight, SNAG
from test_briar_crown import DIRTY, BUD_GAP, BUD_PHASE, RIPE, cell_of, run, shot_at
from test_briar_snake import A

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "tmp/briar-triggers")


def save(name, pics, picks):
    pics[0].save(OUT / f"{name}.gif", save_all=True, append_images=pics[1:], duration=33, loop=0)
    strip = Image.new("RGB", (320 * len(picks), 288))
    for i, n in enumerate(picks):
        strip.paste(pics[min(n, len(pics) - 1)].resize((320, 288), 0), (i * 320, 0))
    strip.save(OUT / f"{name}.png")


def pinned():
    pb, boss = enter_boss(1, keep_open=True)
    pb.memory[boss + 14] = 200
    run(pb, boss, 4, hero=(140, 72))
    pb.memory[DIRTY] = 1                    # the pin moves the trail, not the map
    pics = []

    def go(n):
        for _ in range(n):
            run(pb, boss, 1, hero=(140, 72))
            pics.append(pb.screen.image.convert("RGB").copy())
    return pb, boss, pics, go


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    pb, boss, pics, go = pinned()
    pb.memory[BUD_GAP] = 0
    for _ in range(300):
        run(pb, boss, 1, hero=(140, 72))
        if pb.memory[BUD_PHASE] == RIPE:
            break
    go(16)
    x, y = cell_of(24)
    marks = [4, 12]
    for _ in range(3):
        shot_at(pb, x * 8 + 4, y * 8 + 4)
        marks.append(len(pics) + 5)
        go(26)
    go(20)
    save("bud", pics, marks + [marks[-1] + 14])
    pb.stop(save=False)

    pb, boss, pics, go = pinned()
    go(4)
    x, y = cell_of(26)
    shot_at(pb, x * 8 + 4, y * 8 + 4, element=2)
    go(260)
    save("creep", pics, [6, 14, 60, 120, 180, 225, 240])
    pb.stop(save=False)

    f = Fight()
    pb, boss, m = f.pb, f.boss, f.pb.memory
    m[A["bb_force"]] = 0xFF
    hp = f.set_act(1)
    f.full_growth(hp)
    f.hero = (76, 56)
    m[boss + 15], m[boss + 10], m[boss + 16] = 1, 96, 0
    pics, crash = [], None
    for _ in range(900):
        f.tick(hp=hp, quiet=False)
        pics.append(pb.screen.image.convert("RGB").copy())
        if m[boss + 15] == SNAG and crash is None:
            crash = len(pics)
        if crash and len(pics) > crash + 70:
            break
    assert crash, "no snag to film"
    pics, crash = pics[max(0, crash - 200):], min(crash, 200)
    save("snag", pics, [20, crash - 40, crash - 26, crash - 12, crash + 1, crash + 8, crash + 40])
    pb.stop(save=False)
    print(f"wrote bud, creep, snag to {OUT}")


if __name__ == "__main__":
    main()
