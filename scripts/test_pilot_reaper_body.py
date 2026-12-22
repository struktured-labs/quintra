#!/usr/bin/env python3
"""The QA pilot keeps off the Dread Reaper's body and its told charge lane.

#1662, Normal QA soak: in the stage-3 hunt (Ember room 56) Corvin lost all
8 HP to the Reaper's body, four hits of 2. The stage-3/6/9 hunt Reaper runs
enemy_return_variant's variant 2 (enemy_patterns.c): a 32-frame tell
(ai_data[2] 1) locks a cardinal in ai_data[4], a 24-frame charge of up to
two 1-px steps a frame (2), then a 64-frame rest standing still (3). The
pilot had no Reaper keep-out (the mGBA balance bot has had one since #881):
- its fire taps (RIGHT|A, release, RIGHT|A) double-tapped a dodge-dash
  diagonally up into the told lane, and the charge caught it;
- in the lane it kept backing off along it: evade_filter's 24-frame horizon
  is too short to leave a lane, so every pad tied;
- it stood inside the resting body until its i-frames ran out.

The fixture (scripts/pilot_fixtures/1662-room56-reaper.json) is main's
pilot's observations at those three moments (normal-corvin-s3-entry seed 3,
frames 2362, 2380 and 2440). Each scene is played closed-loop through
controller_action: the hero walks at Corvin's 0.8 px a frame by the cart's
step rule, a re-press of a pad bit within the cart's tap window lunges like
room.c's dodge-dash, and the Reaper moves as the replay showed it (charging
west about 1 px a frame, or standing). The cart charges two 1-px steps a
room-loop pass; in this loaded room a pass took about two frames, so the
replay's 1 px a frame is the speed the hero actually faced. Shots are dropped: this is about the
body. A frame with the hurtbox in the body and no i-frames is a hit.

    uv run --with pyboy==2.7.0 --with numpy python scripts/test_pilot_reaper_body.py
"""

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import run_pyboy_checkpoints as rp  # noqa: E402

FIXTURE = ROOT / "pilot_fixtures/1662-room56-reaper.json"
REAPER = 34
SPEED = 0.8                 # Corvin, spd 4
TAP_WINDOW = 12             # room.c room_tap_age <= 12
DASH_FRAMES, DASH_STEP = 10, 2
IFRAMES = 30
FACE = {rp.ACTION_DOWN: 0, rp.ACTION_RIGHT: 1, rp.ACTION_UP: 2, rp.ACTION_LEFT: 3}


def body(obs):
    r = next(h for h in obs["hostiles"] if h["kind"] == REAPER)
    hb = r["hitbox"]
    return r, (r["x"], r["y"], r["x"] + (hb >> 4), r["y"] + (hb & 15))


def touching(obs) -> bool:
    _r, (x0, y0, x1, y1) = body(obs)
    px, py = obs["x"], obs["y"]
    return px + 11 > x0 and px + 5 < x1 and py + 15 > y0 and py + 9 < y1


def play(scene: dict, frames: int, reaper_moves) -> dict:
    """Run the pilot on one scene; reaper_moves(t, reaper) moves the body."""
    rp.reset_pilot()
    obs = copy.deepcopy(scene["obs"])
    obs["projectiles"] = []
    el = scene["elapsed"]
    fx, fy = float(obs["x"]), float(obs["y"])
    last_pad, press_at, dash, dash_pad = 0, {}, 0, 0
    hits = contact = 0
    walkable = set(rp.WALKABLE) | set(rp.HAZARD_FLOOR)   # the cart walks spikes
    for t in range(frames):
        action = rp.controller_action(obs, el)
        pad = action & 0x0F
        for bit in rp.DIR_ACTIONS:
            if pad & bit and not last_pad & bit:
                if bit in press_at and el - press_at[bit] <= TAP_WINDOW and not dash:
                    dash, dash_pad = DASH_FRAMES, pad
                    obs["iframes"] = max(obs["iframes"], 14)
                press_at[bit] = el
        last_pad = pad
        dx, dy = rp.pad_delta(dash_pad if dash else pad)
        step = DASH_STEP if dash else SPEED
        dash = max(0, dash - 1)
        for axis in (0, 1):
            d = (dx, dy)[axis]
            if not d:
                continue
            nx = fx + d * step if axis == 0 else fx
            ny = fy + d * step if axis == 1 else fy
            rp._move["walkable"] = walkable
            if rp.pose_open(obs, round(nx), round(ny)):
                fx, fy = nx, ny
        obs["x"], obs["y"] = round(fx), round(fy)
        if pad in FACE:
            obs["facing"] = FACE[pad]
        r, _box = body(obs)
        reaper_moves(t, r)
        obs["iframes"] = max(0, obs["iframes"] - 1)
        if touching(obs):
            contact += 1
            if not obs["iframes"]:
                hits += 1
                obs["iframes"] = IFRAMES
        el += 1
        obs["loop_counter"] = (obs.get("loop_counter", 0) + 1) & 0xFFFF
    return {"hits": hits, "contact": contact, "end": (obs["x"], obs["y"])}


def charge_west(start: int, frames: int):
    def move(t, r):
        if start <= t < start + frames and r["x"] > 8:
            r["x"] -= 1
            r["pattern"] = 2
        elif t >= start + frames:
            r["pattern"] = 3
    return move


def main() -> int:
    fx = json.loads(FIXTURE.read_text())
    tell, charge, rest = fx["tell"], fx["charge"], fx["rest"]
    fails = []

    # The fixture is what the replay showed.
    r, _ = body(rest["obs"])
    if not (touching(rest["obs"]) and r["pattern"] == 3):
        fails.append("rest scene: hero not inside the resting body")
    r, _ = body(charge["obs"])
    if not (r["pattern"] == 2 and r["collapse"] == 6 and charge["obs"]["stage"] == 3):
        fails.append("charge scene: not a stage-3 westward charge")
    r, _ = body(tell["obs"])
    if not (r["pattern"] == 1 and r["collapse"] == 6 and not touching(tell["obs"])):
        fails.append("tell scene: not a westward tell with the hero clear")

    runs = {
        # Resting, standing still for the rest of its 64 frames.
        "rest": play(rest, 50, lambda t, r: None),
        # Mid-charge: the replay's last 18 frames, about 1 px a frame west.
        "charge": play(charge, 40, charge_west(0, 18)),
        # The tell's last 12 frames, then the 24-frame charge.
        "tell": play(tell, 60, charge_west(12, 24)),
    }
    for name, run in runs.items():
        print(f"  {name}: {run}")
        if run["hits"]:
            fails.append(f"{name}: {run['hits']} body hits")
    if runs["rest"]["contact"] > 15:
        fails.append(f"rest: {runs['rest']['contact']} frames still in the body")
    # Outside the body to begin with, it never goes in: i-frames (a dash
    # grants 14) only hide the touch, as main's pilot's lunge into the lane
    # showed. The charge scene does not reproduce main's live hit (this walk
    # is steadier than its fire-tap shuffle); it guards the lane escape.
    for name in ("charge", "tell"):
        if runs[name]["contact"]:
            fails.append(f"{name}: {runs[name]['contact']} frames in the body")

    if fails:
        for f in fails:
            print(f"FAIL {f}")
        print("[pilot-reaper-body] FAIL")
        return 1
    print("[pilot-reaper-body] PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
