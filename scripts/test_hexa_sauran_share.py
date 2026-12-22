#!/usr/bin/env python3
"""ROM contract (#1300, grokbot call): Sauran pays SAURAN_HEXA_PCT at Hexa.

A run reaches Hexa Dragmar's sanctum from the Void Lord's room, and the
room counter stays there, so the sanctum counts as the boss room: the per-hero
shares (fight_body_share, #710) skip it and the Colossus soak stops at stage 9.
Every hero paid the whole hit. On Normal Sauran won 9 of 24 average-tier Hexa
fights against about 1 in 10 for the rest (target 0-10%). Sauran now pays
SAURAN_HEXA_PCT of every hit there (180: 5 of 48).

Each case gets a fresh qualified sanctum (test_hexa_dragmar) with the room
counter set to the Void Lord's room, as on a run, and one planted hostile entity
lands on the hero: a shot, then a Rope's body. Each is landed with the share
off (FIGHT_SOAK_OFF) for the raw loss T, then with an empty carry.
fight_body_share rounds up and keeps 99 minus the remainder, so from an empty
carry pct = (100 * lost - carry) / T exactly.

  * Normal: Sauran SAURAN_HEXA_PCT on shots and bodies; Wolfkin, Corvin,
    Picsean and Vespine 100 (unchanged);
  * the fixture's own room counter (0, not a boss room) changes nothing for
    Sauran: the share runs ahead of the boss-room test;
  * Easy: every hit is one half-heart and Sauran pays it whole;
  * Boss Rush (rush_state live): Hexa is its finale (#840) and Sauran pays the
    whole hit there.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import test_hexa_dragmar as th  # noqa: E402

PL, EN = th.PL, th.EN
CARRY = th.addr("_colossus_soak_carry")
RUN_STATE = th.addr("_run_state")
RS_DIFFICULTY, EASY = 26, 1
RUSH_STATE, RUSH_LIVE = th.addr("_rush_state"), 1
SOAK_OFF = 0xFF
ENT_ENEMY, ENT_PROJECTILE, ENEMY_ROPE = 2, 1, 9

SRC = (ROOT / "src/game/fight_relief.c").read_text()
m = re.search(r"^#define SAURAN_HEXA_PCT (\d+)", SRC, re.M)
assert m, "SAURAN_HEXA_PCT not found in fight_relief.c"
SAURAN_HEXA_PCT = int(m.group(1))
assert 100 < SAURAN_HEXA_PCT <= 255, "the Sauran Hexa share is an extra cost in a byte"
NAMES = ("Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine")
RS_ROOM_COUNTER, RS_BOSSES = 1, 11
_rooms = re.search(r"stage_boss_room\[BOSSES_TO_WIN\] = \{([^}]*)\}",
                   (ROOT / "src/game/run_state.c").read_text())
assert _rooms, "stage_boss_room not found in run_state.c"
VOID_LORD_ROOM = int(_rooms.group(1).split(",")[-1])


def put_fix8(mem, address, pixels):
    raw = pixels << 8
    for i in range(4):
        mem[address + i] = (raw >> (i * 8)) & 0xFF


def plant(mem, kind):
    """A hostile shot or a Rope body on the hero, in the first free slot
    from the top: the fight fills the low slots mid-frame."""
    px = mem[PL + 9] | (mem[PL + 10] << 8)
    py = mem[PL + 11] | (mem[PL + 12] << 8)
    slot = next(EN + i * 28 for i in range(31, -1, -1) if not (mem[EN + i * 28 + 1] & 1))
    for i in range(28):
        mem[slot + i] = 0
    if kind == "shot":
        mem[slot], mem[slot + 1] = ENT_PROJECTILE, 3
        put_fix8(mem, slot + 2, px + 5)
        put_fix8(mem, slot + 6, py + 9)
        mem[slot + 14], mem[slot + 16] = 1, 20
        mem[slot + 25], mem[slot + 26] = 0x77, 4
    else:
        mem[slot], mem[slot + 1] = ENT_ENEMY, 0x07
        put_fix8(mem, slot + 2, px + 5)     # on the hurtbox, as the shot is
        put_fix8(mem, slot + 6, py + 9)
        mem[slot + 14], mem[slot + 17] = 250, ENEMY_ROPE
        mem[slot + 25], mem[slot + 26] = 0x88, 4
    return slot


def land(pb, kind, carry):
    """Land one planted hit; return (hp lost, carry after)."""
    mem = pb.memory
    hp = mem[PL + 1]
    mem[PL + 2], mem[PL + 15], mem[CARRY] = hp, 0, carry
    slot = plant(mem, kind)
    for _ in range(30):
        pb.tick()
        if mem[PL + 15]:
            break
        mem[slot + 1] = 0                   # follow the hero (knockback)
        mem[PL + 2] = hp
        slot = plant(mem, kind)
    landed = mem[PL + 15]
    mem[slot + 1] = 0                       # gone before it can land again
    assert landed, f"the planted {kind} never reached the hero"
    lost, after = hp - mem[PL + 2], mem[CARRY]
    mem[PL + 2] = hp
    return lost, after


def share(cls, easy, kind, run_room=True, rush=False):
    """(raw, lost, carry, pct) for one hit in a fresh sanctum."""
    pb = th.qualified_sanctum()
    mem = pb.memory
    try:
        assert mem[th.HEXA_ON] == 1, "not in Hexa's sanctum"
        assert mem[RUN_STATE + RS_BOSSES] == 9, "run_state layout moved"
        if run_room:
            mem[RUN_STATE + RS_ROOM_COUNTER] = VOID_LORD_ROOM
        mem[PL] = cls
        mem[RUN_STATE + RS_DIFFICULTY] = EASY if easy else 0
        mem[RUSH_STATE] = RUSH_LIVE if rush else 0
        raw, _ = land(pb, kind, SOAK_OFF)
        mem[PL + 15] = 0
        lost, carry = land(pb, kind, 0)
        mem[PL + 15] = 0
        again, _ = land(pb, kind, SOAK_OFF)
        assert raw == again and raw > 0, f"raw loss {raw} then {again}"
        return raw, lost, carry, (100 * lost - carry) / raw
    finally:
        pb.stop(save=False)


def main():
    bad = []
    kinds = ("shot", "body")
    cases = [(c, False, k, True, False, SAURAN_HEXA_PCT if c == 1 else 100)
             for c in range(5) for k in kinds]
    cases += [(1, False, k, False, False, SAURAN_HEXA_PCT) for k in kinds]
    cases += [(1, True, k, True, False, 100) for k in kinds]
    cases += [(1, False, k, True, True, 100) for k in kinds]
    for cls, easy, kind, run_room, rush, want in cases:
        raw, lost, carry, pct = share(cls, easy, kind, run_room, rush)
        ok = pct == want and (raw == 1 or not easy)
        label = (f"{NAMES[cls]}{' Easy' if easy else ''}{' Rush' if rush else ''} {kind}"
                 f"{'' if run_room else ' (fixture room)'}")
        print(f"[hexa-sauran-share] {label}: raw {raw} -> lost {lost} carry {carry}: "
              f"{pct:g}% (want {want}%) {'ok' if ok else 'FAIL'}")
        if not ok:
            bad.append(f"{label} {pct:g}% != {want}%")
    if bad:
        print("[hexa-sauran-share] FAIL: " + "; ".join(bad))
        return 1
    print(f"[hexa-sauran-share] PASS: Sauran pays {SAURAN_HEXA_PCT}% of every hit at "
          f"Hexa; the other heroes and Easy are unchanged")
    return 0


if __name__ == "__main__":
    sys.exit(main())
