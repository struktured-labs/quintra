#!/usr/bin/env python3
"""#1266: the hookshot's latch hits and stops, scaled by the Will tier.

Carmelo's beta115 playtest: the hookshot "is not useful enough". It dealt no
damage and stopped its target for 4 frames. Now the latch hits through the
shared player-shot pipeline for 2 / 3 / 4 / 5 (Will tier 0..3) and stops an
ordinary monster for 30 / 40 / 50 / 60 frames. A boss, Colossus, mini-boss
or elite takes half the damage and only the old 4-frame stop, which
status_enemy_apply cuts to a 2-frame stagger.

Per tier (test_will_b_weapons' Will setups), the hero fires the hookshot
right at one body in a flat court:
  ordinary  hp 40 -> 40 - damage; the stop's longest observed run is the
            tier's (within the frame the hook lands in);
  elite     EF_ELITE: hp 40 -> 40 - damage // 2; the stop is at most 2.
Then, at tier 0:
  lethal    hp 2: the latch kills the body; the hook retracts to the hero
            (no stop on whatever takes the slot);
  armor     a Facet Ram (it turns shots away and retires them): no damage,
            the old 4-frame stop, and the hook is not lost: it latches and
            comes back.
LCK is zeroed so no critical doubles a hit.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow python scripts/test_hookshot_strike.py
"""
import sys

from test_will_b_weapons import (
    AUX_HOOK, ITEM_HOOK, E, P, addr, fire_right, put16, scene, set_will, shots)

SETUPS = ((0, 0, 0, 0), (0, 30, 0, 1), (1, 0, 7, 2), (1, 90, 0, 3))  # level, charge, gear, tier
DAMAGE = (2, 3, 4, 5)
STUN = (30, 40, 50, 60)
QSTATUS_STOP = 4
EF_ELITE = 0x20
SLOT, HP = 4, 40
LCK = 8                         # player_state_t.lck


FACET_RAM = 33


def place(pb, elite, hp=HP, eid=0):
    e = E + SLOT * 28
    for k in range(28):
        pb.memory[e + k] = 0
    pb.memory[e] = 2                            # ENT_ENEMY
    pb.memory[e + 1] = 0x07 | (EF_ELITE if elite else 0)
    put16(pb, e + 3, 64)
    put16(pb, e + 7, 64)
    pb.memory[e + 14] = hp
    pb.memory[e + 17] = eid
    pb.memory[e + 25] = 0x88
    return e


def strike(level, charge, gear, elite, hp0=HP, eid=0):
    pb = scene(ITEM_HOOK, x=24, y=64)
    try:
        kind, ticks = addr("_enemy_status_kind"), addr("_enemy_status_ticks")
        pb.memory[P + LCK] = 0
        e = place(pb, elite, hp0, eid)
        set_will(pb, level, charge, gear)
        fire_right(pb)
        hp, stop, latched, hooked, dead = hp0, 0, False, False, False
        for _ in range(240):
            live = shots(pb, AUX_HOOK)
            if live and pb.memory[live[0] + 15] == 1:
                hooked = True                   # state 1: latched, pulling
            if pb.memory[e + 1] & 1 and pb.memory[e + 17] == eid and not dead:
                hp = pb.memory[e + 14]
            else:
                # Nothing else is in the court: the hook killed it. Latch and
                # kill can fall in one frame, so no latch need be seen first.
                dead = True
            if pb.memory[kind + SLOT] == QSTATUS_STOP:
                latched = True
                stop = max(stop, pb.memory[ticks + SLOT])
            if (latched or hooked or dead) and not live:
                break
            pb.tick()
        returned = not shots(pb, AUX_HOOK)
        return dict(dmg=hp0 - (0 if dead else hp), stop=stop, latched=latched or hooked,
                    dead=dead, returned=returned)
    finally:
        pb.stop(save=False)


def main() -> int:
    fails = []
    for level, charge, gear, tier in SETUPS:
        for elite in (False, True):
            r = strike(level, charge, gear, elite)
            dmg, stop, latched = r["dmg"], r["stop"], r["latched"]
            name = f"tier {tier} {'elite' if elite else 'ordinary'}"
            want = max(1, DAMAGE[tier] // 2) if elite else DAMAGE[tier]
            print(f"[hookshot-strike] {name}: damage {dmg} (want {want}), "
                  f"longest stop {stop}")
            if not latched:
                fails.append(f"{name}: the hook never latched")
                continue
            if dmg != want:
                fails.append(f"{name}: damage {dmg}, want {want}")
            if elite and stop > 2:
                fails.append(f"{name}: an elite was stopped {stop} frames, want <= 2")
            if not elite and not STUN[tier] - 2 <= stop <= STUN[tier]:
                fails.append(f"{name}: stop {stop}, want {STUN[tier]}")
    r = strike(0, 0, 0, False, hp0=2)
    print(f"[hookshot-strike] lethal: {r}")
    if not r["dead"] or not r["returned"]:
        fails.append(f"lethal: the body should die and the hook come back: {r}")
    r = strike(0, 0, 0, False, eid=FACET_RAM)
    print(f"[hookshot-strike] armor: {r}")
    if r["dmg"] or r["dead"] or not r["latched"] or not r["returned"] or r["stop"] > 4:
        fails.append(f"armor: want no damage, a latch, the hook back and a stop <= 4: {r}")
    if fails:
        print("[hookshot-strike] FAIL", fails)
        return 1
    print("[hookshot-strike] PASS the latch hits 2-5 and stops 30-60 by tier; elites half, no stun")
    return 0


if __name__ == "__main__":
    sys.exit(main())
