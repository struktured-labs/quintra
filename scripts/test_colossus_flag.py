#!/usr/bin/env python3
"""#1298: an ordinary enemy whose ai_data[3] is odd is not a Colossus.

ai_data[3] bit 0 is the Colossus flag only on ENEMY_STONE_SENTINEL. Ordinary AIs
keep their own state there: the Hex Walker's heading is 0-3, so heading east
is 1. Before the fix, status_enemy_apply and the hookshot's hook_tough read
the bit on any enemy, so a Hex Walker facing east shrugged status like a
Colossus (duration cut to a third, Stop capped at 6) and took the hookshot's
tough-target hit (half damage, the 4-frame stop).

In test_hookshot_strike's flat court, the hero fires the tier-0 hookshot right
at one body. ai_data[3] is held at 1 until the hook latches:
  Hex Walker (enemy 36) facing east: the full 2 damage and a 30-frame stop
                                     (main: 1 damage, stop <= 2);
  Colossus (enemy 1, giant bit set): still tough: 1 damage, stop <= 2.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow python scripts/test_colossus_flag.py
"""
import sys

from test_will_b_weapons import AUX_HOOK, ITEM_HOOK, E, P, addr, fire_right, put16, scene, set_will, shots

QSTATUS_STOP = 4
SLOT, HP, LCK = 4, 40, 8
AI3 = 17 + 3                     # entity_t.ai_data[3]
HEX_WALKER, STONE_SENTINEL = 36, 1
EAST = 1                         # Hex Walker heading 0-3: east and west are odd
TIER0_DAMAGE, TIER0_STOP = 2, 30


def place(pb, eid):
    e = E + SLOT * 28
    for k in range(28):
        pb.memory[e + k] = 0
    pb.memory[e] = 2                            # ENT_ENEMY
    pb.memory[e + 1] = 0x07                     # active, on screen, visible
    put16(pb, e + 3, 64)
    put16(pb, e + 7, 64)
    pb.memory[e + 14] = HP
    pb.memory[e + 17] = eid
    pb.memory[e + AI3] = EAST
    pb.memory[e + 25] = 0x88
    return e


def strike(eid):
    pb = scene(ITEM_HOOK, x=24, y=64)
    try:
        kind, ticks = addr("_enemy_status_kind"), addr("_enemy_status_ticks")
        pb.memory[P + LCK] = 0                  # no critical doubles the hit
        e = place(pb, eid)
        set_will(pb, 0, 0, 0)                   # tier 0
        fire_right(pb)
        hp, stop, latched, odd_at_latch = HP, 0, False, None
        for _ in range(240):
            if not latched:
                pb.memory[e + AI3] = EAST       # hold the odd value until the latch
            live = shots(pb, AUX_HOOK)
            if pb.memory[e + 1] & 1 and pb.memory[e + 17] == eid:
                hp = pb.memory[e + 14]
            if pb.memory[kind + SLOT] == QSTATUS_STOP:
                if not latched:
                    odd_at_latch = pb.memory[e + AI3] & 1
                latched = True
                stop = max(stop, pb.memory[ticks + SLOT])
            if latched and not live:
                break
            pb.tick()
        return dict(dmg=HP - hp, stop=stop, latched=latched, odd_at_latch=odd_at_latch)
    finally:
        pb.stop(save=False)


def main() -> int:
    fails = []
    r = strike(HEX_WALKER)
    print(f"[colossus-flag] Hex Walker facing east: {r}")
    if not r["latched"]:
        fails.append("Hex Walker: the hook never latched")
    else:
        if not r["odd_at_latch"]:
            fails.append("Hex Walker: ai_data[3] was not odd when the hook landed; the case proves nothing")
        if r["dmg"] != TIER0_DAMAGE:
            fails.append(f"Hex Walker: damage {r['dmg']}, want the full {TIER0_DAMAGE} (it is not tough)")
        if not TIER0_STOP - 2 <= r["stop"] <= TIER0_STOP:
            fails.append(f"Hex Walker: stop {r['stop']}, want {TIER0_STOP} (no Colossus cut)")
    r = strike(STONE_SENTINEL)
    print(f"[colossus-flag] Colossus: {r}")
    if not r["latched"]:
        fails.append("Colossus: the hook never latched")
    else:
        if r["dmg"] != max(1, TIER0_DAMAGE // 2):
            fails.append(f"Colossus: damage {r['dmg']}, want {max(1, TIER0_DAMAGE // 2)} (still tough)")
        if r["stop"] > 2:
            fails.append(f"Colossus: stop {r['stop']}, want <= 2 (still resists)")
    if fails:
        print("[colossus-flag] FAIL", fails)
        return 1
    print("[colossus-flag] PASS an odd ai_data[3] makes no Colossus; the Colossus still resists")
    return 0


if __name__ == "__main__":
    sys.exit(main())
