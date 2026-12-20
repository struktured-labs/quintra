#!/usr/bin/env python3
"""Live-ROM contract for the Blood Hydra's bar v2 (#1584).

Spec: docs/superpowers/specs/2026-12-20-blood-hydra-overhaul.md
  - head pools: core damage dealt through a head spends its pool, and a spent
    head withers early; the last living head never withers;
  - Bloodtide starts on its own in Act II with no head striking; its omen
    lasts at least DOOM_OMEN_TICKS and nothing else hurts in it: no hostile
    shots, no live floor patch, no Hydraling, no striking head;
  - the island the omen picks is the farthest one within HY_ISLE_REACH of
    the hero's feet, and from every feet cell some island is within 3/4 of
    the omen at the slowest walk (8-way: both axes step together);
  - the strike: off the island above one heart -> one heart (hp 2); on it,
    spared; Easy never kills;
  - the answer: a head withered in the omen opens a second safe rectangle
    under its stump, painted calm, and a hero there is spared;
  - blood pools (BF_LAVA) pour under a stump and the floor comes back
    exactly; vents (BF_WALL) run along the south wall in Act III;
  - Hydralings: a stump sprouts a red Rope tagged as a summoned body, two an
    act at most, none in the omen.
"""
import re
from pathlib import Path

from test_boss_identity import EN, PL, addr, enter_boss, put16
from test_huge_golem import bg, clear_hostile_shots

ROOT = Path(__file__).resolve().parent.parent
H = (ROOT / "src/game/hydra_bar.h").read_text()
C = (ROOT / "src/game/hydra_bar.c").read_text()
DOOM_H = (ROOT / "src/game/boss_doom.h").read_text()


def const(name, text=H):
    return int(re.search(rf"#define {name}\s+(\d+)", text).group(1))


def carray(name):
    body = re.search(rf"{name}\[[A-Z_0-9]*\] = \{{(.*?)\}};", C, re.S).group(1)
    return [int(v) for v in re.findall(r"\d+", body)]


OMEN = const("DOOM_OMEN_TICKS", DOOM_H)
RECOVER = const("DOOM_RECOVER_TICKS", DOOM_H)
REACH = const("HY_ISLE_REACH")
LINGS = const("HY_LINGS")
ISLES = list(zip(carray("hy_isle_x"), carray("hy_isle_y"),
                 carray("hy_isle_w"), carray("hy_isle_h")))
STUMP_X = carray("stump_x")
STUMP_Y, STUMP_W, STUMP_H = (const(n, C) for n in ("STUMP_Y", "STUMP_W", "STUMP_H"))
DOOM = addr("_reach_queue") + 614
D_N = DOOM + 3
SCRATCH = addr("_reach_queue") + 646
HP, IFRAMES = PL + 2, PL + 15
BOSS_ACT = addr("_boss_act")
HEAD_HP = addr("_hy_head_hp")
HY_ISLE = addr("_hy_isle")
BF_KIND, BF_PAINTED = addr("_bf_kind"), addr("_bf_painted")
BF_TX, BF_TY, BF_W, BF_H = (addr(f"_bf_{k}") for k in ("tx", "ty", "w", "h"))
BF_LAVA, BF_WALL, BF_LIVE = 1, 5, 2
ROPE = 9                                   # ENEMY_ROPE (generated/enemies.h)
PUZZLE_TAG = 0xA5
DEAD = 5
CRYSTAL_PAL = 2
SLOWEST_PX_PER_FRAME = 0.8                 # SPD 4: 4 of 5 sub-steps
SHOTS = ROOT / "tmp"


def rope_id():
    gen = (ROOT / "src/generated/enemies.h").read_text()
    return int(re.search(r"#define ENEMY_ROPE\s+(\d+)", gen).group(1))


def hero_at_tile(pb, tx, ty):
    """Feet (x + 8, y + 12) on tile (tx, ty)."""
    put16(pb, PL + 9, tx * 8 - 8 + 4)
    put16(pb, PL + 11, ty * 8 - 12 + 4)


def heads(pb):
    return [pb.memory[SCRATCH + i * 4 + 2] for i in range(3)]


WILL_OFFSET = 42                            # test_will_max.py: player.will


def no_will(pb):
    """Keep the Will meter empty: these runs fire for long stretches, and a
    full meter turns an A press into a Will art (Wolfkin's Sword Dive flies
    the hero off the cell the scenario put it on)."""
    pb.memory[PL + WILL_OFFSET] = 0


def safe_hold(pb):
    no_will(pb)
    pb.memory[IFRAMES] = 255
    pb.memory[HP] = max(pb.memory[HP], 8)
    clear_hostile_shots(pb)


def to_act(pb, boss, act):
    top = pb.memory[boss + 23]
    pb.memory[boss + 14] = top * (4 - act) // 4 - 1
    for _ in range(60):
        safe_hold(pb)
        pb.tick()
    assert pb.memory[BOSS_ACT] == act, f"no act {act}: {pb.memory[BOSS_ACT]}"
    assert pb.memory[DOOM] != 1, "Bloodtide began with the act"


def wait_omen(pb, setup=safe_hold, limit=1500):
    for f in range(limit):
        setup(pb)
        pb.tick()
        if pb.memory[DOOM] == 1:
            return f
    raise AssertionError(f"no Bloodtide within {limit} frames "
                         f"(act {pb.memory[BOSS_ACT]}, heads {heads(pb)})")


def run_omen(pb, setup, limit=OMEN + 120):
    for f in range(1, limit):
        setup(pb)
        pb.tick()
        if pb.memory[DOOM] != 1:
            return f, pb.memory[HP]
    raise AssertionError("the omen never ended")


def lings(pb, rope):
    out = []
    for i in range(32):
        e = EN + i * 28
        if pb.memory[e] == 2 and pb.memory[e + 1] & 1 and pb.memory[e + 17] == rope:
            out.append(e)
    return out


def live_patches(pb, kind=None):
    return [s for s in range(4) if pb.memory[BF_KIND + s]
            and (kind is None or pb.memory[BF_KIND + s] == kind)
            and pb.memory[BF_PAINTED + s] == BF_LIVE]


def omen_quiet(pb, rope):
    bad = []
    if any(pb.memory[EN + i * 28] == 1 and pb.memory[EN + i * 28 + 1] & 1
           and not pb.memory[EN + i * 28 + 1] & 0x10 for i in range(32)):
        bad.append("hostile shot")
    if live_patches(pb):
        bad.append("live floor patch")
    if lings(pb, rope):
        bad.append("Hydraling")
    if any(s in (2, 3) for s in heads(pb)):
        bad.append("striking head")
    return bad


def walk(fx, fy, isle):
    x, y, w, h = isle
    gx = x - fx if fx < x else (fx - (x + w - 1) if fx > x + w - 1 else 0)
    gy = y - fy if fy < y else (fy - (y + h - 1) if fy > y + h - 1 else 0)
    return max(gx, gy) * 8


def reachability():
    """Every feet cell off the coil has an island the omen would pick within
    3/4 of the omen at the slowest walk."""
    budget = OMEN * SLOWEST_PX_PER_FRAME * 0.75
    assert REACH <= budget, f"HY_ISLE_REACH {REACH} px is past 3/4 of the omen ({budget:.0f})"
    worst = 0
    for ty in range(2, 16):
        for tx in range(1, 27):
            if 8 <= tx < 20 and ty <= 5:
                continue                    # the coil
            best = min(walk(tx, ty, isle) for isle in ISLES)
            assert best <= REACH, f"no island within {REACH} px of ({tx}, {ty})"
            worst = max(worst, best)
    return worst


def calm(pb, x, y, w, h):
    return all((bg(pb, 1, x + c, y + r) & 7) == CRYSTAL_PAL
               for r in range(h) for c in range(w))


def wake(pb, i):
    """An idle head's scales are shut (#1584): send head i at the hero now,
    so it opens (aim, strike, draw back)."""
    if pb.memory[SCRATCH + i * 4 + 2] == 0 and pb.memory[SCRATCH + i * 4 + 3] > 1:
        pb.memory[SCRATCH + i * 4 + 3] = 1


def fire_at(pb, i, frames, until=None):
    """Stand under head i and fire up; wake it whenever it idles."""
    for t in range(frames):
        h = SCRATCH + i * 4
        no_will(pb)
        pb.memory[IFRAMES] = 255
        pb.memory[HP] = max(pb.memory[HP], 8)
        clear_hostile_shots(pb)
        put16(pb, PL + 9, pb.memory[h])
        put16(pb, PL + 11, pb.memory[h + 1] + 40)
        hold_others(pb, i)
        wake(pb, i)
        # Up is held, not tapped: a tapped direction is a double-tap dash
        # (Wolfkin's Sword Dive), which carried the hero off later islands.
        if t == 0:
            pb.button_press("up")
        if t % 2 == 0:
            pb.button_press("a")
        else:
            pb.button_release("a")
        pb.tick()
        if until and until(pb):
            break
    pb.button_release("a")
    pb.button_release("up")
    pb.tick()
    return t


def hold_others(pb, i):
    """Keep the other idle heads idle (an aiming head comes over the hero
    and takes the shots meant for head i; test_huge_hydra.hold_heads)."""
    for k in range(3):
        if k != i and pb.memory[SCRATCH + k * 4 + 2] == 0:
            pb.memory[SCRATCH + k * 4 + 3] = 200


def wither_by_pool(pb, i):
    """Spend head i's pool through the real shot path: pool 1, then fire at
    the head from below until it falls."""
    pb.memory[HEAD_HP + i] = 1
    t = fire_at(pb, i, 600, until=lambda pb: heads(pb)[i] == DEAD)
    assert heads(pb)[i] == DEAD, (f"head {i} never withered (pool "
                                  f"{pb.memory[HEAD_HP + i]}, heads {heads(pb)})")
    return t


def scenario_pools():
    """A spent head withers early; the last head never does."""
    pb, boss = enter_boss(7, keep_open=True)
    try:
        for _ in range(30):
            safe_hold(pb)
            pb.tick()
        assert heads(pb).count(DEAD) == 0
        # The scales: shots on an idle head are refused.
        hp_idle = pb.memory[boss + 14]
        for t in range(120):
            safe_hold(pb)
            for k in range(3):
                if pb.memory[SCRATCH + k * 4 + 2] == 0:
                    pb.memory[SCRATCH + k * 4 + 3] = 200
            put16(pb, PL + 9, pb.memory[SCRATCH + 4])
            put16(pb, PL + 11, pb.memory[SCRATCH + 5] + 40)
            if t % 2 == 0:
                pb.button_press("up")
                pb.button_press("a")
            else:
                pb.button_release("a")
                pb.button_release("up")
            pb.tick()
        pb.button_release("a")
        pb.button_release("up")
        assert heads(pb)[1] == 0, f"the held head left its rest: {heads(pb)}"
        assert pb.memory[boss + 14] == hp_idle, "a shot on an idle (shut) head hurt"
        hp0 = pb.memory[boss + 14]
        wither_by_pool(pb, 0)
        assert pb.memory[boss + 14] < hp0, "the head's damage never reached the core"
        assert pb.memory[BOSS_ACT] == 0, "the test crossed an act"
        wither_by_pool(pb, 2)
        # The middle head is the last: its pool stops at 1 and it lives.
        pb.memory[HEAD_HP + 1] = 1
        hp1 = pb.memory[boss + 14]
        fire_at(pb, 1, 240)
        assert pb.memory[boss + 14] < hp1, "shots at the last head stopped hurting"
        assert heads(pb)[1] != DEAD, "the last head withered"
        assert pb.memory[HEAD_HP + 1] >= 1, "the last head's pool ran out"
        return pb.memory[boss + 14]
    finally:
        pb.stop(save=False)


def scenario_strike(easy=False):
    pb, boss = enter_boss(7, keep_open=True, easy=easy)
    rope = rope_id()
    try:
        to_act(pb, boss, 1)
        hero_at_tile(pb, 4, 4)
        wait_omen(pb, lambda pb: (safe_hold(pb), hero_at_tile(pb, 4, 4)))
        isle = ISLES[pb.memory[HY_ISLE]]
        want = max((walk(4, 4, i), k) for k, i in enumerate(ISLES)
                   if walk(4, 4, i) <= REACH)[1]
        assert pb.memory[HY_ISLE] == want, \
            f"the omen picked island {pb.memory[HY_ISLE]}, not the farthest in reach {want}"
        for _ in range(12):                 # the paint job: 12 cells a tick
            # Look before clearing: a shot fired this tick must be seen.
            bad = omen_quiet(pb, rope)
            assert not bad, f"in the omen: {bad}"
            safe_hold(pb)
            hero_at_tile(pb, 4, 4)
            pb.tick()
        assert calm(pb, *isle), f"island {isle} is not calm"
        pb.screen.image.save(SHOTS / f"hydra-bloodtide-omen{'-easy' if easy else ''}.png")

        def off_isle(pb):
            # Look before clearing: a shot fired last tick must be seen.
            if pb.memory[DOOM] == 1:
                q = omen_quiet(pb, rope)
                assert not q, f"in the omen: {q}"
            pb.memory[IFRAMES] = 0
            pb.memory[HP] = 2 if easy else 10
            clear_hostile_shots(pb)
            hero_at_tile(pb, 4, 4)

        frames, hp = run_omen(pb, off_isle)
        assert frames + 12 >= OMEN, f"the omen lasted {frames + 12} frames"
        hp_struck = pb.memory[HP]
        # The recover: the heads hang limp, open to fire, and nothing flies.
        for t in range(RECOVER - 4):
            if t:
                assert all(h in (0, DEAD) for h in heads(pb)), \
                    f"a head struck in the recover (tick {t}: {heads(pb)})"
                bad = omen_quiet(pb, rope)
                assert not bad, f"in the recover (tick {t}): {bad}"
            pb.memory[IFRAMES] = 255
            pb.tick()
        pb.memory[HP] = hp_struck
        if easy:
            assert hp == 2, f"Easy: a hero on one heart went to {hp}"
        else:
            assert hp == 2, f"the strike left {hp}, not one heart"
        return frames + 12
    finally:
        pb.stop(save=False)


def scenario_spared():
    pb, boss = enter_boss(7, keep_open=True)
    try:
        to_act(pb, boss, 1)
        wait_omen(pb, lambda pb: (safe_hold(pb), hero_at_tile(pb, 13, 9)))
        x, y, w, h = ISLES[pb.memory[HY_ISLE]]

        def on_isle(pb):
            pb.memory[IFRAMES] = 0
            pb.memory[HP] = 10
            clear_hostile_shots(pb)
            hero_at_tile(pb, x + w // 2, y + h // 2)

        _, hp = run_omen(pb, on_isle)
        assert hp == 10, f"a hero on the island lost HP ({hp})"
    finally:
        pb.stop(save=False)


def scenario_answer():
    """A head withered in the omen opens a second island under its stump."""
    pb, boss = enter_boss(7, keep_open=True)
    try:
        to_act(pb, boss, 1)                 # Act II: the left head withered
        alive = [i for i, s in enumerate(heads(pb)) if s != DEAD]
        assert len(alive) == 2, f"Act II heads: {heads(pb)}"
        wait_omen(pb, lambda pb: (safe_hold(pb), hero_at_tile(pb, 13, 9)))
        assert pb.memory[D_N] == 1
        target = alive[-1]
        wither_by_pool(pb, target)
        assert pb.memory[DOOM] == 1, "the wither ended the omen"
        assert pb.memory[D_N] == 2, f"no second island ({pb.memory[D_N]} rects)"
        sx = STUMP_X[target]
        for _ in range(12):
            safe_hold(pb)
            pb.tick()
        assert calm(pb, sx, STUMP_Y, STUMP_W, STUMP_H), "the stump island is not calm"
        pb.screen.image.save(SHOTS / "hydra-bloodtide-answer.png")

        def on_stump(pb):
            no_will(pb)
            pb.memory[IFRAMES] = 0
            pb.memory[HP] = 10
            clear_hostile_shots(pb)
            hero_at_tile(pb, sx + 1, STUMP_Y + 2)

        _, hp = run_omen(pb, on_stump)
        assert hp == 10, f"a hero on the stump island lost HP ({hp})"
        return target
    finally:
        pb.stop(save=False)


def scenario_splash():
    """Splash reaches the core without a shot's box, so it asks hydra_shut
    (as spells, the Vortex, Will arts and the hookshot do): with every head
    idle the blasts take nothing; with a head open they take HP, and the
    damage spends that open head's pool."""
    from test_harkstone import plant_splash
    pb, boss = enter_boss(7, keep_open=True)
    tell = int(re.search(r"#define HH_TELL\s+(\d+)",
                         (ROOT / "src/game/hydra_huge.c").read_text()).group(1))

    def blasts(open_head, count=12):
        lost = 0
        for _ in range(count):
            e = None
            for f in range(10):
                safe_hold(pb)
                if f == 0:
                    pb.memory[boss + 14] = 240      # Act I: no act change
                for k in range(3):
                    if k != open_head:
                        pb.memory[HEAD_HP + k] = 40     # no head withers
                    h = SCRATCH + k * 4
                    if k == open_head:
                        pb.memory[h + 2], pb.memory[h + 3] = 1, tell   # HH_AIM
                    else:
                        pb.memory[h + 2], pb.memory[h + 3] = 0, 255    # HH_IDLE
                if f == 1:
                    e = plant_splash(pb, boss)
                hp = pb.memory[boss + 14]
                pb.tick()
                lost += max(0, hp - pb.memory[boss + 14])
            if e is not None and pb.memory[e] == 1:
                pb.memory[e] = pb.memory[e + 1] = 0
        return lost

    try:
        for _ in range(30):
            safe_hold(pb)
            pb.tick()
        shut = blasts(None)
        pb.memory[HEAD_HP + 1] = 200
        opened = blasts(1)
        pool = pb.memory[HEAD_HP + 1]
    finally:
        pb.stop(save=False)
    assert shut == 0, f"splash took {shut} HP off a Hydra with every head shut"
    assert opened > 0, ("splash on the open Hydra took no HP: the shut run "
                        "proves nothing if the blast never reaches the core")
    assert pool == 200 - opened, (
        f"the open head's pool is {pool} after {opened} splash damage from 200")
    return opened


def scenario_floor_and_lings():
    """Pools pour under a stump and restore exactly; Hydralings rise, two an
    act, red and tagged; vents run in Act III."""
    pb, boss = enter_boss(7, keep_open=True)
    rope = rope_id()
    try:
        before = {(x, y): (bg(pb, 0, x, y), bg(pb, 1, x, y))
                  for x in range(STUMP_X[0], STUMP_X[0] + STUMP_W)
                  for y in range(STUMP_Y, STUMP_Y + 2)}
        to_act(pb, boss, 1)
        pool_seen = ling_max = spawned = 0
        prev = set()
        # Hold the doom off: this scenario is the floor and the adds. (The
        # omen's amber is left on the floor palette; the tile check below
        # reads the map, not colours.)
        for f in range(1500):
            safe_hold(pb)
            hero_at_tile(pb, 24, 14)
            pb.memory[DOOM] = 0 if pb.memory[DOOM] == 1 else pb.memory[DOOM]
            pb.tick()
            if live_patches(pb, BF_LAVA):
                pool_seen += 1
            ls = lings(pb, rope)
            ling_max = max(ling_max, len(ls))
            spawned += len(set(ls) - prev)      # a slot newly a Hydraling
            prev = set(ls)
            for e in ls:
                assert pb.memory[e + 2] == PUZZLE_TAG, \
                    f"a Hydraling is not tagged as summoned ({pb.memory[e + 2]:#x})"
        assert pool_seen, "no blood pool under the stump"
        ls_now = lings(pb, rope)
        risen = pb.memory[addr("_hy_lings_risen")]
        # Counted from the entity table, not the game's own counter, which
        # is the one ling_rise gates on.
        assert 1 <= spawned <= LINGS, f"{spawned} Hydralings rose this act"
        assert ling_max <= LINGS, f"{ling_max} Hydralings at once"
        for e in ls_now:
            assert pb.memory[e + 13] == 4, "a Hydraling is not red"
        # The pools drain: the floor is back exactly.
        for _ in range(400):
            safe_hold(pb)
            hero_at_tile(pb, 24, 14)
            pb.memory[addr("_hy_lings_risen")] = LINGS
            pb.tick()
            if not live_patches(pb) and not any(pb.memory[BF_KIND + s] for s in range(4)):
                break
        after = {k: (bg(pb, 0, *k), bg(pb, 1, *k)) for k in before}
        assert after == before, "the floor under the pool is not as it was"
        # Act III adds the vents along the south wall (BF_WALL).
        to_act(pb, boss, 2)
        vent_seen = 0
        for _ in range(900):
            safe_hold(pb)
            hero_at_tile(pb, 10, 10)
            pb.memory[DOOM] = 0 if pb.memory[DOOM] == 1 else pb.memory[DOOM]
            pb.tick()
            vent_seen += bool(live_patches(pb, BF_WALL))
        assert vent_seen, "no vent in Act III"
        return pool_seen, spawned, vent_seen
    finally:
        pb.stop(save=False)


def main():
    SHOTS.mkdir(exist_ok=True)
    worst = reachability()
    hp_after = scenario_pools()
    frames = scenario_strike()
    scenario_strike(easy=True)
    scenario_spared()
    target = scenario_answer()
    splash = scenario_splash()
    pools, risen, vents = scenario_floor_and_lings()
    print(f"[hydra-bloodtide] PASS pools wither heads early, never the last "
          f"(core {hp_after}); omen {frames} frames, quiet; islands within "
          f"{worst} px of every feet cell; strike to one heart, island spared, "
          f"Easy keeps a heart; head {target} withered in the omen opens its "
          f"stump island; splash turned by shut heads, {splash} HP through an "
          f"open one (its pool); blood pools pour and drain exactly ({pools} live "
          f"frames); {risen} red Hydralings this act; Act III vents live {vents} frames")


if __name__ == "__main__":
    main()
