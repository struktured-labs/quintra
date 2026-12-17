#!/usr/bin/env python3
"""Stage-9 court (room 194) frames a loop pass, per hero, pass-keyed (#1194).

lane3's overrun probe found the stage-9 court, room 194, at 1.67-2.27
frames a main-loop pass for every hero. This tool enters that room
directly (run seed 0x51A6D00D, the stage states') and measures it the
same way test_arena_frame_time measures the Colossus arena (lane3's court
tasks start in the court state's room, STAGE_START[8] + 5 = 196, and the
pilot crosses into 194, cell 3): input is keyed
to loop passes (quintra_pass_input), and the hero's i-frames and HP are
held at each pass entry, so a faster or slower ROM plays the same game pass
for pass and frames a pass is a pure cost. The hero is also put back on
its arrival spot at each pass entry: it turns and fires (the default
pass-keyed walk) but never leaves, so the court's crowd stays live.

Per pass it also hashes the game state at the pass entry: the entity table,
the room's tilemap arrays (narrow, wide extension and wide bottom) and the
player struct ("state"), and separately the shadow OAM that the previous
pass built ("oam"). --save writes those hash streams; --compare diffs two
saved runs and prints the first pass where either stream differs, so a
perf cut can show it changes no gameplay and no picture.

    PYTHONPATH=scripts/quintra_sitecustomize uv run --with "pyboy==2.7.0" \\
        python scripts/court_frame_time.py [--heroes 0,1,2,3,4] [--passes 600]
        [--save OUT.json]
    python scripts/court_frame_time.py --compare A.json B.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

HEROES = ("wolfkin", "sauran", "corvin", "picsean", "vespine")
STAGE, SEED, ROOM = 8, 0x51A6D00D, 194
PLAYER_BYTES = 56


def enter_court(rom: Path, hero: int, settle: bool = True):
    """Boot hero into stage 9 and enter room 194. Returns (pb, addrs).
    settle=False returns as the room counter changes, before its first pass."""
    os.environ["QUINTRA_TEST_ROM"] = str(rom)
    import test_stage_archetypes as tsa
    from make_stage_states import boot_to_stage, symbol_addresses

    tsa.select_rom_topology(rom)
    addrs = dict(symbol_addresses(rom))
    noi = rom.with_suffix(".noi").read_text()
    for name in ("_room_world_extension", "_room_world_bottom", "_shadow_OAM",
                 "_room_tilemap", "_entities", "_player", "_run_state",
                 "_loop_frame_counter"):
        m = re.search(rf"^DEF {name} 0x([0-9A-Fa-f]+)$", noi, re.M)
        addrs[name] = int(m.group(1), 16) & 0xFFFF
    pb, _ram, _entry = boot_to_stage(rom, addrs, STAGE, "normal", hero)
    # enter_cell ends by ticking frames until the room is up, and a faster
    # ROM runs more room passes in those frames. Stop at the room counter
    # instead, so a caller can key everything from the room's first pass.
    wait = tsa.wait_for_generated_room
    if not settle:
        tsa.wait_for_generated_room = lambda pb: None
    try:
        tsa.enter_cell(pb, addrs, STAGE, SEED, ROOM - tsa.STAGE_START[STAGE])
    finally:
        tsa.wait_for_generated_room = wait
    if pb.memory[addrs["_run_state"] + 1] != ROOM:
        room = pb.memory[addrs["_run_state"] + 1]
        pb.stop(save=False)
        raise SystemExit(f"{HEROES[hero]}: entered room {room}, not {ROOM}")
    return pb, addrs


def hold_hero(mem, pl, home):
    """i-frames and HP held, the hero put back on its arrival spot."""
    mem[pl + 15] = 60
    mem[pl + 2] = mem[pl + 1]
    mem[pl + 9:pl + 13] = home


def run_hero(rom: Path, hero: int, passes: int) -> dict:
    from quintra_pass_input import PassInput

    pb, addrs = enter_court(rom, hero, settle=False)
    mem = pb.memory
    rs, pl, ent = addrs["_run_state"], addrs["_player"], addrs["_entities"]
    regions = ((ent, 32 * 28), (addrs["_room_tilemap"], 20 * 17),
               (addrs["_room_world_extension"], 17 * 11),
               (addrs["_room_world_bottom"], 14 * 31), (pl, PLAYER_BYTES))
    shadow = addrs["_shadow_OAM"]
    st = {"frame": 0, "frame_at": [], "state": [], "oam": [], "rooms": set(),
          "hostiles": []}

    home = None                                 # arrival x, y (i16 each)

    def on_pass(n):
        nonlocal home
        if home is None:
            home = bytes(mem[pl + 9:pl + 13])
        hold_hero(mem, pl, home)                # per pass, so every ROM matches
        st["frame_at"].append(st["frame"])
        h = hashlib.sha1()
        for base, size in regions:
            h.update(bytes(mem[base:base + size]))
        st["state"].append(h.hexdigest()[:16])
        st["oam"].append(hashlib.sha1(bytes(mem[shadow:shadow + 160])).hexdigest()[:16])
        st["rooms"].add(mem[rs + 1])
        st["hostiles"].append(sum(1 for i in range(32) if mem[ent + i * 28] == 2
                                  and mem[ent + i * 28 + 1] & 3 == 3))

    drive = PassInput(pb, rom, on_pass)
    while drive.n <= passes and st["frame"] < passes * 6:
        pb.tick()
        st["frame"] += 1
    pb.stop(save=False)
    fa = st["frame_at"]
    if len(fa) <= passes:
        raise SystemExit(f"{HEROES[hero]}: only {len(fa)} passes in {st['frame']} frames")
    per = [fa[i + 1] - fa[i] for i in range(passes)]
    return {"hero": HEROES[hero], "passes": passes,
            "frames_per_pass": (fa[passes] - fa[0]) / passes,
            "median_window": statistics.median(
                (fa[i + 100] - fa[i]) / 100 for i in range(0, passes - 100, 25)),
            "worst_pass": max(per), "rooms": sorted(st["rooms"]),
            "hostiles_mean": sum(st["hostiles"][:passes]) / passes,
            "hostiles_max": max(st["hostiles"][:passes]),
            "state": st["state"][:passes + 1], "oam": st["oam"][:passes + 1]}


def compare(a_path: str, b_path: str) -> int:
    a, b = json.loads(Path(a_path).read_text()), json.loads(Path(b_path).read_text())
    bad = 0
    for ra, rb in zip(a["runs"], b["runs"]):
        line = f"{ra['hero']:8s} {ra['frames_per_pass']:.3f} -> {rb['frames_per_pass']:.3f}"
        for key in ("state", "oam"):
            first = next((i for i, (x, y) in enumerate(zip(ra[key], rb[key])) if x != y), None)
            n = min(len(ra[key]), len(rb[key]))
            line += f"  {key} {'same' if first is None else f'DIFFERS at pass {first}'} ({n})"
            bad += first is not None
        print(line)
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rom", default=str(ROOT / "rom/working/quintra.gbc"))
    ap.add_argument("--heroes", default="0,1,2,3,4")
    ap.add_argument("--passes", type=int, default=600)
    ap.add_argument("--save")
    ap.add_argument("--compare", nargs=2)
    args = ap.parse_args()
    if args.compare:
        return compare(*args.compare)
    rom = Path(args.rom).resolve()
    runs = []
    for hero in (int(h) for h in args.heroes.split(",")):
        r = run_hero(rom, hero, args.passes)
        runs.append(r)
        print(f"[court] {r['hero']:8s} {r['frames_per_pass']:.3f} frames/pass "
              f"(100-pass windows median {r['median_window']:.3f}, worst pass "
              f"{r['worst_pass']}), hostiles mean {r['hostiles_mean']:.1f} max "
              f"{r['hostiles_max']}, rooms {r['rooms']}", flush=True)
    if args.save:
        Path(args.save).write_text(json.dumps({"rom": str(rom), "runs": runs}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
