#!/usr/bin/env python3
"""Prism chamber spawn burrows (#1728), on Stages 1, 5 and 9:

* an unsolved chamber has a live burrow in every room but the goal's, plus
  two in the ring's corners, where the Rust reference (prism-dump) puts them;
* bodies keep coming to the zone the hero is in: with the hero in the switch
  pocket, or out in the ring by switch 1, every body lands where the hero can
  walk to, was told by a muzzle flash, and never lands on the hero;
* they stop at the stage's cap (and never pass SPAWN_LIVE_CAP of their own
  alive, #2102), come back when the hero kills them, and the
  room never holds more than PRISM_SPAWN_ROOM_CAP bodies;
* switches and the seal draw their own bank-1 art, also after the Pack;
* the solve turns every burrow dormant and no further body comes;
* a chamber solved before the hero enters has none.

Run: uv run --with pyboy --with pillow python scripts/test_prism_burrows.py
"""
import os
import re
import subprocess
from pathlib import Path

import test_prism_toggle as tp
from quintra_vram import vram, vram_write
from test_puzzle_spawner import pack_round_trip
from test_stage_archetypes import addr, generated_room

ROOT = Path(__file__).resolve().parent.parent
CURVE = (ROOT / "src/game/stat_curve.h").read_text()
STATE, COUNT = addr("_puzzle_spawner_state"), addr("_entity_enemy_count")
TAG_BITS, SPAWN_TAG = 0xC0, 0xA5
LIVE, DORMANT = 124, 123
ENT_FX, SPR_FX_MUZZLE = 4, 32
SHOTS = os.environ.get("QUINTRA_SPAWNER_SHOTS")


def curve(name):
    text = re.search(rf"#define {name}\s+\{{([^}}]*)\}}", CURVE).group(1)
    return [int(v) for v in text.split(",")]


CAP = curve("PRISM_SPAWN_CAP")
PERIOD = curve("PRISM_SPAWN_PERIOD")
LIVE_CAP = curve("SPAWN_LIVE_CAP")   # #2102: the burrows' own bodies alive at once
ROOM_CAP = int(re.search(r"#define PRISM_SPAWN_ROOM_CAP\s+(\d+)", CURVE).group(1))


def bodies(pb):
    inmate = pb.memory[tp.INMATE]
    return [(i, pb.memory[ep + 2] == SPAWN_TAG, x, y)
            for i, ep, x, y in tp.iter_enemies(pb) if i != inmate]


def muzzles(pb):
    n = 0
    for i in range(32):
        ep = tp.EN + i * 28
        n += pb.memory[ep] == ENT_FX and pb.memory[ep + 12] == SPR_FX_MUZZLE
    return n


def kill(pb, slot):
    ep = tp.EN + slot * 28
    pb.memory[ep] = pb.memory[ep + 1] = 0
    pb.memory[COUNT] = sum(1 for _ in tp.iter_enemies(pb))


def hold(pb, stand):
    pb.memory[tp.PL + 2] = 14
    pb.memory[tp.PL + 15] = 60
    tp.put16(pb, tp.PL + 9, stand[0] * 8)
    tp.put16(pb, tp.PL + 11, stand[1] * 8)


def tile_base(pb):
    return 0x8000 if pb.memory[0xFF40] & 0x10 else 0x9000


def art(pb, ref, label):
    """Switches and the seal draw their own bank-1 art, gates do not."""
    ox, oy = pb.memory[addr("_room_bg_origin_x")], pb.memory[addr("_room_bg_origin_y")]
    src = (ROOT / "src/game/prism_spawner.c").read_text()
    for name, t, chars in (("switch_art", tp.CRYSTAL, "123"), ("seal_art", tp.FLOOR, "G")):
        text = src[src.index(name + "[16] = {"):]
        want = bytes(int(v, 16) for v in re.findall(r"0x(..)", text[:text.index("};")]))
        got = bytes(vram(pb, 1, tile_base(pb) + t * 16, tile_base(pb) + t * 16 + 16))
        assert got == want, f"{label}: {name} is not in VRAM bank 1"
        for cs in tp.cells(ref, chars).values():
            for x, y in cs:
                at = 0x9800 + ((oy + y) & 31) * 32 + ((ox + x) & 31)
                assert pb.memory[1, at] & 8, f"{label}: {name} at {x, y} draws from bank 0"
    for cs in tp.cells(ref, "abcde").values():
        for x, y in cs:
            at = 0x9800 + ((oy + y) & 31) * 32 + ((ox + x) & 31)
            assert not pb.memory[1, at] & 8, f"{label}: gate at {x, y} draws from bank 1"


def pressure(pb, stage, stand, want, label):
    """Hold the hero on ``stand`` until ``want`` bodies arrived."""
    for slot, *_ in bodies(pb):
        kill(pb, slot)
    zone = tp.reach(pb, stand)
    near = {(x + i, y + j) for x, y in zone for i in range(2) for j in range(2)}
    seen, told, sent, peak = set(), -999, [], 0
    limit = (PERIOD[stage] + 160) * (want + 1)
    for frame in range(limit):
        hold(pb, stand)
        pb.tick()
        if muzzles(pb):
            told = frame
        live = bodies(pb)
        peak = max(peak, len(live))
        assert pb.memory[COUNT] <= ROOM_CAP, f"{pb.memory[COUNT]} bodies in the room"
        for slot, tagged, x, y in live:
            if not tagged or slot in seen:
                continue
            seen.add(slot)
            assert frame - told <= 60, f"{label}: body {slot} came untold"
            assert abs(x - stand[0] * 8) >= 24 or abs(y - stand[1] * 8) >= 24, (
                f"{label}: a body landed on the hero at {x, y}")
            at = ((x + 8) >> 3, (y + 8) >> 3)
            assert at in near, f"{label}: a body at {at}, outside the hero's zone"
            sent.append(frame)
            if len(sent) == 1 and SHOTS:
                Path(SHOTS).mkdir(parents=True, exist_ok=True)
                pb.screen.image.save(Path(SHOTS) / f"burrow-s{stage + 1}-{label}.png")
        if len(sent) >= want:
            break
        spawned = [e for e in live if e[1]]
        assert len(spawned) <= LIVE_CAP[stage], (
            f"{label}: {len(spawned)} burrow bodies alive, cap {LIVE_CAP[stage]}")
        if len(live) >= CAP[stage] or len(spawned) >= LIVE_CAP[stage]:
            victim = (spawned or live)[0][0]
            kill(pb, victim)
            seen.discard(victim)
    assert len(sent) >= want, f"{label}: only {len(sent)} bodies in {limit} frames: {sent}"
    assert peak <= CAP[stage], f"{label}: {peak} reachable bodies over the cap {CAP[stage]}"
    return sent


def run_stage(stage):
    seed, role, cell = tp.find_case(stage)

    def probe(pb, _tiles):
        for _ in range(30):
            pb.tick()
        rseed = tp.room_seed(seed, pb.memory[tp.RS], pb.memory[tp.RS + 1])
        ref = tp.reference(rseed, stage)
        state = pb.memory[STATE]
        assert state & TAG_BITS == TAG_BITS, f"no burrows (state {state:#x})"
        live = [xy for i, xy in enumerate(ref["burrows"]) if state >> i & 1]
        pocket = tp.goal_pocket(ref["rows"])
        for i, (x, y) in enumerate(ref["burrows"]):
            in_goal = (x, y) in pocket
            assert tp.tile(pb, x, y) == (LIVE if (x, y) in live else tp.FLOOR), (x, y)
            assert in_goal != ((x, y) in live) or i >= 4, (
                f"burrow {i} at {x, y}: live {(x, y) in live}, goal room {in_goal}")
        assert len(live) >= 4, f"only {len(live)} burrows"

        art(pb, ref, "entry")
        for t in (tp.CRYSTAL, tp.FLOOR):
            vram_write(pb, 1, tile_base(pb) + t * 16, bytes(16))
        pack_round_trip(pb)
        art(pb, ref, "after the Pack")

        orbs = {int(ch) - 1: c[0] for ch, c in tp.cells(ref, "123").items()}
        ox, oy = orbs[0]
        ring = (1, oy) if ox == 3 else (27, oy)
        at_ring = pressure(pb, stage, ring, CAP[stage] + 2, "ring")
        # Strike switch 1 and stand in the next switch's pocket.
        for slot, *_ in bodies(pb):
            kill(pb, slot)
        x, y = orbs[ref["solution"][1]]
        clock = addr("_prism_seconds")
        side = tp.strike(pb, ox, oy, lambda: pb.memory[tp.RAISED] != ref["raised"])
        assert side, "switch 1 did not answer"
        zone = tp.reach(pb, ring)
        face = next((x + dx, y + dy) for _, dx, dy in tp.FACES if (x + dx, y + dy) in zone)
        pb.memory[clock] = 0        # hold the gates: no reset while we count
        at_pocket = pressure(pb, stage, face, CAP[stage] + 2, "pocket")

        # Solve: stand on the seal.
        gx, gy = tp.cells(ref, "G")["G"][0]
        tp.put16(pb, tp.PL + 9, gx * 8)
        tp.put16(pb, tp.PL + 11, gy * 8)
        for _ in range(30):
            pb.tick()
            if not pb.memory[tp.LOCKED]:
                break
        assert not pb.memory[tp.LOCKED], "the seal did not open"
        pb.tick(20)                 # one burrow a frame
        assert pb.memory[STATE] == 0, "a burrow outlived the solve"
        for bx, by in live:
            assert tp.tile(pb, bx, by) == DORMANT, (bx, by, tp.tile(pb, bx, by))
        for slot, *_ in bodies(pb):
            kill(pb, slot)
        for _ in range(1500):
            hold(pb, ring)
            pb.tick()
            assert not [b for b in bodies(pb) if b[1]], "a body came after the solve"
        gap = lambda s: [b - a for a, b in zip(s, s[1:])]
        print(f"  stage {stage + 1}: {len(live)} burrows, cap {CAP[stage]}, frames "
              f"between bodies ring {gap(at_ring)} pocket {gap(at_pocket)}; quiet once solved")

    generated_room(stage, seed, local_room=cell, probe=probe)


def solved_before_entry():
    stage = 4
    seed, role, cell = tp.find_case(stage)
    bit = 1 if role == "trial" else 0x80

    def solve(pb, _addrs):
        pb.memory[tp.RS + 27] |= bit

    def probe(pb, _tiles):
        assert pb.memory[tp.LOCKED] == 0, "a solved chamber is locked"
        assert pb.memory[STATE] == 0, "a solved chamber has live burrows"
        for _ in range(900):
            pb.tick()
            assert not [b for b in bodies(pb) if b[1]], "a solved chamber spawned"
        print("  stage 5, solved before entry: no burrow")

    generated_room(stage, seed, local_room=cell, probe=probe, pre_cross=solve)


def main():
    subprocess.run(["cargo", "build", "--release", "-q", "-p", "quintra-procgen",
                    "--bin", "prism-dump"], cwd=ROOT, check=True)
    for stage in (0, 4, 8):
        run_stage(stage)
    solved_before_entry()
    print("[prism-burrows] PASS live in the hero's zone, told, capped, renewed, "
          "and dormant once solved")


if __name__ == "__main__":
    main()
