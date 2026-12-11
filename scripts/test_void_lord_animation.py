#!/usr/bin/env python3
"""Live-ROM contract: the Stage 9 Void Lord is animated (#321).

Existing tiles only (Carmelo's call, 2026-12-11): the 4x4 OBJ body hovers
0-1-2-1 px, breathes its outer columns, ripples its bottom-row tendrils,
blinks its eye row into the bank-1 blink pose, shudders before a warp, and
assembles out of the void for 8 ticks after one. Checks, in the real Normal
stage-9 Colossus fight:

  * while standing at one anchor the body is never a still picture: at
    least 6 distinct cell layouts in 64 frames (the old body had 1);
  * the hover moves the body 0..2 px up from the anchor, never down;
  * right after a warp the body is spread out and then closes in;
  * the body uses 16 OAM cells (bar a rare pre-existing one-frame hole),
    and never more than 4 of them on one scanline (the old grid's budget);
  * the animation is draw-only: the hittable entity stays on its anchor.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_stage_states import (advance_to_boss, advance_to_sanctuary,  # noqa: E402
                               boot_to_stage, select_rom_topology,
                               symbol_addresses)

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc")).resolve()
STAGE = 8
ANCHORS = {(40, 32), (104, 32), (160, 64), (104, 40)}
BOSS_PAL = 6

failures = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        failures.append(msg)


def body_cells(pb):
    out = []
    for slot in range(40):
        y, x, t, p = (pb.memory[0xFE00 + slot * 4 + k] for k in range(4))
        if y and x and 40 <= t < 144 and (p & 7) == BOSS_PAL:
            out.append((x - 8, y - 16, t, p))
    return out


def main():
    select_rom_topology(ROM)
    addrs = symbol_addresses(ROM)
    ent, player = addrs["_entities"], addrs["_player"]
    pb, _, _ = boot_to_stage(ROM, addrs, STAGE, "normal", 0)
    try:
        advance_to_sanctuary(pb, addrs, STAGE)
        advance_to_boss(pb, addrs, STAGE)
        boss = [ent + s * 28 for s in range(32)
                if pb.memory[ent + s * 28] == 2 and pb.memory[ent + s * 28 + 1] & 1
                and pb.memory[ent + s * 28 + 19] == STAGE
                and pb.memory[ent + s * 28 + 20] & 1]
        check(len(boss) == 1, f"one live Void Lord weak point ({len(boss)})")
        b = boss[0]
        rows = []
        for _ in range(400):
            pb.memory[player + 15] = 255
            pb.tick()
            x = pb.memory[b + 3] | (pb.memory[b + 4] << 8)
            y = pb.memory[b + 7] | (pb.memory[b + 8] << 8)
            rows.append(dict(timer=pb.memory[b + 16], hide=pb.memory[b + 24],
                             x=x, y=y, cells=body_cells(pb)))
    finally:
        pb.stop(save=False)

    check(all((r["x"], r["y"]) in ANCHORS for r in rows),
          "the hittable entity only ever sits on the four anchors")
    shown = [r for r in rows if r["cells"]]
    # entity_kill parks the dead entity's last OAM slot even when that slot
    # now belongs to the boss body (stale oam_slot, #699). That
    # is a pre-existing one-frame, one-cell hole; allow it, but never more.
    short = [len(r["cells"]) for r in shown if len(r["cells"]) != 16]
    check(all(n >= 15 for n in short) and len(short) * 50 <= len(shown),
          f"the body is 16 OAM cells (short frames {short} of {len(shown)})")
    worst = 0
    for r in shown:
        for line in range(144):
            worst = max(worst, sum(1 for c in r["cells"] if c[1] <= line < c[1] + 8))
    check(worst <= 4, f"at most 4 body cells on any scanline (worst {worst})")

    # Standing frames at one anchor: timer 8..23, not hidden.
    stand = [r for r in rows if 8 <= r["timer"] < 24 and not r["hide"] and r["cells"]]
    layouts = {tuple(sorted((c[0], c[1], c[2]) for c in r["cells"])) for r in stand}
    check(len(layouts) >= 6, f"standing body is animated ({len(layouts)} distinct layouts)")
    # Relative hover per anchor: top row y minus its lowest value at that anchor.
    by_anchor = {}
    for r in stand:
        by_anchor.setdefault((r["x"], r["y"]), set()).add(
            min(c[1] for c in r["cells"]))
    spans = {k: max(v) - min(v) for k, v in by_anchor.items()}
    check(all(s <= 2 for s in spans.values()) and any(s >= 1 for s in spans.values()),
          f"hover moves the body 0..2 px at each anchor {spans}")

    # Arrival: the first shown frames after a warp are taller than standing.
    def height(r):
        return max(c[1] for c in r["cells"]) - min(c[1] for c in r["cells"]) + 8
    arrive = [height(r) for r in rows if r["cells"] and r["timer"] < 4 and not r["hide"]]
    settled = [height(r) for r in stand]
    check(arrive and settled and max(arrive) > max(settled),
          f"arrival spreads the body (arrive max {max(arrive) if arrive else None}, "
          f"standing max {max(settled) if settled else None})")

    if failures:
        print(f"FAIL: {len(failures)} check(s)")
        return 1
    print("PASS: Void Lord animates")
    return 0


if __name__ == "__main__":
    sys.exit(main())
