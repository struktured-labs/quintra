#!/usr/bin/env python3
"""The Blood Hydra gives an average player time to walk away (#1823).

Live ROM, all four acts, Normal: the core's HP is put just under each act's
line, the hero's is held, and what the fight then does is timed in its own ticks.

  * bite: the mark holds REACT ticks, an average player's reaction, and LEAVE
    more: the ~14 to walk out of the strike's column and 10 to spare. The last
    act's held 32, so 11 were left;
  * Blood Rain and the wall vents: marked for REACT and LEAVE_POOL more, then
    alight for at most half the time to the next pool. A pool burned 120 of
    the last act's 180 ticks, and most floor damage was walking into one;
  * a head rests REST ticks between strikes, its scales shut (REST_RAGE in the
    last act): a breath for the player, and a longer fight;
  * every act starts with a full bar on Normal; Easy has no refill.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_hydra_warning.py
"""
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402

ROM = ROOT / "rom/working/quintra.gbc"
STATES = Path(os.environ.get("QUINTRA_STAGE_STATE_DIR", ROOT / "tmp/stage-states"))
SYM = {m[1]: int(m[2], 16) for m in re.finditer(
    r"DEF (\S+) 0x([0-9A-Fa-f]+)", ROM.with_suffix(".noi").read_text())}
EN, PL, ACT = SYM["_entities"], SYM["_player"], SYM["_boss_act"]
WARN, LIVE, KIND, DEPTH = (SYM[s] for s in ("_bf_warn", "_bf_live", "_bf_kind", "_hh_depth"))
LUNGE, SPIT, GAPE = 2, 6, 7
IDLE, AIM, COUNTED = 0, 1, 9          # COUNTED: aiming, its mark timed
# A pool or a rest is timed a frame after it is first seen: the cart writes its
# kind first and its timer last, and a frame can end between the two.
SEEN = 8
LAVA, WALL = 1, 5                       # boss_floor.h: Blood Rain, a vent
REACT = 21
LEAVE, LEAVE_POOL = 24, 32
REST, REST_RAGE = 90, 32
FRAMES = 2600
bad = []


def check(ok, what, got=""):
    print(f"[hydra-warning] {'PASS' if ok else 'FAIL'} {what}{'' if ok else f': {got}'}")
    if not ok:
        bad.append(what)


def watch(suffix=""):
    """Per act: {bites, rests, pools (warn, burn), gaps between pools, hp}."""
    env = QuintraPyBoyEnv(ROM)
    env.load_state(STATES / f"quintra-stage-08-boss-wolfkin{suffix}.pyboy")
    mem = env.pb.memory
    core = EN + mem[SYM["_large_boss_index"]] * 28
    heads = env._hydra_heads_at()
    top, out = mem[core + 23], []
    for act in range(4):
        got = dict(bites=[], rests=[], pools=[], vents=[], gaps=[], hp=0)
        if act:
            mem[core + 14] = top * (4 - act) // 4 - 2
            for _ in range(240):
                mem[PL + 2] = mem[PL + 1]
                env.step(0, 1)
                if mem[ACT] == act:
                    break
            assert mem[ACT] == act, f"act {act + 1} never began"
            env.step(0, 6)
        got["hp"] = mem[core + 14] / top
        hold = mem[core + 14]
        was = [mem[heads + 4 * i + 2] for i in range(3)]
        patch, since = [mem[KIND + k] for k in range(4)], None
        lit = {}
        shot = [False] * 3          # #1909: since its bite the head shot
        for f in range(FRAMES):
            mem[PL + 2], mem[core + 14] = mem[PL + 1], hold
            for i in range(3):
                # The strike's depth is read on the mark's first tick.
                if was[i] != COUNTED:
                    mem[DEPTH + i] = 255
            env.step(0, 1)
            for i in range(3):
                state, timer = mem[heads + 4 * i + 2], mem[heads + 4 * i + 3]
                shot[i] = state in (SPIT, GAPE) or shot[i] and state != LUNGE
                if state == AIM and mem[DEPTH + i] != 255 and was[i] != COUNTED:
                    got["bites"].append(timer)
                    was[i] = COUNTED
                elif state == IDLE and was[i] not in (IDLE, SEEN):
                    was[i] = SEEN
                elif state == IDLE and was[i] == SEEN:
                    # After its own attack a head goes on with the rest it had.
                    if not shot[i]:
                        got["rests"].append(timer)
                    was[i] = IDLE
                elif state != AIM or was[i] != COUNTED:
                    was[i] = state
            for k in range(4):
                kind, warn, live = mem[KIND + k], mem[WARN + k], mem[LIVE + k]
                if kind and not patch[k]:
                    patch[k] = SEEN
                elif patch[k] == SEEN and kind in (LAVA, WALL):
                    got["pools" if kind == LAVA else "vents"].append([warn, live])
                    if kind == LAVA:
                        if since is not None:
                            got["gaps"].append(f - since)
                        since = f
                    patch[k] = kind
                else:
                    patch[k] = kind
        out.append(got)
    env.pb.stop(save=False)
    return out


def main():
    for act, g in enumerate(watch(), 1):
        print(f"  act {act}: marks {sorted(set(g['bites']))}, rests {sorted(set(g['rests']))}, "
              f"pools {g['pools'][:3]}, vents {g['vents'][:3]}, pool every {g['gaps'][:3]}, bar {g['hp']:.0%}")
        check(g["bites"] and min(g["bites"]) >= REACT + LEAVE, f"act {act}: a bite's mark leaves time to walk away", g["bites"])
        check(g["rests"] and min(g["rests"]) >= (REST_RAGE if act == 4 else REST), f"act {act}: a head rests", g["rests"])
        for name in ("pools", "vents") if act > 3 else ("pools",) if act > 1 else ():   # #1909: vents in IV
            check(g[name] and min(w for w, _ in g[name]) >= REACT + LEAVE_POOL, f"act {act}: {name} warn in time", g[name])
        if act > 1:
            check(g["gaps"] and 2 * max(b for _, b in g["pools"]) <= min(g["gaps"]), f"act {act}: a pool burns half the time at most", (g["pools"], g["gaps"]))
            check(g["hp"] >= 0.98, f"act {act}: starts with a full bar")
    easy = watch("-easy")
    check(all(g["hp"] < 0.8 for g in easy[1:]), "Easy: no refill")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
