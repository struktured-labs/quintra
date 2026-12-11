#!/usr/bin/env python3
"""Live-ROM contract (#699): a kill never hides a cell of the finished picture.

entity_kill used to park OAM slot `oam_slot` (4 + entity index, set once at
spawn). The rotating allocator draws bodies wherever it likes, so that slot
usually belonged to someone else: a Colossus cell, a Hexa limb quad. A VBlank
landing between the kill (update pass) and the next draw showed the hole.

Contract: between one frame's finished OAM build (oam_guard_end) and the next
build (oam_guard_begin), the update pass hides no visible cell. Measured in
the Stage 9 Void Lord fight, firing, from the stage checkpoint. Before the
fix, 75 of 408 drawn frames hid 112 cells, every one on a frame with a kill.

Run after `make all` (writes tmp/stage-states):
    uv run --with pyboy==2.7.0 python scripts/test_kill_oam_holes.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from pyboy import PyBoy

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
STATE = ROOT / "tmp/stage-states/quintra-stage-09-boss-wolfkin.pyboy"
FRAMES = 600
SCREEN_ROOM = 5


def main() -> int:
    noi = ROM.with_suffix(".noi").read_text()

    def full(name: str) -> int:
        return int(re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", noi).group(1), 16)

    def hook(pb: PyBoy, name: str, cb) -> None:
        addr = full(name)
        pb.hook_register(addr >> 16, addr & 0xFFFF, cb, None)

    oam, player, screen = full("_shadow_OAM"), full("_player"), full("_loop_current_screen")
    pb = PyBoy(str(ROM), window="null", cgb=True, sound_emulated=False)
    with STATE.open("rb") as handle:
        pb.load_state(handle)
    m = pb.memory
    st = {"snap": None, "kills": 0, "kills_total": 0, "frames": 0, "bad": []}

    def visible(k: int) -> bool:
        return 0 < m[oam + 4 * k] < 160 and 0 < m[oam + 4 * k + 1] < 168

    def on_end(_):
        st["snap"] = [visible(k) for k in range(40)]
        st["kills"] = 0

    def on_begin(_):
        if st["snap"] is None:
            return
        st["frames"] += 1
        gone = [k for k in range(40) if st["snap"][k] and not visible(k)]
        if gone:
            st["bad"].append((st["frames"], gone, st["kills"]))

    def on_kill(_):
        st["kills"] += 1
        st["kills_total"] += 1

    hook(pb, "_oam_guard_end", on_end)
    hook(pb, "_oam_guard_begin", on_begin)
    hook(pb, "_entity_kill", on_kill)
    try:
        for f in range(FRAMES):
            m[player + 2] = m[player + 1]  # the hero survives the sample
            if f % 8 < 4:
                pb.button_press("a")
            else:
                pb.button_release("a")
            pb.tick()
            assert m[screen] == SCREEN_ROOM, f"left the boss room at frame {f}"
    finally:
        pb.stop(save=False)
    print(f"[kill-oam] {st['frames']} drawn frames, {st['kills_total']} kills, "
          f"{len(st['bad'])} frames where the update pass hid a visible cell")
    assert st["frames"] >= 300, f"only {st['frames']} drawn frames; fixture broke"
    assert st["kills_total"] >= 20, \
        f"only {st['kills_total']} kills: the sample no longer exercises entity_kill"
    assert not st["bad"], \
        f"update pass hid visible OAM cells (frame, slots, kills): {st['bad'][:5]}"
    print("[kill-oam] PASS no kill hides a cell of the finished picture")
    return 0


if __name__ == "__main__":
    sys.exit(main())
