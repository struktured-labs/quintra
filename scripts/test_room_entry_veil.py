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
"""
import re

from test_stage_archetypes import ROM, RS, generated_room
from test_stage_events import addr

ROOM = (7, 0xB0A710AD, 8)
FROZEN_MAX = 40
GAP_MAX = 115
VEIL = addr("_palette_veil")
NOI = ROM.with_suffix(".noi").read_text()


def banked(sym):
    v = int(re.search(rf"DEF {sym} 0x([0-9A-Fa-f]+)", NOI).group(1), 16)
    return v >> 16, v & 0xFFFF


def main():
    stage, seed, cell = ROOM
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
                         lambda _c: rec["at_traps"].append(pb.memory[VEIL]),
                         None)

    def probe(pb, _tiles):
        for _ in range(200):
            if rec["gap"] is not None:
                break
            pb.tick()

    generated_room(stage, seed=seed, local_room=cell, pre_cross=pre_cross,
                   probe=probe)
    assert rec["at_traps"], "trap_prepare_room never ran on the entry"
    assert rec["at_traps"][0] == 1, (
        "trap_prepare_room ran with the veil down: the old room stood frozen"
        " on screen while the hazards were placed")
    assert rec["frozen"] is not None and rec["frozen"] <= FROZEN_MAX, rec
    assert rec["gap"] is not None and rec["gap"] <= GAP_MAX, rec
    print(f"[room-entry-veil] PASS stage {stage} seed {seed:08X} cell {cell}:"
          f" veil up at trap placement, old room {rec['frozen']} frames,"
          f" room shown at {rec['gap']} (limits {FROZEN_MAX}/{GAP_MAX})")


if __name__ == "__main__":
    main()
