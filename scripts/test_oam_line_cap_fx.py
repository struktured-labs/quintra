#!/usr/bin/env python3
"""#1038: at most 10 OBJs on any scanline, by hiding FX and pickups.

The hardware draws the first 10 OBJs (in OAM order) that touch a line and
drops the rest. lane 3's qa_sweep (#1038) logged 21 on one line in the
stage-3 Easy Vespine Riftwild task: the pilot walks on into Ember Depths and
a fight there put ~18 impact sparks (SPR_FX_IMPACT) on one row, so the
hardware dropped half that line, enemy bodies included. The draw scan now
tags FX and pickups (OAM attr bit 4, ignored on CGB) and oam_cap.c hides the
ones a crowded line has no room for, rotating each build. The hero, enemy
bodies and shots are never hidden.

Since #1145 the pass runs on every build (it used to be skipped for time
when a loop pass had overrun a frame), so every frame is judged.

Two arms, reading hardware OAM (0xFE00) every frame:

  repro    the stage-3 Easy Vespine Riftwild checkpoint (tmp/stage-states,
           written by `make all`), played by qa_sweep's pilot into stage 4's
           rooms. No line holds more than 10 OBJs. (The pilot's route
           shifts with lag, so the 21-OBJ burst itself does not recur on a
           fixed frame; the crowd arm rebuilds that line deterministically.)
  crowd    the repro's line, rebuilt in the opening room: two Crawlers (held
           still, not firing) and 14 impact FX on the hero's row. Run
           with the line pass on and off (_oam_cap_lines_off, the control):
             * off: the line holds more than 10, or nothing is proven;
             * on: at most 10 on every line; the hero's four OBJs and both
               Crawler bodies are drawn on every frame (the FX go first);
             * the hiding is shared: every FX is drawn on some frames and no
               FX stays hidden more than MAX_RUN frames in a row;
             * no meaningful lag: loop frames within LAG_TOLERANCE of off.
  stale    a live large boss that is off screen, on the stage-1 first room:
           every build, before the entities draw, a slot holds an active
           Stone Sentinel boss without EF_ON_SCREEN and large_boss_index
           names it, with large_boss_oam_base/rows left at 4 and 6 as an
           earlier on-screen build left them; large_boss_draw draws nothing
           then. At oam_cap_end shadow OAM is set to the lane1 QA sweep's
           frame (stage-5 Hydra off the left edge, room 110,
           normal-vespine-s5-sanctuary f1846): the hero, a boss bar in 4..7
           and nine shots and sparks in 8..16, 11 on one line. A grid kept
           at 4 un-charges each row start's band by 4 (it takes a row to be
           4 OBJs on one y), so the line read as under 10 and nothing was
           hidden. The control runs the same frame with the pass off: it
           must hold 11. Capped: at most 10 on every line.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow python scripts/test_oam_line_cap_fx.py
"""
from __future__ import annotations

import io
import re
import sys
from pathlib import Path

from pyboy import PyBoy

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from test_performance import boot_room, put32  # noqa: E402

ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()
REPRO = ROOT / "tmp/stage-states/quintra-riftwild-after-stage-03-vespine-easy.pyboy"
REPRO_FRAMES = 2400
CROWD_FRAMES = 240
MAX_RUN = 20
LAG_TOLERANCE = 0.05
SETTLE = 4             # crowd frames before the planted row is judged
FX_TILE, FX_PAL = 33, 5          # SPR_FX_IMPACT, as in the repro
CRAWLER_TILE, CRAWLER_PAL = 20, 3


def addr(name: str) -> int:
    return int(re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI).group(1), 16) & 0xFFFF


EN, PL, OFF, LOOP = (addr(n) for n in (
    "_entities", "_player", "_oam_cap_lines_off", "_loop_frame_counter"))
LB_INDEX, LB_BASE, LB_ROWS = (addr(n) for n in (
    "_large_boss_index", "_large_boss_oam_base", "_large_boss_oam_rows"))
STALE_SLOT = 20          # emptied every crowd frame: never on screen


def full_addr(name: str) -> int:
    return int(re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI).group(1), 16)


def oam(mem):
    return [tuple(mem[0xFE00 + i * 4 + k] for k in range(4)) for i in range(40)]


def line_max(objs, tall=8) -> int:
    rows = [0] * 144
    for y, _x, _t, _a in objs:
        if 0 < y < 160:
            for ly in range(max(0, y - 16), min(144, y - 16 + tall)):
                rows[ly] += 1
    return max(rows)


def repro_run(capped: bool) -> tuple[dict, list[str]]:
    import qa_sweep
    seen = {"max": 0, "over": 0, "frames": 0}
    orig = qa_sweep.scanline_max

    def watch(mem):
        if not capped:
            mem[OFF] = 1
        objs = oam(mem)
        tall = 16 if mem[0xFF40] & 4 else 8
        m = line_max(objs, tall)
        seen["frames"] += 1
        seen["max"] = max(seen["max"], m)
        seen["over"] += m > 10
        return orig(mem)

    qa_sweep.scanline_max = watch
    out = ROOT / "tmp/oam-line-cap-fx"
    task = dict(rom=str(ROM), state=str(REPRO), kind="riftwild",
                name="repro-on" if capped else "repro-off",
                frames=REPRO_FRAMES, shot_every=100000, out=str(out), run_seed=None)
    r = qa_sweep.run_task(task)
    qa_sweep.scanline_max = orig
    seen["rooms"] = [e["detail"].split("->")[1] for e in r["events"] if e["kind"] == "room"]
    seen["deaths"] = [e["frame"] for e in r["events"] if e["kind"] == "death"]
    return seen, []


def repro_arm() -> tuple[list[str], str]:
    on, _ = repro_run(True)
    fails = []
    if on["over"]:
        fails.append(f"repro: {on['over']} frames went over 10 (worst {on['max']})")
    if not any(", False)" in k for k in on["rooms"]):
        fails.append(f"repro: the pilot never left the Riftwild ({on['rooms'][:4]})")
    note = (f"repro: {on['frames']} frames, worst line {on['max']}, "
            f"{on['over']} over 10; "
            f"rooms {' '.join(on['rooms'][:6])}")
    return fails, note


def crowd(capped: bool) -> dict:
    pb = boot_room()
    mem = pb.memory
    row = 72
    hero_x = 72
    mem[PL + 9], mem[PL + 10] = hero_x, 0
    mem[PL + 11], mem[PL + 12] = row - 4, 0

    def plant():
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
    plant()
    pb.tick(2)
    res = {"max": 0, "over": 0, "hero_missing": 0, "body_missing": 0,
           "fx_seen": {}, "fx_run": {}, "fx_max_run": 0}
    start = mem[LOOP] | mem[LOOP + 1] << 8
    fx_xs = {8 + 10 * k + 8 for k in range(14)}   # OAM x = pixel x + 8
    for _f in range(CROWD_FRAMES):
        mem[OFF] = 0 if capped else 1
        mem[PL + 15] = 0                            # no i-frame blink
        mem[PL + 2] = mem[PL + 1]
        for i in range(16):                         # hold the row still
            ep = EN + i * 28
            mem[ep + 16] = 200
            put32(pb, ep + 6, row << 8)
            mem[ep + 10] = mem[ep + 11] = 0
        for i in (0, 1):                            # Crawlers: no fire, no flash
            ep = EN + i * 28
            mem[ep + 20] = mem[ep + 21] = mem[ep + 24] = 0
        for i in range(16, 32):                     # nothing else on the row
            mem[EN + i * 28] = 0
        pb.tick()
        objs = oam(mem)
        if _f < SETTLE:
            continue
        m = line_max(objs, 16 if mem[0xFF40] & 4 else 8)
        res["max"] = max(res["max"], m)
        res["over"] += m > 10
        if any(not 0 < objs[i][0] < 160 for i in range(4)):
            res["hero_missing"] += 1
        bodies = sum(1 for y, _x, t, a in objs
                     if 0 < y < 160 and t == CRAWLER_TILE and a & 7 == CRAWLER_PAL)
        if bodies < 2:
            res["body_missing"] += 1
        shown = {x for y, x, t, _a in objs if 0 < y < 160 and t == FX_TILE}
        for x in fx_xs:
            if x in shown:
                res["fx_seen"][x] = res["fx_seen"].get(x, 0) + 1
                res["fx_run"][x] = 0
            else:
                res["fx_run"][x] = res["fx_run"].get(x, 0) + 1
                res["fx_max_run"] = max(res["fx_max_run"], res["fx_run"][x])
    res["loops"] = ((mem[LOOP] | mem[LOOP + 1] << 8) - start) & 0xFFFF
    res["fx_never"] = sorted(x for x in fx_xs if not res["fx_seen"].get(x))
    pb.stop(save=False)
    return res


# Shadow OAM at the sweep's frame: (y, x, tile, attr) for cells 0..16.
STALE_OAM = [(45, 80, 176, 1), (45, 88, 177, 1), (53, 80, 178, 1), (53, 88, 179, 1),
             (18, 132, 245, 12), (18, 140, 246, 12), (18, 148, 248, 12), (18, 156, 250, 12),
             (54, 16, 209, 3), (56, 18, 209, 3), (58, 17, 209, 3), (59, 15, 209, 3),
             (59, 13, 209, 3), (57, 12, 209, 3), (55, 12, 209, 3), (53, 14, 209, 3),
             (59, 14, 33, 21)]


def stale_boss(capped: bool) -> dict:
    pb = boot_room()
    mem = pb.memory
    shadow, gen_lo, high = (addr(n) for n in (
        "_shadow_OAM", "_oam_cap_gen_lo", "_entity_oam_high"))

    def boss(_ctx):
        ep = EN + STALE_SLOT * 28
        for b in range(28):
            mem[ep + b] = 0
        mem[ep], mem[ep + 1] = 2, 0x01              # ENT_ENEMY, active, off screen
        mem[ep + 14] = 40
        mem[ep + 17], mem[ep + 19], mem[ep + 20] = 1, 4, 1   # sentinel, 4x6, boss
        mem[LB_INDEX], mem[LB_BASE], mem[LB_ROWS] = STALE_SLOT, 4, 6

    def frame(_ctx):
        for i in range(40):
            cell = STALE_OAM[i] if i < len(STALE_OAM) else (0, 0, 0, 0)
            for k in range(4):
                mem[shadow + i * 4 + k] = cell[k]
        mem[gen_lo], mem[high] = 8, len(STALE_OAM)
        mem[OFF] = 0 if capped else 1

    for name, fn in (("_entity_draw_all", boss), ("_oam_cap_end", frame)):
        a = full_addr(name)
        pb.hook_register(a >> 16, a & 0xFFFF, fn, None)
    res = {"max": 0, "over": 0, "frames": 0}
    for f in range(60):
        pb.tick()
        if f < SETTLE:
            continue
        m = line_max(oam(mem))
        res["frames"] += 1
        res["max"] = max(res["max"], m)
        res["over"] += m > 10
    pb.stop(save=False)
    return res


def main() -> int:
    fails: list[str] = []
    off, on = crowd(False), crowd(True)
    print(f"  crowd off: worst line {off['max']}, {off['over']}/{CROWD_FRAMES} frames over 10, "
          f"{off['loops']} loops")
    print(f"  crowd on:  worst line {on['max']}, {on['over']} over, "
          f"{on['loops']} loops, "
          f"longest FX hide {on['fx_max_run']} frames")
    if off["over"] == 0:
        fails.append("control: the planted row never went over 10 with the pass off")
    if on["over"]:
        fails.append(f"crowd: {on['over']} frames over 10 per line (worst {on['max']})")
    if on["hero_missing"]:
        fails.append(f"crowd: the hero's OBJs were missing on {on['hero_missing']} frames")
    if on["body_missing"]:
        fails.append(f"crowd: a Crawler body was missing on {on['body_missing']} frames")
    if on["fx_never"]:
        fails.append(f"crowd: FX at x {on['fx_never']} were never drawn (rotation stuck)")
    if on["fx_max_run"] > MAX_RUN:
        fails.append(f"crowd: an FX stayed hidden {on['fx_max_run']} frames in a row")
    if on["loops"] < off["loops"] * (1 - LAG_TOLERANCE):
        fails.append(f"lag: {on['loops']} loop frames on vs {off['loops']} off")
    s_off, s_on = stale_boss(False), stale_boss(True)
    print(f"  stale large boss off: worst line {s_off['max']}, {s_off['over']}/{s_off['frames']} over; "
          f"on: worst line {s_on['max']}, {s_on['over']} over")
    if s_off["max"] < 11:
        fails.append(f"stale control: the sweep's frame held {s_off['max']} with the pass off")
    if s_on["over"]:
        fails.append(f"stale: an undrawn large boss kept its grid, {s_on['over']} frames over 10 "
                     f"(worst {s_on['max']})")
    if REPRO.exists():
        repro_fails, note = repro_arm()
        print(f"  {note}")
        fails += repro_fails
    else:
        fails.append(f"missing {REPRO.relative_to(ROOT)}: run make all")
    for f in fails:
        print(f"  FAIL {f}")
    print(f"[oam-line-cap-fx] {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
