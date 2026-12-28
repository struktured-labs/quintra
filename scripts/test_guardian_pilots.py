#!/usr/bin/env python3
"""The pilots treat a stone guardian's line and ring as danger (#1923).

They knew only shots, and neither attack is one: an arena or a bot run would
have stood in the ring and in the beam, and every room with a guardian would
read harder than it is.

Live ROM, closed loop, a room of each kind (test_trap_guardians.py's). The hero
stands where the guardian has just locked on, then
  * control: nobody moves, and is hit;
  * the PyBoy pilot plays (run_pyboy_checkpoints.controller_action), and
  * the mGBA bot's DoomPilot.filter answers a held A,
each over LOCKS locks: no hit. And the pilot's boxes hold the spot, with the
time left counting down to the hit.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy --with pillow --with numpy --with lupa python scripts/test_guardian_pilots.py
"""
import sys

import run_pyboy_checkpoints as rpc
import test_bot_doom_shelter as bots
import test_pilot_doom as pilots
from test_stage_archetypes import generated_room
from test_stage_events import PL, addr
from test_trap_guardians import FIRE, FULL, HP, IFRAMES, LASER, LOBBER, LOCK, get16, quiet, ready, sentry, stand_spot

LOCKS = 4
ACTIONS = ((1, "up"), (2, "right"), (4, "down"), (8, "left"), (16, "a"), (32, "b"))
fails = []


def play(pb, spot, keys):
    """From a fresh lock until the attack is over; the health lost."""
    if ready(pb, spot) is None:
        fails.append(f"no lock at {spot}")
        return 0
    pb.memory[HP], pb.memory[IFRAMES] = FULL, 0
    n = 0
    while sentry(pb)["phase"] in (LOCK, FIRE) and n < 200:
        keys(pb, n)
        pb.tick()
        quiet(pb)
        n += 1
    for _ in range(4):
        pb.tick()
        quiet(pb)
    lost = FULL - pb.memory[HP]
    for _bit, name in ACTIONS:
        pb.button_release(name)
    return lost


def probe_kind(kind):
    def probe(pb, _tiles):
        s = sentry(pb)
        pb.memory[addr("_trap_sentry_count")] = 1
        quiet(pb)
        spot = stand_spot(pb, s["x"] * 8 + 8, s["y"] * 8 + 8, 40)
        env = pilots.env_for(pb)
        seen = []

        def stand(pb, n):
            obs = env.observe()
            hx, hy = obs["x"] + 8, obs["y"] + 12
            seen.append([h["delay"] for h in obs["hazards"] if h["kind"] == "guardian"
                         and h["x0"] <= hx < h["x1"] and h["y0"] <= hy < h["y1"]])
        if not play(pb, spot, stand):
            fails.append(f"CONTROL {kind}: a hero who stood still was not hit")
        first = [min(d) for d in seen if d]
        if len(first) < len(seen) - 3 or first != sorted(first, reverse=True) or first[-1] > 2:
            fails.append(f"{kind}: the pilot's boxes miss the spot or the time: "
                         f"{len(first)} of {len(seen)} frames, {first[:3]} to {first[-3:]}")

        rpc.reset_pilot()
        held = [0]

        def pilot(pb, n):
            act = int(rpc.controller_action(env.observe(), n))
            for bit, name in ACTIONS:
                if (act ^ held[0]) & bit:
                    (pb.button_press if act & bit else pb.button_release)(name)
            held[0] = act
        lost = []
        for _ in range(LOCKS):
            held[0] = 0
            lost.append(play(pb, spot, pilot))
        if any(lost):
            fails.append(f"{kind}: the PyBoy pilot was hit for {lost}")

        names = dict(bots.live_env(), QUINTRA_SENTRY_COUNT_ADDR=addr("_trap_sentry_count"))
        bot = bots.Bot(pb.memory, names)
        g = bot.lua.globals()
        g.RS = addr("_run_state")
        # The parts of a large room past 20x17; a Colossus arena has neither.
        g.WX, g.WB = addr("_room_world_extension"), addr("_room_world_bottom")
        bot_lost = []
        for _ in range(LOCKS):
            pad = bots.Pad(pb)
            bot_lost.append(play(pb, spot, lambda pb, n: pad.set(bot.keys(bots.KEY_A, n)[0])))
            pad.set(0)
        if any(bot_lost):
            fails.append(f"{kind}: the mGBA bot was hit for {bot_lost}")
        print(f"  {kind}: the pilot lost {lost}, the bot {bot_lost}, over {LOCKS} locks each")
    return probe


def main():
    for kind, room in (("laser", LASER), ("lobber", LOBBER)):
        generated_room(room[0], seed=room[1], local_room=room[2], probe=probe_kind(kind))
    for f in fails:
        print("  FAIL", f)
    print(f"[guardian-pilots] {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
