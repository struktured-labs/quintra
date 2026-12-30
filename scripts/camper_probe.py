#!/usr/bin/env python3
"""A boss camper (#1996): how much of a boss a hero takes who stands in one
spot, re-aims and fires, and steps off it only when a telegraph demands.

The camper, each frame, from a `make stage-states` boss checkpoint:
  * if the spot it stands on is in a telegraphed danger (hazard_score: boss
    parts, floor marks, Doom-Strike omens, the Sun Golem's grid, the Hydra's
    heads), it walks to the nearest spot within 56 px that is not, and stays
    there while the danger lasts;
  * else it walks back to its camp spot, and on it fires A (3 frames on, 3
    off), turns to face the boss with a 1-frame tap every 8 frames, and at
    full MP fires Spirit Convergence (A+B), the hero's best attack.
It never dodges a plain bullet: a camper tanks them.

Scored per fight: the share of the boss's HP it took (every fall of the
boss's HP counts, also across a phase refill), the fight's end (cleared,
died, timeout), and the share of the time it stood on its camp spot.

  PYTHONPATH=scripts/quintra_sitecustomize:scripts uv run --with pyboy==2.7.0 \\
      python scripts/camper_probe.py --state-dir tmp/ss-typ --stages 7 8 --jobs 3
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

CHAMPIONS = ("wolfkin", "sauran", "corvin", "picsean", "vespine")
UP, RIGHT, DOWN, LEFT, A, B = 0x01, 0x02, 0x04, 0x08, 0x10, 0x20
CAMP_R = 3                     # px: on the spot
SPOTS = 8                      # camp spots round the boss
SPOT_DIST = 56                 # px from the boss's start


RING = None                    # the camp lob's ring this frame (#1996), or None


def danger(obs, px, py):
    """hazard_score, plus the camp lob's ring: the 14 px strike round its middle,
    for the hero's box (centre x + 8, y + 12)."""
    from run_pyboy_checkpoints import hazard_score
    n = hazard_score(obs, px, py)
    if RING and abs(px + 8 - RING[0]) < 15 and abs(py + 12 - RING[1]) < 15:
        n += 1
    return n


def toward(x, y, tx, ty, dead=1):
    keys = 0
    if tx > x + dead:
        keys |= RIGHT
    elif tx < x - dead:
        keys |= LEFT
    if ty > y + dead:
        keys |= DOWN
    elif ty < y - dead:
        keys |= UP
    return keys


def route(obs, x, y, goal):
    """Poses on an 8 px grid from (x, y): to the camp spot `goal`, or with no
    goal to the nearest pose clear of hazards with 4 px to spare. Floor the
    pilot calls walkable, every pose but the first clear of hazards (going to
    the camp spot); first steps by breadth, so the shortest."""
    from collections import deque

    def clear(px, py):
        return danger(obs, px, py) == 0

    def safe(px, py):
        return all(clear(px + dx, py + dy) for dx, dy in ((0, 0), (4, 0), (-4, 0), (0, 4), (0, -4)))

    seen = {(x, y): None}
    q = deque([(x, y)])
    end = None
    while q and len(seen) < 700:
        p = q.popleft()
        if p != (x, y) and (abs(p[0] - goal[0]) <= 4 and abs(p[1] - goal[1]) <= 4 if goal else safe(*p)):
            end = p
            break
        for dx, dy in ((8, 0), (-8, 0), (0, 8), (0, -8), (8, 8), (8, -8), (-8, 8), (-8, -8)):
            n = (p[0] + dx, p[1] + dy)
            if n in seen or not (4 <= n[0] <= 212 and 8 <= n[1] <= 124) or not open_floor(obs, *n):
                continue
            if goal and not clear(*n):
                continue
            seen[n] = p
            q.append(n)
    if end is None:
        return []
    out = []
    while end != (x, y):
        out.append(end)
        end = seen[end]
    out.reverse()
    if goal:
        out.append(goal)
    return out


def open_floor(obs, px, py):
    """The hero's feet cell is floor the pilot's map calls walkable."""
    from run_pyboy_checkpoints import WALKABLE, HAZARD_FLOOR, observation_grid
    tiles, w, h = observation_grid(obs)
    for fx, fy in ((px + 4, py + 9), (px + 11, py + 9), (px + 4, py + 15), (px + 11, py + 15)):
        cx, cy = fx // 8, fy // 8
        if not (0 <= cx < w and 0 <= cy < h) or tiles[cy * w + cx] not in WALKABLE - HAZARD_FLOOR:
            return False
    return True


def face(x, y, bx, by):
    dx, dy = bx - x, by - y
    if abs(dx) >= abs(dy):
        return RIGHT if dx > 0 else LEFT
    return DOWN if dy > 0 else UP


def boss_of(obs):
    g = [h for h in obs["hostiles"] if h["giant"]]
    return g[0] if g else None


def run(task):
    global RING
    from quintra_pyboy_env import QuintraPyBoyEnv
    from run_pyboy_checkpoints import hazard_score
    env = QuintraPyBoyEnv(Path(task["rom"]))
    try:
        obs = env.load_state(task["state"])
        for _ in range(task["idle"]):
            obs, _, _, _ = env.step(0, 1)
        boss = boss_of(obs)
        if not boss:
            return dict(task, outcome="no-boss")
        bx0, by0 = boss["x"] + 8, boss["y"] + 8
        # Camp spots: floor clear at the start, 48 px or more from the boss's
        # middle, one per eighth of the circle round it, the nearest SPOT_DIST.
        ang = 2 * math.pi * task["spot"] / SPOTS
        best = None
        for px in range(8, 209, 8):
            for py in range(12, 121, 8):
                ddx, ddy = px + 8 - bx0, py + 12 - by0
                d = math.hypot(ddx, ddy)
                off = abs((math.atan2(ddy, ddx) - ang + math.pi) % (2 * math.pi) - math.pi)
                if d < 48 or off > math.pi / SPOTS or hazard_score(obs, px, py) or not open_floor(obs, px, py):
                    continue
                if best is None or abs(d - SPOT_DIST) < best[0]:
                    best = (abs(d - SPOT_DIST), px, py)
        if best is None:
            return dict(task, outcome="no-spot")
        cx, cy = best[1], best[2]
        start_hp = boss["hp"]
        last_boss, removed = start_hp, 0
        before = obs["bosses"]
        hp0 = last_hp = obs["hp"]
        taken = frame = on_spot = dodging = reached = 0
        outcome = "timeout"
        path, plan_at = [], -99
        mem = env.pb.memory
        import re
        noi = dict(re.findall(r"DEF (\S+) 0x([0-9A-Fa-f]+)", Path(task["rom"]).with_suffix(".noi").read_text()))
        lob_at = int(noi["_miniboss_lob_t"], 16) if "_miniboss_lob_t" in noi else None
        if lob_at:
            assert int(noi["_miniboss_lob_x"], 16) == lob_at + 1 and int(noi["_miniboss_lob_y"], 16) == lob_at + 2
        rings = last_lob = 0
        while frame < task["frames"]:
            x, y = obs["x"], obs["y"]
            boss = boss_of(obs)
            keys = 0
            lob = mem[lob_at] if lob_at else 0
            RING = (mem[lob_at + 1], mem[lob_at + 2]) if lob and not task.get("ignore_rings") else None
            if lob and not last_lob:
                rings += 1
            last_lob = lob
            in_danger = danger(obs, x, y) > 0
            home = abs(x - cx) <= CAMP_R and abs(y - cy) <= CAMP_R
            if in_danger:
                dodging += 1
            if in_danger or not home:
                if frame - plan_at >= 8 or not path or (path and danger(obs, *path[-1]) > 0):
                    path = route(obs, x, y, None if in_danger else (cx, cy))
                    plan_at = frame
                while path and abs(path[0][0] - x) <= 1 and abs(path[0][1] - y) <= 1:
                    path.pop(0)
                if path:
                    keys = toward(x, y, *path[0], dead=0)
            else:
                path = []
                reached = 1
                on_spot += 1
            if not keys:
                # On the spot, or waiting for the way back to clear: aim and fire.
                if boss and frame % 8 == 0:
                    keys |= face(x + 8, y + 12, boss["x"] + 8, boss["y"] + 8)
                if obs["mp"] >= obs["mp_max"] > 0 and obs["active_charge"] == 0 and frame % 6 == 0:
                    keys |= A | B
                elif frame % 6 < 3:
                    keys |= A
            if task.get("trace") and frame % 20 == 0:
                print(f"f{frame} at {x},{y} camp {cx},{cy} keys {keys:02x} hz {danger(obs, x, y)} "
                      f"path {path[:1]} boss {boss and (boss['x'], boss['y'], boss['hp'])} hp {obs['hp']}", flush=True)
            obs, _, terminal, _ = env.step(keys, 1)
            frame += 1
            if obs["hp"] < last_hp:
                taken += last_hp - obs["hp"]
            last_hp = obs["hp"]
            b = boss_of(obs)
            if b:
                if b["hp"] < last_boss:
                    removed += last_boss - b["hp"]
                last_boss = b["hp"]
            if obs["bosses"] > before:
                removed += last_boss
                outcome = "cleared"
                break
            if obs["hp"] == 0 or terminal:
                outcome = "died"
                break
        return dict(task, outcome=outcome, frames=frame, boss_start=start_hp,
                    removed=removed, removed_pct=round(100 * removed / max(1, start_hp), 1),
                    hp_start=hp0, hp_max=obs["hp_max"], taken=taken,
                    still_pct=round(100 * on_spot / max(1, frame), 1),
                    dodge_pct=round(100 * dodging / max(1, frame), 1), reached=reached,
                    camp=f"{cx},{cy}", rings=rings)
    finally:
        env.close() if hasattr(env, "close") else None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rom", type=Path, default=ROOT / "rom/working/quintra.gbc")
    ap.add_argument("--state-dir", type=Path, default=ROOT / "tmp/stage-states")
    ap.add_argument("--stages", type=int, nargs="+", default=[7, 8])
    ap.add_argument("--heroes", nargs="+", default=list(CHAMPIONS), choices=CHAMPIONS)
    ap.add_argument("--spots", type=int, nargs="+", default=list(range(SPOTS)))
    ap.add_argument("--difficulty", choices=("normal", "easy"), default="normal")
    ap.add_argument("--frames", type=int, default=10800)
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--trace", action="store_true")
    ap.add_argument("--ignore-rings", action="store_true", help="a camper who stays put under the lob")
    ap.add_argument("--out", type=Path, default=ROOT / "tmp/camper.csv")
    a = ap.parse_args()
    manifest = json.loads((a.state_dir / "manifest.json").read_text())
    states = {(r["stage"], r["champion"]): a.state_dir / Path(r["file"]).name
              for r in manifest["states"] if r.get("checkpoint") == "boss"
              and r.get("difficulty", "normal") == a.difficulty}
    tasks = [dict(rom=str(a.rom), state=str(states[s, h]), stage=s, hero=h, spot=k,
                  idle=7 * k % 23, frames=a.frames, trace=a.trace, ignore_rings=a.ignore_rings)
             for s in a.stages for h in a.heroes for k in a.spots if (s, h) in states]
    a.out.parent.mkdir(parents=True, exist_ok=True)
    keys = ["stage", "hero", "spot", "camp", "outcome", "frames", "boss_start", "removed",
            "removed_pct", "hp_start", "hp_max", "taken", "still_pct", "dodge_pct", "reached", "rings"]
    rows = []
    with ProcessPoolExecutor(a.jobs) as ex, a.out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        for r in ex.map(run, tasks):
            w.writerow(r)
            f.flush()
            rows.append(r)
            print(f"stage {r['stage']} {r['hero']:8} spot {r['spot']}: {r.get('outcome')} "
                  f"removed {r.get('removed_pct')}% in {r.get('frames', 0) / 60:.0f}s, "
                  f"still {r.get('still_pct')}%, took {r.get('taken')}/{r.get('hp_max')}", flush=True)
    for s in a.stages:
        got = [r for r in rows if r["stage"] == s and r.get("reached")]
        if got:
            best = max(got, key=lambda r: r["removed_pct"])
            print(f"stage {s}: best camp {best['removed_pct']}% ({best['hero']}, spot {best['spot']}, "
                  f"{best['outcome']}); median {sorted(r['removed_pct'] for r in got)[len(got) // 2]}%; "
                  f"cleared {sum(r['outcome'] == 'cleared' for r in got)}/{len(got)}")


if __name__ == "__main__":
    main()
