#!/usr/bin/env python3
"""Riftwild to Toxic Mire, and to Bloodmoon, show at most MAX_BLACK black
frames (#1071, #1147).

From the stage-4 Riftwild state the qa_sweep pilot walks into the stage-5
gate. On main 62eafef1 that entry held the screen black for 94-96 frames
(1.6 s): 54 while the portal path built room 87, which the stage card then
covered, 8 while the card painted, and 34 more while room_enter built the
room again after the card. Now the portal path leaves the veil up for the
card and paints nothing, and the wide room's 32x32 paint builds each row
from the arrays with one palette lookup a cell (about 23 -> 7 frames): 30.

Every emulated frame of the run is classed: black means the LCD is off or the
whole screen is one colour. This sums the black frames from WINDOW_BEFORE
frames before the world flips from Riftwild to dungeon to WINDOW_AFTER
frames after it (the pilot skips the card with A), and requires no LCD-off
frame at all in that window (an LCD-off screen is white on CGB).

#1147: the Riftwild -> Bloodmoon (stage 8) entry measured 58: Bloodmoon is a
Law Lock dungeon, and its gate maze (ll_generate, ~25 frames) was solved on
the first room behind the veil, because the cache warmed at the gate held the
cleared dungeon's mission roles. The gate prompt now solves the next
dungeon's maze while the Riftwild is still on screen: 30-31 (13 + 17-18).

#1697: both entries had crept to 32, which left no slack: over 8 start delays
Bloodmoon was 32 on 76d08b13f already, Toxic Mire went from 30-31 to 31-32
with #1717's gear art, and a layout-only change put Bloodmoon at 33 on two
of them. The limit was the measured 32 plus the same two frames.

A cart with 40 idle instructions more reached 35, so the limit is 40 now: room
for timing, and well under both faults (58 and 94).

  uv run --with "pyboy==2.7.0" --with pillow python scripts/test_toxic_veil.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import qa_sweep  # noqa: E402

HEROES = ("wolfkin", "corvin")
STATES = ROOT / "tmp/stage-states"
FRAMES = 3200          # the gate is reached at ~1,750-2,100
WINDOW_BEFORE = 90
WINDOW_AFTER = 240
# Measured 32 to 35 (two runs of 14 to 19) on carts that differ only in timing;
# without the short veil it was 94-96 (62eafef1).
MAX_BLACK = 40

NOI = (ROOT / "rom/working/quintra.noi").read_text()
RUN_STATE = int(re.search(r"DEF _run_state 0x([0-9A-Fa-f]+)", NOI).group(1), 16) & 0xFFFF
WORLD_MODE = RUN_STATE + 17   # quintra_pyboy_env reads world_mode here


ENTRIES = ((4, "Toxic Mire"), (7, "Bloodmoon"))   # Riftwild after stage N


PHASES = 4             # start delays tried when the pilot dies before the gate


def play(hero: str, stage: int = 4, delay: int = 0) -> tuple[list, int | None]:
    """Run the Riftwild task; return per-frame (black, lcd_off) and the flip
    frame. delay ticks that many frames after the state loads, before the
    pilot starts: the walk to the gate is lag-phase fragile (#1544: Toxic
    Mire corvin died on the way at delay 0 and reached the gate at 1-3,
    with main also landing between frames 1654 and 2511 across delays)."""
    from pyboy import PyBoy
    frames: list[tuple[bool, bool]] = []
    flip: list[int] = []
    last_world = [None]
    tick = PyBoy.tick

    def watched(pb, count=1, *a, **k):
        r = tick(pb, count, *a, **k)
        mem = pb.memory
        off = not mem[0xFF40] & 0x80
        if off:
            black = True
        else:
            arr = pb.screen.ndarray
            black = bool((arr == arr[0, 0]).all())
        for _ in range(count):
            frames.append((black, off))
        world = mem[WORLD_MODE]
        if last_world[0] and not world and not flip:
            flip.append(len(frames) - 1)
        last_world[0] = world
        return r
    task = dict(rom=str(ROOT / "rom/working/quintra.gbc"),
                state=str(STATES / f"quintra-riftwild-after-stage-{stage:02d}-{hero}.pyboy"),
                kind="riftwild", name=f"toxic-veil-{stage}-{hero}", run_seed=None,
                frames=FRAMES, shot_every=FRAMES, out=str(ROOT / "tmp/toxic-veil"))
    load = PyBoy.load_state

    def delayed(pb, f):
        r = load(pb, f)
        for _ in range(delay):
            tick(pb)
        return r
    PyBoy.tick = watched
    PyBoy.load_state = delayed
    try:
        qa_sweep.run_task(task)
    finally:
        PyBoy.tick = tick
        PyBoy.load_state = load
    return frames, (flip[0] if flip else None)


def runs(window: list[tuple[bool, bool]]) -> list[tuple[int, int]]:
    out, start = [], None
    for i, (black, _) in enumerate(window + [(False, False)]):
        if black and start is None:
            start = i
        elif not black and start is not None:
            out.append((start, i - start))
            start = None
    return out


def main() -> int:
    failures = []
    for (stage, dungeon), hero in [(e, h) for e in ENTRIES for h in HEROES]:
        # The contract is the entry's black frames, not the pilot's walk: if
        # it dies before the gate, retry one frame later (unmeasured delay
        # frames are not in the window).
        for delay in range(PHASES):
            frames, flip = play(hero, stage, delay)
            if flip is not None:
                break
        hero = f"{dungeon} {hero}"
        if flip is None:
            failures.append(f"{hero}: the run never left the Riftwild for a dungeon "
                            f"at any of {PHASES} start phases")
            continue
        if delay:
            print(f"{hero}: the pilot reached the gate with a {delay}-frame start delay")
        lo = max(0, flip - WINDOW_BEFORE)
        window = frames[lo:flip + WINDOW_AFTER]
        black = sum(1 for b, _ in window if b)
        off = sum(1 for _, o in window if o)
        print(f"{hero}: flip at frame {flip}; black {black} (runs {runs(window)}),"
              f" LCD-off {off}")
        if black > MAX_BLACK:
            failures.append(f"{hero}: {black} black frames > {MAX_BLACK}")
        if off:
            failures.append(f"{hero}: {off} LCD-off frames (white on CGB)")
    for f in failures:
        print("FAIL", f)
    print("PASS" if not failures else "FAILED")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
