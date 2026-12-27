#!/usr/bin/env python3
"""The pilot's Trial puzzle planner (pilot_puzzles.py, #1061 / #1068). No ROM.

Prism Toggle, against the Rust reference (quintra-procgen prism-dump):
  * every template x mirror (22 chambers) is laid out and wired the same by
    the reference and by this test's reading of prism_layout.c;
  * from the reference's ring start, prism_plan reaches the gold seal for
    every chamber with every hero's own strike (kit: shots from px+6, eight
    headings, stopped by walls; Wolfkin's claw through walls), and a replay
    of the plan on the model is legal step by step;
  * every plan needs the reference's fewest strikes and its return trips
    (Stages 1; 2-3; 4-6; 7-9: 0; 1; 1; 2), diagonal shots included;
  * from round every switch, the one Sauran's plan strikes next is the one
    their three-way fan throws first (#1881).
Rune Sequence: the next plate follows the pitch order, other unlit plates
  are never crossed, and a dark opening plate flips the guessed direction.
Sun Lattice: strike counts follow SL_NEXT_ANG; the crystal goes first.

  python3 scripts/test_pilot_puzzles.py
"""
from __future__ import annotations

import os
import random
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


def templates() -> list[dict]:
    """Every chamber: tier, rows, gate_sw (switches per gate), gate_up."""
    src = (ROOT / "src/game/prism_layout.c").read_text()
    body = src[src.index("PRISM-TEMPLATES-BEGIN"):src.index("PRISM-TEMPLATES-END")]
    out: list = []
    for line in body.splitlines():
        line = line.strip()
        tier = re.match(r"/\* tier (\d+)", line)
        if tier:
            out.append({"tier": int(tier.group(1)), "rows": []})
        elif line.startswith('"'):
            out[-1]["rows"].append(line.split('"')[1])

    def table(name):
        text = body[body.index(name + "["):]
        text = text[text.index("= {"):text.index("};")]
        return [int(v, 16) for v in re.findall(r"0x[0-9A-Fa-f]+", text)]
    wiring, up = table("prism_gate_sw"), table("prism_gate_up")
    for n, t in enumerate(out):
        t["gate_sw"], t["gate_up"] = wiring[n * 5:n * 5 + 5], up[n]
        t["flips"] = [sum(1 << g for g, sw in enumerate(t["gate_sw"]) if sw >> i & 1)
                      for i in range(3)]
    return out


def court(rows: list[str], mirror: bool):
    """(tiles, prism_class rows, legend rows) as the cart prepares them."""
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
            elif ch in "123":
                tiles[ty * PW + tx] = pp.BGT_CRYSTAL
                classes[y][x] = pp.KIND_ORB | (int(ch) - 1) << 2 | 4 << 5
            elif ch == "G":
                classes[y][x] = pp.KIND_GOAL | 3 << 5
            elif ch in "abcde":
                classes[y][x] = pp.KIND_GATE | (ord(ch) - 97) << 2 | 4 << 5
            legend[ty][tx] = ch
    return tiles, classes, ["".join(r) for r in legend]


def prism_dump(seed: int, bosses: int):
    """The reference's header fields, its 31 rows and its burrows."""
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
    return ([int(v) for v in lines[0].split()], lines[1:1 + PH],
            [tuple(map(int, line.split())) for line in lines[1 + PH:]])


def replay(tiles, classes, raised, start, edges, k, flips) -> tuple[bool, str, str]:
    """Walk the plan on the model; every move must be one the cart allows.
    Returns (legal, why not, the switches struck in order)."""
    gates, switches, goals, r, _ = pp.prism_parts(classes, raised, flips)
    cell, struck = start, ""
    for kind, arg in edges:
        field = pp.prism_tiles(tiles, PW, gates, r)
        if kind == "strike":
            heading, pose, orb = arg
            gx, gy = cell[0] * 8 - 2, cell[1] * 8 - 8
            if (pose[0] != gx and pose[1] != gy) or max(abs(pose[0] - gx), abs(pose[1] - gy)) > pp.ADJUST:
                return False, f"stance {pose} is not a slide from cell {cell}", struck
            lo_x, hi_x = sorted((gx, pose[0]))
            lo_y, hi_y = sorted((gy, pose[1]))
            if not all(pp.grid_pose_open(field, PW, PH, x, y)
                       for x in range(lo_x, hi_x + 1) for y in range(lo_y, hi_y + 1)):
                return False, f"stance {pose} is not open from cell {cell}", struck
            if not pp.strike_hits(field, PW, PH, pose, heading, orb, k):
                return False, f"no strike from {pose} heading {heading:#x}", struck
            struck += str(switches[orb] + 1)
            r ^= flips[switches[orb]]
            if not rp.cell_open(pp.prism_tiles(tiles, PW, gates, r), PW, PH, *cell):
                return False, f"the strike from {cell} raises a gate under the hero", struck
            continue
        if abs(arg[0] - cell[0]) + abs(arg[1] - cell[1]) != 1:
            return False, f"step {cell}->{arg} is not one cell", struck
        if not rp.cell_open(field, PW, PH, *arg):
            return False, f"step {cell}->{arg} into a raised gate", struck
        cell = arg
    if cell not in goals:
        return False, f"ends at {cell}, not on the seal", struck
    return True, "", struck


def returns(struck: str) -> int:
    """Return trips: strikes on a switch struck before, coming from another."""
    return sum(1 for i, c in enumerate(struck)
               if i and c in struck[:i] and struck[i - 1] != c)


def first_struck(field, pose, heading, switches, class_id):
    """(switch, px flown) a press at ``pose`` throws first, of every shot it
    fires, px by px: Sauran's fan is three (projectile_tail_fan), a diagonal one
    living 8 ticks of 4 px, a straight one 12."""
    compass = ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1))
    at = compass.index(pp._unit(heading))
    lanes = [compass[(at + turn) % 8] for turn in ((0, 1, -1) if class_id == 1 else (0,))]
    live = {n: d for n, d in enumerate(lanes)}
    for px in range(1, 97):
        for n, (dx, dy) in list(live.items()):
            x, y = (pose[0] + 6 + dx * px) >> 3, (pose[1] + 6 + dy * px) >> 3
            if (x, y) in switches:
                return switches[(x, y)], px
            if (field[y * PW + x] not in rp.WALKABLE
                    or class_id == 1 and px >= (33 if dx and dy else 49)):
                del live[n]
    return None, 0


def fan_checks(tpls) -> None:
    """#1881: from wherever Sauran stands, the switch the plan strikes next is
    the one the fan throws first."""
    checked = wrong = 0
    for t in tpls:
        for mirror in (False, True):
            tiles, classes, _ = court(t["rows"], mirror)
            raised, flips = t["gate_up"], t["flips"]
            gates, switches = pp.prism_parts(classes, raised, flips)[:2]
            field = pp.prism_tiles(tiles, PW, gates, raised)
            near = sorted({(x + dx, y + dy) for x, y in switches
                           for dx in range(-6, 7) for dy in range(-6, 7)
                           if rp.cell_open(field, PW, PH, x + dx, y + dy)})
            k = pp.prism_kit(1)
            for start in random.Random(1881).sample(near, 6):
                plan = pp.prism_plan(field, PW, PH, classes, raised, start, k, flips=flips)
                hit = next((arg for kind, arg in (plan or ((), 0))[0]
                            if kind == "strike"), None)
                if hit is None:
                    continue
                checked += 1
                heading, pose, orb = hit
                wrong += first_struck(field, pose, heading, switches, 1)[0] != switches[orb]
    check(checked > 60 and not wrong,
          f"Sauran, {checked} first strikes from round the switches: {wrong} throw another "
          f"switch, or none")

    # Two switches in an open court, every stance and heading that reaches the
    # first: the shot is held exactly when another lands first or may tie.
    tiles = [WALL if x in (0, PW - 1) or y in (0, PH - 1) else FLOOR
             for y in range(PH) for x in range(PW)]
    held = missed = needless = ties = 0
    k = pp.prism_kit(1)
    for other in ((15, 18), (18, 15), (12, 12), (15, 20)):
        switches = {(x + dx, y + dy): n for n, (x, y) in enumerate(((15, 15), other))
                    for dx in (0, 1) for dy in (0, 1)}
        field = [pp.BGT_CRYSTAL if (i % PW, i // PW) in switches else t
                 for i, t in enumerate(tiles)]
        for x in range(70, 170, 3):
            for y in range(70, 170, 3):
                for heading in k["headings"]:
                    if not pp.strike_hits(field, PW, PH, (x, y), heading, (15, 15), k):
                        continue
                    hold = pp.fan_strikes_first(field, PW, PH, (x, y), heading, (15, 15),
                                                switches, k)
                    got, at = first_struck(field, (x, y), heading, switches, 1)
                    held += hold
                    missed += got != 0 and not hold
                    if hold and got == 0:     # only for a tie: a tick's flight
                        late, then = first_struck(
                            field, (x, y), heading,
                            {c: n for c, n in switches.items() if n}, 1)
                        ties += 1
                        needless += late is not None and then - at > pp.FAN_TIE
    check(held - ties > 20 and not missed and not needless,
          f"beside a second switch: {held} shots held ({ties} for a tie), "
          f"{missed} wrong ones let go, {needless} held for nothing")

    # Another shot than the plan knows (a MATES orb) threw the wrong switch:
    # that stance is dropped for the state it was planned in.
    switches, flips = {(9, 9): 0, (5, 5): 1}, (1, 2, 4)
    for raised, dropped in ((0b011, True), (0b000, False), (0b001, False)):
        pp._state.clear()
        pp._state["commit"] = {"signature": ("prism", 0b001), "cell": (4, 4),
                               "target": (9, 9), "pressed": 10}
        pp.note_wrong_switch(raised, flips, switches)
        check(((("prism", 1), (4, 4)) in pp._state.get("failed", ())) == dropped,
              f"gates 001 -> {raised:03b} after a strike at switch 1: stance "
              f"{'dropped' if dropped else 'kept'}")
    pp._state.clear()


def prism_checks() -> None:
    tpls = templates()
    check(len(tpls) == 11, f"prism_layout.c has 11 chambers ({len(tpls)})")
    tier_bosses = {0: 0, 1: 1, 2: 3, 3: 6}
    seen = 0
    for idx, t in enumerate(tpls):
        same_tier = [i for i, o in enumerate(tpls) if o["tier"] == t["tier"]]
        pick = same_tier.index(idx)
        for mirror in (False, True):
            seed = (pick << 8) | (0x10 if mirror else 0)
            tiles, classes, legend = court(t["rows"], mirror)
            label = f"tpl {idx} mirror {int(mirror)}"
            ref = prism_dump(seed, tier_bosses[t["tier"]])
            check(ref is not None, f"{label}: prism-dump ran")
            if ref is None:
                continue
            head, r_rows, r_burrows = ref
            r_strikes, r_seq = head[3], str(head[9])
            check(head[:3] == [idx, int(mirror), 0] and r_rows == legend
                  and head[5:9] == [t["gate_up"], *t["flips"]],
                  f"{label}: layout and wiring equal prism-dump")
            for x, y in r_burrows:          # solid while the room is locked
                tiles[y * PW + x] = WALL
            raised, flips = t["gate_up"], t["flips"]
            gates = pp.prism_parts(classes, raised, flips)[0]
            start = (1, 2)    # the reference's ring start, body at (1, 1)
            row = []
            for class_id, hero in enumerate(HEROES):
                k = pp.prism_kit(class_id)
                live = pp.prism_tiles(tiles, PW, gates, raised)  # as the cart paints it
                plan = pp.prism_plan(live, PW, PH, classes, raised, start, k,
                                     flips=flips)
                if plan is None:
                    check(False, f"{label} {hero}: plan reaches the seal")
                    continue
                edges, strikes = plan
                ok, why, struck = replay(tiles, classes, raised, start, edges, k, flips)
                check(ok, f"{label} {hero}: plan replays legally {why}")
                check(strikes == r_strikes and returns(struck) == head[4],
                      f"{label} {hero}: {struck} is as long and as winding as "
                      f"the reference's {r_seq}")
                row.append(struck)
            print(f"     {label}: reference {r_seq}, heroes {row}")
            seen += 1
    check(seen == 22, f"all 22 chambers checked ({seen})")
    fan_checks(tpls)

    # While the cart builds the room prism_class holds template letters.
    half = [[ord(".")] * pp.PRISM_W] + classes[1:]
    check(pp.prism_beat({"x": 6, "y": 8, "class_id": 0, "tiles": tiles,
                         "world_tiles": tiles, "world_width": 248, "world_height": 248},
                        {"prism_class": half, "prism_raised": 0,
                         "prism_flips": [1, 2, 4]}, 0) == 0,
          "a half-built chamber is waited out")

    # The recordings from before #1728 had two colours and one switch kind.
    # Stage 2 room 30: the hero stood in a gate while its own strike raised
    # it. The cart leaves that tile open until the hero steps off, so the
    # plan must walk on; painting it raised walled the hero in and struck
    # straight back, forever.
    old = """############
a....#.....#
a....#.....#
#....#.....#
#....b..GG.#
o....b..GG.#
#....#.....#
#....#.....#
#....#.....#
#....#.....#
############""".splitlines()
    classes = [[{"a": 1, "b": 2, "o": 3, "G": 4}.get(old[y // 2][x // 2], 0)
                for x in range(pp.PRISM_W)] for y in range(pp.PRISM_H)]
    tiles = [WALL if x in (0, PW - 1) or y in (0, PH - 1) else FLOOR
             for y in range(PH) for x in range(PW)]
    for y in range(pp.PRISM_H):
        for x in range(pp.PRISM_W):
            ch = old[y // 2][x // 2]
            if ch in "#o":
                tiles[(pp.PRISM_Y0 + y) * PW + pp.PRISM_X0 + x] = (
                    WALL if ch == "#" else pp.BGT_CRYSTAL)
    gates, _, _, mask, _ = pp.prism_parts(classes, 1)
    live = pp.prism_tiles(tiles, PW, gates, mask)
    for y in (12, 13):
        for x in (13, 14):
            live[y * PW + x] = pp.BGT_FLOOR2
    plan = pp.prism_plan(live, PW, PH, classes, 1, (13, 13), pp.prism_kit(2))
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

    # #1688: a wrong opener pressed in a fight teaches the way too. Stage-6
    # room 118 (Vespine, seed 0x2): the fight had the pad, so the solver
    # never learned, both openers stayed "safe" and the fight crossed the
    # same dark plate five times in 121 frames, half a heart each.
    low, high = (10, 5), (14, 10)
    beast = {"kind": 1, "slot": 3, "x": 88, "y": 40, "hp": 5, "giant": False}
    for falling, wrong, right in ((True, low, high), (False, high, low)):
        way = "falling" if falling else "rising"
        for name, frames, hurt in (("a stand", 10, 0), ("a walk across", 5, 0),
                                   ("a dash across", 1, 1)):
            pp.reset()
            obs = {**rune_obs(wrong[0] * 8 - 24, wrong[1] * 8 - 8, runes, 0), "hp": 10}
            obs["hostiles"] = [{**beast, "x": obs["x"] + 10, "y": obs["y"]}]
            solver = pp.puzzle_action(obs, 0)
            free = pp.rune_trap_cells(obs)
            for f in range(1, frames + 1):
                on = {**obs, "x": wrong[0] * 8 - 2, "hp": 10 - hurt}
                pp.puzzle_action(on, f)
            off = {**obs, "x": wrong[0] * 8 + 14, "hp": 10 - hurt}
            pp.puzzle_action(off, frames + 1)
            traps = pp.rune_trap_cells(off)
            check(solver is None and wrong not in free and right not in free
                  and wrong in traps and right not in traps,
                  f"{way} phrase, {name} the wrong opener in a fight: it is a trap from then on")
        # The beast is gone: the solver opens on the right plate at once.
        state.update(lit=0, wrong=0, last=None)
        obs = {**off, "hostiles": []}
        for f in range(20, 820):
            action = rp.rune_guard(obs, pp.puzzle_action(obs, f) or 0)
            dx, dy = rp.pad_delta(action & 0x0F)
            if rp.pose_open(obs, obs["x"] + dx, obs["y"] + dy):
                obs = {**obs, "x": obs["x"] + dx, "y": obs["y"] + dy}
            obs = make(obs, ((obs["x"] + 8) >> 3, (obs["y"] + 12) >> 3), f, falling)
            if not obs["puzzle"]["locked"]:
                break
        check(state["lit"] == 0b111 and state["wrong"] == 0,
              f"{way} phrase: the solver then makes no wrong press ({state})")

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


def rune_dash_checks() -> None:
    """#1688: two quick route taps are a dodge-dash; one that would cross a
    dark plate is dropped (Corvin, room 118: 17 px below the plate, past
    rune_guard's 4 px)."""
    runes = [(16, 4, 1), (3, 4, 2), (15, 12, 3), (4, 12, 4), (9, 8, 0)]
    saved = rp._pilot_action
    try:
        for what, lit, want in (("a dark plate", 0b01100, 0), ("a lit plate", 0b11100, rp.ACTION_UP)):
            rp.reset_pilot()
            pp.reset()
            obs = {**rune_obs(68, 77, runes, lit), "hostiles": [], "projectiles": [], "hazards": [],
                   "pickups": [], "screen": rp.SCREEN_ROOM, "hp": 5, "hp_max": 10, "mp": 0,
                   "iframes": 0}
            beats = [rp.ACTION_UP, 0, rp.ACTION_UP]
            rp._pilot_action = lambda _obs, elapsed: beats[elapsed - 1]
            got = [rp.controller_action({**obs, "loop_counter": 100 + 3 * f}, f) & 0x0F
                   for f in (1, 2, 3)]
            check(got == [rp.ACTION_UP, 0, want], f"a second tap toward {what} within the dash window ({got})")
    finally:
        rp._pilot_action = saved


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
            k = pp.prism_kit(2)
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
    rune_dash_checks()
    sun_checks()
    if failures:
        print(f"[pilot-puzzles] FAIL {len(failures)}")
        return 1
    print("[pilot-puzzles] PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
