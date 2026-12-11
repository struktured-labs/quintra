#!/usr/bin/env python3
"""Headless balance pass for the Fold Star (#263 slice 8).

One Fold Star is planted in a fresh run's first room, with the run's stage
byte set so the cartridge assigns the depth it uses on that stage (N=1 on
stages 1-2, N=2 on 3-5, N=3 on 6-9; Normal). The maintained PyBoy pilot
(run_pyboy_checkpoints.controller_action) fights it through the same human
filter as balance_arena.py (bot, skilled, average, nonexpert).

Each hit on the hero is attributed exactly:
  body / shot  status_hostile_damage_taken(idx) (balance_rooms hook, #710);
  bloom / laser HP dropped with no such call while a live star had its
                bloom (ai_data[5] bit 6) or laser (bit 5) out. Both follow
                the Leybeam rule and never take the last half-heart.

The star's BG cells reach the pilot as obs["hazards"] (the env's opt-in
report_fold_cells); --blind leaves them off, as every other balance run
does, to measure what seeing them buys.

Output: one CSV row per fight in --out, and a summary per (skill, N).
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from balance_arena import CHAMPIONS, SKILLS, HumanFilter, noi_symbols  # noqa: E402

STAGE_FOR_N = {1: 0, 2: 2, 3: 5}       # run_state stage index per depth
FOLD_STAR, ENT = 11, 28
FIELDS = ("skill", "n", "hero", "seed", "blind", "outcome", "frames", "kill_frame",
          "hp_start", "hp_end", "hp_min", "dmg_body", "dmg_shot", "dmg_bloom",
          "dmg_laser", "dmg_other", "blooms", "lasers", "fold_frames")


def run_fight(task: dict) -> dict:
    from balance_rooms import hook_hit_sources
    from loop_sync import LoopSync
    from quintra_pyboy_env import QuintraPyBoyEnv
    from run_pyboy_checkpoints import controller_action
    import test_fold_star_depth as D

    rom = Path(task["rom"])
    syms = noi_symbols(rom)
    env = QuintraPyBoyEnv(rom)
    try:
        env.report_fold_cells = not task["blind"]
        obs = env.reset(task["cls"])
        pb, mem = env.pb, env.pb.memory
        en, rs = env.addrs["_entities"], env.addrs["_run_state"]
        hx, hy = obs["x"], obs["y"]
        # 40 px to the side the room has more of, level with the hero.
        sx = hx + 40 if hx < 96 else hx - 40

        def plant(p):
            for i in range(32 * ENT):
                p.memory[en + i] = 0
            p.memory[rs + D.RS_BOSSES] = STAGE_FOR_N[task["n"]]
            p.memory[rs + D.RS_DIFFICULTY] = 0
            D.plant_star(p, 0, sx, hy, clock=1 + task["seed"] * 7 % 40, state=0)

        # At a game-loop boundary, or a resumed update can overwrite it (#760).
        LoopSync(pb, rom.with_suffix(".noi").read_text()).read(plant)
        seen = hook_hit_sources(pb, syms, en)
        human = HumanFilter(task["skill"], task["seed"], task["cls"])
        row = dict(skill=task["skill"], n=task["n"], hero=CHAMPIONS[task["cls"]],
                   seed=task["seed"], blind=int(task["blind"]), kill_frame="")
        dmg = defaultdict(int)
        obs, _, _, _ = env.step(0, 1)
        assert any(e["kind"] == FOLD_STAR for e in obs["hostiles"]), "the star did not take"
        hp_start = last_hp = hp_min = obs["hp"]
        blooms = lasers = fold_frames = 0
        was = 0
        outcome, frame = "timeout", 0
        # A person needs the profile's reaction time to notice a cell that
        # just appeared too, not only a shot: a cell is hidden from the pilot
        # until it has shown fold art for `reaction` frames.
        react = human.p["reaction"] if human.p else 0
        cell_born: dict[tuple[int, int], int] = {}
        while frame < task["frames"]:
            hidden = human.scan(mem, en, frame)
            live = {(h["x0"], h["y0"]) for h in obs.get("hazards", ()) if h["kind"] == "fold"}
            cell_born = {c: cell_born.get(c, frame) for c in live}
            view = obs
            if hidden or (react and live):
                view = dict(obs)
                view["projectiles"] = [s for s in obs["projectiles"]
                                       if (s["x"], s["y"]) not in hidden]
                view["hazards"] = [h for h in obs.get("hazards", ())
                                   if h["kind"] != "fold"
                                   or frame - cell_born[(h["x0"], h["y0"])] >= react]
            threatened = bool(view["projectiles"]) or bool(view.get("hazards")) or any(
                max(abs(e["x"] - obs["x"]), abs(e["y"] - obs["y"])) <= 40
                for e in obs["hostiles"])
            seen.clear()
            action = human.apply(controller_action(view, frame), threatened)
            obs, _, terminal, _ = env.step(action, 1)
            frame += 1
            fold_frames += any(h["kind"] == "fold" for h in obs.get("hazards", ()))
            star = [s for s in range(32) if mem[en + s * ENT] == 2
                    and mem[en + s * ENT + 1] & 1 and mem[en + s * ENT + 17] == FOLD_STAR]
            flags = mem[en + star[0] * ENT + 22] if star else 0
            blooms += bool(flags & 0x40 and not was & 0x40)
            lasers += bool(flags & 0x20 and not was & 0x20)
            hp = obs["hp"]
            if hp < last_hp:
                taken = last_hp - hp
                if seen:
                    dmg[seen[0][0]] += taken
                elif (flags | was) & 0x40:
                    dmg["bloom"] += taken
                elif (flags | was) & 0x20:
                    dmg["laser"] += taken
                else:
                    dmg["other"] += taken
            was = flags
            last_hp = hp
            hp_min = min(hp_min, hp)
            if not star:
                outcome, row["kill_frame"] = "kill", frame
                break
            if hp == 0 or terminal:
                outcome = "death"
                break
        row.update(outcome=outcome, frames=frame, hp_start=hp_start, hp_end=obs["hp"],
                   hp_min=hp_min, dmg_body=dmg["body"], dmg_shot=dmg["shot"],
                   dmg_bloom=dmg["bloom"], dmg_laser=dmg["laser"],
                   dmg_other=dmg["other"] + dmg["hazard"], blooms=blooms, lasers=lasers,
                   fold_frames=fold_frames)
        return row
    finally:
        env.close()


def summarize(rows: list[dict]) -> str:
    groups = defaultdict(list)
    for r in rows:
        groups[(r["blind"], r["skill"], r["n"])].append(r)
    out = ["blind skill      N  fights kill% death% avg_kill_s  dmg/fight body shot bloom laser other  blooms lasers"]
    for (blind, skill, n), rs in sorted(groups.items()):
        k = len(rs)
        kills = [r for r in rs if r["outcome"] == "kill"]
        avg = (sum(r["kill_frame"] for r in kills) / len(kills) / 60) if kills else 0
        tot = {f: sum(r[f"dmg_{f}"] for r in rs) / k for f in ("body", "shot", "bloom", "laser", "other")}
        out.append(f"{blind:5} {skill:10} {n}  {k:6} {100*len(kills)/k:5.0f} "
                   f"{100*sum(r['outcome']=='death' for r in rs)/k:6.0f} {avg:10.1f} "
                   f"{sum(tot.values()):10.2f} {tot['body']:4.1f} {tot['shot']:4.1f} "
                   f"{tot['bloom']:5.1f} {tot['laser']:5.1f} {tot['other']:5.1f}  "
                   f"{sum(r['blooms'] for r in rs)/k:6.1f} {sum(r['lasers'] for r in rs)/k:6.1f}")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rom", type=Path, default=ROOT / "rom/working/quintra.gbc")
    ap.add_argument("--skills", nargs="+", default=list(SKILLS), choices=SKILLS)
    ap.add_argument("--depths", nargs="+", type=int, default=[1, 2, 3], choices=(1, 2, 3))
    ap.add_argument("--heroes", nargs="+", default=list(CHAMPIONS), choices=CHAMPIONS)
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--frames", type=int, default=3600)
    ap.add_argument("--blind", action="store_true")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--out", type=Path, default=ROOT / "tmp/balance/fold_star.csv")
    args = ap.parse_args()
    tasks = [dict(rom=str(args.rom), skill=s, n=n, cls=CHAMPIONS.index(h), seed=seed,
                  frames=args.frames, blind=args.blind)
             for s in args.skills for n in args.depths for h in args.heroes
             for seed in range(1, args.seeds + 1)]
    with ProcessPoolExecutor(args.jobs) as ex:
        rows = list(ex.map(run_fight, tasks))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(summarize(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
