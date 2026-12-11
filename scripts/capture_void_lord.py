#!/usr/bin/env python3
"""Capture the live Stage 9 Void Lord headless (#321).

Boots a Normal stage-9 run, walks to the Colossus, keeps the hero
invulnerable and records N frames: an animated GIF, a contact strip of every
8th frame, and the boss body's OAM box per frame (so two builds can be
compared without eyeballing).

    python3 scripts/capture_void_lord.py --out-dir /tmp/quintra-design/321-void --tag after
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image

from make_stage_states import (advance_to_boss, advance_to_sanctuary,
                               boot_to_stage, select_rom_topology,
                               symbol_addresses)

ROOT = Path(__file__).resolve().parent.parent
STAGE = 8


def boss_oam(pb, tile_lo=40, tile_hi=144):
    """(x0, y0, x1, y1, n) of OBJ cells in the boss atlas, screen coords."""
    xs, ys, n = [], [], 0
    for slot in range(40):
        y, x, t = (pb.memory[0xFE00 + slot * 4 + k] for k in range(3))
        if not y or not x or not (tile_lo <= t < tile_hi):
            continue
        xs.append(x - 8)
        ys.append(y - 16)
        n += 1
    if not n:
        return None
    return (min(xs), min(ys), max(xs) + 8, max(ys) + 8, n)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rom", type=Path, default=ROOT / "rom/working/quintra.gbc")
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--tag", default="capture")
    ap.add_argument("--frames", type=int, default=160)
    args = ap.parse_args()
    rom = args.rom.resolve()
    select_rom_topology(rom)
    addrs = symbol_addresses(rom)
    player = addrs["_player"]
    pb, _, _ = boot_to_stage(rom, addrs, STAGE, "normal", 0)
    frames, boxes = [], []
    try:
        advance_to_sanctuary(pb, addrs, STAGE)
        advance_to_boss(pb, addrs, STAGE)
        for _ in range(args.frames):
            pb.memory[player + 15] = 255          # i-frames: the hero survives
            pb.tick()
            frames.append(pb.screen.image.convert("RGB").copy())
            boxes.append(boss_oam(pb))
    finally:
        pb.stop(save=False)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    gif = args.out_dir / f"void_lord_{args.tag}.gif"
    big = [f.resize((320, 288), Image.NEAREST) for f in frames]
    big[0].save(gif, save_all=True, append_images=big[1:], duration=1000 // 60 * 2,
                loop=0)
    picks = frames[::8][:20]
    strip = Image.new("RGB", (160 * 10, 144 * ((len(picks) + 9) // 10)))
    for i, f in enumerate(picks):
        strip.paste(f, ((i % 10) * 160, (i // 10) * 144))
    strip.save(args.out_dir / f"void_lord_{args.tag}_strip.png")
    (args.out_dir / f"void_lord_{args.tag}_boxes.json").write_text(json.dumps(boxes))
    print(f"wrote {gif} and the strip; {sum(1 for b in boxes if b)} frames with a body")


if __name__ == "__main__":
    main()
