#!/usr/bin/env python3
"""Rimeweaver's lunge costs what it looks like (#1756).

The bite is worth 3 before the stage's share of a Colossus hit, which is 14 to
32% here by hero, so the north-to-south lunge cost a half-heart now and then
and nothing the rest of the time: Vespine lost half a heart to it in Boss Rush.
On Normal the fangs now cost WY_LUNGE_FANGS half-hearts, whoever is hit and
whatever they wear. The coils beside them keep the share: they brush a player
who stepped out of the jaws.

Real lunges, one after another, on every hero: under the fangs, under the
coils and clear of both; at DEF 0, 3 and 6; in a run and in Boss Rush's own
Rimeweaver. Easy keeps its share of one half-heart a hit, a bite never kills
Corvin from full hearts, and the ward still blocks it.

  --table prints the mean loss a lunge instead (for the pull request).
"""
import re
import sys
from pathlib import Path

import quintra_rush_page as page
import test_boss_identity as tbi
from test_arena_frame_time import enter_as
from test_boss_rush import BOSS, ROOM, TITLE, Emu
from test_frost_wyrm import EN, PL, WM, WY, addr, freeze, put16, clear_hostile_shots

HEROES = ("Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine")
SRC = (Path(__file__).resolve().parent.parent / "src/game/frost_wyrm.h").read_text()
HP_MAX, HP, DEF, IFRAMES, SHIELD = PL + 1, PL + 2, PL + 6, PL + 15, PL + 20
EASY = tbi.RS + 26
IC_T, CARRY = addr("_wy_ic_t"), addr("_colossus_soak_carry")
DX = {"fangs": 0, "coils": 32, "clear": 56}   # hero's x from the head's


def least(name):
    m = re.search(rf"#define {name} (\d+)", SRC)
    return int(m.group(1)) if m else 0


def lunge(pb, where, hp=40, shield=0):
    """One whole lunge at a hero who stands still; the half-hearts it took."""
    m = pb.memory
    m[WY["tx"]], m[WY["ty"]] = m[WY["tx"]], m[WY["ty"]]
    m[WY["open"]] = 0
    freeze(pb, WM["WM_REAR"], 0)
    x = m[WY["tx"]] * 8 + 32 + DX[where]
    if x > 215:
        x = m[WY["tx"]] * 8 + 32 - DX[where]
    m[HP_MAX] = m[HP] = hp
    m[SHIELD] = shield
    m[IFRAMES] = 0
    hit = False
    for _ in range(160):
        clear_hostile_shots(pb)
        for k in range(3):
            m[IC_T + k] = 0                  # no icicle confounds it
        if not hit and m[WY["mode"]] in (WM["WM_REAR"], 3):
            put16(pb, PL + 9, x)
            put16(pb, PL + 11, 104)
            if m[IFRAMES] == 0:
                m[HP] = hp
        if shield:
            m[SHIELD] = shield
        pb.tick()
        hit |= m[IFRAMES] != 0
        if m[WY["mode"]] == WM["WM_STUCK"]:
            break
    lost = hp - m[HP]
    # Pull the body home for the next one.
    m[HP] = hp
    for _ in range(120):
        m[IFRAMES] = 200
        clear_hostile_shots(pb)
        m[WY["open"]] = 0
        if m[WY["mode"]] == WM["WM_IDLE"]:
            break
        pb.tick()
    return lost


def run_fight(hero, easy=False):
    pb, _ = enter_as(hero)
    assert pb.memory[PL] == hero
    pb.memory[EASY] = easy
    return pb


def rush_fight(hero):
    """Boss Rush practice opened on its fourth fight, by the controller."""
    e = Emu()
    assert e.until(lambda: e.scr() == TITLE, 3000) >= 0
    e.tick(20)
    e.tap("b")
    assert e.until(lambda: e.scr() == BOSS, 600) >= 0
    e.tick(25)
    page.pick_hero(e.pb, hero)
    page.to_row(e.pb, page.OPT_BOSS)
    for _ in range(3):
        page.tap(e.pb, "right")
    e.tap("a")
    assert e.until(lambda: e.scr() == ROOM and e.m[tbi.addr("_procgen_current_room_is_boss")],
                   1500) >= 0
    for _ in range(120):
        e.m[IFRAMES] = 200
        e.tick()
    assert e.m[PL] == hero and e.m[tbi.addr("_rush_state")]
    return e.pb


def sample(pb, where, defence, n, hp=40):
    pb.memory[DEF] = defence
    pb.memory[CARRY] = 0
    return [lunge(pb, where, hp) for _ in range(n)]


def table(n=20):
    print("mode    hero      where  DEF0  DEF3  DEF6   (mean half-hearts a lunge; min-max)")
    for mode, start in (("Normal", run_fight), ("Easy", lambda h: run_fight(h, True)),
                        ("Rush", rush_fight)):
        for hero in range(5):
            pb = start(hero)
            for where in ("fangs", "coils"):
                got = [sample(pb, where, d, n) for d in (0, 3, 6)]
                print(f"{mode:7} {HEROES[hero]:9} {where} "
                      + "".join(f"{sum(g) / n:6.2f}" for g in got)
                      + f"   {min(map(min, got))}-{max(map(max, got))}", flush=True)
            pb.stop(save=False)


def main():
    fangs = least("WY_LUNGE_FANGS")
    assert fangs == 4, f"the lunge's fangs: {fangs} half-hearts"
    for name, start in (("run", run_fight), ("rush", rush_fight)):
        for hero in range(5):
            pb = start(hero)
            for defence in (0, 3, 6):
                got = sample(pb, "fangs", defence, 4)
                assert all(g == fangs for g in got), (name, HEROES[hero], defence, "fangs", got)
                got = sample(pb, "coils", defence, 4)
                assert max(got) <= 1, (name, HEROES[hero], defence, "coils", got)
            assert not any(sample(pb, "clear", 0, 2)), (name, HEROES[hero], "a clean dodge cost")
            full = 6 if hero == 2 else 8              # the smallest hearts they have
            assert max(sample(pb, "fangs", 0, 3, full)) < full, (name, HEROES[hero], "one hit")
            pb.memory[DEF] = 0
            assert lunge(pb, "fangs", shield=60) == 0, (name, HEROES[hero], "through the ward")
            pb.stop(save=False)
            print(f"[wyrm-lunge] {name} {HEROES[hero]}: fangs {fangs}, coils 0-1, "
                  "dodge and ward free", flush=True)
    for hero in range(5):
        pb = run_fight(hero, True)
        got = sample(pb, "fangs", 0, 8)
        assert max(got) <= 1 and sum(got) < 8, ("Easy", HEROES[hero], got)
        pb.stop(save=False)
    print("[wyrm-lunge] PASS; Easy never costs more than a half-heart")


if __name__ == "__main__":
    table() if "--table" in sys.argv else main()
