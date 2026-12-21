#!/usr/bin/env python3
"""The pilot's Trial puzzle planner (pilot_puzzles.py, #1061 / #1068). No ROM.

Prism Toggle, against the Rust reference (quintra-procgen prism-dump):
  * every template x mirror x colour swap (20 chambers) is laid out the same
    by the reference and by this test's reading of prism_toggle.c;
  * from the reference's ring start, prism_plan reaches the gold seal for
    every chamber with every hero's own strike (kit: shots from px+6, eight
    headings, stopped by walls; Wolfkin's claw through walls), and a replay
    of the plan on the model is legal step by step;
  * every plan needs exactly the reference's fewest strikes.
Rune Sequence: the next plate follows the pitch order, other unlit plates
  are never crossed, and a dark opening plate flips the guessed direction.
Sun Lattice: strike counts follow SL_NEXT_ANG; the crystal goes first.

  python3 scripts/test_pilot_puzzles.py
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import pilot_puzzles as pp  # noqa: E402
import run_pyboy_checkpoints as rp  # noqa: E402

W, H = 20, 17
PW, PH = 31, 31
HEROES = ("wolfkin", "sauran", "corvin", "picsean", "vespine")
FLOOR, WALL, NOTE0 = 1, 2, 111
failures: list[str] = []


def check(ok: bool, label: str) -> None:
    print(f"{'PASS' if ok else 'FAIL'} {label}")
    if not ok:
        failures.append(label)


def templates() -> list[tuple[int, list[str]]]:
    src = (ROOT / "src/game/prism_toggle.c").read_text()
    body = src[src.index("PRISM-TEMPLATES-BEGIN"):src.index("PRISM-TEMPLATES-END")]
    out: list = []
    for line in body.splitlines():
        line = line.strip()
        tier = re.match(r"/\* tier (\d+)", line)
        if tier:
            out.append((int(tier.group(1)), []))
        elif line.startswith('"'):
            out[-1][1].append(line.split('"')[1])
    return out


def court(rows: list[str], mirror: bool, swap: bool):
    """The cart's wide court for one variant: (tiles, classes, legend)."""
    tiles = [WALL if x in (0, PW - 1) or y in (0, PH - 1) else FLOOR
             for y in range(PH) for x in range(PW)]
    classes = [[0] * pp.PRISM_W for _ in range(pp.PRISM_H)]
    legend = [["#" if x in (0, PW - 1) or y in (0, PH - 1) else "."
               for x in range(PW)] for y in range(PH)]
    for y in range(pp.PRISM_H):
        row = "".join(c * 2 for c in rows[y // 2])
        for x in range(pp.PRISM_W):
            ch = row[pp.PRISM_W - 1 - x if mirror else x]
            tx, ty = pp.PRISM_X0 + x, pp.PRISM_Y0 + y
            if ch == "#":
                tiles[ty * PW + tx] = WALL
            elif ch == "o":
                tiles[ty * PW + tx] = pp.BGT_CRYSTAL
                classes[y][x] = pp.CLASS_ORB
            elif ch == "G":
                classes[y][x] = pp.CLASS_GOAL
            elif ch in "ab":
                colour = (ch == "b") ^ swap
                classes[y][x] = pp.CLASS_AZURE if colour else pp.CLASS_AMBER
                ch = "b" if colour else "a"
            legend[ty][tx] = ch
    return tiles, classes, ["".join(r) for r in legend]


def prism_dump(seed: int, bosses: int) -> tuple[list[int], list[str]] | None:
    """The reference's (tpl mirror swap flips) line and its 31 rows."""
    built = ROOT / "target/release/prism-dump"      # make builds it
    if built.exists():
        cmd = [str(built)]
    else:
        cargo = shutil.which("cargo") or str(Path.home() / ".cargo/bin/cargo")
        if not Path(cargo).exists():
            return None
        cmd = [cargo, "run", "--quiet", "--release", "-p", "quintra-procgen",
               "--bin", "prism-dump", "--"]
    out = subprocess.run(cmd + [hex(seed), str(bosses)], cwd=ROOT / "tools",
                         capture_output=True, text=True, check=True).stdout
    lines = out.splitlines()
    return [int(v) for v in lines[0].split()], lines[1:1 + PH]


def replay(tiles, classes, raised, start, edges, k) -> tuple[bool, str]:
    """Walk the plan on the model; every move must be one the cart allows."""
    cell, r = start, raised
    deferred = False
    for kind, arg in edges:
        field = pp.prism_tiles(tiles, PW, classes, r)
        if kind == "strike":
            heading, pose, _orb = arg
            orbs = [(pp.PRISM_X0 + x, pp.PRISM_Y0 + y) for y in range(pp.PRISM_H)
                    for x in range(pp.PRISM_W) if classes[y][x] == pp.CLASS_ORB]
            gx, gy = cell[0] * 8 - 2, cell[1] * 8 - 8
            if (pose[0] != gx and pose[1] != gy) or max(abs(pose[0] - gx), abs(pose[1] - gy)) > pp.ADJUST:
                return False, f"stance {pose} is not a slide from cell {cell}"
            lo_x, hi_x = sorted((gx, pose[0]))
            lo_y, hi_y = sorted((gy, pose[1]))
            if not all(pp.grid_pose_open(field, PW, PH, x, y)
                       for x in range(lo_x, hi_x + 1) for y in range(lo_y, hi_y + 1)):
                return False, f"stance {pose} is not open from cell {cell}"
            if not any(pp.strike_hits(field, PW, PH, pose, heading, o, k) for o in orbs):
                return False, f"no strike from {pose} heading {heading:#x}"
            r ^= 1
            deferred = not rp.cell_open(pp.prism_tiles(tiles, PW, classes, r), PW, PH, *cell)
            continue
        if abs(arg[0] - cell[0]) + abs(arg[1] - cell[1]) != 1:
            return False, f"step {cell}->{arg} is not one cell"
        new_ok = rp.cell_open(field, PW, PH, *arg)
        old_ok = rp.cell_open(pp.prism_tiles(tiles, PW, classes, r ^ 1), PW, PH, *arg)
        if not (new_ok or (deferred and old_ok)):
            return False, f"step {cell}->{arg} into a raised barrier"
        deferred = deferred and not new_ok
        cell = arg
    if pp.prism_class_at(classes, *cell) != pp.CLASS_GOAL:
        return False, f"ends at {cell}, not on the seal"
    return True, ""


def prism_checks() -> None:
    tpls = templates()
    check(len(tpls) == 5, f"prism_toggle.c has 5 templates ({len(tpls)})")
    tier_bosses = {0: 0, 1: 1, 2: 3}
    seen = 0
    for idx, (tier, rows) in enumerate(tpls):
        same_tier = [i for i, (t, _) in enumerate(tpls) if t == tier]
        pick = same_tier.index(idx)
        for mirror in (False, True):
            for swap in (False, True):
                seed = (pick << 8) | (0x10 if mirror else 0) | (0x20 if swap else 0)
                tiles, classes, legend = court(rows, mirror, swap)
                label = f"tpl {idx} mirror {int(mirror)} swap {int(swap)}"
                ref = prism_dump(seed, tier_bosses[tier])
                check(ref is not None, f"{label}: prism-dump ran")
                if ref is None:
                    continue
                (r_idx, r_mirror, r_swap, r_flips), r_rows = ref
                check((r_idx, r_mirror, r_swap) == (idx, int(mirror), int(swap))
                      and r_rows == legend, f"{label}: layout equals prism-dump")
                raised = 1 if swap else 0
                start = (1, 2)    # the reference's ring start, body at (1, 1)
                row = []
                for class_id, hero in enumerate(HEROES):
                    k = pp.kit(class_id)
                    live = pp.prism_tiles(tiles, PW, classes, raised)  # as the cart paints it
                    plan = pp.prism_plan(live, PW, PH, classes, raised, start, k)
                    if plan is None:
                        check(False, f"{label} {hero}: plan reaches the seal")
                        continue
                    edges, flips = plan
                    ok, why = replay(tiles, classes, raised, start, edges, k)
                    check(ok, f"{label} {hero}: plan replays legally {why}")
                    check(flips == r_flips,
                          f"{label} {hero}: {flips} strikes = reference {r_flips}")
                    row.append(flips)
                print(f"     {label}: reference {r_flips} strikes, heroes {row}")
                seen += 1
    check(seen == 20, f"all 20 chambers checked ({seen})")

    # Deferred rise (stage 2 room 30, seed 0xDEC13001): the hero's own
    # strike raised azure while it stood in tier 0's inner azure gate at
    # (13, 12)-(14, 13). The cart keeps those tiles down until the hero steps
    # off, so the live field shows them open. A plan from a painted field
    # walled the hero in and struck straight back, forever.
    tiles, classes, _ = court(tpls[0][1], False, False)
    live = pp.prism_tiles(tiles, PW, classes, 1)
    for y in (12, 13):
        for x in (13, 14):
            live[y * PW + x] = pp.BGT_FLOOR2
    plan = pp.prism_plan(live, PW, PH, classes, 1, (13, 13), pp.kit(2))
    check(plan is not None and plan[1] == 0 and plan[0][0][0] == "step",
          f"a deferred gate under the hero is walked through, no strike "
          f"({plan and (plan[1], plan[0][:2])})")


def rune_obs(px, py, runes, lit):
    tiles = [WALL if x in (0, W - 1) or y in (0, H - 1) else FLOOR
             for y in range(H) for x in range(W)]
    for x, y, pitch in runes:
        tiles[y * W + x] = NOTE0 + pitch
    return {"x": px, "y": py, "tiles": tiles, "world_tiles": [],
            "world_width": 160, "world_height": 136, "class_id": 0,
            "room": 7, "world_screen": 0, "world_mode": 0,
            "puzzle": {"kind": pp.PUZZLE_RUNE, "locked": 1,
                       "runes": runes, "rune_lit": lit}}


def walk(obs_fn, steps=400, lag=0, guard=False):
    """Drive rune_beat on a 1 px/frame model; return the cells visited.
    ``lag`` frames of input delay make the hero overshoot as on the cart;
    ``guard`` passes each beat through rune_guard as the pilot does."""
    pp.reset()
    obs = obs_fn()
    visited = []
    queue = [0] * lag
    for f in range(steps):
        action = pp.puzzle_action(obs, f)
        if action is None:
            break
        if guard:
            action = rp.rune_guard(obs, action)
        queue.append(action)
        action = queue.pop(0)
        dx, dy = rp.pad_delta(action & 0x0F)
        if dx or dy:
            if rp.pose_open(obs, obs["x"] + dx, obs["y"] + dy):
                obs = {**obs, "x": obs["x"] + dx, "y": obs["y"] + dy}
        trigger = ((obs["x"] + 8) >> 3, (obs["y"] + 12) >> 3)
        if not visited or visited[-1] != trigger:
            visited.append(trigger)
        obs = obs_fn(obs, trigger, f)
    return visited


def rune_checks() -> None:
    # Three plates on the stage-1 spots; pitch order 1 at (5,8), 0 at
    # (10,5), 2 at (14,10). Rising runs (10,5) -> (5,8) -> (14,10).
    runes = [(5, 8, 1), (10, 5, 0), (14, 10, 2)]
    state = {"lit": 0, "wrong": 0}

    def make(obs=None, trigger=None, f=0, falling=False):
        if obs is None:
            state.update(lit=0, wrong=0, last=None)
            return rune_obs(2 * 8 - 2, 14 * 8 - 8, runes, 0)
        order = sorted(range(3), key=lambda i: runes[i][2], reverse=falling)
        lit = state["lit"]
        entered = trigger != state.get("last")
        state["last"] = trigger      # the cart's contact latch: once a visit
        for i, (x, y, _) in enumerate(runes):
            if entered and trigger == (x, y) and not lit >> i & 1:
                done = bin(lit).count("1")
                if order[done] == i:
                    lit |= 1 << i
                else:
                    state["wrong"] += 1
                    lit = 0
        state["lit"] = lit
        if lit == 0b111:
            obs["puzzle"] = {**obs["puzzle"], "locked": 0}
        obs["puzzle"] = {**obs["puzzle"], "rune_lit": lit}
        return obs

    walk(make)
    check(state["lit"] == 0b111 and state["wrong"] == 0,
          f"rising phrase: all plates lit, no wrong plate ({state})")

    def make_falling(obs=None, trigger=None, f=0):
        return make(obs, trigger, f, falling=True)

    visited = walk(make_falling, 800)
    check(state["lit"] == 0b111 and state["wrong"] == 1,
          f"falling phrase: one wrong opening plate teaches the way ({state})")
    check((10, 5) in visited, "the guess tried the lowest plate first")
    walk(make_falling, 1200, lag=2)
    check(state["lit"] == 0b111 and state["wrong"] == 1,
          f"falling phrase with 2 frames of input lag ({state})")

    # #1487: off the grid pose the route's start cell ((x + 2) >> 3) and the
    # cart's contact cell ((x + 8) >> 3) differ. The stage-2 rune court
    # (Picsean, seed 0x1) left the hero at x 108 with the low plate lit and
    # the dark top plate one column east: the route's Right was vetoed by
    # rune_guard every frame and the hero shuttled 2 px until the run ended
    # (a pillar block above made the guard's substitute flip Up/Down).
    near = [(3, 12, 2), (16, 12, 1), (4, 4, 0), (15, 4, 3)]
    nstate = {"lit": 0b100, "wrong": 0, "last": None, "frames": 0}

    def make_near(obs=None, trigger=None, f=0):
        if obs is None:
            nstate.update(lit=0b100, wrong=0, last=None, frames=0)
            obs = rune_obs(108, 24, near, 0b100)
            for x, y in ((12, 1), (13, 1), (12, 2), (13, 2)):
                obs["tiles"][y * W + x] = 21     # the court's pillar block
            return obs
        entered = trigger != nstate["last"]
        nstate["last"] = trigger
        lit = nstate["lit"]
        for i, (x, y, _) in enumerate(near):
            if entered and trigger == (x, y) and not lit >> i & 1:
                if i == 1 and lit == 0b100:
                    lit |= 1 << i
                else:
                    nstate["wrong"] += 1
        nstate["lit"], nstate["frames"] = lit, f
        if lit != 0b100:
            obs["puzzle"] = {**obs["puzzle"], "locked": 0}
        obs["puzzle"] = {**obs["puzzle"], "rune_lit": lit}
        return obs

    walk(make_near, 600, lag=2, guard=True)
    check(nstate["lit"] == 0b110 and nstate["wrong"] == 0,
          f"off the grid pose beside a dark plate the next plate is still "
          f"reached through rune_guard, no wrong plate ({nstate})")


def sun_checks() -> None:
    check([pp.vane_turns(a, s) for a, s in ((3, 3), (3, 0), (0, 2), (2, 1), (1, 3))]
          == [0, 1, 1, 1, 1], "vane_turns follows SL_NEXT_ANG one strike a step")
    check(pp.vane_turns(3, 1) == 3, "'|' to '\\' takes three strikes")
    tiles = [WALL if x in (0, W - 1) or y in (0, H - 1) else FLOOR
             for y in range(H) for x in range(W)]
    tiles[5 * W + 10] = pp.BGT_PILLAR          # the vane
    tiles[5 * W + 14] = pp.BGT_CRYSTAL         # the blocking crystal
    obs = {"x": 6 * 8 - 2, "y": 9 * 8 - 8, "tiles": tiles, "world_tiles": [],
           "world_width": 160, "world_height": 136, "class_id": 2,
           "room": 9, "world_screen": 0, "world_mode": 0,
           "puzzle": {"kind": pp.PUZZLE_SUN, "locked": 1,
                      "vanes": [(10, 5, 3, 0)], "sl_crystal": (14, 5)}}
    pp.reset()
    struck = None
    for f in range(400):
        action = pp.puzzle_action(obs, f)
        if action & rp.ACTION_A:
            heading = action & 0x0F
            k = pp.kit(2)
            struck = next((t for t in ((14, 5), (10, 5))
                           if pp.strike_hits(tiles, W, H, (obs["x"], obs["y"]),
                                             heading, t, k)), None)
            break
        dx, dy = rp.pad_delta(action & 0x0F)
        if rp.pose_open(obs, obs["x"] + dx, obs["y"] + dy):
            obs = {**obs, "x": obs["x"] + dx, "y": obs["y"] + dy}
    check(struck == (14, 5), f"the crystal is struck before the vane ({struck})")


def main() -> int:
    os.environ.setdefault("CARGO_TERM_QUIET", "true")
    prism_checks()
    rune_checks()
    sun_checks()
    if failures:
        print(f"[pilot-puzzles] FAIL {len(failures)}")
        return 1
    print("[pilot-puzzles] PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
