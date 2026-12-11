#!/usr/bin/env python3
"""#755: a Riftwild seam's offscreen tail streams during play, never in view.

The seam returns control once its visible lines are resident and leaves the
12-15 offscreen lines to room_seam_tail_tick (one a frame, nearest first).
This crosses a seam in each direction and keeps walking into the new field.
Every frame, each BG row (or column) the LCD shows must already hold its
final tile and attribute; the final map is the one after the tail is done.
It also pins the seam length so the saving cannot silently regress.

Stage state from `make stage-states` (tmp/stage-states).
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quintra_pyboy_env import DEFAULT_ROM, QuintraPyBoyEnv  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "tmp/stage-states/quintra-riftwild-after-stage-01-wolfkin.pyboy"
NOI = DEFAULT_ROM.with_suffix(".noi").read_text()


def addr(name):
    return int(re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI).group(1), 16)


PL = addr("_player")
EN = addr("_entities")
TAIL = addr("_room_seam_tail")
ORIGIN_X, ORIGIN_Y = addr("_room_bg_origin_x"), addr("_room_bg_origin_y")
SAVE = addr("_sram_save_run")
WALK = 70
# (name, exit x, exit y, button to keep walking, seam limit). Exits are
# test_regional_riftwild's; the reverse crossings come back. The limit is
# frames from the exit step to the suspend save, measured plus 6
# (S 45, N 55, E 37, W 60). #803 deferred the offscreen tail (it had
# streamed in the seam at about a frame a line: S 15, N 12, E 12, W 6;
# seams S 54, N 78, E 46, W 89); the camera then followed the stream at the
# line cost instead of one line a VBlank, with the dress and palette passes
# in asm (#755 option 3: N 69, W 73). The set-piece search then probed row
# bitmaps in asm instead of a C call per cell (#755 field build).
CROSSINGS = [
    ("south", 72, 232, "down", 51),
    ("north", 72, 0, "up", 61),
    ("east", 232, 60, "right", 43),
    ("west", 0, 60, "left", 66),
]


def put16(pb, p, v):
    pb.memory[p] = v & 0xFF
    pb.memory[p + 1] = (v >> 8) & 0xFF


def bg(pb):
    return (list(pb.memory[0, 0x9800:0x9C00]), list(pb.memory[1, 0x9800:0x9C00]))


def visible_cells(pb):
    """(map index) of every BG cell any LCD pixel above the HUD shows."""
    scx, scy = pb.memory[0xFF43], pb.memory[0xFF42]
    cells = set()
    for py in range(0, 136, 4):
        y = ((scy + py) & 0xFF) >> 3
        for px in range(0, 160, 4):
            x = ((scx + px) & 0xFF) >> 3
            cells.add(y * 32 + x)
        cells.add(y * 32 + (((scx + 159) & 0xFF) >> 3))
    for px in range(0, 160, 4):
        cells.add((((scy + 135) & 0xFF) >> 3) * 32 + (((scx + px) & 0xFF) >> 3))
    return cells


def cross(env, name, x, y, button, limit):
    pb = env.pb
    saves = []
    if not getattr(env, "_seam_hook", False):
        pb.hook_register(SAVE >> 16, SAVE & 0xFFFF,
                         lambda _: env._seam_saves.append(pb.frame_count), None)
        env._seam_hook = True
    env._seam_saves = saves
    origin = (pb.memory[ORIGIN_X], pb.memory[ORIGIN_Y])
    for i in range(1, 32):           # a quiet crossing
        pb.memory[EN + i * 28] = 0
    put16(pb, PL + 9, x)
    put16(pb, PL + 11, y)
    f0 = pb.frame_count
    for _ in range(200):
        pb.memory[PL + 2] = pb.memory[PL + 1]
        pb.tick()
        if saves:
            break
    assert saves, f"{name}: no seam (hero at {x},{y})"
    seam = saves[0] - f0
    assert (pb.memory[ORIGIN_X], pb.memory[ORIGIN_Y]) != origin, f"{name}: origin unchanged"
    tail0 = pb.memory[TAIL]
    frames = []
    pb.button_press(button)
    for _ in range(WALK):
        pb.memory[PL + 2] = pb.memory[PL + 1]
        pb.tick()
        frames.append((visible_cells(pb), bg(pb), pb.memory[TAIL]))
    pb.button_release(button)
    for _ in range(4):
        pb.tick()
    assert pb.memory[TAIL] == 0, f"{name}: tail still pending ({pb.memory[TAIL]:#04x})"
    final = bg(pb)
    for t, (cells, (m0, m1), tail) in enumerate(frames):
        bad = [c for c in cells if m0[c] != final[0][c] or m1[c] != final[1][c]]
        assert not bad, (f"{name}: frame {t} after the seam showed {len(bad)} unstreamed "
                         f"cells (tail {tail:#04x}), first map index {bad[0]}")
    print(f"[seam-tail] {name}: seam {seam} frames, tail {tail0:#04x} streamed in play, "
          f"no stale cell in view over {WALK} walking frames")
    assert seam <= limit, f"{name}: seam took {seam} frames (limit {limit})"


def main():
    if not STATE.exists():
        print(f"[seam-tail] FAIL missing stage state (make stage-states): {STATE.name}")
        sys.exit(1)
    env = QuintraPyBoyEnv(DEFAULT_ROM)
    try:
        env.load_state(STATE)
        for _ in range(30):
            env.pb.tick()
        for name, x, y, button, limit in CROSSINGS:
            cross(env, name, x, y, button, limit)
    finally:
        env.close()
    print("[seam-tail] PASS deferred seam tail never shows an unstreamed cell")


if __name__ == "__main__":
    main()
