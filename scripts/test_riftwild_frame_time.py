"""#1226: a stage-8 Riftwild field's loop pass, in frames, does not regress.

Outside the Colossus arenas the worst rooms in lane1's QA sweep were the
stage-8 Riftwild fields (room 190): screen 23 ran at a median of 2.06 frames
a pass on the Picsean tasks, with a Nox Basilisk, its boss-style shots and a
crowd of field enemies. test_arena_frame_time pins the stage-4 arena; this
pins that field the same way, so a change that slows it fails here.

From the generated Riftwild-after-stage-8 Picsean state with the QA sweep's
run seed 0x1A2B3C4D, the hero crosses the sweep's own route 8 -> 14 -> 15 ->
16 -> 17 -> 23 with test_riftwild_landmarks.cross_to (each crossing clears
the slots behind it, so every field builds its own population). On screen 23
inputs are keyed to loop passes (quintra_pass_input) and the hero's HP and
i-frames are held per pass, so a faster or slower ROM plays exactly the same
game and frames per pass is a pure cost measure.

Measured on main a5765649: 1.855 frames a pass. #1226's exact cuts (the
specialist scan and the Basilisk/blast blocks in SM83, the boss shots' u8
wall test, banked slot walks for the shop and Wingmates scans, bottom-strip
rows read in place) give 1.667. The pin is that plus 0.01, as in
test_arena_frame_time; lower it as cuts land.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow python scripts/test_riftwild_frame_time.py
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_riftwild_landmarks as L
from pyboy import PyBoy
from quintra_pass_input import J_A, J_LEFT, J_RIGHT, PassInput
from test_overworld import PL, ROM, RS, addr

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "tmp/stage-states/quintra-riftwild-after-stage-08-picsean.pyboy"
SEED = 0x1A2B3C4D
RUN_SEED_OFFSET = 2          # run_state.run_seed (qa_sweep.seed_run)
ROOM = 190                   # run_state.room_counter (run_state + 1)
START_SCREEN = 8
# (screen, mouth x, mouth y) in cross_to's convention: x 232 east, y 232 south.
ROUTE = ((14, 72, 232), (15, 232, 60), (16, 232, 60), (17, 232, 60), (23, 72, 232))
SETTLE_PASSES = 60
PASSES = 600
SCREEN23_MAX = 1.68


def keys(n):
    """Shuffle left and right 20 passes each, A held 3 passes in 8: the hero
    fights near screen 23's north mouth and never walks back out of it."""
    return (J_LEFT if (n // 20) % 2 else J_RIGHT) | (J_A if n % 8 < 3 else 0)


def measure():
    """Frames a pass on screen 23, or a failure string."""
    pb = PyBoy(str(ROM), window="null", cgb=True, sound_emulated=False)
    try:
        with open(STATE, "rb") as fh:
            pb.load_state(fh)
        mem = pb.memory
        run_state = addr("_run_state")
        for i in range(4):
            mem[run_state + RUN_SEED_OFFSET + i] = (SEED >> (8 * i)) & 0xFF
        if (mem[RS + 1], mem[RS + 17], mem[RS + 18]) != (ROOM, 1, START_SCREEN):
            return (f"the state starts in room {mem[RS + 1]} world {mem[RS + 17]} "
                    f"screen {mem[RS + 18]}, not room {ROOM} screen {START_SCREEN}")
        for screen, x, y in ROUTE:
            mem[PL + 2] = mem[PL + 1]
            L.cross_to(pb, screen, x, y)
            if mem[RS + 18] != screen:
                return f"crossing to screen {screen} landed on {mem[RS + 18]}"
        st = {"frame": 0, "frame_at": {}}

        def on_pass(n):
            mem[PL + 2] = mem[PL + 1]          # HP and i-frames, per pass
            mem[PL + 15] = 60
            st["frame_at"][n] = st["frame"]

        drive = PassInput(pb, ROM, on_pass, keys)
        end = SETTLE_PASSES + PASSES
        while drive.n <= end and st["frame"] < end * 6:
            pb.tick()
            st["frame"] += 1
        if drive.n <= end:
            return f"only {drive.n} passes in {st['frame']} frames"
        if (mem[RS + 1], mem[RS + 18]) != (ROOM, 23):
            return f"the walk left screen 23 (room {mem[RS + 1]} screen {mem[RS + 18]})"
        fa = st["frame_at"]
        return (fa[end] - fa[SETTLE_PASSES]) / PASSES
    finally:
        pb.stop(save=False)


def main():
    r = measure()
    if isinstance(r, str):
        print("FAIL:", r)
        sys.exit(1)
    print(f"[riftwild-frame-time] stage-8 field screen 23: {r:.3f} frames a pass "
          f"({PASSES} passes, max {SCREEN23_MAX})")
    if r > SCREEN23_MAX:
        print(f"FAIL: screen 23 passes take {r:.3f} frames (max {SCREEN23_MAX})")
        sys.exit(1)
    print("PASS: test_riftwild_frame_time")


if __name__ == "__main__":
    main()
