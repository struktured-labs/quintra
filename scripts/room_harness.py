#!/usr/bin/env python3
"""Fixed-room A/B harness for the mGBA balance pilot (#203).

A whole-run matrix judges a pilot change on trajectories that the change
itself reshuffles: one different input in room 1 means every later room is a
different fight, so three unrelated pilot changes all scored "68 rooms seen".
This harness pins the fights instead.

  capture  plays the pilot from boot and saves one native mGBA state at the
           first save-safe frame of every room it enters (per run x class).
  compare  resumes every saved room twice, once per pilot (A and B), with the
           same ROM, state and seed, and stops each replay when the hero leaves
           that room. Per-room outcomes are paired, so the only difference
           between the two replays is the pilot.

Outcomes come from the observation trace, so an A pilot taken from an older
git ref (which lacks STOP_ON_EXIT and simply plays on) is scored identically:
  exit    hero left the starting room alive (progress)
  death   HP reached 0 inside the room
  timeout neither within --frames
plus hits taken (HP drops), HP lost and frames to exit.

Example (pilot flag vs. the same pilot without it):
  scripts/room_harness.py capture --out tmp/room-harness/states
  scripts/room_harness.py compare --states tmp/room-harness/states \\
      --out tmp/room-harness/lane-aware --b-env QUINTRA_BOT_LANE_AWARE=1

See docs/balance/room-harness.md.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ROM = ROOT / "rom/working/quintra.gbc"
RUNNER = ROOT / "scripts/run_balance_bot.sh"
BOT = ROOT / "scripts/quintra_balance_bot.lua"
CHAMPIONS = ("wolfkin", "sauran", "corvin", "picsean", "vespine")
# The weekly Endurance seeds: run ids 1..3 for every class.
DEFAULT_RUNS = (1, 2, 3)
DEFAULT_CLASSES = (0, 1, 2, 3, 4)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def runner(env: dict[str, str], rom: Path, log: Path) -> int:
    """One run_balance_bot.sh invocation under xvfb, output to log."""
    full = dict(os.environ)
    full.update(env)
    full.setdefault("QUINTRA_BALANCE_SKIP_REPORT", "1")
    with log.open("w") as out:
        return subprocess.call(
            ["xvfb-run", "-a", "bash", str(RUNNER), str(rom)],
            env=full, stdout=out, stderr=subprocess.STDOUT)


def capture(args: argparse.Namespace) -> int:
    out = Path(args.out).resolve()
    if out.exists() and any(out.iterdir()):
        sys.exit(f"capture: {out} is not empty; pick a fresh directory")
    out.mkdir(parents=True, exist_ok=True)
    rom = Path(args.rom).resolve()
    report = out / "report.tsv"
    jobs = []
    for run in args.runs:
        for cls in args.classes:
            work = out / "work" / f"r{run}-c{cls}"
            work.mkdir(parents=True)
            jobs.append((run, cls, work))

    def one(job):
        run, cls, work = job
        rep = work / "report.tsv"
        rc = runner({
            "QUINTRA_BOT_ROOM_STATES": "1",
            "QUINTRA_BOT_ROOM_STATES_MAX": str(args.max_rooms),
            "QUINTRA_BOT_STATE_DIR": str(out),
            "QUINTRA_BOT_STATE_REPORT": str(rep),
            "QUINTRA_BALANCE_RUNS": str(run),
            "QUINTRA_BALANCE_CLASSES": str(cls),
            "QUINTRA_BALANCE_FRAMES": str(args.frames),
            "QUINTRA_BALANCE_OUT": str(work / "runs.csv"),
        }, rom, work / "log")
        return run, cls, rc, rep

    records = []
    with cf.ThreadPoolExecutor(args.jobs) as pool:
        for run, cls, rc, rep in pool.map(one, jobs):
            if rc != 0 or not rep.is_file():
                sys.exit(f"capture: run {run} class {cls} failed (rc={rc}); "
                         f"see {rep.parent / 'log'}")
            for line in rep.read_text().splitlines():
                if line == "DONE":
                    continue
                f = line.split("\t")
                state = out / f[0]
                if not state.is_file() or state.stat().st_size < 1024:
                    sys.exit(f"capture: missing/truncated state {state}")
                records.append({
                    "file": f[0], "run": run, "class": cls,
                    "champion": CHAMPIONS[cls], "frame": int(f[1]),
                    "room": int(f[3]), "stage": int(f[4]) + 1, "hp": int(f[5]),
                    "world_mode": int(f[6]), "world_screen": int(f[7]),
                    "sha256": sha256(state),
                })
    manifest = {
        "rom": str(rom), "rom_sha256": sha256(rom),
        "bot_sha256": sha256(BOT), "frames": args.frames,
        "max_rooms": args.max_rooms, "states": records,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(f"capture: {len(records)} room states in {out}")
    return 0


def parse_env(pairs: list[str]) -> dict[str, str]:
    env = {}
    for pair in pairs:
        key, sep, value = pair.partition("=")
        if not sep or not key:
            sys.exit(f"bad --env value {pair!r}; expected KEY=VALUE")
        env[key] = value
    return env


def bot_for(side: str, ref: str | None, path: str | None, out: Path) -> Path:
    if ref and path:
        sys.exit(f"--{side}-ref and --{side}-bot are exclusive")
    if path:
        return Path(path).resolve()
    if ref:
        dest = out / f"bot-{side}.lua"
        text = subprocess.check_output(
            ["git", "-C", str(ROOT), "show", f"{ref}:scripts/quintra_balance_bot.lua"])
        dest.write_bytes(text)
        return dest
    return BOT


def score_trace(path: Path, budget: int,
                end: tuple[int, int] | None = None) -> dict:
    """Outcome of one replay, from its observation trace (first room only)."""
    rows = []
    with path.open() as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            v = line.rstrip("\n").split(",")
            rows.append((int(v[0]), int(v[1]), int(v[2]), int(v[3]), int(v[6])))
    if not rows:
        return {"outcome": "error"}
    start_key = rows[0][1:4]
    hp0 = prev = rows[0][4]
    hits = lost = 0
    for frame, room, world, screen, hp in rows:
        if (room, world, screen) != start_key:
            return {"outcome": "death" if hp == 0 else "exit", "frames": frame,
                    "hits": hits, "hp_lost": lost, "hp_start": hp0}
        if hp < prev:
            hits += 1
            lost += prev - hp
        prev = hp
        if hp == 0:
            return {"outcome": "death", "frames": frame, "hits": hits,
                    "hp_lost": lost, "hp_start": hp0}
    # The pilot breaks out of its loop on death or (STOP_ON_EXIT) on leaving
    # the room before it writes that frame's trace row, so the trial's own
    # CSV row says how it ended: min_hp 0 is a death, an early end an exit.
    if end is not None:
        end_frame, min_hp = end
        if min_hp == 0:
            return {"outcome": "death", "frames": end_frame, "hits": hits + 1,
                    "hp_lost": lost + prev, "hp_start": hp0}
        if end_frame < budget:
            return {"outcome": "exit", "frames": end_frame, "hits": hits,
                    "hp_lost": lost, "hp_start": hp0}
    return {"outcome": "timeout", "frames": budget, "hits": hits,
            "hp_lost": lost, "hp_start": hp0}


def trial_end(runs_csv: Path) -> tuple[int, int] | None:
    """(frames, min_hp) from the pilot's one-row trial CSV, if written."""
    if not runs_csv.is_file():
        return None
    with runs_csv.open() as f:
        rows = list(csv.DictReader(f))
    if not rows:
        return None
    return int(rows[-1]["frames"]), int(rows[-1]["min_hp"])


RANK = {"exit": 2, "timeout": 1, "death": 0, "error": -1}


def better(a: dict, b: dict) -> int:
    """+1 if b beat a in this room, -1 if a beat b, 0 if tied."""
    ra, rb = RANK[a["outcome"]], RANK[b["outcome"]]
    if ra != rb:
        return 1 if rb > ra else -1
    if a.get("hp_lost", 0) != b.get("hp_lost", 0):
        return 1 if b["hp_lost"] < a["hp_lost"] else -1
    if a.get("frames", 0) != b.get("frames", 0):
        # A quicker exit is better; a death that comes later is better.
        quicker = b["frames"] < a["frames"]
        if a["outcome"] == "death":
            quicker = not quicker
        return 1 if quicker else -1
    return 0


def compare(args: argparse.Namespace) -> int:
    states = Path(args.states).resolve()
    manifest = json.loads((states / "manifest.json").read_text())
    rom = Path(args.rom).resolve() if args.rom else Path(manifest["rom"])
    if sha256(rom) != manifest["rom_sha256"]:
        sys.exit(f"compare: {rom} is not the ROM the states were captured "
                 "on; rebuild that commit or recapture")
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    sides = {
        "A": (bot_for("a", args.a_ref, args.a_bot, out), parse_env(args.a_env)),
        "B": (bot_for("b", args.b_ref, args.b_bot, out), parse_env(args.b_env)),
    }
    picked = [s for s in manifest["states"]
              if not args.classes or s["class"] in args.classes]
    if args.limit:
        picked = picked[: args.limit]
    jobs = [(s, side) for s in picked for side in sides]

    def one(job):
        s, side = job
        bot, extra = sides[side]
        work = out / side / s["file"].removesuffix(".ss0")
        work.mkdir(parents=True, exist_ok=True)
        env = {
            "QUINTRA_BALANCE_BOT_SCRIPT": str(bot),
            "QUINTRA_MGBA_STATE": str(states / s["file"]),
            "QUINTRA_BALANCE_RESUME_STATE": "1",
            "QUINTRA_BOT_STOP_ON_EXIT": "1",
            "QUINTRA_BALANCE_RUNS": str(s["run"]),
            "QUINTRA_BALANCE_CLASSES": str(s["class"]),
            "QUINTRA_BALANCE_FRAMES": str(args.frames),
            "QUINTRA_BALANCE_TRACE_DIR": str(work),
            "QUINTRA_BALANCE_OUT": str(work / "runs.csv"),
        }
        env.update(extra)
        rc = runner(env, rom, work / "log")
        traces = sorted(work.glob("run-*.obs.csv"))
        if rc != 0 or not traces:
            return s, side, {"outcome": "error"}
        return s, side, score_trace(traces[-1], args.frames,
                                    trial_end(work / "runs.csv"))

    results: dict[str, dict] = {}
    with cf.ThreadPoolExecutor(args.jobs) as pool:
        for s, side, res in pool.map(one, jobs):
            results.setdefault(s["file"], {"state": s})[side] = res

    rows, tally = [], {"B better": 0, "A better": 0, "tie": 0}
    totals = {side: {"exit": 0, "death": 0, "timeout": 0, "error": 0,
                     "hits": 0, "hp_lost": 0} for side in sides}
    for name in sorted(results):
        r = results[name]
        for side in sides:
            t = totals[side]
            t[r[side]["outcome"]] += 1
            t["hits"] += r[side].get("hits", 0)
            t["hp_lost"] += r[side].get("hp_lost", 0)
        verdict = better(r["A"], r["B"])
        tally["B better" if verdict > 0 else "A better" if verdict < 0 else "tie"] += 1
        rows.append((name, r))
    (out / "results.json").write_text(json.dumps(
        {"states": str(states), "frames": args.frames,
         "a": {"bot": str(sides["A"][0]), "env": sides["A"][1]},
         "b": {"bot": str(sides["B"][0]), "env": sides["B"][1]},
         "totals": totals, "paired": tally,
         "rooms": [r for _, r in rows]}, indent=1) + "\n")
    with (out / "rooms.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["state", "champion", "run", "room", "hp",
                    "a_outcome", "a_hits", "a_hp_lost", "a_frames",
                    "b_outcome", "b_hits", "b_hp_lost", "b_frames"])
        for name, r in rows:
            s = r["state"]
            w.writerow([name, s["champion"], s["run"], s["room"], s["hp"]]
                       + [r[x].get(k, "") for x in ("A", "B")
                          for k in ("outcome", "hits", "hp_lost", "frames")])
    print(f"rooms: {len(rows)}   budget {args.frames} frames")
    print(f"{'':4}{'exit':>6}{'death':>7}{'timeout':>9}{'error':>7}{'hits':>6}{'hp_lost':>9}")
    for side in sides:
        t = totals[side]
        print(f"{side:4}{t['exit']:>6}{t['death']:>7}{t['timeout']:>9}"
              f"{t['error']:>7}{t['hits']:>6}{t['hp_lost']:>9}")
    print("paired:", ", ".join(f"{k} {v}" for k, v in tally.items()))
    errors = totals["A"]["error"] + totals["B"]["error"]
    return 1 if errors else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("capture", help="save one state per room entered")
    c.add_argument("--out", required=True)
    c.add_argument("--rom", default=str(DEFAULT_ROM))
    c.add_argument("--runs", type=int, nargs="+", default=list(DEFAULT_RUNS))
    c.add_argument("--classes", type=int, nargs="+", default=list(DEFAULT_CLASSES))
    c.add_argument("--frames", type=int, default=30000,
                   help="frames per capture trial (default 30000)")
    c.add_argument("--max-rooms", type=int, default=12,
                   help="room states per trial (default 12)")
    c.add_argument("--jobs", type=int, default=4)
    c.set_defaults(func=capture)
    p = sub.add_parser("compare", help="replay every room under pilots A and B")
    p.add_argument("--states", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--rom", help="default: the ROM recorded at capture")
    p.add_argument("--frames", type=int, default=5400,
                   help="per-room budget (default 5400 = 90 s)")
    p.add_argument("--classes", type=int, nargs="+")
    p.add_argument("--limit", type=int, help="first N states only (smoke)")
    p.add_argument("--jobs", type=int, default=4)
    for side in ("a", "b"):
        p.add_argument(f"--{side}-ref", help="git ref whose pilot to use")
        p.add_argument(f"--{side}-bot", help="pilot script path")
        p.add_argument(f"--{side}-env", action="append", default=[],
                       metavar="KEY=VALUE")
    p.set_defaults(func=compare)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
