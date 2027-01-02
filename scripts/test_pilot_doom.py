#!/usr/bin/env python3
"""The arena pilot answers the Doom Strike and Briar's Bramble Creep (#1621).

Live ROM, closed loop: the real run_pyboy_checkpoints.controller_action
reads QuintraPyBoyEnv observations of the cart and its pad drives the cart.

  1. Doom Strike omen on Harkstone (Prism Cataclysm), Kiln King (Kiln
     Eruption) and Briar Crown (Crown of Thorns). The hero starts on open
     floor 7+ cells from every safe cell. Control: a hero standing there is
     struck (10 -> 2 HP). Pilot: it reaches a safe cell, stands on one of the
     deepest cells it can reach in time (not an edge: #1622), and is spared.
  2. Absolute Zero on Rimeweaver. All five heroes reach shelter from the
     far corner after a Slow request, including immune Picsean.
  3. Bramble Creep (Briar, Act IV). The band starts on the hero in a corner
     (BRAMBLE_SPOTS). Control: a hero standing there has its feet on live
     thorn. Pilot: its feet are never on a live thorn cell (the thorn-blind
     pilot was, 167 and 95 frames).

Also the observation (ROM-free): obs["doom"] is None outside a boss room
and in Hexa's sanctum, whose coil state shares SCRATCH_DOOM's bytes.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_pilot_doom.py
"""
import re
import sys
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as rpc  # noqa: E402
from quintra_pyboy_env import QuintraPyBoyEnv, _symbol_addresses  # noqa: E402
from test_boss_identity import ROM, PL, addr, enter_boss, put16  # noqa: E402

DOOM = addr("_reach_queue") + 614
HP, IFRAMES = PL + 2, PL + 15
BUTTONS = ((0x01, "up"), (0x02, "right"), (0x04, "down"), (0x08, "left"),
           (0x10, "a"), (0x20, "b"))
DOOM_H = (ROOT / "src/game/boss_doom.h").read_text()
RECOVER = int(re.search(r"#define DOOM_RECOVER_TICKS +(\d+)", DOOM_H).group(1))
FAR_CELLS = 7           # the hero starts at least this many steps from shelter
STALL_MAX = 8           # frames a held pad may fail to move the hero
failures = 0


def check(ok, msg):
    global failures
    print(("PASS " if ok else "FAIL ") + msg)
    failures += not ok


def env_for(pb):
    env = QuintraPyBoyEnv.__new__(QuintraPyBoyEnv)
    env.rom = Path(ROM)
    env.addrs = _symbol_addresses(Path(ROM))
    env.pb = pb
    env.report_fold_cells = False
    env.episode_frames = 0
    env._bb_bands = [None, None]
    env._bb_seen_idle = [False, False]
    return env


class Pad:
    def __init__(self, pb):
        self.pb, self.held = pb, 0

    def set(self, mask):
        for bit, name in BUTTONS:
            if mask & bit and not self.held & bit:
                self.pb.button_press(name)
            elif self.held & bit and not mask & bit:
                self.pb.button_release(name)
        self.held = mask


def tick(env, pad, action):
    """One frame, the way qa_sweep drives the cart: the emulator ticks and
    env.episode_frames does not move (the env must not lean on it)."""
    pad.set(action)
    env.pb.tick(1, render=False, sound=False)


def hero_at_cell(pb, cell):
    """The grid-aligned pose of a pilot cell (feet cell == cell)."""
    put16(pb, PL + 9, cell[0] * 8 - 2)
    put16(pb, PL + 11, cell[1] * 8 - 8)


def far_cell(obs):
    """An open, hazard-free cell FAR_CELLS+ walking steps from every safe
    cell, but well inside the omen's reach at the slowest walk."""
    cells = rpc.doom_safe_cells(obs)
    assert cells, "the omen has no open safe cell"
    tiles, w, h = rpc.doom_grid(obs)
    dist, queue = {c: 0 for c in cells}, list(cells)
    for cur in queue:
        x, y = cur
        for nxt in ((x, y - 1), (x + 1, y), (x, y + 1), (x - 1, y)):
            if nxt not in dist and rpc.cell_open(tiles, w, h, *nxt):
                dist[nxt] = dist[cur] + 1
                queue.append(nxt)
    budget = obs["doom"]["left"] * rpc.DOOM_PX_PER_FRAME / 8
    ok = [c for c, d in dist.items() if FAR_CELLS <= d <= budget * 0.6
          and not rpc.hazard_score(obs, *rpc._doom_pose(c))]
    assert ok, "no open floor far enough from shelter"
    return min(ok, key=lambda c: (-dist[c], c))


def run_omen(env, pad, pilot, keep):
    """Drive the omen to its strike. Returns (hp after, feet at the strike,
    rects)."""
    pb = env.pb
    rpc.reset_pilot()
    rects, feet = env.observe()["doom"]["rects"], None
    stall = run_omen.stall = 0
    last = None
    for n in range(400):
        keep(pb)
        pb.memory[HP] = 10
        pb.memory[IFRAMES] = 120       # no other hit muddles the reading
        obs = env.observe()
        if obs["doom"] is None:
            break
        feet = rpc.doom_feet_cell(obs)
        action = rpc.controller_action(obs, n) if pilot else 0
        here = (obs["x"], obs["y"])
        stall = stall + 1 if action & 0x0F and here == last else 0
        run_omen.stall = max(run_omen.stall, stall)
        last = here
        tick(env, pad, action)
        if pb.memory[DOOM] != 1:
            # A strike leaves DOOM_RECOVER_TICKS; a cancel (a popped bud, a
            # gimmick answer) leaves DOOM_CANCEL_TICKS and is no "spared".
            assert pb.memory[DOOM] == 2 and pb.memory[DOOM + 1] == RECOVER, (
                f"the omen ended without a strike (state {pb.memory[DOOM]}, "
                f"t {pb.memory[DOOM + 1]})")
            return pb.memory[HP], feet, rects
    raise AssertionError("the omen never struck")


def depth_of(cell, rects):
    best = -1
    for tx, ty, rw, rh in rects:
        x, y = cell
        if tx <= x < tx + rw and ty <= y < ty + rh:
            best = max(best, min(x - tx, tx + rw - 1 - x, y - ty, ty + rh - 1 - y))
    return best


def omen_case(name, setup, keep):
    """setup() -> (pb, boss) with the omen live; run control, then pilot."""
    for pilot in (False, True):
        pb, boss = setup()
        try:
            env, pad = env_for(pb), Pad(pb)
            obs = env.observe()
            check(obs["doom"] is not None and obs["doom"]["rects"],
                  f"{name}: obs['doom'] reports the omen and its safe cells")
            start = far_cell(obs)
            hero_at_cell(pb, start)
            hp, feet, rects = run_omen(env, pad, pilot, lambda p: keep(p, boss))
            if not pilot:
                check(hp == 2, f"{name}: control, a hero standing at {start} is struck "
                      f"(hp {hp}, want 2)")
                continue
            reach = rpc.doom_safe_cells(obs)
            deepest = max(d for _, d in reach.values())
            check(hp == 10, f"{name}: the pilot from {start} is spared (hp {hp})")
            # Under Harkstone's stone the route pressed into the statue box
            # (no step) for ~45 frames before the box was a wall.
            check(run_omen.stall <= STALL_MAX,
                  f"{name}: no pad held against a wall (longest {run_omen.stall} frames)")
            check(depth_of(feet, rects) >= min(deepest, 1),
                  f"{name}: it stands in from the edge at {feet} "
                  f"(depth {depth_of(feet, rects)}, deepest {deepest})")
        finally:
            pb.stop(save=False)


def absolute_zero():
    """The southwest corner is nine cardinal steps from a pillar (#1581)."""
    import test_boss_doom as wyrm
    for hero, name in enumerate(("Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine")):
        pb, boss = enter_boss(3, keep_open=True, hero=hero)
        try:
            wyrm.settle(pb, 10)
            pb.memory[boss + 14] = pb.memory[boss + 23] * 3 // 4 - 1
            wyrm.settle(pb, 60)
            # Request the breath's condition through the game's immunity check.
            pb.memory[addr("_status_apply_req")] = wyrm.QSTATUS_SLOW
            pb.tick(8)
            slowed = pb.memory[wyrm.STATUS_KIND] == wyrm.QSTATUS_SLOW
            check(slowed == (hero != 3), f"{name} before Absolute Zero: Slow={slowed}")
            wyrm.start_doom(pb)
            env = env_for(pb)
            hero_at_cell(pb, (1, 15))
            if hero == 2:
                # With a wall on that diagonal, follow the cardinal route.
                rpc.reset_pilot()
                blocked = dict(env.observe(), statue_box=(2, 14, 1, 1))
                check(rpc.doom_action(blocked) in (rpc.ACTION_UP, rpc.ACTION_RIGHT),
                      "Corvin walks around a blocked corner")
            state = BytesIO()
            pb.save_state(state)
            # From the east the routing grid can reach the target column
            # before the feet enter it. Test both directions of approach.
            for start in ((1, 15), (25, 15)):
                state.seek(0)
                pb.load_state(state)
                hero_at_cell(pb, start)
                hp, feet, rects = run_omen(env, Pad(pb), True, lambda p: None)
                check(hp == 10 and depth_of(feet, rects) >= 0,
                      f"{name}: {start} to shelter at {feet} before Absolute Zero (hp {hp})")
        finally:
            pb.stop(save=False)


def harkstone():
    import test_harkstone_bar as T
    pb, boss = enter_boss(0, keep_open=True)
    T.settle(pb, 10)
    top = pb.memory[boss + 23] or pb.memory[boss + 14]
    pb.memory[boss + 14] = top * 3 // 4 - 2
    T.settle(pb, 60)
    T.omen(pb)
    T.settle(pb, 12)                     # the well cells recolour
    return pb, boss


def harkstone_keep(pb, boss):
    import test_harkstone_bar as T
    T.clear_hostile_shots(pb)


def kiln():
    import test_kiln_bar as T
    from test_kiln_king import fuse
    pb, boss = enter_boss(2, keep_open=True)
    fuse(pb, boss, (16, 112))
    T.erupt(pb, boss)
    return pb, boss


def kiln_keep(pb, boss):
    import test_kiln_bar as T
    T.calm(pb, boss)


def briar():
    import test_briar_bar as T
    f = T.Fight()
    f.hero = (40, 100)
    hp = f.set_act(1)
    f.full_growth(hp)
    f.hero = None
    T.hero_at_tile(f.pb, 4, 13)
    T.erupt(f, hp)
    briar.hp = hp
    return f.pb, f.boss


def briar_keep(pb, boss):
    import test_briar_bar as T
    T.clear_shots(pb, boss)
    pb.memory[boss + 14] = briar.hp


# Spots where the thorn-blind pilot stood on live thorn 167 and 95 frames
# (the fight walked it into a corner band; a pad + A stab lunged it in).
BRAMBLE_SPOTS = ((16, 17), (64, 104))


def bramble_case():
    import io
    import test_briar_bar as T
    from test_briar_crown import T_DEAD, vram_cell
    f = T.Fight()
    pb, boss = f.pb, f.boss
    try:
        f.hero = (40, 100)
        hp = f.set_act(3)            # #1726: the creep is Act IV's
        f.full_growth(hp)
        snap = io.BytesIO()
        pb.save_state(snap)
        for spot in BRAMBLE_SPOTS:
            for pilot in (False, True):
                snap.seek(0)
                pb.load_state(snap)
                f.hero = spot
                f.tick(hp=hp)
                f.hero = None
                env, pad = env_for(pb), Pad(pb)
                rpc.reset_pilot()
                env.observe()                    # the env sees the walls idle
                pb.memory[T.CREEP_T] = 1         # the creep starts on the hero
                on_thorn = frames = was = 0
                out_at_live = None
                for n in range(2 * 48 + T.HOLD + 200):
                    pb.memory[HP] = 10
                    pb.memory[boss + 14] = hp
                    T.clear_shots(pb, boss)
                    obs = env.observe()
                    tick(env, pad, rpc.controller_action(obs, n) if pilot else 0)
                    ph = pb.memory[T.PHASE]
                    if ph in (2, 3):
                        if out_at_live is None:
                            # The observation adds a one-cell safety margin
                            # around the warning. Check the actual dry or
                            # live twigs underfoot as the first band grows.
                            tile, attr = vram_cell(pb, rpc.doom_feet_cell(env.observe()))
                            out_at_live = not (T_DEAD <= tile <= T_DEAD + 2
                                               and attr in (0x08, T.ATTR_LIVE))
                        frames += 1
                        _, a = vram_cell(pb, rpc.doom_feet_cell(env.observe()))
                        # Two frames running: a throw off the hedge tries its
                        # ways inside one pass, and a frame can end in a try
                        # it takes back (#1828).
                        live = a == T.ATTR_LIVE
                        on_thorn += live and was
                        was = live
                    if frames and ph == 0:
                        break
                    if n == 60 and not frames and ph == 0:
                        raise AssertionError("no Bramble Creep started")
                who = "pilot" if pilot else "control"
                check(frames > 0, f"bramble {spot} ({who}): the thorns went live")
                if pilot:
                    check(on_thorn == 0, f"bramble {spot}: the pilot's feet were on live "
                          f"thorn {on_thorn} frames")
                    check(out_at_live, f"bramble {spot}: the pilot left the band in its "
                          f"warning, before the thorns went live")
                else:
                    check(out_at_live is False, f"bramble {spot}: the stationary control "
                          "starts the live phase on the warning")
                    check(on_thorn > 0, f"bramble {spot}: control, a hero standing there is "
                          f"on live thorn ({on_thorn} frames)")
    finally:
        pb.stop(save=False)


def observation_gates():
    """obs['doom'] reads SCRATCH_DOOM only in a boss room."""
    class Mem(dict):
        def __getitem__(self, k):
            return self.get(k, 0)
    env = QuintraPyBoyEnv.__new__(QuintraPyBoyEnv)
    env.addrs = {"_reach_queue": 0xD000, "_procgen_current_room_is_boss": 0xC000,
                 "_hexa_boss_active": 0xC001, "_room_world_width": 0xC002,
                 "_room_world_height": 0xC003}
    mem = Mem()
    base = 0xD000 + env.DOOM_OFS
    for k, v in enumerate((1, 150, 150, 1, 4, 5, 3, 3)):
        mem[base + k] = v
    check(env._doom(mem) is None, "obs['doom'] is None outside a boss room")
    mem[0xC000] = 1
    got = env._doom(mem)
    check(got == {"left": 150, "length": 150, "rects": [(4, 5, 3, 3)]},
          f"obs['doom'] in a boss room: {got}")
    for k, v, what in ((2, 1, "a length no omen has"), (1, 0, "no ticks left"),
                       (6, 0xF0, "a rect wider than DOOM_SAFE_SIDE"),
                       (4, 30, "a rect past the room")):
        keep = mem[base + k]
        mem[base + k] = v
        check(env._doom(mem) is None, f"obs['doom'] ignores stale bytes: {what}")
        mem[base + k] = keep
    mem[base + 6] = 9
    check(env._doom(mem) is None, "no Colossus gives a 9-cell shelter")
    mem[0xC001] = 1
    check(env._doom(mem) is not None, "but a lane shut in Hexa's sanctum does (#1586)")


def main():
    observation_gates()
    absolute_zero()
    omen_case("Harkstone", harkstone, harkstone_keep)
    omen_case("Kiln King", kiln, kiln_keep)
    omen_case("Briar Crown", briar, briar_keep)
    bramble_case()
    print(f"test_pilot_doom: {'FAIL' if failures else 'PASS'} ({failures} failure(s))")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
