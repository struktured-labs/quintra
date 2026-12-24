#!/usr/bin/env python3
"""#1724: the pilot's shots at Briar Crown's buds go where it thinks.

The cart tests one point, a shot's centre, against 8x8 cells, and the first
live hedge cell under it takes the shot. The pilot used a loose box overlap
that never saw the hedge, and pressed A before it had turned, so Sauran, who
can only open the crown in Act I by pruning, hardly ever pruned.

1. ROM: on test_briar_crown's pinned hedge, with a ripe bud in a row of it,
   the hero stands on a sweep of poses above the row, turns down and fires.
   briar_lane says "lane" exactly where the bud counts a hit. Control: the
   old check (hostile_firing_action) accepts poses whose shots miss.
2. ROM: with live hedge between, the shot dies on it; briar_lane says no.
3. The bud beat turns first: pad without A until the aim has been held two
   beats, then A alone.
4. The nearest bud has no lane and the next one has: the pilot takes it.
5. Wolfkin swings a blade, not a shot: he keeps the old pad + A beat.

  uv run --with "pyboy==2.7.0" --with pillow --with numpy \\
      python scripts/test_pilot_briar_aim.py
"""
from __future__ import annotations

import io

import run_pyboy_checkpoints as pilot
from quintra_pyboy_env import ACTION_A, ACTION_DOWN, ACTION_RIGHT, QuintraPyBoyEnv
from test_boss_identity import PL, TM, enter_boss, put16
from test_briar_crown import (BUD_GAP, BUD_HITS, BUD_PHASE, RIPE, cell_of, pin, run)

REACH = 96
fails: list[str] = []


def check(ok, what):
    print(("  ok  " if ok else "FAILED") + " " + what)
    if not ok:
        fails.append(what)


def ripe_state():
    """The pinned arena with a ripe bud on segment 24, as a saved state."""
    pb, boss = enter_boss(1, keep_open=True)
    for i in range(20 * 17):
        if pb.memory[TM + i] not in (0, 3):
            pb.memory[TM + i] = 1
    pb.memory[boss + 14] = 200
    run(pb, boss, 20)
    pb.memory[BUD_GAP] = 0
    for _ in range(260):
        run(pb, boss, 1)
        if pb.memory[BUD_PHASE] == RIPE:
            break
    assert pb.memory[BUD_PHASE] == RIPE, "the bud never ripened"
    run(pb, boss, 4)
    buf = io.BytesIO()
    pb.save_state(buf)
    pb.stop(save=False)
    return buf, boss


def stand(env, buf, boss, x, y):
    """The hero (Corvin's single straight shot) at (x, y); its observation."""
    buf.seek(0)
    env.pb.load_state(buf)
    env._held = 0
    m = env.pb.memory
    m[PL], m[PL + 21] = 2, 2
    pin(env.pb, boss)
    put16(env.pb, PL + 9, x)
    put16(env.pb, PL + 11, y)
    return env.observe()


def hits(env, boss, x, y, pad, frames=70):
    """Turn, then fire from a held pose: did the bud count a hit?"""
    m = env.pb.memory
    for f in range(frames):
        pin(env.pb, boss)
        put16(env.pb, PL + 9, x)
        put16(env.pb, PL + 11, y)
        m[PL + 15] = 120
        env._set_action(pad if f < 4 else ACTION_A)
        env.pb.tick()
        if m[BUD_HITS] or m[BUD_PHASE] != RIPE:
            return True
    return False


def main() -> int:
    buf, boss = ripe_state()
    env = QuintraPyBoyEnv(pilot.ROOT / "rom/working/quintra.gbc")
    bx, by = (c * 8 for c in cell_of(24))
    target = {"x": bx, "y": by, "hitbox": 0x88, "giant": False}

    # 1. A sweep above the row.
    wrong, loose, n_hit = [], 0, 0
    for x in range(bx - 14, bx + 9):
        obs = stand(env, buf, boss, x, by - 44)
        says = pilot.briar_lane(obs, (bx, by), REACH, x, by - 44) == ACTION_DOWN
        old = pilot.hostile_firing_action(obs, target, REACH) == ACTION_DOWN
        real = hits(env, boss, x, by - 44, ACTION_DOWN)
        n_hit += real
        loose += old and not real
        if says != real:
            wrong.append((x - bx, says, real))
    check(n_hit == 8, f"8 columns of 23 hit the 8 px cell ({n_hit})")
    check(not wrong, f"briar_lane agrees with the cart on every column {wrong}")
    check(loose > 0, f"control: the old check accepts columns that miss ({loose})")

    # 2. Along the row, from beyond the live hedge.
    x, y = bx - 60, by - 1
    obs = stand(env, buf, boss, x, y)
    check(pilot.briar_lane(obs, (bx, by), REACH, x, y) == 0,
          "no lane through live hedge")
    check(not hits(env, boss, x, y, ACTION_RIGHT), "the cart: that shot never arrives")

    # 3. Turn, then fire.
    x, y = bx - 1, by - 44
    obs = stand(env, buf, boss, x, y)
    crown = next(h for h in obs["hostiles"] if h.get("briar_target"))
    check(crown["briar_buds"][0] == crown["briar_target"] == (bx, by),
          f"observe() lists the ripe bud {crown['briar_buds']}")
    pilot.reset_pilot()
    pilot._taps.update(aim=ACTION_RIGHT, aim_held=9)
    check(pilot.briar_action(obs, crown, 5) == ACTION_DOWN, "off aim: the pad, no A")
    pilot._taps.update(aim=ACTION_DOWN, aim_held=1)
    check(pilot.briar_action(obs, crown, 5) == ACTION_DOWN, "one beat of aim: still turning")
    pilot._taps.update(aim=ACTION_DOWN, aim_held=2)
    check(pilot.briar_action(obs, crown, 5) == ACTION_A, "on aim: A alone, on any beat")

    # 4. Nearest first, but a bud without a lane does not hold the hero.
    two = {**crown, "briar_target": (bx + 24, by),
           "briar_buds": [(bx + 24, by), (bx, by)]}
    check(pilot.briar_action(obs, two, 0) == ACTION_A,
          "a farther bud with a lane is shot at before walking to the nearer")

    # 5. Wolfkin's blade keeps its own beat: pad + A is his stab.
    pilot.reset_pilot()
    blade = {**obs, "class_id": 0}
    near = {**target, "y": by}
    blade["y"] = by - 30
    check(pilot.hostile_firing_action(blade, near, pilot.FIRE_RANGES[0]) == ACTION_DOWN
          and pilot.briar_action(blade, crown, 0) == ACTION_DOWN | ACTION_A,
          "Wolfkin stabs (pad + A), he does not turn and spin")
    pilot.reset_pilot()
    env.close()
    print("FAILED: " + "; ".join(fails) if fails
          else "[pilot-briar-aim] PASS shots go where the pilot aims")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
