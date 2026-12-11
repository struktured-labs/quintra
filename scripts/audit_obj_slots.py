#!/usr/bin/env python3
"""OBJ tile-slot audit (#508): which 8x8 OBJ tiles are ever used, per bank.

New shot shapes need OBJ tiles, and both OBJ VRAM banks look full on paper.
This replays the PyBoy stage-state curriculum (`make build` writes it to
tmp/stage-states) with a fixed combat input script and records, for each of
the 512 OBJ tiles (two banks x 256 at 0x8000-0x8FFF):

  drawn    seen in a visible OAM entry (8x16 mode counts both halves)
  bg       reached by a BG/window map cell (the 0x8800-0x8FFF half is
           shared with BG tiles; with LCDC.4 set the whole range is)
  loaded   ever held non-zero bytes in a VRAM sample

A tile that is never drawn, never reached by a map cell and never loaded is
FREE in every sampled context. A loaded tile that is never drawn or mapped
is RECLAIMABLE only after reading the code that loads it: the samples cover
rooms, bosses, Riftwild and villages, not the title, intro or victory.

Usage:
  uv run --with pyboy==2.7.0 python scripts/audit_obj_slots.py \
      [--states tmp/stage-states] [--frames 480] [--out tmp/obj-slot-audit]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from pyboy import PyBoy

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROOT / "rom/working/quintra.noi"

# A loop of real inputs: walk, fire A, tap B, hold B (ward), A+B, hold A.
SCRIPT = (
    ("right", 20), ("a", 6), (None, 6), ("up", 20), ("b", 4), (None, 30),
    ("left", 20), ("hold_b", 32), (None, 20), ("down", 20), ("a", 6),
    ("ab", 6), (None, 30), ("hold_a", 60), (None, 20),
)


def sym(name: str) -> int | None:
    for line in NOI.read_text().splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[0] == "DEF" and parts[1] == name:
            return int(parts[2], 16)
    return None


class Audit:
    def __init__(self) -> None:
        self.drawn = [[0] * 256 for _ in range(2)]
        self.bg = [[0] * 256 for _ in range(2)]
        self.loaded = [[0] * 256 for _ in range(2)]
        self.where: dict[tuple[int, int], set[str]] = {}

    def oam(self, pb: PyBoy, label: str) -> None:
        tall = bool(pb.memory[0xFF40] & 0x04)
        for i in range(40):
            y, x, t, a = (pb.memory[0xFE00 + i * 4 + k] for k in range(4))
            if y == 0 or y >= 160 or x == 0 or x >= 168:
                continue
            bank = (a >> 3) & 1
            tiles = (t & 0xFE, t | 1) if tall else (t,)
            for tile in tiles:
                self.drawn[bank][tile] += 1
                self.where.setdefault((bank, tile), set()).add(label)

    def maps(self, pb: PyBoy) -> None:
        lcdc = pb.memory[0xFF40]
        unsigned = bool(lcdc & 0x10)
        for base in (0x9800, 0x9C00):
            # PyBoy's banked view rejects a slice that ends at 0xA000, so
            # read one short and append the last cell on its own.
            end = base + 0x3FF
            ids = list(pb.memory[0, base:end]) + [pb.memory[0, end]]
            attrs = list(pb.memory[1, base:end]) + [pb.memory[1, end]]
            for tid, at in zip(ids, attrs):
                bank = (at >> 3) & 1
                if unsigned:
                    self.bg[bank][tid] += 1
                elif tid >= 128:
                    self.bg[bank][tid] += 1     # 0x8800-0x8FFF = OBJ 128-255

    def vram(self, pb: PyBoy) -> None:
        for bank in (0, 1):
            data = pb.memory[bank, 0x8000:0x9000]
            for t in range(256):
                if any(data[t * 16:t * 16 + 16]):
                    self.loaded[bank][t] += 1


def press(pb: PyBoy, key: str | None, frames: int, audit: Audit,
          label: str, hp_addr: int, hp_max_addr: int) -> None:
    held: tuple[str, ...] = ()
    if key in ("a", "b", "up", "down", "left", "right"):
        held = (key,)
    elif key == "hold_b":
        held = ("b",)
    elif key == "hold_a":
        held = ("a",)
    elif key == "ab":
        held = ("a", "b")
    for k in held:
        pb.button_press(k)
    for f in range(frames):
        # Keep the hero alive so every state runs its full script.
        pb.memory[hp_addr] = max(pb.memory[hp_addr], pb.memory[hp_max_addr])
        pb.tick()
        audit.oam(pb, label)
        if f % 15 == 0:
            audit.maps(pb)
    for k in held:
        pb.button_release(k)


def run_state(path: Path, frames: int, audit: Audit) -> None:
    pb = PyBoy(str(ROM), window="null", cgb=True, sound_emulated=False)
    try:
        with path.open("rb") as fh:
            pb.load_state(fh)
        player = sym("_player")
        assert player is not None, "no _player symbol"
        label = path.stem
        done = 0
        while done < frames:
            for key, n in SCRIPT:
                press(pb, key, n, audit, label, player + 2, player + 1)
                done += n
                if done % 60 < n:
                    audit.vram(pb)
                if done >= frames:
                    break
        audit.vram(pb)
        audit.maps(pb)
    finally:
        pb.stop(save=False)


def runs(cells: list[int]) -> str:
    """Sorted tile list as contiguous ranges: 3-7, 12, 40-41."""
    groups, prev = [], None
    for t in cells:
        if prev is not None and t == prev + 1:
            groups[-1][1] = t
        else:
            groups.append([t, t])
        prev = t
    return ", ".join(f"{a}" if a == b else f"{a}-{b}" for a, b in groups)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--states", type=Path, default=ROOT / "tmp/stage-states")
    ap.add_argument("--frames", type=int, default=480)
    ap.add_argument("--out", type=Path, default=ROOT / "tmp/obj-slot-audit")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    states = sorted(args.states.glob("*.pyboy"))
    if args.limit:
        states = states[:args.limit]
    assert states, f"no .pyboy files in {args.states}"
    audit = Audit()
    for i, s in enumerate(states):
        run_state(s, args.frames, audit)
        print(f"[obj-audit] {i + 1}/{len(states)} {s.name}", flush=True)

    args.out.mkdir(parents=True, exist_ok=True)
    report = {"states": len(states), "frames_per_state": args.frames,
              "banks": {}}
    lines = [f"# OBJ tile-slot audit: {len(states)} states x {args.frames} frames", ""]
    for bank in (0, 1):
        free = [t for t in range(256) if not audit.drawn[bank][t]
                and not audit.bg[bank][t] and not audit.loaded[bank][t]]
        reclaim = [t for t in range(256) if not audit.drawn[bank][t]
                   and not audit.bg[bank][t] and audit.loaded[bank][t]]
        drawn = [t for t in range(256) if audit.drawn[bank][t]]
        report["banks"][bank] = {
            "free": free, "loaded_never_drawn": reclaim, "drawn": drawn,
            "drawn_counts": audit.drawn[bank], "bg_counts": audit.bg[bank],
            "loaded_counts": audit.loaded[bank],
        }
        lines += [f"## VRAM bank {bank}", "",
                  f"- drawn by OAM: {len(drawn)} tiles",
                  f"- FREE (never drawn, mapped or loaded): {len(free)}: "
                  f"{runs(free) or 'none'}",
                  f"- loaded but never drawn or mapped: {len(reclaim)}: "
                  f"{runs(reclaim) or 'none'}", ""]
    (args.out / "audit.json").write_text(json.dumps(report))
    (args.out / "audit.md").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
