#!/usr/bin/env python3
"""Live-ROM contract for the Reaper's flank blink, without a painted cloak."""
from pathlib import Path

from test_boss_identity import PL, addr, enter_boss, projection_cells, put16
from quintra_vram import vram


ROOT = Path(__file__).resolve().parent.parent
VOID_TILE, EYE_TILE = 55, 59
FRAME = addr("_loop_frame_counter")


def position(pb, entity):
    return pb.memory[entity + 3], pb.memory[entity + 7]


def phase_art(frame):
    pb, _ = enter_boss(5, keep_open=True)
    put16(pb, FRAME, frame)
    for _ in range(4):
        pb.tick()
    lcdc = pb.memory[0xFF40]
    pb.memory[0xFF40] = lcdc & 0x7F
    base = 0x8000 if lcdc & 0x10 else 0x9000
    void = bytes(vram(pb, 0, base + VOID_TILE * 16, base + (VOID_TILE + 1) * 16))
    eye = bytes(vram(pb, 0, base + EYE_TILE * 16, base + (EYE_TILE + 1) * 16))
    pb.stop(save=False)
    return void, eye


def main():
    pb, boss = enter_boss(5, keep_open=True)
    assert projection_cells(pb) == 0, "Reaper still paints a detached cloak mural"

    put16(pb, PL + 9, 24)
    put16(pb, PL + 11, 72)
    pb.memory[PL + 15] = 255
    before_x = pb.memory[PL + 9]
    pb.button_press("right")
    for _ in range(12):
        pb.tick()
    pb.button_release("right")
    assert pb.memory[PL + 9] > before_x, "Reaper projection became collision"

    # Force the existing hunt countdown through its warned flank re-entry.
    # The mobile OBJ weak point, not the huge robe, remains the actual target.
    put16(pb, PL + 9, 80)
    put16(pb, PL + 11, 72)
    before = position(pb, boss)
    pb.memory[boss + 10] = 1
    for _ in range(4):
        pb.tick()
    after = position(pb, boss)
    leap = abs(after[0] - before[0]) + abs(after[1] - before[1])
    assert leap >= 20, f"Reaper weak point stopped re-entering: {before}->{after}"

    screenshot = ROOT / "tmp" / "reaper-colossal-arena.png"
    pb.screen.image.save(screenshot)
    pb.stop(save=False)

    solid_void, open_eye = phase_art(0x0E)
    phased_void, closed_eye = phase_art(0x2E)
    assert solid_void == phased_void and open_eye == closed_eye, (
        "Retired reaper mural phased again")
    assert solid_void != open_eye and any(solid_void) and any(open_eye), (
        "Reaper BG atlas lost its distinct cloak tiles")
    print(f"[colossal-reaper] PASS no mural, weak-point re-entry {leap}px, "
          f"static atlas, walkable")


if __name__ == "__main__":
    main()
