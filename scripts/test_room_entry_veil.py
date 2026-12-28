#!/usr/bin/env python3
"""#1438: a blanked door entry is built behind the veil, and quickly.

Stage 8 (Bloodmoon, bosses_beaten 7), seed 0xB0A710AD, local cell 8 (room
171, the LOWER district court) entered through its real door from its
graph predecessor (test_stage_archetypes.generated_room). On
main 08db3f727 the old room stood frozen on screen for 125 frames while the
new one was generated and its hazards placed, then 16 frames of veil: 141
frames from the door to the room. Most of it was trap placement: each
candidate pit, press or field site read its 6x6-8x8 ring one
room_tile_at_px call a tile and split its stride with three u16 divisions.

  veil    when trap_prepare_room starts, the veil (palette_veil) is already
          up: the door path decides right after procgen that this entry is
          a blanked rebuild, not a slide or a seam stream, and raises it.
  budget  the old room is on screen at most FROZEN_MAX frames after the
          room changes (procgen only), and the room shows within GAP_MAX.
          This build: 26 and 94 (main: 125 and 141); the rest is
          procgen and puzzle preparation, not the traps.

test_lcd_on_transitions keeps a compact door's Zelda slide unveiled, and
the room fingerprint sweep in the PR (#1438) shows every hazard of 513
generated rooms placed byte-for-byte as before.

#1490: stage 5 (Toxic Mire, bosses_beaten 4), seed 0x2, local cell 8 (room
95), a law-gated court with presses, a pivot floor, a stone guardian and a
thorn bloom. On main 7670e1183 its real door from room 89 held the screen
black for 73 frames. Here the case pins the part after procgen:
  build   frames from trap_prepare_room (veil up) until the room shows.
          Main: 72. This build: 40. Most of it was the thorn bloom's sweep
          reading its square one tile at a time with three u16 divisions a
          candidate, every one of a law room's 1024 cells taking the per-cell
          attribute path, and trap_pit_flips' per-line indexing.
The harness's own crossing also pays a cold law-lock build before the traps
(about 24 frames), which a real run has done at the stage entry, so the
build limit starts at trap placement.
"""
import re

from test_stage_archetypes import ROM, RS, generated_room
from test_stage_events import addr

# (stage, seed, cell), old-room frames, room-shown frame, build frames.
CASES = [
    ((7, 0xB0A710AD, 8), 40, 115, None),   # #1438, room 171
    ((4, 0x00000002, 8), 40, None, 52),    # #1490, room 95
]
VEIL = addr("_palette_veil")
NOI = ROM.with_suffix(".noi").read_text()


def banked(sym):
    v = int(re.search(rf"DEF {sym} 0x([0-9A-Fa-f]+)", NOI).group(1), 16)
    return v >> 16, v & 0xFFFF


def check(case):
    (stage, seed, cell), frozen_max, gap_max, build_max = case
    rec = dict(k=None, at_traps=[], frozen=None, gap=None)

    def pre_cross(pb, _addrs):
        from quintra_topology import STAGE_START
        room = STAGE_START[stage] + cell
        tick = pb.tick

        def counted(*a, **kw):
            r = tick(*a, **kw)
            m = pb.memory
            if rec["k"] is None:
                if m[RS + 1] == room:
                    rec["k"] = 0
                return r
            rec["k"] += 1
            arr = pb.screen.ndarray
            shown = (m[0xFF40] & 0x80 and not m[VEIL]
                     and not (arr == arr[0, 0]).all())
            if not shown and rec["frozen"] is None:
                rec["frozen"] = rec["k"] - 1
            if shown and rec["frozen"] is not None and rec["gap"] is None:
                rec["gap"] = rec["k"]
            return r
        pb.tick = counted
        pb.hook_register(*banked("_trap_prepare_room"),
                         lambda _c: rec["at_traps"].append(
                             (pb.memory[VEIL], rec["k"])),
                         None)

    def probe(pb, _tiles):
        for _ in range(200):
            if rec["gap"] is not None:
                break
            pb.tick()

    generated_room(stage, seed=seed, local_room=cell, pre_cross=pre_cross,
                   probe=probe)
    assert rec["at_traps"], "trap_prepare_room never ran on the entry"
    veil, at = rec["at_traps"][0]
    assert veil == 1, (
        "trap_prepare_room ran with the veil down: the old room stood frozen"
        " on screen while the hazards were placed")
    assert rec["frozen"] is not None and rec["frozen"] <= frozen_max, rec
    assert rec["gap"] is not None, rec
    build = rec["gap"] - (at or 0)
    if gap_max is not None:
        assert rec["gap"] <= gap_max, rec
    if build_max is not None:
        assert build <= build_max, (
            f"room built {build} frames after trap placement began"
            f" (limit {build_max}): {rec}")
    print(f"[room-entry-veil] PASS stage {stage} seed {seed:08X} cell {cell}:"
          f" veil up at trap placement, old room {rec['frozen']} frames,"
          f" room shown at {rec['gap']}, {build} after trap placement"
          f" (limits {frozen_max}/{gap_max}/{build_max})")


def main():
    for case in CASES:
        check(case)


if __name__ == "__main__":
    main()
