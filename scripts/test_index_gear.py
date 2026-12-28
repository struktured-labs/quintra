#!/usr/bin/env python3
"""Gear for a run started at a later stage through the Rift Index (#1925).

- Stage 1 gets nothing and no page. From stage 2 on: exactly the Waygear the
  skipped Wardens hold (Glove, + Raft, + Hook), 0..4 B tools, 0..2 merchant
  relics, 1..3 charges, over SEEDS seeds a stage.
- The Road Echo comes along now and then, rarer than a tool, more often deeper;
  he stands in the first room, and the hidden vault finds him already known.
- Deeper is more, on average: tools, relics and charges, stage by stage.
- Nothing twice but charges; no weapon, no Hollow relic, no sigil or stat beyond
  what the Index already gave; the class's own weapon and spell stay.
- One seed, one roll: the same for every hero, and again.
- The page names every item in the Pack, no line cut, and leaves on A, or by
  itself. A plain New Game has no page and no gear.
- Every hero can throw all four B tools and use all three charges.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with pyboy --with pillow python scripts/test_index_gear.py
"""
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_title_stage_warp import (CLASS_SELECT, ROOM, SCREEN, boot, enter_index,  # noqa: E402
                                   press, symbol, ticks, until)
from quintra_tmp import tmp_path  # noqa: E402

PL, RS, EN = symbol("player"), symbol("run_state"), symbol("entities")
CLOCK = symbol("loop_frame_counter")
ECHO = RS + 51                             # run_state.companion_cooldown
RUN_INIT, PACK_SCREEN, COMPANION = 3, 9, 23
KINDS = ("HEARTH ECHO", "AETHER ECHO", "WAY ECHO")
GEAR, PACK = PL + 44, PL + 24
SEEDS = 48
HEROES = ("wolfkin", "sauran", "corvin", "picsean", "vespine")
KEYS = (45, 46, 47, 48)
RELICS = (33, 34, 35, 36, 37, 38)
CHARGES = (40, 41, 42)
NAMES = {33: "PHOENIX", 34: "ECHO PRISM", 35: "RICOCHET", 36: "THORN CROWN", 37: "WAR DRUM",
         38: "MOON FLASK", 40: "RIFT BOMB", 41: "ECHO CHIME", 42: "MIRROR SHARD",
         45: "BOOMERANG", 46: "HOOKSHOT", 47: "MORNINGSTAR", 48: "BOMB BAG"}
STATS = [22, 27, 29, 22, 27, 29, 22, 27]


def choose(stage, hero=0):
    """The class page of an Index run at `stage`, `hero` lit, as a state."""
    pb = boot()
    enter_index(pb)
    for _ in range(stage):
        press(pb, "right", 8)
    press(pb, "a", 20)
    until(pb, CLASS_SELECT)
    ticks(pb, 40)
    for _ in range(hero):
        press(pb, "down", 14)
    out = io.BytesIO()
    pb.save_state(out)
    return pb, out.getvalue()


def start(pb, state, seed):
    """Confirm the hero with the run's seed pinned; stops with the gear dealt."""
    pb.load_state(io.BytesIO(state))
    m = pb.memory
    pb.button_press("a")
    for t in range(60):
        if m[SCREEN] == CLASS_SELECT:
            m[CLOCK], m[CLOCK + 1] = seed & 255, seed >> 8
        pb.tick()
        if t == 4:
            pb.button_release("a")
        if m[SCREEN] == RUN_INIT:
            break
    pb.button_release("a")
    assert m[SCREEN] == RUN_INIT, "no run began"
    ticks(pb, 12)                        # the pass that deals it takes a few


def owned(pb):
    m = pb.memory
    pack = [m[PACK + i] for i in range(16) if m[PACK + i] != 255]
    return dict(way=m[GEAR] & 15, keys=[k for i, k in enumerate(KEYS) if m[GEAR] & 0x10 << i],
                relics=[i for i in pack if i in RELICS], charges=[i for i in pack if i in CHARGES],
                rest=[i for i in pack if i not in RELICS + CHARGES], pack=pack,
                stats=[m[PL + i] for i in (1, 2, 3, 4, 5, 6, 7, 8)], hero=m[PL],
                echo=m[ECHO] >> 7, weapon=m[PL + 21], spell=m[PL + 18],
                seed=int.from_bytes(bytes(m[RS + 2 + i] for i in range(4)), "little"))


def screen_rows(pb):
    font = " 0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    m = pb.memory
    return ["".join(font[m[0x9800 + y * 32 + x]] if m[0x9800 + y * 32 + x] < 37 else " "
                    for x in range(20)).strip() for y in range(18)]


def rolls():
    mean, first = [], {}
    echo = [0] * 9
    for stage in range(9):
        pb, state = choose(stage)
        n = [0, 0, 0]
        for k in range(SEEDS):
            seed = (k * 1361 + 77) & 0xFFFF
            start(pb, state, seed)
            g = owned(pb)
            first[stage, seed] = g
            assert g["way"] == (1 << min(stage, 3)) - 1, f"stage {stage + 1}: Waygear {g['way']:04b}"
            assert g["rest"] == STATS[:stage], f"stage {stage + 1}: unexpected in the Pack {g['rest']}"
            assert len(set(g["relics"])) == len(g["relics"]), f"a relic twice: {g['relics']}"
            assert (g["weapon"], g["spell"]) == (first[0, 77]["weapon"], first[0, 77]["spell"]), (
                "the class's weapon or spell changed")
            lim = (4, 2, 3) if stage else (0, 0, 0)
            got = (len(g["keys"]), len(g["relics"]), len(g["charges"]))
            assert all(a <= b for a, b in zip(got, lim)), f"stage {stage + 1}: {got} over {lim}"
            assert not stage or got[2], f"stage {stage + 1}: no charge"
            n = [a + b for a, b in zip(n, got)]
            echo[stage] += g["echo"]
        mean.append([v / SEEDS for v in n])
        pb.stop(save=False)
    for k, what in enumerate(("tools", "relics", "charges")):
        col = [r[k] for r in mean]
        for a, b in ((0, 2), (2, 5), (5, 8)):
            assert col[b] > col[a], f"{what} do not grow from stage {a + 1} to {b + 1}: {col}"
    total = [sum(r) for r in mean]
    assert all(b >= a - 0.15 for a, b in zip(total, total[1:])), f"a deeper stage gives less: {total}"
    assert len({tuple(first[8, (k * 1361 + 77) & 0xFFFF]["keys"]) for k in range(SEEDS)}) > 3, (
        "every deep run has the same tools")
    assert not echo[0] and sum(echo[1:4]) < sum(echo[6:]), f"the Echo is no likelier deeper: {echo}"
    assert all(e < r[0] * SEEDS or not e for e, r in zip(echo, mean)), f"the Echo is no rarer than a tool: {echo}"
    return mean, first, echo


def heroes(first):
    """Every hero: the seed's own roll, and each tool and charge used."""
    seed = 1361 + 77
    for hero in range(5):
        pb, state = choose(8, hero)
        m = pb.memory
        start(pb, state, seed)
        g = owned(pb)
        assert g["hero"] == hero, f"{HEROES[hero]} was not chosen: {g['hero']}"
        want = first[8, seed]
        for key in ("way", "keys", "relics", "charges", "echo", "seed"):
            assert g[key] == want[key], f"{HEROES[hero]}: {key} {g[key]}, not the seed's {want[key]}"
        ticks(pb, 40)
        press(pb, "a", 6)
        until(pb, ROOM)
        ticks(pb, 90)
        for i, key in enumerate(KEYS):           # B throws each of the four
            m[GEAR] |= 0xF0
            for e in range(32):
                m[EN + e * 28] = m[EN + e * 28 + 1] = 0
            m[PL + 15], m[PL + 2], m[PL + 18], m[PL + 19] = 200, m[PL + 1], key, 0
            pb.button_press("b")
            seen = 0
            for t in range(40):
                pb.tick()
                if t == 5:
                    pb.button_release("b")
                seen = max(seen, sum(m[EN + e * 28] == 1 and m[EN + e * 28 + 1] & 0x11 == 0x11
                                     for e in range(32)), 1 if m[PL + 19] else 0)
            assert seen, f"{HEROES[hero]} threw nothing with {NAMES[key]}"
            ticks(pb, 90)
        for i, charge in enumerate(CHARGES):     # and the Pack spends each charge
            for e in range(32):
                m[EN + e * 28] = m[EN + e * 28 + 1] = 0
            pack = [m[PACK + k] for k in range(16)]
            if charge not in pack:
                m[PACK + pack.index(255)] = charge
            had = sum(m[PACK + k] == charge for k in range(16))
            m[PL + 15] = 200
            m[PL + 45] &= 0x0F                   # B items seen: START opens page 1
            pb.button_press("start"); ticks(pb, 5); pb.button_release("start")
            until(pb, PACK_SCREEN, 200)
            ticks(pb, 30)
            m[symbol("selected_tool")] = 0
            for _ in range(i):
                press(pb, "right", 10)
            press(pb, "a", 5)
            until(pb, ROOM, 300)
            ticks(pb, 30)
            now = sum(m[PACK + k] == charge for k in range(16))
            assert now == had - 1, f"{HEROES[hero]} could not use {NAMES[charge]}: {had} -> {now}"
        pb.stop(save=False)


def page(first):
    rows = {}
    for stage in (1, 2, 5, 8):
        pb, state = choose(stage)
        # The longest list, and the first.
        for seed in {77, max((s for st, s in first if st == stage),
                             key=lambda s: len(first[stage, s]["pack"]) + len(first[stage, s]["keys"]))}:
            start(pb, state, seed)
            ticks(pb, 30)
            g, text = owned(pb), screen_rows(pb)
            pb.screen.image.save(tmp_path(f"index_gear_{stage + 1}_{seed}.png"))
            for i in g["keys"] + g["relics"] + sorted(set(g["charges"])):
                row = [t for t in text if t.startswith(NAMES[i])]
                assert len(row) == 1, f"stage {stage + 1}: {NAMES[i]} on {len(row)} lines: {text}"
                n = g["charges"].count(i)
                assert n < 2 or row[0].endswith(f"X{n}"), f"{row[0]!r} does not say X{n}"
            said = [t for t in text if any(k in t for k in KINDS)]
            assert len(said) == g["echo"], f"Echo {g['echo']}, page says {said}"
            assert pb.memory[SCREEN] == RUN_INIT, "the page did not wait"
            rows[stage] = text
        press(pb, "a", 6)
        until(pb, ROOM, 300)
        pb.stop(save=False)
    # A seed that brings the Echo: named, then beside the hero in the first room.
    seed = next(s for (st, s), g in first.items() if st == 8 and g["echo"])
    pb, state = choose(8)
    start(pb, state, seed)
    ticks(pb, 30)
    text = screen_rows(pb)
    assert sum(any(k in t for k in KINDS) for t in text) == 1, f"the page does not name the Echo: {text}"
    pb.screen.image.save(tmp_path("index_gear_echo.png"))
    press(pb, "a", 6)
    until(pb, ROOM, 300)
    ticks(pb, 60)
    m = pb.memory
    assert any(m[EN + i * 28] == 3 and m[EN + i * 28 + 1] & 1 and m[EN + i * 28 + 17] == COMPANION
               for i in range(32)), "the Echo is not in the first room"
    pb.stop(save=False)
    pb, state = choose(4)                        # nobody presses: it leaves by itself
    start(pb, state, 77)
    until(pb, ROOM, 700)
    pb.stop(save=False)
    return rows


def plain():
    """START on the title: no page, no gear."""
    pb = boot()
    press(pb, "start", 30)
    until(pb, CLASS_SELECT)
    ticks(pb, 40)
    press(pb, "a", 6)
    until(pb, ROOM, 300)
    g = owned(pb)
    assert not g["way"] and not g["keys"] and not g["pack"], f"a New Game began with {g}"
    pb.stop(save=False)


def main():
    plain()
    mean, first, echo = rolls()
    page(first)
    heroes(first)
    print("[index-gear] PASS " + ", ".join(
        f"stage {s + 1}: {t:.1f} tools {r:.1f} relics {c:.1f} charges"
        for s, (t, r, c) in enumerate(mean))
        + f" ({SEEDS} seeds each); the Road Echo in " + "/".join(map(str, echo)) + "; Waygear as the Wardens passed; one seed one roll for five "
          "heroes; each throws all four tools and spends all three charges; the page names them")


if __name__ == "__main__":
    main()
