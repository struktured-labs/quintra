#!/usr/bin/env python3
"""The arena pilot keeps striking a shut boss body it may not walk into (#1828).

Live ROM, closed loop: run_pyboy_checkpoints.controller_action in the Sun
Golem's arena. Its torso takes hits while it is shut, and touching it costs a
heart. The pilot's keep-off looked 8 px ahead and stopped Wolfkin 2 px short of
its reach: 20 of 32 fights ended with no damage dealt at all.

  * no hero goes TEN SECONDS without hurting the Golem, from the arena door and
    from the three spots where a hero used to freeze for the rest of the fight:
    one or two pixels short of a firing pose, and turned away from the body with
    no room for an aim tap;
  * a hero with range fights the shut body from further off: at most NEAR of the
    time inside 10 px of it, where a slipped thumb costs a heart. Wolfkin has to
    stand there;
  * nor does the pilot pay for that by leaning on it: TOUCHES at most, a minute;
  * control: a hero that stands still trips the ten seconds.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_pilot_boss_reach.py
"""
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import run_pyboy_checkpoints as rpc  # noqa: E402
from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402

ROM = ROOT / "rom/working/quintra.gbc"
STATES = Path(os.environ.get("QUINTRA_STAGE_STATE_DIR", ROOT / "tmp/stage-states"))
SYM = {m[1]: int(m[2], 16) for m in re.finditer(
    r"DEF (\S+) 0x([0-9A-Fa-f]+)", ROM.with_suffix(".noi").read_text())}
EN, PL = SYM["_entities"], SYM["_player"]
FACING = PL + 13
TEN_SECONDS = 600
FRAMES = 1800
TOUCHES = 3
NEAR = 0.10


def fight(hero, idle=0, pose=None, facing=None, pilot=True):
    """(longest spell in frames without hurting the Golem, touches paid for,
    share of the shut frames spent within 10 px of the body)."""
    env = QuintraPyBoyEnv(ROM)
    obs = env.load_state(STATES / f"quintra-stage-07-boss-{hero}.pyboy")
    mem = env.pb.memory
    core = EN + mem[SYM["_large_boss_index"]] * 28
    rpc.reset_pilot()
    for _ in range(idle):
        obs, *_ = env.step(0, 1)
    for k, v in enumerate(pose or ()):
        mem[PL + 9 + 2 * k], mem[PL + 10 + 2 * k] = v, 0
    if facing is not None:
        mem[FACING] = facing
    if pose:
        obs, *_ = env.step(0, 1)
        assert (obs["x"], obs["y"], obs["facing"]) == (*pose, facing), "not planted"
    paid = [0]
    bank, at = next((b, a) for n, (b, a) in ((n, divmod(v, 0x10000)) for n, v in SYM.items())
                    if n == "_boss_touch_throw_from")
    env.pb.hook_register(bank, at, lambda n: n.__setitem__(0, n[0] + 1), paid)
    full = mem[core + 14]
    since = longest = near = shut = 0
    for f in range(FRAMES):
        mem[core + 14] = full
        mem[PL + 2] = max(1, mem[PL + 1] - 1)       # one hit down: no free sword beam
        obs, *_ = env.step(rpc.controller_action(obs, f) if pilot else 0, 1)
        since = 0 if mem[core + 14] < full else since + 1
        longest = max(longest, since)
        cx, cy = obs["x"] + 8, obs["y"] + 12
        for h in obs["hazards"]:
            if h["kind"] == "solid" and f > 200:        # past the walk in
                shut += 1
                near += max(h["x0"] - cx, cx + 1 - h["x1"],
                            h["y0"] - cy, cy + 1 - h["y1"]) < 10
    env.pb.stop(save=False)
    return longest, paid[0], near / max(1, shut)


def main():
    bad = []
    for what, args in (
            ("Wolfkin from the door", dict(hero="wolfkin")),
            ("Wolfkin two pixels short", dict(hero="wolfkin", pose=(58, 27), facing=1)),
            ("Corvin turned away at the body",
             dict(hero="corvin", idle=30, pose=(61, 28), facing=3)),
            ("Wolfkin a pixel short", dict(hero="wolfkin", pose=(61, 4), facing=2)),
            ("Sauran from the door", dict(hero="sauran")),
            ("Corvin from the door", dict(hero="corvin")),
            ("Picsean from the door", dict(hero="picsean")),
            ("Vespine from the door", dict(hero="vespine"))):
        gap, paid, near = fight(**args)
        print(f"{what}: {gap} frames at most without a hit, {paid} touches, near {near:.0%}")
        if (gap >= TEN_SECONDS or paid > TOUCHES
                or args["hero"] != "wolfkin" and near > NEAR):
            bad.append(what)
    gap, *_ = fight("wolfkin", pilot=False)
    assert gap >= TEN_SECONDS, f"control: a still hero went only {gap} frames"
    assert not bad, f"stood idle, or too near the body: {bad}"
    print("PASS pilot boss reach")


if __name__ == "__main__":
    main()
