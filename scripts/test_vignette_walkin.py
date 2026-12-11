#!/usr/bin/env python3
"""Live-ROM: the dungeon-entry vignette hero turns into the door (#568).

The new-game foyer plays the Crystal Caverns vignette. The hero:
  * stands facing the camera before the walk (front view),
  * walks up into the entrance with its back to us (back view, striding),
  * and stands at the threshold still facing the door.

The back view is the same art the room draws for an idle hero facing north.
Checked for Wolfkin (front-native art) and Sauran (profile-native art, whose
front view comes from the hero-dir atlas).
"""
import os
os.environ["QUINTRA_KEEP_VIGNETTES"] = "1"

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_stage_vignettes import (  # noqa: E402
    PL, ROM, SCREEN, SCREEN_ROOM, SCREEN_VIGNETTE, tap, wait_screen,
)
from pyboy import PyBoy  # noqa: E402

FACING = PL + 13
CLASS = PL + 0          # player.class_id
IFRAMES = PL + 15
SPR_CLASS_WALK_A_BASE = 82
FACE_S, FACE_N = 0, 2


def boot_class(class_id):
    pb = PyBoy(str(ROM), window="null", cgb=True)
    pb.tick(240)
    tap(pb, "start", after=30)
    for _ in range(class_id):
        tap(pb, "down", after=12)
    pb.button_press("a")
    pb.tick(4)
    pb.button_release("a")
    got = wait_screen(pb, (SCREEN_VIGNETTE, SCREEN_ROOM), 240)
    assert pb.memory[CLASS] == class_id, f"picked class {pb.memory[CLASS]}"
    assert got == SCREEN_VIGNETTE, f"new-game foyer vignette did not play ({got})"
    return pb


def hero_tile(pb):
    return pb.memory[0xFE02]          # OAM sprite 0 tile


def run_vignette(pb):
    """Per-frame (tile, y) of OAM sprite 0 while the vignette plays."""
    seen = []
    while pb.memory[SCREEN] == SCREEN_VIGNETTE and len(seen) < 400:
        pb.memory[IFRAMES] = 3
        pb.tick()
        y = pb.memory[0xFE00]
        if y:
            seen.append((hero_tile(pb), y))
    return seen


def room_idle_tile(pb, facing):
    """The room's idle tile for `facing` (skipping hurt and stride frames)."""
    pb.tick(60)
    assert pb.memory[SCREEN] == SCREEN_ROOM, "vignette did not reach the room"
    for i in range(120):
        pb.memory[FACING] = facing
        # player.iframes: keep the hero safe, but below the blink bit (0x04)
        # so the room redraws it every frame.
        pb.memory[IFRAMES] = 3
        pb.tick()
        if i >= 4 and hero_tile(pb) < SPR_CLASS_WALK_A_BASE:
            return hero_tile(pb)
    raise AssertionError("hero never stood idle in the room")


def check(label, class_id):
    pb = boot_class(class_id)
    try:
        seen = run_vignette(pb)
        assert len(seen) > 60, f"{label}: hero barely visible ({len(seen)} frames)"
        y_start = seen[0][1]
        before = [t for t, y in seen if y == y_start][:8]
        walking = [t for t, y in seen if y < y_start]
        y_end = min(y for _, y in seen)
        at_door = [t for t, y in seen if y == y_end][-8:]
        up_idle = room_idle_tile(pb, FACE_N)
        down_idle = room_idle_tile(pb, FACE_S)
    finally:
        pb.stop(save=False)
    assert up_idle != down_idle, f"{label}: room up and down idle tiles match ({up_idle})"
    assert set(before) == {down_idle}, (
        f"{label}: before the walk tiles {sorted(set(before))}, "
        f"want the front view {down_idle}")
    assert walking and up_idle in walking and down_idle not in walking, (
        f"{label}: walking tiles {sorted(set(walking))}, want the back view "
        f"{up_idle} (not the front {down_idle})")
    assert len(set(walking)) >= 2, f"{label}: no stride while walking"
    assert set(at_door) == {up_idle}, (
        f"{label}: at the door tiles {sorted(set(at_door))}, want {up_idle}")
    print(f"  {label}: front {down_idle} -> walks in on {sorted(set(walking))} "
          f"-> faces the door {up_idle}")


def main():
    check("Wolfkin", 0)
    check("Sauran", 1)
    print("[vignette-walkin] PASS heroes face the camera, then walk into the "
          "dungeon facing away (#568)")


if __name__ == "__main__":
    main()
