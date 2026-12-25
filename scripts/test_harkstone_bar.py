#!/usr/bin/env python3
"""Live-ROM contract for Harkstone's boss bar v2 (#1578).

Spec: docs/superpowers/specs/2026-12-19-boss-bar-v2.md
  - Prism Cataclysm (the Doom Strike) starts in the centre well: the two
    empty wells are the safe floor (crystal palette), shots clear, the omen
    lasts HK_DOOM_OMEN ticks; a hero in an empty well is spared, a hero in
    the open drops to one heart, and the stone opens after the strike;
  - every empty well is in reach: the slowest hero reaches one within 3/4 of
    the omen;
  - tuning every standing pylon in the omen turns the light back: no strike,
    the pylons burst, the stone loses a tenth of its HP and staggers;
  - Geode Rain drops crystal comets (boss_floor BF_COMET) in Act II;
  - Shardlings: Act IV (the Choir breaks) brings Shard Crabs, two at most,
    and the omen's light takes them.
"""
import re
from pathlib import Path

from test_boss_identity import EN, PL, addr, enter_boss
from test_harkstone import ANCHORS, WELLS, HK, bg, clear_hostile_shots, hold_safe

ROOT = Path(__file__).resolve().parent.parent
HDR = (ROOT / "src/game/harkstone.h").read_text()
DOOM_H = (ROOT / "src/game/boss_doom.h").read_text()
SHOTS = ROOT / "tmp"


def const(text, name):
    return int(re.search(rf"#define {name} +(\d+)", text).group(1))


OMEN = const(HDR, "HK_DOOM_OMEN")
DOOM_WELL = const(HDR, "HK_DOOM_WELL")
DOOM = addr("_reach_queue") + 614
HP, IFRAMES = PL + 2, PL + 15
WELL, WAIT, WINDOW = addr("_hk_well"), addr("_hk_doom_wait"), addr("_hk_window")
PYLON = addr("_hk_pylon")
BOSS_ACT = addr("_boss_act")
BF_KIND = addr("_bf_kind")
SHARD_CRAB = 30
CRYSTAL_PAL = 2
SLOWEST_PX_PER_FRAME = 0.8


def put16(pb, address, value):
    pb.memory[address] = value & 0xFF
    pb.memory[address + 1] = (value >> 8) & 0xFF


def hero_at_tile(pb, tx, ty):
    put16(pb, PL + 9, tx * 8 - 4)
    put16(pb, PL + 11, ty * 8 - 8)


def crabs(pb):
    return sum(1 for i in range(32)
               if pb.memory[EN + i * 28] == 2 and pb.memory[EN + i * 28 + 1] & 1
               and pb.memory[EN + i * 28 + 17] == SHARD_CRAB)


def reachability():
    worst = 0
    cells = [(x, y) for k, (wx, wy) in enumerate(WELLS) if k != DOOM_WELL
             for x in range(wx, wx + HK) for y in range(wy, min(16, wy + HK))]
    sx, sy = WELLS[DOOM_WELL]
    for ty in range(1, 16):
        for tx in range(1, 27):
            if sx <= tx < sx + HK and sy <= ty < sy + HK:
                continue
            worst = max(worst, min(abs(tx - a) + abs(ty - b) for a, b in cells) * 8)
    budget = OMEN * SLOWEST_PX_PER_FRAME
    assert worst <= budget * 0.75, f"an empty well is {worst} px away, past 3/4 of {budget:.0f} px"
    return worst


def settle(pb, frames):
    for _ in range(frames):
        hold_safe(pb)
        clear_hostile_shots(pb)
        pb.tick()


def at_centre(pb, limit=600):
    """Run until the stone stands whole in the centre well, no omen live."""
    for _ in range(limit):
        settle(pb, 1)
        if pb.memory[WELL] == DOOM_WELL and not pb.memory[DOOM] and pb.memory[WINDOW] == 0:
            settle(pb, 14)                       # its rows rise (HK_DOOM_SETTLE)
            if pb.memory[WELL] == DOOM_WELL:
                return
    raise AssertionError("the stone never stood in the centre well")


def omen(pb):
    at_centre(pb)
    # At 1 the omen starts on the first tick the stone is free: a volley or a
    # signature under way holds it (harkstone.c), and which tick that is moves
    # with the fight's frame timing (#1737).
    pb.memory[WAIT] = 1
    for _ in range(90):
        settle(pb, 1)
        if pb.memory[DOOM]:
            break
    settle(pb, 1)
    assert pb.memory[DOOM] == 1, f"no Prism Cataclysm (doom {pb.memory[DOOM]})"


def run_omen(pb, where, hp):
    for f in range(400):
        hero_at_tile(pb, *where)
        pb.memory[IFRAMES] = 0
        if pb.memory[DOOM] == 1:
            pb.memory[HP] = hp
        clear_hostile_shots(pb)
        pb.tick()
        if pb.memory[DOOM] != 1:
            return f + 1, pb.memory[HP]
    raise AssertionError("the omen never struck")


def main():
    SHOTS.mkdir(exist_ok=True)
    worst = reachability()
    pb, boss = enter_boss(0, keep_open=True)
    settle(pb, 10)
    top = pb.memory[boss + 23] or pb.memory[boss + 14]
    pb.memory[boss + 14] = top * 3 // 4 - 2
    settle(pb, 60)
    assert pb.memory[BOSS_ACT] == 1, f"no Act II (act {pb.memory[BOSS_ACT]})"

    # 1. Geode Rain falls on Act II landings.
    comets = False
    for _ in range(700):
        settle(pb, 1)
        if 4 in [pb.memory[BF_KIND + k] for k in range(4)]:
            comets = True
            break
    assert comets, "no Geode Rain in Act II"
    pb.screen.image.save(SHOTS / "harkstone-geode-rain.png")

    # 2. The omen: empty wells calm, the hero in one spared.
    omen(pb)
    empty = [k for k in range(3) if k != DOOM_WELL]
    wx, wy = WELLS[empty[0]]
    assert bg(pb, 1, wx + 2, wy + 2) & 7 == CRYSTAL_PAL, "the empty well is not safe-coloured"
    pb.screen.image.save(SHOTS / "harkstone-cataclysm-omen.png")
    frames, hp = run_omen(pb, (wx + 2, wy + 3), 10)
    assert frames + 2 >= OMEN, f"omen {frames + 2} ticks, want {OMEN}"
    assert hp == 10, f"a hero in an empty well was struck: hp {hp}"
    assert pb.memory[WINDOW], "the stone did not open after the strike"
    settle(pb, 120)

    # 3. In the open: one heart.
    omen(pb)
    _, hp = run_omen(pb, (13, 14), 10)
    assert hp == 2, f"Prism Cataclysm left {hp} half-hearts, want 2"
    settle(pb, 120)

    # 4. Every standing pylon tuned in the omen turns the light back.
    omen(pb)
    hp0 = pb.memory[boss + 14]
    standing = [p for p in range(3) if pb.memory[PYLON + p] in (1, 2)]
    assert len(standing) >= 2, f"pylons standing {standing}"
    for p in standing:
        pb.memory[PYLON + p] = 2
    settle(pb, 3)
    assert pb.memory[DOOM] != 1, "tuned pylons did not turn the light back"
    settle(pb, 12)
    assert pb.memory[DOOM] == 0, "the cancelled omen never cleared"
    assert all(pb.memory[PYLON + p] >= 3 for p in standing), "the tuned pylons did not burst"
    chunk = max(1, top // 10)
    assert pb.memory[boss + 14] <= hp0 - chunk + 1, (
        f"the stone took no light: HP {hp0} -> {pb.memory[boss + 14]}")
    settle(pb, 120)

    # 5. Shardlings when the Choir breaks (Act IV).
    pb.memory[boss + 14] = top // 2 - 2
    settle(pb, 240)
    pb.memory[boss + 14] = top // 4 - 2
    settle(pb, 120)
    assert pb.memory[BOSS_ACT] == 3, f"no Act IV (act {pb.memory[BOSS_ACT]})"
    n = crabs(pb)
    assert 1 <= n <= 2, f"the Choir's break brought {n} Shardlings, want 1-2"
    pb.stop(save=False)
    print(f"[harkstone-bar] PASS Geode Rain, Prism Cataclysm (empty wells safe, open -> one heart, "
          f"the stone opens), tuned pylons turn it back, Shardlings in Act IV; "
          f"worst well walk {worst} px of a {OMEN}-tick omen")


if __name__ == "__main__":
    main()
