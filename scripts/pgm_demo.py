#!/usr/bin/env python3
"""Philly Game Mechanics (PGM) demo kit: a scripted route and its fixtures.

The kit is files only. Nothing here is a ROM or a save state: both are
built from the current cartridge on the demo machine, so they always match.
See docs/pgm-demo/README.md for the show-day steps.

  route   Play the demo route headlessly on rom/working/quintra.gbc and
          write one screenshot per beat, a contact sheet and route.json
          (beats, seam frames, ROM hash) to tmp/pgm-demo/route/.
  check   The same route as a contract: exits must land on the expected
          fields, the Compass must open on a recorded chart, every shot
          must show a drawn screen. Exit status 1 on any failure.
  states  Build the PyBoy checkpoints listed in docs/pgm-demo/fixtures.json
          with scripts/make_stage_states.py (manifest-bound to the ROM),
          into tmp/pgm-demo/states/. Open one live with
          scripts/play_stage_state.py --state-dir tmp/pgm-demo/states ...

  uv run --with pyboy==2.7.0 --with pillow python scripts/pgm_demo.py route
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

FIXTURES = ROOT / "docs/pgm-demo/fixtures.json"
OUT = ROOT / "tmp/pgm-demo"

# The route: (beat, Riftwild exit to take or None, field expected after it).
# Field 0 is where a cleared first dungeon lets out; south, then east,
# keeps to open edges, and the Compass then charts all three fields (#291).
ROUTE = (
    ("riftwild-arrival", None, 0),
    ("south-seam", (72, 232), 6),
    ("east-seam", (232, 60), 7),
)


def shot_ok(image) -> bool:
    """A drawn screen, not a blank or single-colour frame."""
    return len(set(image.convert("RGB").getdata())) >= 4


def contact_sheet(shots, path: Path) -> None:
    from PIL import Image
    w, h = shots[0][1].size
    sheet = Image.new("RGB", (w * len(shots), h), "black")
    for i, (_, image) in enumerate(shots):
        sheet.paste(image.convert("RGB"), (i * w, 0))
    sheet.resize((sheet.width * 2, sheet.height * 2), Image.NEAREST).save(path)


def run_route(out: Path) -> dict:
    """Play the route; returns the report. Raises AssertionError on drift."""
    from pyboy import PyBoy
    import test_overworld as O
    from test_compass_map import close_compass, open_compass
    from test_riftwild_landmarks import boot_world

    rom = O.ROM
    out.mkdir(parents=True, exist_ok=True)
    report = {
        "rom_sha256": hashlib.sha256(rom.read_bytes()).hexdigest(),
        "beats": [],
    }
    shots = []

    def snap(pb, name):
        image = pb.screen.image.copy()
        assert shot_ok(image), f"beat {name}: the screen is blank"
        image.save(out / f"{len(shots):02d}-{name}.png")
        shots.append((name, image))

    # Beat 0: the title, from power-on (the test sitecustomize mutes the
    # lore intro, so this is the title the attract loop returns to).
    pb = PyBoy(str(rom), window="null", cgb=True)
    for _ in range(240):
        pb.tick()
    snap(pb, "title")
    pb.stop(save=False)
    report["beats"].append({"beat": "title"})

    # The rest: a cleared first dungeon lets out into the Riftwild
    # (boot_world: the regression fixture every Riftwild test starts from),
    # then real field exits and the real SELECT Compass.
    save = O.addr("_sram_save_run")
    saves = []
    pb = boot_world()
    pb.hook_register(save >> 16, save & 0xFFFF,
                     lambda _: saves.append(pb.frame_count), None)
    try:
        for beat, exit_xy, field in ROUTE:
            entry = {"beat": beat, "field": field}
            if exit_xy:
                saves.clear()
                start = pb.frame_count
                O.exit_at(pb, *exit_xy)
                entry["seam_frames"] = (saves[0] - start) if saves else None
            got = pb.memory[O.RS + 18]
            assert got == field, f"beat {beat}: on field {got}, want {field}"
            snap(pb, beat)
            report["beats"].append(entry)

        open_compass(pb, O.SCREEN, wait_lcd=True)
        snap(pb, "compass-chart")
        # The chart (#291) recorded every field on the route.
        recorded = []
        for field in (0, 6, 7):
            cells = [pb.memory[2, 0xA000 + 16 + field * 3 + i] for i in range(3)]
            recorded.append({"field": field, "cells": cells})
            assert any(cells), f"Compass chart has no record for field {field}"
        close_compass(pb, O.SCREEN, O.PL)
        report["beats"].append({"beat": "compass-chart", "chart": recorded})
    finally:
        pb.stop(save=False)

    contact_sheet(shots, out / "contact.png")
    (out / "route.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def build_states(out: Path) -> int:
    spec = json.loads(FIXTURES.read_text())
    cmd = [sys.executable, str(ROOT / "scripts/make_stage_states.py"),
           "--out", str(out)]
    for stage in spec["stages"]:
        cmd += ["--stage", str(stage)]
    for champion in spec["champions"]:
        cmd += ["--champion", champion]
    for difficulty in spec["difficulties"]:
        cmd += ["--difficulty", difficulty]
    print("+", " ".join(cmd), flush=True)
    return subprocess.call(cmd, cwd=ROOT, env=os.environ.copy())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("route", "check", "states"))
    parser.add_argument("--out", type=Path, help="output directory")
    args = parser.parse_args()
    if args.command == "states":
        return build_states(args.out or OUT / "states")
    out = args.out or OUT / "route"
    report = run_route(out)
    seams = ", ".join(f"{b['beat']} {b['seam_frames']}f"
                      for b in report["beats"] if b.get("seam_frames"))
    print(f"[pgm-demo] PASS {args.command}: title, {len(ROUTE)} Riftwild "
          f"beats ({seams}), Compass chart for fields 0/6/7; shots in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
