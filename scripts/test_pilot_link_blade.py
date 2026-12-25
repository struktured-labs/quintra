#!/usr/bin/env python3
"""Wolfkin's pilot keeps his blade off Duskharrow while the Soul Link holds (#1788).

The two wisps circle 28 px from the reaper's middle. Level with it they are
inside its 40x24 hit box, so a stab at one there reached the reaper too, and
the link sent the hit back: about half of what the arena's Wolfkin lost.

  1. Live ROM (stage-6 boss checkpoint): for each of the eight headings and
     the spin, every live blade segment lies inside blade_boxes' reach, and
     some segment comes within 4 px of its far end.
  2. Live ROM, the link on: a stab with the reaper in blade_boxes comes back
     (HP lost, the reaper unhurt); one blade_on_reaper calls clear does not.
  3. link_guard: holds A for a wisp beside the reaper, keeps it for a wisp
     above it, for another hero, and once the link is off. With no clean
     stab, linked_blade_action stands off without attacking.
  4. The HUD's LINK warning (Act II on, clock 96..127) backs him off from
     tick 104: his Flame Ward would sear the reaper through the link.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_pilot_link_blade.py
"""
import io
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as rpc  # noqa: E402
from quintra_pass_input import PassInput  # noqa: E402
from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402

STATE = Path(os.environ.get("QUINTRA_STAGE_STATE_DIR", ROOT / "tmp/stage-states")) \
    / "quintra-stage-06-boss-wolfkin.pyboy"
U, R, D, L = rpc.ACTION_UP, rpc.ACTION_RIGHT, rpc.ACTION_DOWN, rpc.ACTION_LEFT
A, SPIN, ES, FANG = rpc.ACTION_A, 0, 28, 0xF1
KEY = {U: 0x04, R: 0x01, D: 0x08, L: 0x02, A: 0x10}


def main() -> int:
    env = QuintraPyBoyEnv(ROOT / "rom/working/quintra.gbc")
    env.load_state(STATE)
    pb, m, g = env.pb, env.pb.memory, env.addrs
    en, pl = g["_entities"], g["_player"]
    boss = next(en + i * ES for i in range(32)
                if m[en + i * ES] == 2 and m[en + i * ES + 1] & 1 and m[en + i * ES + 20] & 1)
    cur = {"pad": 0, "hero": (100, 60), "reaper": (100, 60), "link": 0, "n": 0}

    def put(at, v):
        m[at], m[at + 1] = v & 255, v >> 8

    def on_pass(_n):
        cur["n"] += 1
        put(pl + 9, cur["hero"][0]); put(pl + 11, cur["hero"][1])
        put(boss + 3, cur["reaper"][0]); put(boss + 7, cur["reaper"][1])
        # boss_phase.c links from Act II (x_frac: act + 1) while the clock
        # (y_frac) is 128..223.
        m[boss + 2], m[boss + 6] = 1 + cur["link"], 150 if cur["link"] else 0
        for i in range(32):                 # nothing else may hurt or be hit
            e = en + i * ES
            if e != boss and m[e] and not (m[e] == 1 and m[e + 1] & 0x10):
                m[e] = m[e + 1] = 0

    def keys(_n):
        k = sum(v for b, v in KEY.items() if cur["pad"] & b)
        return k | KEY[A] if 2 <= cur["n"] <= 3 else k

    PassInput(pb, ROOT / "rom/working/quintra.gbc", on_pass=on_pass, keys=keys)
    snap = io.BytesIO()
    pb.save_state(snap)

    def swing(pad, hero, reaper, link):
        """(segment boxes seen, HP lost, reaper HP lost) over one swing."""
        snap.seek(0)
        pb.load_state(snap)
        cur.update(pad=pad, hero=hero, reaper=reaper, link=link, n=0)
        m[pl + 1] = m[pl + 2] = 10
        m[pl + 15] = 0
        hp, bhp, seen = 10, m[boss + 14], set()
        for _ in range(90):
            pb.tick()
            if cur["n"] < 2:
                m[pl + 15] = 0
                hp, bhp = m[pl + 2], m[boss + 14]
            for i in range(32):
                e = en + i * ES
                if m[e] == 1 and m[e + 1] & 0x11 == 0x11 and m[e + 23] == FANG:
                    x, y, hb = m[e + 3], m[e + 7], m[e + 25]
                    seen.add((x, y, x + (hb >> 4), y + (hb & 15)))
            if cur["n"] > 34:
                break
        return seen, hp - m[pl + 2], bhp - m[boss + 14]

    bad = []
    hx, hy = 100, 60
    for pad in (U, U | R, R, D | R, D, D | L, L, U | L, SPIN):
        seen, _, _ = swing(pad, (hx, hy), (8, 100), 0)
        boxes = rpc.blade_boxes(hx, hy, pad)
        edge = [f(b[k] for b in boxes) for k, f in enumerate((min, min, max, max))]
        real = [f(b[k] for b in seen) for k, f in enumerate((min, min, max, max))] \
            if seen else None
        # The hero walks a pixel or two under a held pad before on_pass re-seats it.
        ok = real and all(abs(a - b) <= 4 for a, b in zip(edge, real))
        print(f"[link-blade] pad {pad:2d}: model {edge}, cart {real}")
        if not ok:
            bad.append(f"pad {pad}: the blade reaches {real}, the pilot thinks {edge}")

    def obs(hero, reaper, wisp, link=True, cls=0):
        body = {"giant": True, "pattern": rpc.DUSK_SKIN, "x": reaper[0], "y": reaper[1]}
        return {"x": hero[0], "y": hero[1], "class_id": cls, "dusk": {"link": link},
                "hostiles": [body, {"giant": False, "x": wisp[0], "y": wisp[1], "hitbox": 0x66}]}

    # The wisp stands level with the reaper (left of it), or above it.
    reaper = (112, 64)
    beside, above = (reaper[0] - 24, reaper[1] + 8), (reaper[0] + 4, reaper[1] - 20)
    side_hero = (beside[0] - 30, beside[1] - 3)
    top_hero = (above[0] - 34, above[1] - 6)
    for name, hero, wisp, holds in (("beside", side_hero, beside, True),
                                    ("above", top_hero, above, False)):
        reach = rpc.blade_on_reaper(obs(hero, reaper, wisp), *hero, R)
        _, lost, hurt = swing(R, hero, reaper, 1)
        kept = bool(rpc.link_guard(obs(hero, reaper, wisp), R | A) & A)
        print(f"[link-blade] wisp {name}: pilot says reach={reach}, the cart took {lost} HP "
              f"(reaper lost {hurt}), A kept={kept}")
        if reach != holds or bool(lost) != holds or hurt or kept == holds:
            bad.append(f"wisp {name}: reach {reach}, HP lost {lost}, reaper lost {hurt}, A kept {kept}")
    beside_obs = dict(hero=side_hero, reaper=reaper, wisp=beside)
    if not rpc.link_guard(obs(**beside_obs, cls=2), R | A) & A:
        bad.append("a ranged hero's shot at a wisp was held")
    if not rpc.link_guard(obs(**beside_obs, link=False), R | A) & A:
        bad.append("the blade was held with no link")
    real_obs = env.observe()
    near = dict(beside_obs, hero=(side_hero[0] + 12, side_hero[1]))
    real_obs.update(obs(**near))
    act = rpc.linked_blade_action(real_obs)
    print(f"[link-blade] beside the linked reaper the pilot plays {act:#x}")
    if act & A or not act & L:
        bad.append(f"no stand-off beside the linked reaper: {act:#x}")
    # The LINK warning, read from the cart's clock: late in it he backs off
    # already; early in it, and with no warning, he fights on.
    for clock, act_no, soon in ((108, 1, True), (98, 1, False), (108, 0, False), (60, 1, False)):
        m[g["_boss_phase_clock"]], m[g["_boss_act"]] = clock, act_no
        m[g["_boss_link_active"]] = 0
        dusk = env.observe()["dusk"]
        warned = dict(real_obs, dusk=dusk)
        act = rpc._controller_action(warned, 1)
        print(f"[link-blade] act {act_no} clock {clock}: link_in {dusk.get('link_in')}, plays {act:#x}")
        if rpc.dusk_link_soon(warned) != soon or (soon and act & A):
            bad.append(f"act {act_no} clock {clock}: soon {rpc.dusk_link_soon(warned)}, plays {act:#x}")
    env.close()
    for b in bad:
        print(f"[link-blade] FAIL {b}")
    if not bad:
        print("[link-blade] PASS the pilot knows the blade's reach and keeps it off the linked reaper")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
