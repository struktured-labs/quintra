#!/usr/bin/env python3
"""Live-ROM contract (#1306, #1883): a boss's bullets are drawn, in every act.

The hardware has 40 OBJ and draws 10 on a line. A Colossus drawn from many
sprites takes slots before the generic pass, so the fight's own hostile shots
compete for the rest. When they lose, the player dodges something they cannot
see. Measured in #1306: a 4x6 Duskharrow (24 OBJ) left 14.5% of hostile
shot-frames undrawn, and four-segment Hydra necks (24 OBJ) 8.3%.

Until #1883 this looked at three bosses' first acts on Normal. The later acts
were worse: the line cap counted sprites in 16-line windows, so it hid bullets
on lines that had room (the Sun Golem, the Briar Crown, the Hydra).

Every boss, on Normal and on Easy, plays its four acts in one run, FRAMES of
each, on STARTS runs that differ in seed and in the moment the count starts.
The hero is safe and stands still. An act is reached the way a fight reaches
it, by the boss's HP crossing 75, 50 and 25%, and HP is then held there. Hexa
Dragmar's are its three head phases and the open heart, won as its own tests
win them.

A hostile projectile on screen counts once a frame, and is undrawn when no
visible OBJ sits within 10 px of it. Two things are asked:

  * the undrawn share of each act stays within LIMIT, or within KNOWN where a
    boss still fails: those limits are what the act measures today, so that it
    gets no worse;
  * the cap hides next to no bullet that would have fitted: ROOM_LIMIT.

The Unnamer's Acts III and IV open with the Refusal's ring, which no other
bullet joins, so holding HP there watched the ring and never the fight after
it, where 6.3% of his shots went undrawn (#1910). Those two acts are counted
from the moment the ring breaks (RF_DONE, his own end of it).
"""
import collections
import os
from concurrent.futures import ProcessPoolExecutor

import test_hexa_dragmar as hexa
from test_boss_identity import PL, addr, enter_boss

EN, CX, CY = addr("_entities"), addr("_room_camera_x"), addr("_room_camera_y")
HID, ACT = addr("_oam_cap_hid_y"), addr("_boss_act")
RF_STATE, RF_DONE, UNNAMER = addr("_rf_state"), 5, 8
FRAMES = 700
STARTS = 3
SETTLE = 174            # frames from an act's first to the first counted
LIMIT = 3.0             # percent of hostile shot-frames undrawn
ROOM_LIMIT = 0.5        # percent hidden by the cap though all eight lines had room
# Starts where three are too few to read ROOM_LIMIT: the Blood Hydra on
# Normal, Act I, hides an OBJ 5 frames at a time, 0.17% of three starts'
# shot-frames. Over twelve (#1997, Dec 29) main had 0.32% (0 to 0.70 a start),
# the faster bullets 0.26% (0 to 1.03); three read 0.16% and 0.52%.
MORE_STARTS = {(7, False): 12}
MIN_SHOTS = 300
JOBS = int(os.environ.get("QUINTRA_VISIBILITY_JOBS", "4"))
HEXA = 9
NAMES = ("Harkstone", "Briar Crown", "Kiln King", "Rimeweaver", "Bogheart",
         "Duskharrow", "Sun Golem", "Hydra", "The Unnamer", "Hexa Dragmar")
# (boss, easy): the four acts' limits, where an act is over LIMIT or close to it.
# A little over the worst of five sets of seeds on Dec 27: Duskharrow Normal
# 0.9, 1.0, 1.5, 4.3 (all fifteen runs together 2.2 in Act IV; 6 to 15 before he
# stopped taking OBJ for blank cells, dusk_draw.c); the Kiln King Normal 0.0, 0.7, 2.8, 2.9 (a shot's first frame or
# two, before its sprite, on few shots).
KNOWN = {
    (2, False): (3.0, 3.0, 3.5, 3.5),
    (5, False): (3.0, 3.0, 3.0, 6.0),
}


def count(pb, tally):
    """One frame's hostile shots: on screen, undrawn, undrawn with room."""
    m = pb.memory
    cx, cy = m[CX], m[CY]
    oam = [(m[0xFE01 + i * 4], m[0xFE00 + i * 4]) for i in range(40)]
    shown = [(x, y) for x, y in oam if 0 < y < 160]
    lines = [0] * 176
    for _x, y in shown:
        for line in range(y, y + 8):
            lines[line] += 1
    hidden = [(oam[i][0], m[HID + i]) for i in range(40) if m[HID + i]]
    for i in range(32):
        e = EN + i * 28
        flags = m[e + 1]
        if m[e] != 1 or not flags & 1 or flags & 0x10:
            continue                               # live hostile projectiles only
        x = (m[e + 3] | m[e + 4] << 8) - cx + 8
        y = (m[e + 7] | m[e + 8] << 8) - cy + 16
        if not (8 <= x < 168 and 16 <= y < 144):
            continue
        tally["shots"] += 1
        if any(abs(ox - x) <= 10 and abs(oy - y) <= 10 for ox, oy in shown):
            continue
        tally["undrawn"] += 1
        tally["room"] += any(abs(ox - x) <= 10 and abs(oy - y) <= 10
                             and max(lines[oy:oy + 8]) < 10 for ox, oy in hidden)


def colossus(stage, easy, k):
    pb, core = enter_boss(stage, keep_open=True, clock=171 + 5 * k, easy=easy)
    m = pb.memory

    def play(frames, hp=0, tally=None):
        for _ in range(frames):
            m[PL + 15] = 255                       # i-frames: the probe lives
            m[PL + 2] = m[PL + 1]
            if hp:
                m[core + 14] = hp
            pb.tick()
            if tally is not None:
                count(pb, tally)

    play(60)
    full = m[core + 23] or m[core + 14]
    acts = []
    for act in range(4):
        hp = max(1, full * (4 - act) // 4 - 2) if act else 0
        play(SETTLE + 67 * k, hp)
        if m[ACT] != act:
            raise SystemExit(f"{NAMES[stage]}: act {act + 1} never began (boss_act {m[ACT]})")
        if stage == UNNAMER and act >= 2:
            m[RF_STATE] = RF_DONE                  # count the fight after the ring
        acts.append(collections.Counter())
        play(FRAMES, hp, acts[-1])
    pb.stop(save=False)
    return acts


def dragmar(easy, k):
    pb = hexa.qualified_sanctum()
    m = pb.memory
    m[hexa.RS + 26] = int(easy)
    at = ((150, 150), (60, 60), (150, 200))[k]
    acts = []
    for act in range(4):
        if act:
            hexa.clear_to_phase(pb, act)
        acts.append(collections.Counter())
        for f in range(SETTLE + 67 * k + FRAMES):
            hexa.hold_safe(pb)
            m[PL + 9], m[PL + 10], m[PL + 11], m[PL + 12] = at[0], 0, at[1], 0
            pb.tick()
            if f >= SETTLE + 67 * k:
                count(pb, acts[-1])
    pb.stop(save=False)
    return acts


def run(job):
    stage, easy, k = job
    return job, dragmar(easy, k) if stage == HEXA else colossus(stage, easy, k)


def main():
    total = collections.defaultdict(lambda: [collections.Counter() for _ in range(4)])
    jobs = [(s, e, k) for s in range(len(NAMES)) for e in (False, True)
            for k in range(MORE_STARTS.get((s, e), STARTS))]
    with ProcessPoolExecutor(JOBS) as pool:
        for (stage, easy, _k), acts in pool.map(run, jobs):
            for act, tally in enumerate(acts):
                total[stage, easy][act].update(tally)
    fails = []
    for (stage, easy), acts in total.items():
        who = f"{NAMES[stage]}, {'Easy' if easy else 'Normal'}"
        limits = KNOWN.get((stage, easy), (LIMIT,) * 4)
        shares = [100 * t["undrawn"] / max(1, t["shots"]) for t in acts]
        room = [100 * t["room"] / max(1, t["shots"]) for t in acts]
        print(f"  {who:22} undrawn " + " ".join(f"{s:5.1f}" for s in shares)
              + "   hidden with room " + " ".join(f"{s:4.1f}" for s in room)
              + "   shots " + " ".join(f"{t['shots']:6}" for t in acts))
        for act in range(4):
            if acts[act]["shots"] < MIN_SHOTS:
                fails.append(f"{who} act {act + 1}: only {acts[act]['shots']} shot-frames")
            if shares[act] > limits[act]:
                fails.append(f"{who} act {act + 1}: {shares[act]:.1f}% of hostile shot-frames "
                             f"undrawn (max {limits[act]})")
            if room[act] > ROOM_LIMIT:
                fails.append(f"{who} act {act + 1}: the cap hid {room[act]:.1f}% of them on "
                             f"lines with room (max {ROOM_LIMIT})")
    for f in fails:
        print("  FAIL", f)
    print(f"[boss-shot-visibility] {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
