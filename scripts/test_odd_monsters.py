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
NAMES = {HOPPER: "cinder_hopper", GLAIVE: "rim_glaive", CENSER: "hollow_censer"}
# stage index -> odd bodies homed there (content/src/stages.rs)
HOMES = {HOPPER: {2, 7}, GLAIVE: {3, 6}, CENSER: {5, 8}}
AUX_ODD = 0xF8
FX_SHADOW = 0xD5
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


def shadows(pb):
    return [e for _, e in entities(pb)
            if pb.memory[e] == 4 and pb.memory[e + 17] == FX_SHADOW]


def safe(pb):
    pb.memory[PLAYER + P_IFRAMES] = 120
    pb.memory[PLAYER + P_HP] = max(pb.memory[PLAYER + P_HP], 12)


def poke_odd(pb, eid, x, y, d, i=0, **ai):
    hp, dmg = d[eid]
    e = poke_enemy(pb, eid, x, y, hp=hp, i=i, hitbox=0xDD, damage=dmg)
    pb.memory[e + 12] = 112
    pb.memory[e + 13] = {HOPPER: 4, GLAIVE: 3, CENSER: 6}[eid]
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
    e = poke_odd(pb, GLAIVE, 40, 8, d, a5=99, a6=0x80)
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
    e = poke_odd(pb, GLAIVE, 40, 8, d, a5=99, a6=0x80)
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
    e = poke_odd(pb, CENSER, 64, 40, d, a3=8, a4=5, a5=140, a6=0x80)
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
    e = poke_odd(pb2, CENSER, 64, 40, d, a3=8, a4=5, a5=140, a6=0x80)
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
    ex, ey = max(16, px - 40), max(16, py - 32)
    e = poke_odd(pb, eid, ex, ey, d, i=i)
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
    for eid in (HOPPER, GLAIVE, CENSER):
        check(eid in d, f"{NAMES[eid]} defined (hp/dmg {d.get(eid)})")
    p = pools()
    for eid, homes in HOMES.items():
        got = {s for s, ids in enumerate(p) if eid in ids}
        check(got == homes, f"{NAMES[eid]} homes {sorted(got)} == {sorted(homes)}")
    test_hopper(d)
    test_glaive(d)
    test_censer(d)
    for eid in (HOPPER, GLAIVE, CENSER):
        test_kill_and_loot(d, eid)
    if not os.environ.get("ODD_SKIP_REAL"):
        real_room(d, HOPPER, 2)
        real_room(d, GLAIVE, 3)
        real_room(d, CENSER, 5)
    if FAILS:
        print(f"[odd-monsters] FAIL {len(FAILS)}: " + "; ".join(FAILS))
        sys.exit(1)
    print("[odd-monsters] PASS")


if __name__ == "__main__":
    main()
