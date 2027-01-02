#!/usr/bin/env python3
"""#2087: the triple shot (Formation) lasts longer and drops more often.

Carmelo (beta261): spawn it more often and make it last much longer.

- Duration: a Formation Capsule starts at 180 beats (24 s; it was 90, 12 s).
  A Colossus or mini-boss room clips it to 75 beats (10 s; it was 60).
- Easy with the Sun Censer stretches 180 to 281 beats, past a byte: it holds
  at 255 instead of wrapping round to 25 (pu_base_duration).
- Drop rate: kills whose drop byte lands in the Normal Capsule band, each
  with its own pinned RNG stream, pay Formation at least FORMATION_MIN of
  the time. This counts what monsters actually pay, the never-twice-running
  rule included: about 21% now, about 10% before #2087.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_magic import RUN, arena  # noqa: E402
from test_powerup_ceremony import (POWERUP, RUN_TIMER, bands,  # noqa: E402
                                   kinds)
from test_stage_perks_slice3 import (ENTITIES, PU_ID, PU_TICKS, RNG,  # noqa: E402
                                     ROLL_DROP, SUN, plant, put_fix8,
                                     set_perks)
from test_will_max import PLAYER, addr, boot  # noqa: E402

FORMATION = 4
RS_DIFFICULTY = 26
BOSS_FLAG = addr("_procgen_current_room_is_boss")
KILLS = 200
FORMATION_MIN = 0.15
LAG = 1


def collect_formation(pb):
    """Plant a Formation Capsule on the hero; return the peak timer."""
    pb.memory[PU_ID] = 0
    pb.memory[PU_TICKS] = 0
    e = plant(pb, 0, 3, 3, 35, POWERUP, FORMATION)
    pb.memory[e + 13] = 5
    peak = 0
    for _ in range(30):
        pb.tick()
        if pb.memory[PU_ID] == FORMATION:
            peak = max(peak, pb.memory[PU_TICKS])
    assert peak, "Formation Capsule was not collected"
    return peak


def check_duration(pb):
    arena(pb)
    set_perks(pb, 0)
    normal = collect_formation(pb)
    assert abs(normal - 180) <= LAG, f"Formation lasts {normal} beats, want 180"
    pb.memory[BOSS_FLAG] = 1
    pb.tick(4)
    clipped = pb.memory[PU_TICKS]
    pb.memory[BOSS_FLAG] = 0
    assert 75 - 2 <= clipped <= 75, f"boss room clipped Formation to {clipped}, want 75"

    arena(pb)
    pb.memory[RUN + RS_DIFFICULTY] = 1
    set_perks(pb, SUN)
    try:
        stretched = collect_formation(pb)
    finally:
        pb.memory[RUN + RS_DIFFICULTY] = 0
        set_perks(pb, 0)
    assert stretched >= 255 - LAG, (
        f"Easy + Sun Censer Formation {stretched} beats: the timer wrapped past 255")
    pb.memory[PU_ID] = 0
    pb.memory[PU_TICKS] = 0
    return normal, clipped, stretched


def capsule_seed(rnd, lo, hi):
    """A fresh rng_state whose next xorshift32 byte lies in [lo, hi)."""
    while True:
        x = rnd.getrandbits(32) or 1
        y = x ^ ((x << 13) & 0xFFFFFFFF)
        y ^= y >> 17
        y ^= (y << 5) & 0xFFFFFFFF
        if lo <= (y & 0xFF) < hi:
            return x


def one_kill(pb, seed):
    """test_powerup_ceremony.one_kill with the whole stream pinned."""
    rolled = []
    arena(pb)
    now = (pb.memory[RUN_TIMER] | pb.memory[RUN_TIMER + 1] << 8) + 11
    pb.memory[RUN_TIMER], pb.memory[RUN_TIMER + 1] = now & 0xFF, (now >> 8) & 0xFF
    bank, at = ROLL_DROP >> 16, ROLL_DROP & 0xFFFF

    def pin(_ctx):
        rolled.append(1)
        for i in range(4):
            pb.memory[RNG + i] = (seed >> (8 * i)) & 0xFF
    for i in range(1, 32):
        pb.memory[ENTITIES + i * 28] = 0
    pb.hook_register(bank, at, pin, None)
    got = []
    try:
        enemy = plant(pb, 1, 2, 7, 40, 0, hitbox=0x88)
        pb.memory[enemy + 14] = 1
        shot = plant(pb, 2, 1, 0x13, 33, 0, hitbox=0x77, dmg=20)
        pb.memory[shot + 14], pb.memory[shot + 16] = 1, 30
        x = pb.memory[PLAYER + 9]
        for e in (enemy, shot):
            put_fix8(pb, e + 2, x + 44)
        for _ in range(12):
            pb.tick()
            got = kinds(pb)
            if got:
                break
    finally:
        pb.hook_deregister(bank, at)
    return rolled, got


def check_drop_rate(pb):
    b = bands()
    lo = (b["HEART_DROP_NORMAL"] + b["COIN_DROP_NORMAL"] + b["STAT_ORB_DROP_NORMAL"]
          + b["SURGE_DROP_NORMAL"] + b["WILDCARD_DROP_NORMAL"])
    hi = lo + b["CAPSULE_DROP_NORMAL"]
    rnd = random.Random(2087)
    faces = []
    while len(faces) < KILLS:
        seed = capsule_seed(rnd, lo, hi)
        for _ in range(4):
            rolled, got = one_kill(pb, seed)
            if rolled:
                break
        assert rolled, "planted kills never rolled a drop"
        assert got and got[0][0] == POWERUP, f"capsule byte paid {got}"
        faces.append(got[0][1])
    share = faces.count(FORMATION) / len(faces)
    assert share >= FORMATION_MIN, (
        f"Formation is {100 * share:.0f}% of {len(faces)} Capsules, want "
        f"{100 * FORMATION_MIN:.0f}%+: {sorted((f, faces.count(f)) for f in set(faces))}")
    return share, faces


def main():
    pb = boot(1)
    try:
        normal, clipped, stretched = check_duration(pb)
        share, faces = check_drop_rate(pb)
    finally:
        pb.stop(save=False)
    print(f"[formation-uptime] PASS Formation {normal} beats ({normal * 8 / 60:.0f} s), "
          f"boss {clipped}, Easy+Sun {stretched}; {100 * share:.0f}% of "
          f"{len(faces)} Capsules (#2087)")


if __name__ == "__main__":
    main()
