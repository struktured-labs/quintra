#!/usr/bin/env python3
"""Boss Rush balance sweep: whole rushes played by the PyBoy pilot.

Each task boots a fresh cart, starts a Boss Rush from the title with a chosen
seed, and lets the maintained pilot (run_pyboy_checkpoints.controller_action)
fight every arena through the same human filter as balance_arena.py
(skill tiers: bot, skilled, average, nonexpert). Between fights it takes a
draft card by --policy and records what the intermission did:

  per fight  hero, seed, fight index (0..9), outcome (cleared/died/timeout),
             frames, HP at entry / at the kill / minimum, damage taken,
             ATK/DEF at entry, the heal the next intermission gave,
             the three offers and the card taken.

Seeding: the rush seeds its RNG from the loop frame counter on the B press
(boss_rush.c start_body), so the driver writes the counter just before the
press. The run's real seed is read back from SRAM bank 3 and reported.

The rush state block lives in cart SRAM bank 3 (rush_sav_t); this reads it
through PyBoy's banked view and never touches the MBC registers (#550).

  uv run --with pyboy python scripts/balance_rush.py --seeds 40 \
      --skills bot average nonexpert --out tmp/balance/rush.csv

--heroes picks each hero on class select (SELECT on the reveal page), so a
per-hero sweep needs no lucky seeds; rows carry picked=1. --continue rewinds
a lost fight (death or timeout), records the loss, grants the kill and goes
on, so all ten fights are measured (#812: a timeout used to end the run).
"""
from __future__ import annotations

import argparse
import csv
import io
import os
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from balance_arena import CHAMPIONS, HumanFilter, noi_symbols  # noqa: E402

TITLE, CLASS_SELECT, ROOM, BOSS, DIALOG = 1, 2, 5, 7, 10
ENT_PICKUP = 3                 # entity_type_t (entity.h)
PAGE_REVEAL, PAGE_INTER, PAGE_RESULTS = 0, 1, 2
# rush_sav_t in SRAM bank 3 (boss_rush.c), packed by SDCC.
R_PAGE, R_K, R_CURSOR, R_FAILED, R_BASE_ATK, R_PICKED = 0, 1, 2, 3, 4, 5
R_OFFER, R_SPLIT, R_RS, R_SEED = 6, 11, 31, 35
PL_ATK, PL_DEF, PL_SPD, PL_LCK, PL_WEAPON, PL_INV = 5, 6, 7, 8, 21, 24
CARD_NAMES = {20: "IRON HEART", 21: "SPEED RING", 22: "POWERSTONE", 23: "TOUGH SKIN",
              24: "LUCKY COIN", 25: "MANA GEM", 26: "WARD CHARM", 27: "SWIFT FANG",
              28: "HUNTERS EYE", 29: "VAMP SIGIL", 30: "RIFT FLAIL", 31: "ASTRAL SPEAR",
              45: "BOOMERANG", 46: "HOOKSHOT", 47: "MORNINGSTAR", 48: "BOMB BAG",
              40: "RIFT BOMB", 41: "ECHO CHIME", 42: "MIRROR SHARD", 43: "BLAST SEED",
              44: "RIFT LENS"}
# "greedy": a player reading the cards. Weapons and ATK first; a heart when
# the next fight would start low.
POST_REWIND_FRAMES = 3600     # #812: kill beat + walk to the intermission
GREEDY = [31, 30, 27, 22, 29, 20, 23, 26, 21, 44, 43, 47, 48, 45, 46, 25, 28, 24,
          40, 42, 41]


def sram2(mem, off, n=1):
    return bytes(mem[3, 0xA000 + off + i] for i in range(n))


def pick_card(policy: str, offers: list[int], hp: int, hp_max: int, rng: random.Random) -> int:
    if policy == "first":
        return 0
    if policy == "random":
        return rng.randrange(3)
    # greedy
    if hp_max and hp * 5 < hp_max * 3 + 1 and 20 in offers:   # healed only to the floor
        return offers.index(20)
    rank = {cid: i for i, cid in enumerate(GREEDY)}
    return min(range(3), key=lambda i: rank.get(offers[i], 99))


def run_rush(task: dict) -> list[dict]:
    from quintra_pyboy_env import ACTION_A, QuintraPyBoyEnv
    from run_pyboy_checkpoints import controller_action
    from quintra_pyboy_env import ENEMY_STONE_SENTINEL

    rom = Path(task["rom"])
    syms = noi_symbols(rom)
    lfc = syms["_loop_frame_counter"]
    env = QuintraPyBoyEnv(rom)
    rows: list[dict] = []
    try:
        pb, mem = env.pb, env.pb.memory
        pl = env.addrs["_player"]
        for _ in range(3000):
            pb.tick()
            if mem[env.addrs["_loop_current_screen"]] == TITLE:
                break
        pb.tick(30)
        # Seed (#758): rs = (lfc * 0x9E3779B1) ^ 0x5EED1A2B on the press frame.
        seed16 = task["seed"] & 0xFFFF
        pb.button_press("b")
        for _ in range(4):
            mem[lfc], mem[lfc + 1] = seed16 & 0xFF, seed16 >> 8
            pb.tick()
        pb.button_release("b")
        for _ in range(600):
            pb.tick()
            if mem[env.addrs["_loop_current_screen"]] == BOSS:
                break
        pb.tick(20)
        if task.get("hero"):
            # #812: PICK the hero as a player does: SELECT on the reveal page
            # opens class select, DOWN to the hero, A (RUN_INIT rerolls the
            # kit for that hero; the results page tags the run PICKED). SELECT
            # there toggles Easy, which is how a player starts an Easy rush:
            # pressed once only for --difficulty easy. Never B (back to title).
            want = CHAMPIONS.index(task["hero"])
            cursor = syms["_class_select_cursor"]
            screen = env.addrs["_loop_current_screen"]
            pb.button("select")
            for _ in range(300):
                pb.tick()
                if mem[screen] == CLASS_SELECT:
                    break
            assert mem[screen] == CLASS_SELECT, "PICK: reveal SELECT did not open class select"
            pb.tick(20)
            for _ in range(len(CHAMPIONS)):
                if mem[cursor] == want:
                    break
                pb.button("down")
                pb.tick(8)
            assert mem[cursor] == want, f"PICK: cursor {mem[cursor]} never reached {want}"
            easy = syms["_class_select_easy_mode"]
            if task.get("difficulty") == "easy":
                pb.button("select")
                pb.tick(8)
            assert mem[easy] == (task.get("difficulty") == "easy"), (
                f"PICK: class select Easy flag {mem[easy]} for {task.get('difficulty')}")
            pb.button("a")
            for _ in range(600):
                pb.tick()
                if mem[screen] == BOSS:
                    break
            pb.tick(20)
            assert mem[screen] == BOSS and mem[pl] == want, (
                f"PICK: back on screen {mem[screen]} with hero {mem[pl]}, wanted {want}")
        difficulty = env.observe()["difficulty"]
        assert difficulty == task.get("difficulty", "normal"), (
            f"rush runs {difficulty}, wanted {task.get('difficulty')}")
        seed = int.from_bytes(sram2(mem, R_SEED, 4), "little")
        cls = mem[pl]
        hero = CHAMPIONS[cls] if cls < 5 else str(cls)
        weapon0 = mem[pl + PL_WEAPON]
        human = HumanFilter(task["skill"], task["seed"], cls)
        rng = random.Random(f"card:{task['seed']}")
        pb.button("a")
        pb.tick(8)
        fight = 0
        cur = None
        frame = total = 0
        last_hp = 0
        last_page_k = 0
        outcome_run = "timeout"
        snap = None
        deaths = 0
        finishing = 0
        rs_addr = env.addrs["_run_state"]

        def force_kill():
            # As test_boss_rush.kill_boss: what combat_defeat_enemy() reports.
            for slot in range(32):
                b = env.addrs["_entities"] + slot * 28
                if mem[b] and (mem[b + 20] & 1):
                    mem[b] = 0
            mem[rs_addr + 11] = mem[rs_addr + 11] + 1
            mem[rs_addr + 12] = 1

        while total < task["max_frames"]:
            scr = mem[env.addrs["_loop_current_screen"]]
            if scr == ROOM:
                obs = env.observe()
                if cur is None:
                    cur = dict(skill=task["skill"], policy=task["policy"], seed=f"{seed:08X}",
                               hero=hero, weapon0=weapon0, fight=fight, hp_in=obs["hp"],
                               hp_max=obs["hp_max"], atk=mem[pl + PL_ATK], def_=mem[pl + PL_DEF],
                               spd=mem[pl + PL_SPD], lck=mem[pl + PL_LCK],
                               weapon=mem[pl + PL_WEAPON], dmg_taken=0, hits=0,
                               hp_min=obs["hp"], frames=0, outcome="timeout",
                               hp_kill=-1, heal=0, offers="", took="",
                               picked=int(bool(task.get("hero"))),
                               difficulty=difficulty)
                    cur.update(boss_hp0=0, boss_hp_end=0, revived=0, finisher="",
                               inv=sum(1 for i in range(16) if mem[pl + PL_INV + i] != 0xFF))
                    frame = 0
                    last_hp = obs["hp"]
                    if task["continue"]:
                        env._set_action(0)
                        snap = io.BytesIO()
                        pb.save_state(snap)
                    if task.get("save_states") and fight in task.get("save_fights", ()):
                        # #861: the fight's entry state, for a single-fight
                        # replay or trace (scripts/trace_rush_fight.py).
                        env._set_action(0)
                        sd = Path(task["save_states"])
                        sd.mkdir(parents=True, exist_ok=True)
                        with open(sd / f"{hero}-{task['skill']}-{seed:08X}-f{fight}.state", "wb") as fh:
                            pb.save_state(fh)
                    human = HumanFilter(task["skill"], task["seed"] * 16 + fight, cls)
                hidden = human.scan(mem, env.addrs["_entities"], frame)
                view = obs
                if hidden:
                    view = dict(obs)
                    view["projectiles"] = [s for s in obs["projectiles"]
                                           if (s["x"], s["y"]) not in hidden]
                threatened = bool(view["projectiles"]) or any(
                    max(abs(e["x"] - obs["x"]), abs(e["y"] - obs["y"])) <= 40
                    for e in obs["hostiles"])
                action = human.apply(controller_action(view, frame), threatened)
                env._set_action(action)
                pb.tick()
                frame += 1
                total += 1
                giants = [e["hp"] for e in obs["hostiles"] if e["giant"]]
                hp = mem[pl + 2]
                # Spawn-in and death frames carry transient values: take the
                # boss's HP from frame 60 on, while the hero is alive.
                if giants and frame >= 60 and hp and not finishing and not cur.get("revived"):
                    if not cur["boss_hp0"]:
                        cur["boss_hp0"] = cur["boss_hp_end"] = giants[0]
                    cur["boss_hp_end"] = min(cur["boss_hp_end"], giants[0])
                if task["continue"] and snap is not None and (
                        hp == 0 or frame >= task["fight_frames"]):
                    # Record the loss, rewind to the fight's start and hand
                    # the rush the kill so every later fight is measured too.
                    cur["outcome"] = "died" if hp == 0 else "timeout"
                    cur["frames"] = frame
                    cur["hp_min"] = 0 if hp == 0 else cur["hp_min"]
                    deaths += 1
                    snap.seek(0)
                    pb.load_state(snap)
                    env._held = 0
                    cur["revived"] = 1
                    # #812: the rewound fight starts its clock over. Left at
                    # fight_frames after a timeout, the check below ended the
                    # run on the next tick and no later fight was measured.
                    frame = 0
                    last_hp = mem[pl + 2]
                    snap = None
                    if task["finisher"]:
                        # A real kill: the boss at 1 HP, the hero invulnerable,
                        # so combat_defeat_enemy() drops the true spoils and the
                        # 180-frame beat decides what the hero collects.
                        finishing = 1
                    else:
                        force_kill()
                        mem[pl + 15] = 240           # i-frames through the post-kill beat
                    pb.tick()
                    total += 1
                    continue
                if finishing:
                    mem[pl + 15] = 60                     # i-frames
                    for slot in range(32):
                        b = env.addrs["_entities"] + slot * 28
                        if mem[b] == 2 and (mem[b + 1] & 1) and mem[b + 17] == ENEMY_STONE_SENTINEL \
                                and (mem[b + 20] & 1) and mem[b + 14] > 1:
                            mem[b + 14] = 1
                    finishing += 1
                    if mem[rs_addr + 11] > fight or finishing > 1800:
                        if mem[rs_addr + 11] <= fight:
                            force_kill()
                            cur["finisher"] = "forced"
                        else:
                            cur["finisher"] = "real"
                        mem[pl + 15] = 240   # through the post-kill beat
                        finishing = 0
                if not cur.get("revived"):
                    # After a rewind the row already holds the loss; the
                    # finisher frames that follow are not part of it.
                    if hp < last_hp:
                        cur["dmg_taken"] += last_hp - hp
                        cur["hits"] += 1
                    cur["hp_min"] = min(cur["hp_min"], hp)
                    cur["frames"] = frame
                last_hp = hp
                # After a rewind the kill is granted: the beat and the walk
                # to the intermission get their own stuck guard, not the
                # fight's clock (a short --fight-frames would cut them off).
                if frame >= (POST_REWIND_FRAMES if cur.get("revived") else task["fight_frames"]):
                    if not cur.get("revived"):
                        cur["outcome"] = "timeout"
                    rows.append(cur)
                    outcome_run = "timeout"
                    break
                continue
            env._set_action(0)
            # A Colossus's spoils can hold a relic, whose reward card
            # (SCREEN_DIALOG, "A/B CONTINUE") waits for a press. Pulse A as a
            # player does (a held button is ignored while it paints); left
            # alone the run idled to max_frames and returned no rows.
            if scr == DIALOG and total % 8 == 0:
                env._set_action(ACTION_A)
            if scr == BOSS:
                page, k = sram2(mem, R_PAGE)[0], sram2(mem, R_K)[0]
                if cur is not None and (page == PAGE_RESULTS or k > last_page_k):
                    failed = sram2(mem, R_FAILED)[0]
                    if page == PAGE_RESULTS and failed:
                        cur["outcome"] = "died"
                    elif not cur.get("revived"):
                        cur["outcome"] = "cleared"
                        cur["hp_kill"] = mem[pl + 2]
                if page == PAGE_RESULTS:
                    if cur is not None:
                        rows.append(cur)
                    outcome_run = "failed" if sram2(mem, R_FAILED)[0] else "cleared"
                    break
                if page == PAGE_INTER and k > last_page_k:
                    last_page_k = k
                    pb.tick(30)
                    # Spoils the hero left behind: live pickup entities on the page.
                    left = [mem[env.addrs["_entities"] + slot * 28 + 17] for slot in range(32)
                            if mem[env.addrs["_entities"] + slot * 28] == ENT_PICKUP
                            and mem[env.addrs["_entities"] + slot * 28 + 1] & 1]
                    cur["spoils_left"] = len(left)
                    cur["spoils_kinds"] = " ".join(str(k) for k in left)
                    offers = list(sram2(mem, R_OFFER, 3))
                    if cur.get("revived"):
                        mem[pl + 2] = 1      # scraped through: the heal starts from 1 HP
                    hp_before = mem[pl + 2]
                    i = pick_card(task["policy"], offers, hp_before, mem[pl + 1], rng)
                    for _ in range(i):
                        pb.button("down")
                        pb.tick(6)
                    pb.button("a")
                    for _ in range(300):
                        pb.tick()
                        if mem[env.addrs["_loop_current_screen"]] == ROOM:
                            break
                    cur["hp_max_next"] = mem[pl + 1]
                    cur["inv_next"] = sum(1 for i in range(16) if mem[pl + PL_INV + i] != 0xFF)
                    cur["heal"] = mem[pl + 2] - hp_before
                    cur["hp_after_heal"] = mem[pl + 2]
                    cur["offers"] = " ".join(CARD_NAMES.get(o, str(o)) for o in offers)
                    cur["took"] = CARD_NAMES.get(offers[i], str(offers[i]))
                    rows.append(cur)
                    cur = None
                    fight = k
                    continue
            pb.tick()
            total += 1
        for r in rows:
            r["run"] = outcome_run if not deaths else f"{outcome_run}+{deaths}revives"
            r["deaths_total"] = deaths
            r["reached"] = max(x["fight"] for x in rows) + (outcome_run == "cleared")
        return rows
    finally:
        env.close()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rom", type=Path, default=ROOT / "rom/working/quintra.gbc")
    ap.add_argument("--skills", nargs="+", default=["bot", "average", "nonexpert"])
    ap.add_argument("--policy", choices=("greedy", "random", "first"), default="greedy")
    ap.add_argument("--seeds", type=int, default=20)
    ap.add_argument("--seed-base", type=int, default=1)
    ap.add_argument("--fight-frames", type=int, default=10800)
    ap.add_argument("--max-frames", type=int, default=120000)
    ap.add_argument("--continue", dest="cont", action="store_true",
                    help="on a death or timeout, rewind the fight and grant the kill so all "
                         "ten fights are measured (per-fight stats, not run completion)")
    ap.add_argument("--finisher", action="store_true",
                    help="with --continue: after a rewind, set the boss to 1 HP and keep the hero "
                         "invulnerable until the pilot lands the real kill (true spoils)")
    ap.add_argument("--heroes", nargs="+", choices=CHAMPIONS, default=None,
                    help="pick each hero on class select (the rush's SELECT path) instead of "
                         "the seed's draw; one task per hero per seed and skill")
    ap.add_argument("--difficulty", choices=("normal", "easy"), default="normal",
                    help="easy toggles Easy on class select (SELECT) as a player does, "
                         "so it needs --heroes (the seeded draw never visits class select)")
    ap.add_argument("--save-states", type=Path, default=None,
                    help="write a PyBoy state at the entry of each --save-fights fight")
    ap.add_argument("--save-fights", type=int, nargs="+", default=[9])
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--out", type=Path, default=ROOT / "tmp/balance/rush.csv")
    args = ap.parse_args()
    if args.difficulty == "easy" and not args.heroes:
        ap.error("--difficulty easy needs --heroes: Easy is chosen on class select")
    tasks = [dict(rom=str(args.rom), skill=s, policy=args.policy,
                  seed=args.seed_base + i * 7919, fight_frames=args.fight_frames,
                  finisher=args.finisher, **{"continue": args.cont},
                  max_frames=args.max_frames, hero=h, difficulty=args.difficulty,
                  save_states=str(args.save_states) if args.save_states else None,
                  save_fights=tuple(args.save_fights))
             for s in args.skills for h in (args.heroes or [None]) for i in range(args.seeds)]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    fields = ["skill", "policy", "seed", "hero", "picked", "difficulty", "weapon0", "fight", "outcome", "frames",
              "hp_in", "hp_max", "hp_min", "hp_kill", "boss_hp0", "boss_hp_end", "dmg_taken", "hits", "heal",
              "hp_after_heal", "hp_max_next", "inv", "inv_next", "finisher", "revived", "spoils_left", "spoils_kinds", "atk", "def_", "spd", "lck", "weapon", "offers", "took",
              "run", "reached", "deaths_total"]
    t0 = time.time()
    done = 0
    with open(args.out, "w", newline="") as fh, ProcessPoolExecutor(args.jobs) as pool:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        futs = [pool.submit(run_rush, t) for t in tasks]
        for f in as_completed(futs):
            try:
                rows = f.result()
            except Exception as exc:  # report, keep the sweep going
                print(f"[rush] task failed: {exc!r}", flush=True)
                continue
            for r in rows:
                w.writerow(r)
            fh.flush()
            done += 1
            if not rows:
                print(f"[rush] {done}/{len(tasks)} task returned no rows "
                      f"(never reached a fight)", flush=True)
            if rows:
                print(f"[rush] {done}/{len(tasks)} {rows[0]['skill']} {rows[0]['hero']} "
                      f"seed {rows[0]['seed']} -> {rows[0]['run']} reached {rows[0]['reached']} "
                      f"({time.time() - t0:.0f}s)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
