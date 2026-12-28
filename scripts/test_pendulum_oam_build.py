#!/usr/bin/env python3
"""The pendulum draws inside room_draw's guarded build, under the line cap (#1631).

Lane 2's soak of main f1956bb15 (Corvin, stage-4 court room 66, seed
0x9C1F0A37) showed 11 OBJs on one line for a frame. The pendulum's tick ran
in the update, outside the build, and wrote OAM 34..39 there. On a lag frame
the next update starts before VBlank. The guard is idle outside a build, so
VBlank's DMA copies shadow OAM as it stands: the last build's capped cells
plus whatever the tick just drew. That frame the cap had counted a Will MAX
art in 34..35; the art ended, the tick drew the pivot and head there, and
the line held 11.

Rule checked here: between the end of one build (oam_guard_end) and the start
of the next (oam_cap_begin), no pendulum cell is newly shown or moved. On
main the tick moves the blade there every frame; fixed, it is drawn in the
build. The blade must still be drawn and still swing (hardware OAM 34..39
carry its tiles and the head moves across beats).

Room: stage 5 (index 4), cell 9 of seed 0xCAFE1234, a y-swing pendulum, as
in test_trap_pendulum.
"""
import re
import sys
from pathlib import Path

from test_stage_archetypes import ROM, generated_room
from test_stage_events import PL, addr, clear_entities, put16

TRAP = addr("_reach_queue") + 642
PEND_SLOT = addr("_trap_pend_live")
OAM_LO = 34
TILE = int(re.search(r"#define PEND_TILE +(\d+)", (
    Path(__file__).resolve().parent.parent / "src/game/trap_pendulum.c").read_text())[1])
ROOM = (4, 9)
FRAMES = 240          # two full beats
SHADOW = 0xC000

noi = ROM.with_suffix(".noi").read_text()


def sym(name: str) -> int:
    return int(re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", noi).group(1), 16)


failures: list[str] = []


def check(ok: bool, label: str) -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {label}")
    if not ok:
        failures.append(label)


def cells(mem, base):
    return [tuple(mem[base + 4 * n + k] for k in range(4)) for n in range(OAM_LO, 40)]


def main() -> int:
    pb = generated_room(ROOM[0], local_room=ROOM[1], keep_running=True)
    try:
        check(pb.memory[PEND_SLOT] != 0, f"stage {ROOM[0] + 1} cell {ROOM[1]} has a live pendulum")
        # Stand beside the band, out of its reach, as test_trap_pendulum does,
        # and let the camera scroll over. Enemies are cleared every frame, so
        # only the blade uses 34..39.
        n = pb.memory[TRAP + 5]
        i = next(k for k in range(n) if pb.memory[TRAP + 14 + k] & 0x30 == 0x30)
        x, y = pb.memory[TRAP + 6 + i], pb.memory[TRAP + 10 + i]
        clear_entities(pb)
        put16(pb, PL + 9, (x + 4) * 8)
        put16(pb, PL + 11, (y - 1) * 8)
        for _ in range(60):
            pb.tick()
            clear_entities(pb)
        st = {"post": None, "outside": [], "builds": 0}

        def on_build_end(ctx):
            st["post"] = cells(ctx.memory, SHADOW)
            st["builds"] += 1

        def on_build_begin(ctx):
            if st["post"] is None:
                return
            now = cells(ctx.memory, SHADOW)
            for n, (a, b) in enumerate(zip(st["post"], now)):
                if b[0] and b != a:          # shown, and moved or redrawn
                    st["outside"].append((OAM_LO + n, a, b))

        pb.hook_register(sym("b_oam_guard_end"), sym("_oam_guard_end") & 0xFFFF,
                         on_build_end, pb)
        pb.hook_register(sym("b_oam_cap_begin"), sym("_oam_cap_begin") & 0xFFFF,
                         on_build_begin, pb)
        heads, tiles_ok = set(), 0
        for _ in range(FRAMES):
            pb.memory[PL + 2] = 20                # the blade may clip the hero
            pb.tick()
            clear_entities(pb)
            hw = cells(pb.memory, 0xFE00)
            if all(c[0] for c in hw[1:5]):        # the 2x2 head is on screen
                heads.add((hw[1][0], hw[1][1]))
            if sorted(c[2] for c in hw) == list(range(TILE, TILE + 6)):
                tiles_ok += 1
        check(st["builds"] >= FRAMES // 2, f"room_draw built {st['builds']} times in {FRAMES} frames")
        check(not st["outside"],
              f"no pendulum cell is drawn or moved between builds "
              f"({len(st['outside'])} writes, first {st['outside'][:2]})")
        check(tiles_ok >= FRAMES // 2,
              f"hardware OAM 34..39 show the blade's six tiles ({tiles_ok}/{FRAMES} frames)")
        check(len(heads) >= 10, f"the head swings ({len(heads)} distinct head poses)")
    finally:
        pb.stop(save=False)
    ok = not failures
    print(f"[pendulum-oam-build] {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
