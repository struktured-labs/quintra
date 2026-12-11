#!/usr/bin/env python3
"""Lane-13 odd bodies (docs/superpowers/specs/2026-12-07-odd-monsters.md).

Per monster: stage homes, movement, a telegraphed attack, damage to the
hero, killable, loot. Then each body is dropped into a real stage-entry room
(checkpoint from `make stage-states`) to prove its bank-1 art is resident,
and frames are written to tmp/odd_capture/ (PNG + GIF).

  uv run --with pyboy --with pillow python scripts/test_odd_monsters.py
"""
import os
import re
import sys
from pathlib import Path

from pyboy import PyBoy
from quintra_new_monsters import (
    boot, spawn_arena, poke_enemy, pos, slot, ENTITIES, PLAYER, ENTITY_SIZE,
    OFF_X, OFF_Y, OFF_AI2, OFF_HP, OFF_ID,
)
from test_will_max import addr, put16, ROM

ROOT = Path(__file__).resolve().parent.parent
CAP = ROOT / "tmp" / "odd_capture"
STATES = ROOT / "tmp" / "stage-states"

HOPPER, GLAIVE, CENSER = 45, 46, 47
MOLE, KNIGHT, WEAVER = 48, 49, 50
ALL = (HOPPER, GLAIVE, CENSER, MOLE, KNIGHT, WEAVER)
NAMES = {HOPPER: "cinder_hopper", GLAIVE: "rim_glaive", CENSER: "hollow_censer",
         MOLE: "grave_mole", KNIGHT: "glass_knight", WEAVER: "rune_weaver"}
PALS = {HOPPER: 4, GLAIVE: 3, CENSER: 6, MOLE: 7, KNIGHT: 3, WEAVER: 4}
# stage index -> odd bodies homed there (content/src/stages.rs)
HOMES = {HOPPER: {2}, GLAIVE: {3}, CENSER: {5}, MOLE: {7}, KNIGHT: {6}, WEAVER: {8}}
AUX_ODD = 0xF8
FX_SHADOW = 0xD5
FX_DOT = 0xD6
SHOT_BOULDER, SHOT_LANCE, SHOT_MINE = 2, 3, 4
EF_ON_SCREEN = 0x04
P_HP, P_IFRAMES = 2, 15   # player_state_t offsets
RS_SCORE = 14             # run_state_t.score

FAILS = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def defs():
    src = (ROOT / "src/generated/enemies.c").read_text()
    out = {}
    for m in re.finditer(r"\.id=(\d+), .*?\.hp=(\d+), \.damage=(\d+)", src, re.S):
        out[int(m.group(1))] = (int(m.group(2)), int(m.group(3)))
    return out


def pools():
    src = (ROOT / "src/generated/stages.c").read_text()
    body = src.split("stage_pool_ids[N_STAGES][STAGE_POOL_MAX] = {")[1]
    body = body.split("};")[0]
    rows = re.findall(r"\{([^}]*)\}", body)
    ns = re.search(r"stage_pool_n\[N_STAGES\] = \{([^}]*)\}", src).group(1)
    ns = [int(v) for v in ns.split(",")]
    return [[int(v) for v in r.split(",")][:ns[i]] for i, r in enumerate(rows)]


def entities(pb):
    for i in range(32):
        e = slot(i)
        if pb.memory[e + 1] & 1:
            yield i, e


def big_shots(pb):
    return [e for _, e in entities(pb)
            if pb.memory[e] == 1 and pb.memory[e + 17 + 6] == AUX_ODD
            and not pb.memory[e + 1] & 0x10]


def hostile_shots(pb):
    return [e for _, e in entities(pb)
            if pb.memory[e] == 1 and not pb.memory[e + 1] & 0x10]


def shadows(pb, tag=FX_SHADOW):
    return [e for _, e in entities(pb)
            if pb.memory[e] == 4 and pb.memory[e + 17] == tag]


def shots_of(pb, kind):
    return [e for e in big_shots(pb) if pb.memory[e + 17] == kind]


def plain_hostile(pb):
    return [e for e in hostile_shots(pb) if pb.memory[e + 17 + 6] != AUX_ODD]


def safe(pb):
    pb.memory[PLAYER + P_IFRAMES] = 120
    pb.memory[PLAYER + P_HP] = max(pb.memory[PLAYER + P_HP], 12)


def poke_odd(pb, eid, x, y, d, i=0, **ai):
    hp, dmg = d[eid]
    e = poke_enemy(pb, eid, x, y, hp=hp, i=i, hitbox=0xDD, damage=dmg)
    pb.memory[e + 12] = 112
    pb.memory[e + 13] = PALS[eid]
    for k, v in ai.items():
        pb.memory[e + 17 + int(k[1:])] = v
    return e


def runs(seq, value):
    """Lengths of consecutive runs of `value` in seq."""
    out, n = [], 0
    for v in seq:
        if v == value:
            n += 1
        elif n:
            out.append(n)
            n = 0
    if n:
        out.append(n)
    return out


# ------------------------------------------------------------ per monster

def test_hopper(d):
    print("[cinder hopper] leap + shockwave")
    pb = boot(0)
    spawn_arena(pb)
    e = poke_odd(pb, HOPPER, 32, 32, d)
    phases, xs, ys, shadow_in_tell, waves = [], [], [], 0, 0
    prev = 0
    for _ in range(260):
        safe(pb)
        pb.tick()
        ph = pb.memory[e + OFF_AI2]
        phases.append(ph)
        xs.append(pos(pb, e, OFF_X))
        ys.append(pos(pb, e, OFF_Y))
        if ph == 1 and shadows(pb):
            shadow_in_tell += 1
        if ph == 3 and pb.memory[e + 18] < 4:
            # Slots below the hopper were already walked this frame, so the
            # ring finishes appearing on the next one: take the peak.
            waves = max(waves, len(hostile_shots(pb)))
        prev = ph
    pb.stop(save=False)
    tell = runs(phases, 1)
    check(bool(tell) and min(tell) >= 24, f"crouch tell >= 24 frames ({tell})")
    check(shadow_in_tell >= 20, f"landing shadow shown during tell ({shadow_in_tell})")
    check(2 in phases and 3 in phases, f"leaps and lands (phases {sorted(set(phases))})")
    travel = (max(xs) - min(xs)) + (max(ys) - min(ys))
    check(travel >= 24, f"leap covers ground ({travel}px)")
    check(waves >= 8, f"landing shockwave throws an 8-ember ring ({waves})")


def test_glaive(d):
    print("[rim glaive] wall-hug + returning glaive")
    pb = boot(0)
    spawn_arena(pb)
    # On the top rim, attack clock primed, hero lined up below.
    e = poke_odd(pb, GLAIVE, 40, 8, d, a5=99, a3=0x80)
    put16(pb, PLAYER + 9, 38)
    put16(pb, PLAYER + 11, 88)
    phases, ys, shot_seen, returned = [], [], 0, False
    hp0 = None
    for f in range(220):
        if hp0 is None:
            safe(pb)
        pb.tick()
        put16(pb, PLAYER + 9, 38)
        put16(pb, PLAYER + 11, 88)
        phases.append(pb.memory[e + OFF_AI2])
        shots = big_shots(pb)
        if shots and not shot_seen:
            shot_seen = f
            s = shots[0]
            check(pb.memory[s + 17] == 1, "shot is the glaive kind")
            # let the blade reach the hero: drop i-frames once it is out
            pb.memory[PLAYER + P_IFRAMES] = 0
            pb.memory[PLAYER + P_HP] = 12
            hp0 = 12
        if shots:
            ys.append(pos(pb, shots[0], OFF_Y))
            if pb.memory[shots[0] + 15] == 1:
                returned = True
    hp1 = pb.memory[PLAYER + P_HP]
    pb.stop(save=False)
    tell = runs(phases, 1)
    check(bool(tell) and tell[0] >= 24, f"rear-up tell >= 24 frames ({tell})")
    check(shot_seen > 0, f"glaive thrown (frame {shot_seen})")
    check(len(ys) > 4 and max(ys) - ys[0] >= 12, f"glaive flies down the lane ({ys[:1]}..{max(ys) if ys else None})")
    check(hp0 is not None and hp1 < hp0, f"glaive hurts the hero ({hp0} -> {hp1})")

    # Return path with the hero out of the lane.
    pb = boot(0)
    spawn_arena(pb)
    e = poke_odd(pb, GLAIVE, 40, 8, d, a5=99, a3=0x80)
    put16(pb, PLAYER + 9, 38)
    put16(pb, PLAYER + 11, 88)
    seen = gone = 0
    for f in range(260):
        safe(pb)
        pb.tick()
        if f > 30:  # step aside once the throw is committed
            put16(pb, PLAYER + 9, 120)
        shots = big_shots(pb)
        if shots:
            seen += 1
            if pb.memory[shots[0] + 15] == 1:
                returned = True
        elif seen and not gone:
            gone = f
    pb.stop(save=False)
    check(returned, "glaive turns back to its thrower")
    check(gone > 0, f"glaive is caught / despawns (frame {gone})")


def test_censer(d):
    print("[hollow censer] figure-8 + homing orb")
    pb = boot(0)
    spawn_arena(pb)
    e = poke_odd(pb, CENSER, 64, 40, d, a6=8, a4=5, a5=140, a3=0x80)
    put16(pb, PLAYER + 9, 64)
    put16(pb, PLAYER + 11, 104)
    phases, xs, ys, orb, dists = [], [], [], None, []
    for f in range(200):
        safe(pb)
        pb.tick()
        phases.append(pb.memory[e + OFF_AI2])
        xs.append(pos(pb, e, OFF_X))
        ys.append(pos(pb, e, OFF_Y))
        shots = big_shots(pb)
        if shots and orb is None:
            orb = shots[0]
            check(pb.memory[orb + 17] == 0, "shot is the orb kind")
        if orb is not None and pb.memory[orb + 1] & 1:
            ox, oy = pos(pb, orb, OFF_X), pos(pb, orb, OFF_Y)
            dists.append(abs(ox - 64) + abs(oy - 104))
    tell = runs(phases, 1)
    check(bool(tell) and tell[0] >= 30, f"ring tell >= 30 frames ({tell})")
    check(orb is not None, "orb released")
    check(len(dists) > 10 and dists[-1] < dists[0], f"orb homes on the hero ({dists[:1]} -> {dists[-1:]})")
    # Three player shots pop the orb.
    pb2 = boot(0)
    spawn_arena(pb2)
    e = poke_odd(pb2, CENSER, 64, 40, d, a6=8, a4=5, a5=140, a3=0x80)
    put16(pb2, PLAYER + 9, 120)
    put16(pb2, PLAYER + 11, 120)
    orb = None
    for _ in range(80):
        safe(pb2)
        pb2.tick()
        shots = big_shots(pb2)
        if shots:
            orb = shots[0]
            break
    hits = 0
    for k in range(6):
        if orb is None or not pb2.memory[orb + 1] & 1:
            break
        poke_player_shot(pb2, pos(pb2, orb, OFF_X) + 3, pos(pb2, orb, OFF_Y) + 3, slot_hint=30)
        hits += 1
        for _ in range(12):
            safe(pb2)
            pb2.tick()
    alive = orb is not None and pb2.memory[orb + 1] & 1 and pb2.memory[orb] == 1 \
        and pb2.memory[orb + 23] == AUX_ODD
    pb2.stop(save=False)
    check(orb is not None and not alive and hits == 3, f"orb pops on the third shot ({hits} shots)")
    travel = (max(xs) - min(xs)) + (max(ys) - min(ys))
    pb.stop(save=False)
    check(travel >= 8, f"figure-8 drift ({travel}px)")


def hero_at(pb, x, y):
    put16(pb, PLAYER + 9, x)
    put16(pb, PLAYER + 11, y)


def test_mole(d):
    print("[grave mole] burrow + split boulder")
    pb = boot(0)
    spawn_arena(pb)
    e = poke_odd(pb, MOLE, 24, 24, d, a5=50, a3=0x80)
    hero_at(pb, 112, 96)
    phases, boulder, shards, hp0, hp1 = [], None, 0, None, None
    hidden_frames = mound_frames = 0
    hid_hp = hit_while_hidden = None
    surfaced_at = None
    start = (pos(pb, e, OFF_X), pos(pb, e, OFF_Y))
    for f in range(420):
        if hp0 is None:
            safe(pb)
        pb.tick()
        hero_at(pb, 112, 96)
        ph = pb.memory[e + OFF_AI2]
        phases.append(ph)
        b = shots_of(pb, SHOT_BOULDER)
        if b and boulder is None:
            boulder = f
            pb.memory[PLAYER + P_IFRAMES] = 0
            pb.memory[PLAYER + P_HP] = 12
            hp0 = 12
        if boulder is not None and not b:
            shards = max(shards, len(plain_hostile(pb)))
        if hp0 is not None and hp1 is None and pb.memory[PLAYER + P_HP] < hp0:
            hp1 = pb.memory[PLAYER + P_HP]
        if hp1 is not None:
            safe(pb)
        if ph == 4:
            hidden_frames += 1
            if pb.memory[e + 1] & EF_ON_SCREEN:
                hidden_frames = -999
            if shadows(pb):
                mound_frames += 1
            if hid_hp is None and hidden_frames == 10:
                # A shot right on the buried body must pass through.
                hid_hp = pb.memory[e + OFF_HP]
                poke_player_shot(pb, pos(pb, e, OFF_X) + 4, pos(pb, e, OFF_Y) + 4, dmg=4)
            if hid_hp is not None and hidden_frames == 16:
                hit_while_hidden = pb.memory[e + OFF_HP] < hid_hp
        if surfaced_at is None and phases[-2:] == [5, 0]:
            surfaced_at = (pos(pb, e, OFF_X), pos(pb, e, OFF_Y))
            check(bool(pb.memory[e + 1] & EF_ON_SCREEN), "surfaces targetable again")
    pb.stop(save=False)
    tell = runs(phases, 1)
    check(bool(tell) and tell[0] >= 24, f"boulder tell >= 24 frames ({tell})")
    check(boulder is not None, f"boulder lobbed (frame {boulder})")
    check(shards >= 4, f"boulder bursts into four shards ({shards})")
    check(hp1 is not None and hp1 < 12, f"boulder/shards hurt the hero (12 -> {hp1})")
    check(hidden_frames >= 30, f"buried with EF_ON_SCREEN clear ({hidden_frames} frames)")
    check(mound_frames >= 20, f"dirt mound shows while buried ({mound_frames})")
    check(hit_while_hidden is False, "a shot on the buried mole does nothing")
    if surfaced_at:
        d0 = abs(start[0] - 108) + abs(start[1] - 92)
        d1 = abs(surfaced_at[0] - 108) + abs(surfaced_at[1] - 92)
        check(d1 < d0 and d1 >= 20, f"surfaces nearer the hero, not on them ({d0} -> {d1})")
    else:
        check(False, "mole surfaced")


def test_mole_close(d):
    """A hero standing still beside the dig spot is never surfaced on."""
    pb = boot(0)
    spawn_arena(pb)
    e = poke_odd(pb, MOLE, 64, 56, d, a3=0x80, a5=50)
    hero_at(pb, 76, 68)
    phases, at = [], None
    for f in range(400):
        safe(pb)
        pb.tick()
        hero_at(pb, 76, 68)
        phases.append(pb.memory[e + OFF_AI2])
        if phases[-2:] == [5, 0]:
            at = (pos(pb, e, OFF_X), pos(pb, e, OFF_Y))
            break
    pb.stop(save=False)
    gap = abs(at[0] - 72) + abs(at[1] - 64) if at else None
    check(at is not None and gap >= 20,
          f"surfaces beside a still hero, not under them (gap {gap})")


def test_mirror_shatters(d):
    """A Mirror-tool reflection (player-owned odd shot) is destroyed."""
    pb = boot(0)
    spawn_arena(pb)
    e = poke_odd(pb, CENSER, 64, 40, d, a6=8, a4=5, a5=140, a3=0x80)
    hero_at(pb, 120, 110)
    orb = None
    for _ in range(80):
        safe(pb)
        pb.tick()
        shots = big_shots(pb)
        if shots:
            orb = shots[0]
            break
    gone = False
    if orb is not None:
        pb.memory[orb + 1] |= 0x10          # what tool_mirror does
        for _ in range(2):
            pb.tick()
        gone = not (pb.memory[orb + 1] & 1) or pb.memory[orb + 23] != AUX_ODD
    pb.stop(save=False)
    check(orb is not None and gone, "a reflected odd shot shatters")


def test_knight(d):
    print("[glass knight] mirror the hero + aimed lance")
    pb = boot(0)
    spawn_arena(pb)
    e = poke_odd(pb, KNIGHT, 72, 24, d, a3=0x80)
    # Hero left of centre: the reflection is right of centre, same row.
    xs = []
    for f in range(90):
        safe(pb)
        pb.tick()
        hero_at(pb, 40, 64)
        pb.memory[e + 17 + 5] = 0          # no strike while we watch it walk
        xs.append((pos(pb, e, OFF_X), pos(pb, e, OFF_Y)))
    hero_x0 = xs[-1]
    for f in range(90):
        safe(pb)
        pb.tick()
        hero_at(pb, 112, 64)
        pb.memory[e + 17 + 5] = 0
        xs.append((pos(pb, e, OFF_X), pos(pb, e, OFF_Y)))
    hero_x1 = xs[-1]
    # Reflection of hero x 40 (body x 36) is 160-16-36 = 108; of 112 is 36.
    check(abs(hero_x0[0] - 108) <= 4 and abs(hero_x0[1] - 60) <= 4,
          f"stands at the hero's reflection ({hero_x0} ~ (108, 60))")
    check(abs(hero_x1[0] - 36) <= 6, f"follows the reflection across ({hero_x1[0]} ~ 36)")
    # Now let it strike: aim line, then the lance down the row.
    phases, dots, lance, speeds, hp0, hp1 = [], 0, None, [], None, None
    last = None
    for f in range(200):
        if hp0 is None:
            safe(pb)
        pb.tick()
        hero_at(pb, 112, 64)
        ph = pb.memory[e + OFF_AI2]
        phases.append(ph)
        if ph == 1:
            dots = max(dots, len(shadows(pb, FX_DOT)))
        ls = shots_of(pb, SHOT_LANCE)
        if ls:
            if lance is None:
                lance = f
                pb.memory[PLAYER + P_IFRAMES] = 0
                pb.memory[PLAYER + P_HP] = 12
                hp0 = 12
            x = pos(pb, ls[0], OFF_X)
            if last is not None:
                speeds.append(x - last)
            last = x
        if hp0 is not None and hp1 is None and pb.memory[PLAYER + P_HP] < hp0:
            hp1 = pb.memory[PLAYER + P_HP]
            safe(pb)
    pb.stop(save=False)
    tell = runs(phases, 1)
    check(bool(tell) and tell[0] >= 36, f"aim-line tell >= 36 frames ({tell})")
    check(dots >= 2, f"dotted aim line drawn ({dots} dots)")
    check(lance is not None, "lance fired")
    check(bool(speeds) and min(speeds) >= 3, f"lance is fast and flies at the hero ({speeds[:4]})")
    check(hp1 is not None and hp1 < 12, f"lance hurts the hero (12 -> {hp1})")


def test_weaver(d):
    print("[rune weaver] sine drift + mines")
    pb = boot(0)
    spawn_arena(pb)
    e = poke_odd(pb, WEAVER, 24, 48, d, a3=0x80)
    hero_at(pb, 130, 112)
    xs, ys, phases, mine_kinds, max_mines, max_big = [], [], [], set(), 0, 0
    burst = 0
    for f in range(600):
        safe(pb)
        pb.tick()
        hero_at(pb, 130, 112)
        xs.append(pos(pb, e, OFF_X))
        ys.append(pos(pb, e, OFF_Y))
        phases.append(pb.memory[e + OFF_AI2])
        mines = shots_of(pb, SHOT_MINE)
        max_mines = max(max_mines, len(mines))
        max_big = max(max_big, len(big_shots(pb)) - len(mines))
        burst = max(burst, len(plain_hostile(pb)))
    pb.stop(save=False)
    tell = runs(phases, 1)
    check(bool(tell) and tell[0] >= 24, f"hover tell >= 24 frames ({tell})")
    check(max(xs) - min(xs) >= 40, f"drifts across its lane ({min(xs)}..{max(xs)})")
    # Bob: within the first 120 frames y swings without a lane change.
    check(max(ys[:120]) - min(ys[:120]) >= 8, f"sine bob ({min(ys[:120])}..{max(ys[:120])})")
    check(1 <= max_mines <= 3, f"lays mines, never more than three ({max_mines})")
    check(burst >= 4, f"an armed mine bursts four ways ({burst})")
    # A mine hurts on contact.
    pb = boot(0)
    spawn_arena(pb)
    e = poke_odd(pb, WEAVER, 24, 48, d, a3=0x80, a5=99)
    hero_at(pb, 130, 112)
    mine = None
    for _ in range(80):
        safe(pb)
        pb.tick()
        hero_at(pb, 130, 112)
        ms = shots_of(pb, SHOT_MINE)
        if ms:
            mine = ms[0]
            break
    hp1 = None
    if mine is not None:
        mx, my = pos(pb, mine, OFF_X), pos(pb, mine, OFF_Y)
        pb.memory[e + 1] &= 0xFE                   # weaver away: just the mine
        pb.memory[PLAYER + P_IFRAMES] = 0
        pb.memory[PLAYER + P_HP] = 12
        for _ in range(20):
            hero_at(pb, mx + 2, my + 2)
            pb.tick()
            if pb.memory[PLAYER + P_HP] < 12:
                hp1 = pb.memory[PLAYER + P_HP]
                break
    pb.stop(save=False)
    check(mine is not None, "mine laid at the weaver's feet")
    check(hp1 is not None, f"stepping on a mine hurts ({hp1})")


def test_mixed_combo(d):
    """The shared attack layer keeps the two-big-shot cap with three
    shooters (two lancers and a censer) on screen."""
    pb = boot(0)
    spawn_arena(pb)
    poke_odd(pb, KNIGHT, 20, 30, d, i=1, a3=0x80, a5=200)
    poke_odd(pb, KNIGHT, 20, 90, d, i=2, a3=0x80, a5=200)
    poke_odd(pb, CENSER, 80, 40, d, i=3, a6=10, a4=5, a5=200, a3=0x80)
    worst = 0
    for f in range(400):
        safe(pb)
        pb.tick()
        hero_at(pb, 120, 60 if (f // 60) & 1 else 90)
        n = len([s for s in big_shots(pb) if pb.memory[s + 17] != SHOT_MINE])
        worst = max(worst, n)
    pb.stop(save=False)
    check(1 <= worst <= 2, f"at most two big shots live with three shooters ({worst})")


def poke_player_shot(pb, x, y, slot_hint=30, dmg=4):
    e = slot(slot_hint)
    for n in range(ENTITY_SIZE):
        pb.memory[e + n] = 0
    pb.memory[e] = 1
    pb.memory[e + 1] = 0x13
    put16(pb, e + 3, x)
    put16(pb, e + 7, y)
    pb.memory[e + 14] = 1
    pb.memory[e + 16] = 20
    pb.memory[e + 25] = 0x44
    pb.memory[e + 26] = dmg
    return e


def test_kill_and_loot(d, eid):
    pb = boot(0)
    spawn_arena(pb)
    e = poke_odd(pb, eid, 48, 48, d)
    pb.memory[e + 1] |= 0x20                      # elite: sure loot
    rs = addr("_run_state") + RS_SCORE
    score0 = pb.memory[rs] | (pb.memory[rs + 1] << 8)
    dead = picked = 0
    for k in range(20):
        if not (pb.memory[e + 1] & 1) or pb.memory[e + OFF_ID] != eid:
            dead = 1
            break
        poke_player_shot(pb, pos(pb, e, OFF_X) + 4, pos(pb, e, OFF_Y) + 4, dmg=40)
        for _ in range(6):
            safe(pb)
            pb.tick()
            if not (pb.memory[e + 1] & 1):
                break
    for _ in range(20):
        safe(pb)
        pb.tick()
        if any(pb.memory[s] == 3 for _, s in entities(pb)):
            picked = 1
    score1 = pb.memory[rs] | (pb.memory[rs + 1] << 8)
    pb.stop(save=False)
    check(dead == 1, f"{NAMES[eid]} dies to player shots")
    check(picked == 1, f"{NAMES[eid]} drops loot (elite)")
    check(score1 > score0, f"{NAMES[eid]} kill scores ({score0} -> {score1})")


# ------------------------------------------------------- real room + art

def real_room(d, eid, stage):
    state = STATES / f"quintra-stage-{stage + 1:02d}-entry-wolfkin.pyboy"
    if not state.exists():
        check(False, f"missing checkpoint {state.name} (run make stage-states)")
        return
    pb = PyBoy(str(ROM), window="null", cgb=True)
    with open(state, "rb") as fh:
        pb.load_state(fh)
    pb.tick(2)
    # VRAM bank 1, OBJ tile 112: the stage's slot-A body must be resident.
    vb = pb.memory[1, 0x8000 + 112 * 16:0x8000 + 120 * 16]
    check(any(vb), f"{NAMES[eid]} art resident in bank 1 on stage {stage + 1}")
    used = {i for i, _ in entities(pb)}
    i = next(k for k in range(31, 0, -1) if k not in used)
    px, py = pos(pb, PLAYER, 9), pos(pb, PLAYER, 11)
    # Room spawns pick clear tiles; a poke can land in a pillar and pin
    # the body. Take the first spot from which it actually moves.
    for ox, oy in ((-40, -32), (40, -32), (-40, 32), (40, 32), (0, -40), (0, 40)):
        ex, ey = max(16, px + ox), max(16, py + oy)
        e = poke_odd(pb, eid, ex, ey, d, i=i)
        pb.memory[e + 17 + 5] = 0
        for _ in range(40):
            pb.memory[PLAYER + P_IFRAMES] = 60
            pb.tick()
        if (pos(pb, e, OFF_X), pos(pb, e, OFF_Y)) != (ex, ey):
            break
    pb.memory[e + 17 + 5] = 60                   # attack soon for the capture
    frames = []
    CAP.mkdir(parents=True, exist_ok=True)
    for f in range(240):
        pb.memory[PLAYER + P_IFRAMES] = 60
        pb.tick()
        if f % 3 == 0:
            frames.append(pb.screen.image.copy().convert("RGB"))
    alive = pb.memory[e + 1] & 1 and pb.memory[e + OFF_ID] == eid
    pb.stop(save=False)
    check(bool(alive), f"{NAMES[eid]} lives in a real stage-{stage + 1} room")
    name = NAMES[eid]
    frames[len(frames) // 2].resize((480, 432)).save(CAP / f"{name}.png")
    big = [fr.resize((320, 288)) for fr in frames]
    big[0].save(CAP / f"{name}.gif", save_all=True, append_images=big[1:],
                duration=50, loop=0)


def main():
    d = defs()
    for eid in ALL:
        check(eid in d, f"{NAMES[eid]} defined (hp/dmg {d.get(eid)})")
    p = pools()
    for eid, homes in HOMES.items():
        got = {s for s, ids in enumerate(p) if eid in ids}
        check(got == homes, f"{NAMES[eid]} homes {sorted(got)} == {sorted(homes)}")
    test_hopper(d)
    test_glaive(d)
    test_censer(d)
    test_mole(d)
    test_mole_close(d)
    test_mirror_shatters(d)
    test_knight(d)
    test_weaver(d)
    test_mixed_combo(d)
    for eid in ALL:
        test_kill_and_loot(d, eid)
    if not os.environ.get("ODD_SKIP_REAL"):
        for eid in ALL:
            real_room(d, eid, min(HOMES[eid]))
    if FAILS:
        print(f"[odd-monsters] FAIL {len(FAILS)}: " + "; ".join(FAILS))
        sys.exit(1)
    print("[odd-monsters] PASS")


if __name__ == "__main__":
    main()
