#!/usr/bin/env python3
"""The fight's route does not shuttle at a dark Rune plate (#1630). No ROM.

Fixture: lane 2's soak of main f1956bb15, task
normal-corvin-s3-riftwild-seed9c1f0a37, stage-4 room 82 at the pos_stall.
The rune phrase is locked with nothing lit. Corvin stands at (69, 49), and
the fight targets a Frost Lancer at (72, 200), south through the plates.
The fight's route (_route_to_lane) knew no plates, so it led DOWN across a
dark one; rune_guard turned that aside every beat and the next beat routed
straight back. The hero shuttled x 68-71 for 2,300 frames.

The model drives route_to_hostile through rune_guard at 1 px a frame (the
pilot's own pose test for walls). It checks:
  * the hero gets clear of the stall: more than 24 px from (69, 49), the
    pos_stall box, within 300 frames;
  * no frame's step is refused by rune_guard twice in a row at the same
    pose (the shuttle's signature);
  * the hero's contact cell never lands on a dark plate.

#1630 also hands immortal Bubbles (and note crawlers) to evasion as hazard
rectangles; the bubble_hazard box is checked against the cart's touch
(entity.c aabb_overlap_player).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import pilot_puzzles as pp  # noqa: E402
import run_pyboy_checkpoints as rp  # noqa: E402

FIXTURE = ROOT / "scripts/pilot_fixtures/1630-room82-rune-route.json"
LANCER = (72, 200)
STALL_BOX = 24
FRAMES = 300

failures: list[str] = []


def check(ok: bool, label: str) -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {label}")
    if not ok:
        failures.append(label)


def route_walk() -> None:
    obs0 = json.loads(FIXTURE.read_text())
    rp.reset_pilot()
    gates = rp.passable_gates(obs0.get("class_id", -1), obs0.get("waygear_owned", 0))
    rp._move["walkable"] = rp.move_walkable(obs0, gates)
    target = next(h for h in obs0["hostiles"] if (h["x"], h["y"]) == LANCER)
    traps = pp.rune_trap_cells(obs0)
    check(len(traps) >= 2, f"the fixture's phrase is locked with dark plates ({len(traps)} traps)")
    obs = dict(obs0)
    x0, y0 = obs["x"], obs["y"]
    far, vetoed, on_trap, last_veto = 0, 0, [], None
    for f in range(FRAMES):
        step = rp.route_to_hostile(obs, target, rp.FIRE_RANGES[obs["class_id"]])
        guarded = rp.rune_guard(obs, step)
        if guarded != step:
            if last_veto == (obs["x"], obs["y"], step):
                vetoed += 1
            last_veto = (obs["x"], obs["y"], step)
        dx, dy = rp.pad_delta(guarded & 0x0F)
        if (dx or dy) and rp.pose_open(obs, obs["x"] + dx, obs["y"] + dy):
            obs = {**obs, "x": obs["x"] + dx, "y": obs["y"] + dy}
        if rp._rune_cell(obs["x"], obs["y"]) in traps:
            on_trap.append((f, obs["x"], obs["y"]))
        far = max(far, abs(obs["x"] - x0) + abs(obs["y"] - y0))
    check(far > STALL_BOX,
          f"the hero gets clear of the stall pose: {far} px from ({x0}, {y0}) "
          f"in {FRAMES} frames (pos_stall box {STALL_BOX})")
    check(vetoed == 0, f"no step is refused twice at one pose ({vetoed} repeats)")
    check(not on_trap, f"the hero never stands on a dark plate ({on_trap[:3]})")


def bubble_box() -> None:
    """bubble_hazard against entity.c aabb_overlap_player, 6x6 body at (ex, ey)."""
    ex, ey = 100, 60
    if not hasattr(rp, "bubble_hazard"):
        check(False, "run_pyboy_checkpoints.bubble_hazard exists")
        return
    h = rp.bubble_hazard({"x": ex, "y": ey})
    bad = []
    for x in range(ex - 20, ex + 20):
        for y in range(ey - 25, ey + 15):
            touch = (x + 5 < ex + 6 and ex < x + 11
                     and y + 9 < ey + 6 and ey < y + 15)
            cx, cy = x + 8, y + 12
            inside = h["x0"] <= cx < h["x1"] and h["y0"] <= cy < h["y1"]
            if touch and not inside:
                bad.append((x, y))
    check(not bad, f"every pose the cart counts as a touch is inside bubble_hazard ({bad[:3]})")
    # ... and the box is not loose: 2 px clear of the touch span is outside.
    loose = [(cx, cy) for cx, cy in ((ex - 5, ey + 3), (ex + 11, ey + 3),
                                     (ex + 3, ey - 5), (ex + 3, ey + 11))
             if h["x0"] <= cx < h["x1"] and h["y0"] <= cy < h["y1"]]
    check(not loose, f"poses 3 px clear of the touch span are outside it ({loose})")
    obs = {"hostiles": [{"kind": rp.ENEMY_BUBBLE, "pattern": rp.BUBBLE_IMMORTAL,
                         "x": ex, "y": ey}], "hazards": []}
    check(rp.hazard_score({**obs, "hostiles": [], "hazards": [h]}, ex - 8, ey - 12) == 1,
          "a pose centred on the Bubble scores as a hazard")


def wiring() -> None:
    """controller_action hands an immortal Bubble to the pilot as a hazard,
    not a hostile (#893 kept it out of the fight; #1630 keeps its contact)."""
    obs = json.loads(FIXTURE.read_text())
    crawler = next(h for h in obs["hostiles"] if rp.is_clear_hazard(h))
    seen = {}
    real = rp._pilot_action

    def spy(o, elapsed):
        seen["obs"] = o
        return real(o, elapsed)
    rp.reset_pilot()
    rp._pilot_action = spy
    try:
        rp.controller_action(obs, 1)
    finally:
        rp._pilot_action = real
    o = seen.get("obs") or {}
    check(not any(rp.is_clear_hazard(e) for e in o.get("hostiles", [])),
          "the crawler is not a hostile to the pilot (#893)")
    check(rp.bubble_hazard(crawler) in (o.get("hazards") or []),
          "the crawler reaches the pilot as a bubble_hazard rectangle")


def main() -> int:
    route_walk()
    bubble_box()
    if hasattr(rp, "bubble_hazard"):
        wiring()
    ok = not failures
    print(f"[pilot-rune-route] {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
