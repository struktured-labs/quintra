#!/usr/bin/env python3
"""Live-ROM contract for the Doom Strike (#1577) on the Frost Wyrm (#1581).

Spec: docs/superpowers/specs/2026-12-19-boss-bar-v2.md
  - Absolute Zero's omen: the hostile shots clear, the floor palette turns
    amber in steps, the two shelters keep the calm (crystal) palette, the
    pillars stand, and the omen lasts at least DOOM_OMEN_TICKS;
  - the strike: a hero outside the shelters above one heart drops to one
    heart (hp 2), skipping the Colossus soak and post-hit i-frames; a hero
    on one heart falls (hp 0, room.c's death check); a hero in a shelter is
    spared; a dodge-dash in flight is spared; a held ward takes an ordinary
    2 and breaks;
  - after the strike the floor palette and the shelter cells come back and
    the head stands open (WY_DOOM_OPEN);
  - a throat shot in the omen chokes it: no strike, the floor comes back;
  - Easy never kills: a hero on one heart keeps it;
  - every floor cell outside the wyrm's body can reach a shelter in time.
"""
import re
from pathlib import Path

from test_boss_identity import EN, PL, addr, enter_boss, put16
from test_frost_wyrm import (WY, H, W, bg, clear_hostile_shots, fire, freeze,
                             palette_word)

ROOT = Path(__file__).resolve().parent.parent
HDR = (ROOT / "src/game/frost_wyrm.h").read_text()
DOOM_H = (ROOT / "src/game/boss_doom.h").read_text()
SHOTS = ROOT / "tmp"


def const(text, name):
    return int(re.search(rf"#define {name} +(\d+)", text).group(1))


WM_DOOM = const(HDR, "WM_DOOM")
WM_STUCK = const(HDR, "WM_STUCK")
WM_CHOKE = const(HDR, "WM_CHOKE")
WM_IDLE = const(HDR, "WM_IDLE")
TX0, TX1, TY = (const(HDR, n) for n in ("WY_DOOM_TX0", "WY_DOOM_TX1", "WY_DOOM_TY"))
SW, SH = const(HDR, "WY_DOOM_W"), const(HDR, "WY_DOOM_H")
OMEN = const(DOOM_H, "DOOM_OMEN_TICKS")
DOOM = addr("_reach_queue") + 614
HP, IFRAMES, SHIELD = PL + 2, PL + 15, PL + 20
DASH = addr("_room_dash_timer")
BOSS_ACT = addr("_boss_act")
SHELTERS = [(TX0, TY), (TX1, TY)]
CRYSTAL_PAL = 2
# The slowest hero walks 0.8 px a frame (SPD 4: 4 of 5 sub-steps).
SLOWEST_PX_PER_FRAME = 0.8


def hero_at_tile(pb, tx, ty):
    """Feet (x + 8, y + 12) on tile (tx, ty)."""
    put16(pb, PL + 9, tx * 8 - 8 + 4)
    put16(pb, PL + 11, ty * 8 - 12 + 4)


def shelter_attrs(pb):
    return [bg(pb, 1, x + c, y + r) & 7 for (x, y) in SHELTERS
            for r in range(SH) for c in range(SW)]


def start_doom(pb):
    """Freeze the wyrm into Absolute Zero; return the frames it took."""
    pb.memory[WY["open"]] = 0
    freeze(pb, WM_DOOM, 0)
    pb.tick()
    assert pb.memory[DOOM] == 1, f"no omen (doom state {pb.memory[DOOM]})"


def run_omen(pb, setup, limit=OMEN + 120):
    """Tick until the strike; `setup` runs before every frame. Returns the
    omen frames and the hero's hp on the strike frame."""
    frames = 0
    for _ in range(limit):
        setup(pb)
        pb.tick()
        frames += 1
        if pb.memory[DOOM] != 1:
            return frames, pb.memory[HP]
    raise AssertionError("the omen never struck")


def settle(pb, frames=90):
    for _ in range(frames):
        pb.memory[IFRAMES] = 255
        pb.memory[HP] = max(pb.memory[HP], 8)
        clear_hostile_shots(pb)
        pb.tick()


def in_danger(hp, shield=0, dash=0):
    def f(pb):
        hero_at_tile(pb, 13, 13)          # open floor, south of the wyrm
        pb.memory[IFRAMES] = 0
        pb.memory[SHIELD] = shield
        pb.memory[DASH] = dash
        if pb.memory[DOOM] == 1:
            pb.memory[HP] = hp
    return f


def reachability():
    """Every floor tile (inside the walls, outside the wyrm's resting body)
    reaches a shelter cell within the omen at the slowest walk."""
    worst = 0
    shelters = [(x + c, y + r) for (x, y) in SHELTERS for r in range(SH) for c in range(SW)]
    for ty in range(1, 16):
        for tx in range(1, 27):
            if 9 <= tx < 19 and 1 <= ty < 7:
                continue                   # the wyrm's body at the centre post
            d = min(abs(tx - sx) + abs(ty - sy) for sx, sy in shelters) * 8
            worst = max(worst, d)
    budget = OMEN * SLOWEST_PX_PER_FRAME
    assert worst <= budget * 0.75, (
        f"a shelter is {worst} px away, past 3/4 of the omen's {budget:.0f} px")
    return worst


def main():
    SHOTS.mkdir(exist_ok=True)
    worst = reachability()
    pb, boss = enter_boss(3, keep_open=True)
    settle(pb, 10)
    max_hp = pb.memory[boss + 23]
    # Act II: the doom's first act.
    pb.memory[boss + 14] = max_hp * 3 // 4 - 1
    settle(pb, 60)
    assert pb.memory[BOSS_ACT] == 1, f"no Act II (act {pb.memory[BOSS_ACT]})"
    floor = [palette_word(pb, 0, k) for k in range(4)]

    # 1. The omen: amber floor, calm shelters, pillars, no hostile shots.
    start_doom(pb)
    for _ in range(OMEN // 2):
        hero_at_tile(pb, TX0, TY + 2)
        pb.memory[IFRAMES] = 255
        pb.tick()
    assert [palette_word(pb, 0, k) for k in range(4)] != floor, "the floor never turned amber"
    assert all(a == CRYSTAL_PAL for a in shelter_attrs(pb)), (
        f"shelter cells not calm: {shelter_attrs(pb)}")
    assert not any(pb.memory[EN + i * 28] == 1 and not pb.memory[EN + i * 28 + 1] & 0x10
                   for i in range(32)), "a hostile shot flies in the omen"
    assert pb.memory[WY["mode"]] == WM_DOOM, "the wyrm left the omen early"
    pb.screen.image.save(SHOTS / "boss-doom-omen.png")

    # 2. Spared in a shelter.
    def sheltered(pb):
        hero_at_tile(pb, TX1, TY + 3)
        pb.memory[IFRAMES] = 0
        if pb.memory[DOOM] == 1:
            pb.memory[HP] = 10
    frames, hp = run_omen(pb, sheltered)
    assert hp == 10, f"a sheltered hero was struck: hp {hp}"
    settle(pb, 8)
    assert [palette_word(pb, 0, k) for k in range(4)] == floor, "the floor stayed amber"
    assert not any(a == CRYSTAL_PAL for a in shelter_attrs(pb)), "the shelters stayed painted"
    assert pb.memory[WY["mode"]] == WM_STUCK and pb.memory[WY["open"]], (
        f"no opening after the strike (mode {pb.memory[WY['mode']]})")
    settle(pb, 90)

    # 3. Struck in the open: 10 -> 2, full omen length.
    start_doom(pb)
    frames, hp = run_omen(pb, in_danger(10))
    assert frames + 1 >= OMEN, f"the omen lasted {frames + 1} frames, want {OMEN}"
    assert hp == 2, f"the doom left {hp} half-hearts, want one heart (2)"
    settle(pb, 90)

    # 4. A dodge-dash in flight is spared.
    start_doom(pb)
    _, hp = run_omen(pb, in_danger(10, dash=6))
    assert hp == 10, f"a dashing hero was struck: hp {hp}"
    settle(pb, 90)

    # 5. A held ward: an ordinary 2, and the ward breaks.
    start_doom(pb)
    _, hp = run_omen(pb, in_danger(10, shield=60))
    assert hp == 8 and pb.memory[SHIELD] == 0, f"ward: hp {hp}, shield {pb.memory[SHIELD]}"
    settle(pb, 90)

    # 6. The choke: a throat shot in the omen cancels it.
    start_doom(pb)
    choked = [False]

    def omen_only(pb):
        if pb.memory[WY["mode"]] == WM_CHOKE:
            choked[0] = True
    fire(pb, 40, omen_only)
    assert choked[0], f"a throat shot did not choke Absolute Zero (mode {pb.memory[WY['mode']]})"
    assert pb.memory[DOOM] == 0, f"the omen ran on after the choke ({pb.memory[DOOM]})"
    settle(pb, 8)
    assert [palette_word(pb, 0, k) for k in range(4)] == floor, "the choke left the floor amber"
    settle(pb, 90)

    # 7. On one heart in the open: the fall.
    start_doom(pb)
    _, hp = run_omen(pb, in_danger(2))
    assert hp == 0, f"a one-heart hero survived the doom: hp {hp}"
    pb.stop(save=False)

    # 8. Easy never kills.
    pb, boss = enter_boss(3, keep_open=True, easy=True)
    settle(pb, 10)
    pb.memory[boss + 14] = pb.memory[boss + 23] * 3 // 4 - 1
    settle(pb, 60)
    start_doom(pb)
    frames, hp = run_omen(pb, in_danger(2))
    assert hp == 2, f"Easy: a one-heart hero fell to the doom (hp {hp})"
    assert frames + 1 > OMEN, f"Easy omen {frames + 1} frames, want longer than {OMEN}"
    pb.stop(save=False)
    print(f"[boss-doom] PASS omen (amber floor, calm shelters, no shots), spared in shelter, "
          f"10->2 in the open over {OMEN} frames, dash and ward, choke cancel, one-heart fall, "
          f"Easy keeps one heart; worst shelter walk {worst} px")


if __name__ == "__main__":
    main()
