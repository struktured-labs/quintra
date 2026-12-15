#!/usr/bin/env python3
"""A converging boss orb ring draws no duplicate cells (#1243).

The stage-9 Colossus (room 220) fires orb rings (boss_projectile.c,
BOSS_SHAPE_ORB, tile 209 / its impact flash). Spawned and split, a ring sits
within a few pixels of one point: 8 identical one-cell OBJs on the same
lines beside the Colossus's 4-wide row, 11-12 on a line, and the hardware
dropped 1-2 of them. boss_projectile_draw now draws nothing for a one-cell
shot that would land within 2 px of the cell drawn just before it with the
same tile and attributes. Draw only: hitboxes are not touched.

This plays the QA-sweep task normal-sauran-s9-sanctuary-seed4c414e36 (main
f877cd39 overflowed at f1254) and samples OAM after every frame in room 220:
  * no two consecutive cells are a duplicate one-cell boss shot (same tile,
    same attr, within 2 px), the thing the draw now drops;
  * no line holds more than 10 OBJs while two boss-shot cells on it overlap
    (an orb-made overflow);
  * fixture: rings were in view (boss-shot cells seen) and the room reached.
Main has duplicates and orb overflows on this run; the fix has none.

  uv run --with "pyboy==2.7.0" --with pillow --with numpy \\
      python scripts/test_orb_ring_dedup.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import qa_sweep  # noqa: E402
from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402

STATE = ROOT / "tmp/stage-states/quintra-stage-09-sanctuary-sauran.pyboy"
SEED = 0x4C414E36
ROOM = 220
FRAMES = 2400                # the overflow was at f1254; the room is entered ~f100
ORB_TILES = {209}            # BOSS_SHAPE_ORB; its flash frame is SPR_FX_IMPACT
NEAR = 2


def oam_cells(mem) -> list[tuple[int, int, int, int]]:
    return [(mem[0xFE00 + i * 4], mem[0xFE00 + i * 4 + 1],
             mem[0xFE00 + i * 4 + 2], mem[0xFE00 + i * 4 + 3]) for i in range(40)]


def is_dup(a, b) -> bool:
    return (a[2] == b[2] and a[3] == b[3]
            and abs(a[0] - b[0]) <= NEAR and abs(a[1] - b[1]) <= NEAR)


def main() -> int:
    seen = {"frames": 0, "orb_cells": 0, "dups": 0, "dup_at": None,
            "orb_over": 0, "over_at": None, "worst": 0}
    observe = QuintraPyBoyEnv.observe

    def watch(self, *a, **k):
        obs = observe(self, *a, **k)
        if obs.get("room") != ROOM or obs.get("world_mode"):
            return obs
        mem = self.pb.memory
        seen["frames"] += 1
        cells = oam_cells(mem)
        tall = 16 if mem[0xFF40] & 4 else 8
        orbs = [c for c in cells if c[2] in ORB_TILES and 0 < c[0] < 160]
        seen["orb_cells"] += len(orbs)
        for prev, cur in zip(cells, cells[1:]):
            if cur[2] in ORB_TILES and 0 < cur[0] < 160 and is_dup(prev, cur):
                seen["dups"] += 1
                seen["dup_at"] = seen["dup_at"] or (seen["frames"], prev, cur)
        for line in range(144):
            on = [c for c in cells if c[0] - 16 <= line < c[0] - 16 + tall]
            seen["worst"] = max(seen["worst"], len(on))
            if len(on) > 10:
                ring = [c for c in on if c[2] in ORB_TILES]
                if any(is_dup(x, y) for i, x in enumerate(ring) for y in ring[i + 1:]):
                    seen["orb_over"] += 1
                    seen["over_at"] = seen["over_at"] or (seen["frames"], line, len(on))
                break
        return obs

    QuintraPyBoyEnv.observe = watch
    try:
        task = dict(rom=str(ROOT / "rom/working/quintra.gbc"), state=str(STATE),
                    kind="sanctuary", name="sauran-s9-sanctuary-4c414e36",
                    run_seed=SEED, frames=FRAMES, shot_every=FRAMES,
                    out=str(ROOT / "tmp/orb-ring-dedup"))
        events = qa_sweep.run_task(task).get("events", [])
    finally:
        QuintraPyBoyEnv.observe = observe
    error = next((e["detail"] for e in events if e["kind"] == "task_error"), None)
    if error:
        print(f"FAIL task error: {error}")
        return 1
    print(f"room {ROOM}: {seen['frames']} frames, orb cells {seen['orb_cells']}, "
          f"duplicate cells drawn {seen['dups']} (first {seen['dup_at']}), "
          f"orb-made lines over 10 {seen['orb_over']} (first {seen['over_at']}), "
          f"worst line {seen['worst']}")
    if seen["frames"] < 300 or seen["orb_cells"] < 50:
        print("FAIL fixture moved: the run no longer fights the stage-9 Colossus's orb rings")
        return 1
    ok = True
    if seen["dups"]:
        print(f"FAIL {seen['dups']} duplicate orb cells drawn")
        ok = False
    if seen["orb_over"]:
        print(f"FAIL {seen['orb_over']} frames with an orb-made line over 10")
        ok = False
    print("[orb-ring-dedup] " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
