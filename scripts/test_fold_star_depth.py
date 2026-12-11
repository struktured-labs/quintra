#!/usr/bin/env python3
"""Live-ROM contract for Fold Star tendril depth N (#263, spec slice 1).

docs/superpowers/specs/2026-11-27-fractal-tendril-variants.md §3.1 and §3.6:

  * N comes from the stage's content row (Normal / Easy). The endless descent
    keeps the last stage's row.
  * Carmelo's call (2026-12-11, #263 slice 2): Normal N=2 on stages 3-5 and
    N=3 from stage 6; Easy stays at N=1. Elites get no bump.
  * Per room, at most two Fold Stars are fractal (N>=2) and at most one is
    N=3. Extras are demoted, never despawned.

It also pins today's base behaviour, which this slice must not change: a
60-frame contracted phase, an 83-frame expanded phase, and echoes that are
harmless ENT_FX (hitbox 0).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pyboy import PyBoy  # noqa: E402
from test_boss_identity import EN, PL, ROM, addr  # noqa: E402

SCREEN = addr("_loop_current_screen")
RS = addr("_run_state")
RS_BOSSES, RS_DIFFICULTY = 11, 26
NORMAL, EASY = 0, 1
TITLE, CLASS_SELECT, ROOM = 1, 2, 5
ENTITY_SIZE, MAX_ENTITIES = 28, 32
ENT_ENEMY, ENT_FX = 2, 4
EF_ACTIVE, EF_ALIVE, EF_ON_SCREEN, EF_ELITE, EF_ALPHA = 0x01, 0x02, 0x04, 0x20, 0x40
AI = 17                      # ai_data[0]
FOLD_STAR = 11
DEPTH_SET = 0x80

# content/src/stages.rs fold_depth, [Normal, Easy] per stage id 0..8.
TABLE = [(1, 1), (1, 1), (2, 1), (2, 1), (2, 1), (3, 1), (3, 1), (3, 1), (3, 1)]

failures = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        failures.append(msg)


def tick(pb, n=1):
    for _ in range(n):
        pb.tick()


def until(pb, pred, limit):
    for _ in range(limit):
        if pred():
            return True
        pb.tick()
    return pred()


def tap(pb, button):
    pb.button_press(button)
    tick(pb, 4)
    pb.button_release(button)
    tick(pb, 6)


def start_run():
    pb = PyBoy(str(ROM), window="null", cgb=True, sound_emulated=False)
    assert until(pb, lambda: pb.memory[SCREEN] == TITLE, 3000), "no title"
    tick(pb, 30)
    tap(pb, "start")
    assert until(pb, lambda: pb.memory[SCREEN] == CLASS_SELECT, 300), "no class select"
    tick(pb, 20)
    tap(pb, "a")
    assert until(pb, lambda: pb.memory[SCREEN] == ROOM, 1500), "no room"
    tick(pb, 90)
    return pb


def clear_entities(pb):
    for i in range(MAX_ENTITIES * ENTITY_SIZE):
        pb.memory[EN + i] = 0


def hero_xy(pb):
    return (pb.memory[PL + 9] | (pb.memory[PL + 10] << 8),
            pb.memory[PL + 11] | (pb.memory[PL + 12] << 8))


def plant_star(pb, slot, x, y, flags=0, clock=50, state=0):
    a = EN + slot * ENTITY_SIZE
    pb.memory[a] = ENT_ENEMY
    # The opening room scrolls: only on-camera enemies run their AI.
    pb.memory[a + 1] = EF_ACTIVE | EF_ALIVE | EF_ON_SCREEN | flags
    pb.memory[a + 3] = x & 0xFF
    pb.memory[a + 4] = (x >> 8) & 0xFF
    pb.memory[a + 7] = y & 0xFF
    pb.memory[a + 8] = (y >> 8) & 0xFF
    pb.memory[a + 12] = 72                     # SPR_ENEMY_FOLD_STAR
    pb.memory[a + 14] = 18
    pb.memory[a + 15] = state
    pb.memory[a + AI] = FOLD_STAR
    pb.memory[a + AI + 1] = clock
    pb.memory[a + 25] = 0x66
    pb.memory[a + 26] = 2


def depth_byte(pb, slot):
    return pb.memory[EN + slot * ENTITY_SIZE + AI + 5]


def run_case(pb, stage, difficulty, flags_list):
    """Plant one star per flags entry; return the N each one was given."""
    clear_entities(pb)
    pb.memory[RS + RS_BOSSES] = stage
    pb.memory[RS + RS_DIFFICULTY] = difficulty
    hx, hy = hero_xy(pb)
    spots = [(hx - 40, hy - 32), (hx + 40, hy - 32), (hx - 40, hy + 32),
             (hx + 40, hy + 32)]
    for slot, flags in enumerate(flags_list):
        x, y = spots[slot]
        plant_star(pb, slot, max(16, x), max(16, y), flags)
    tick(pb, 3)
    out = []
    for slot in range(len(flags_list)):
        b = depth_byte(pb, slot)
        active = pb.memory[EN + slot * ENTITY_SIZE + 1] & EF_ACTIVE
        out.append(((b >> 1) & 3) if (b & DEPTH_SET) and active else None)
    return out


def base_behaviour(pb):
    """Today's N=1 bloom: 60 contracted, 83 expanded, harmless FX echoes."""
    clear_entities(pb)
    pb.memory[RS + RS_BOSSES] = 1              # Verdant, N=1
    pb.memory[RS + RS_DIFFICULTY] = NORMAL
    hx, hy = hero_xy(pb)
    # clock 1 + state 1: the next update flips into the contracted phase.
    plant_star(pb, 0, max(16, hx - 48), max(16, hy - 40), clock=1, state=1)
    a = EN
    states, fx_hitboxes = [], set()
    for _ in range(400):
        tick(pb, 1)
        if not pb.memory[a + 1] & EF_ACTIVE:
            break
        states.append(pb.memory[a + 15])
        for s in range(1, MAX_ENTITIES):
            b = EN + s * ENTITY_SIZE
            if pb.memory[b] == ENT_FX and pb.memory[b + 1] & EF_ACTIVE \
                    and pb.memory[b + 12] == 72:
                fx_hitboxes.add(pb.memory[b + 25])
        # Park the hero away so contact damage cannot end the run.
        pb.memory[PL + 9], pb.memory[PL + 11] = hx & 0xFF, hy & 0xFF
    runs, cur, n = [], None, 0
    for s in states:
        if s == cur:
            n += 1
        else:
            if cur is not None:
                runs.append((cur, n))
            cur, n = s, 1
    full = runs[1:]                            # the first run may be partial
    check(any(r == (0, 60) for r in full), f"contracted phase lasts 60 frames {full}")
    check(any(r == (1, 83) for r in full), f"expanded phase lasts 83 frames {full}")
    check(fx_hitboxes == {0}, f"N=1 echoes are hitbox-0 FX {sorted(fx_hitboxes)}")
    # Bits 0 and 3-5 carry the laser state (#263 slices 6-7).
    check((depth_byte(pb, 0) & 0xC6) == (DEPTH_SET | (1 << 1)),
          "the base star was given N=1")


def main():
    pb = start_run()
    try:
        for stage, (normal, easy) in enumerate(TABLE):
            got = run_case(pb, stage, NORMAL, [0])
            check(got == [normal], f"stage {stage + 1} Normal N={normal}: {got}")
            got = run_case(pb, stage, EASY, [0])
            check(got == [easy], f"stage {stage + 1} Easy N={easy}: {got}")
        got = run_case(pb, 12, NORMAL, [0])
        check(got == [3], f"endless Normal keeps N=3: {got}")
        got = run_case(pb, 12, EASY, [0])
        check(got == [1], f"endless Easy keeps N=1: {got}")
        got = run_case(pb, 1, NORMAL, [EF_ELITE, EF_ALPHA])
        check(got == [1, 1], f"no elite/alpha bump before stage 3: {got}")
        got = run_case(pb, 2, EASY, [EF_ELITE])
        check(got == [1], f"Ember Easy elite stays N=1: {got}")
        got = run_case(pb, 8, NORMAL, [0, 0, 0, 0])
        check(got == [3, 2, 1, 1],
              f"room cap: one N=3, two fractal, extras demoted not despawned: {got}")
        got = run_case(pb, 8, EASY, [0, 0, 0])
        check(got == [1, 1, 1], f"Easy stays at the base form: {got}")
        base_behaviour(pb)
    finally:
        pb.stop(save=False)
    if failures:
        print(f"FAIL: {len(failures)} check(s)")
        return 1
    print("PASS: Fold Star depth plumbing and base bloom")
    return 0


if __name__ == "__main__":
    sys.exit(main())
