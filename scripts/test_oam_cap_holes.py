#!/usr/bin/env python3
"""#1175: two holes in the 10-OBJs-a-line cap, where the beta110 stage 1-4 QA
sweep saw 11 to 18 OBJs on a line in boss arenas and sanctuaries.

  * The vortex hole (oam_cap.c). The Will MAX arts and the Tide Vortex set
    picsean_vortex_ticks, and oam_cap_apply clamped its hideable cells below
    them (OAM 24, or 32 for an art since #1183) as if they ended the generic
    cells. They end at PICSEAN_VORTEX_OAM_HI (36): the generic pass still
    draws 36 and up, which were never hidden, and the arms and art cels are
    cosmetic (their hits ride an inert carrier) yet were never hidden either.
  * The tableau hole (room.c). The Sigil-claim tableau
    (room_major_reward_pending) redrew every frame outside the guarded,
    capped build, so a VBlank could show its coin and spark burst uncapped:
    18 OBJs on one line after the stage-4 boss with Sauran.

Two arms, each judged by hardware OAM (0xFE00) every frame, as the sweep was:

  vortex   qa_sweep's pilot replays the stage-4 boss with Picsean (Normal):
           14 on main, the vortex arms beside the hero and a 6-wide boss row
           (both kept). No frame over 10, and the vortex live in at least 50
           builds, so a replay that drifts away cannot pass by missing it.
  tableau  test_oam_line_cap_fx's crowd (two Crawlers and 14 impact FX on the
           hero's row) held in the Sigil tableau for TABLEAU_FRAMES. Where a
           VBlank lands in the tableau is timing, so the arm also judges the
           draw itself: every tableau entity_draw_all runs inside a guarded
           build (oam_guard's HRAM state non-zero), and every finished build
           holds at most 10 on a line. Nothing changes the crowd: the tableau
           freezes the world. The control runs it with the line pass off
           (_oam_cap_lines_off): a finished build must then hold over 10.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow --with numpy python scripts/test_oam_cap_holes.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from quintra_tmp import tmp_path  # noqa: E402

ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()
VORTEX_STATE = ROOT / "tmp/stage-states/quintra-stage-04-boss-picsean.pyboy"
VORTEX_FRAMES = 600
VORTEX_MIN_BUILDS = 50
TABLEAU_FRAMES = 120
TABLEAU_MIN_DRAWS = 100
OG_STATE = 0xFF9E            # oam_guard.c: non-zero only inside a guarded build
FX_TILE, FX_PAL = 33, 5      # SPR_FX_IMPACT, as in test_oam_line_cap_fx
CRAWLER_TILE, CRAWLER_PAL = 20, 3


def sym(name: str) -> int:
    found = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not found:
        raise SystemExit(f"missing symbol {name}")
    return int(found.group(1), 16)


def addr(name: str) -> int:
    return sym(name) & 0xFFFF


SHADOW, VORTEX = addr("_shadow_OAM"), addr("_picsean_vortex_ticks")
REWARD, EN, PL = addr("_room_major_reward_pending"), addr("_entities"), addr("_player")
LINES_OFF = addr("_oam_cap_lines_off")
GUARD_END, DRAW_ALL = sym("_oam_guard_end"), sym("_entity_draw_all")


def line_max(mem, base: int) -> int:
    """The most OBJs on one line, OAM at base (8x8, or 8x16 per LCDC)."""
    tall = 16 if mem[0xFF40] & 0x04 else 8
    rows = [0] * 144
    for i in range(40):
        y, x = mem[base + i * 4], mem[base + i * 4 + 1]
        if y == 0 or y >= 160 or x == 0 or x >= 168:
            continue
        for ly in range(max(0, y - 16), min(144, y - 16 + tall)):
            rows[ly] += 1
    return max(rows)


def vortex_arm() -> tuple[list[str], str]:
    import pyboy
    import qa_sweep
    live = {"n": 0}
    real = pyboy.PyBoy

    class Hooked(real):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self.hook_register(GUARD_END >> 16, GUARD_END & 0xFFFF, self._built, None)

        def _built(self, _ctx):
            live["n"] += bool(self.memory[VORTEX])

    pyboy.PyBoy = Hooked
    try:
        r = qa_sweep.run_task(dict(
            rom=str(ROM), state=str(VORTEX_STATE), kind="boss", name="oam-cap-holes",
            run_seed=None, frames=VORTEX_FRAMES, shot_every=10 ** 6,
            out=str(tmp_path("oam-cap-holes"))))
    finally:
        pyboy.PyBoy = real
    fails = []
    if live["n"] < VORTEX_MIN_BUILDS:
        fails.append(f"vortex: only {live['n']} builds with the vortex live "
                     f"(< {VORTEX_MIN_BUILDS}): the replay no longer casts it in the crowd")
    if r["oam_frames"]:
        fails.append(f"vortex: {r['oam_frames']} frames with more than 10 OBJs on a "
                     f"line (worst {r['oam_max']})")
    return fails, (f"vortex: {r['frames']} frames, worst line {r['oam_max']}, "
                   f"{r['oam_frames']} over 10; {live['n']} builds with the vortex live")


def tableau_run(capped: bool) -> dict:
    from test_performance import boot_room, put32
    pb = boot_room()
    mem = pb.memory
    res = {"draws": 0, "unguarded": 0, "builds": 0, "build_max": 0, "hw_max": 0, "hw_over": 0}

    def drew(_ctx):
        if mem[REWARD]:
            res["draws"] += 1
            res["unguarded"] += mem[OG_STATE] == 0

    def built(_ctx):
        if mem[REWARD]:
            res["builds"] += 1
            res["build_max"] = max(res["build_max"], line_max(mem, SHADOW))

    row, hero_x = 72, 72
    mem[PL + 9], mem[PL + 10] = hero_x, 0
    mem[PL + 11], mem[PL + 12] = row - 4, 0
    for i in range(32):
        for b in range(28):
            mem[EN + i * 28 + b] = 0
    spots = [(16, 2, CRAWLER_TILE, CRAWLER_PAL), (136, 2, CRAWLER_TILE, CRAWLER_PAL)]
    spots += [(8 + 10 * k, 4, FX_TILE, FX_PAL) for k in range(14)]
    for i, (x, kind, tile, pal) in enumerate(spots):
        ep = EN + i * 28
        mem[ep] = kind
        mem[ep + 1] = 0x07 if kind == 2 else 0x01
        put32(pb, ep + 2, x << 8)
        put32(pb, ep + 6, row << 8)
        mem[ep + 12], mem[ep + 13] = tile, pal
        mem[ep + 14] = 40
        mem[ep + 16] = 200
        mem[ep + 25] = 0x66
    pb.tick(2)
    pb.hook_register(DRAW_ALL >> 16, DRAW_ALL & 0xFFFF, drew, None)
    pb.hook_register(GUARD_END >> 16, GUARD_END & 0xFFFF, built, None)
    for f in range(TABLEAU_FRAMES):
        mem[REWARD] = 100                 # held in the tableau (it counts down)
        mem[LINES_OFF] = 0 if capped else 1
        pb.tick()
        if f < 4:
            continue
        m = line_max(mem, 0xFE00)
        res["hw_max"] = max(res["hw_max"], m)
        res["hw_over"] += m > 10
    mem[REWARD] = 0
    pb.stop(save=False)
    return res


def tableau_arm() -> tuple[list[str], str]:
    off, res = tableau_run(False), tableau_run(True)
    fails = []
    if off["build_max"] <= 10:
        fails.append(f"tableau: with the line pass off the crowd held only "
                     f"{off['build_max']} on a line: nothing is proven")
    if res["draws"] < TABLEAU_MIN_DRAWS:
        fails.append(f"tableau: only {res['draws']} tableau draws (< {TABLEAU_MIN_DRAWS}): "
                     "the room never held the Sigil tableau")
    if res["unguarded"]:
        fails.append(f"tableau: {res['unguarded']} of {res['draws']} tableau draws ran "
                     "outside a guarded build: a VBlank can show them uncapped")
    if res["build_max"] > 10:
        fails.append(f"tableau: a finished tableau build held {res['build_max']} OBJs on a line")
    if res["hw_over"]:
        fails.append(f"tableau: {res['hw_over']} frames with more than 10 OBJs on a line "
                     f"(worst {res['hw_max']})")
    return fails, (f"tableau: line pass off, worst build {off['build_max']}; on: "
                   f"{res['draws']} draws, {res['unguarded']} unguarded; "
                   f"{res['builds']} builds, worst {res['build_max']}; hardware worst "
                   f"{res['hw_max']}, {res['hw_over']} frames over 10")


def main() -> int:
    if not VORTEX_STATE.exists():
        print(f"[oam-cap-holes] FAIL missing {VORTEX_STATE.relative_to(ROOT)}: run make all")
        return 1
    fails = []
    for arm in (tableau_arm, vortex_arm):
        f, note = arm()
        print(f"  {note}")
        fails += f
    for f in fails:
        print(f"  FAIL {f}")
    print(f"[oam-cap-holes] {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
