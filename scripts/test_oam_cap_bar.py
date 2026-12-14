#!/usr/bin/env python3
"""#1229: beside the Cinder Rex, the boss bar's excess cells flicker in turn.

The boss HP bar is four cells at OAM y 18 (screen lines 2-9), drawn before
the generic entity pass, so the line cap kept it. In the Rex phase the hero
plus the bar plus one 6-wide Rex row on those lines is 12 OBJs, and the
hardware dropped the same two cells every frame (the stage-3 QA sweep's last
lines over 10). The cap now hides only the excess bar cells, round robin
(0 and 2, then 1 and 3), and only in the Rex phase. The hero and the Rex
stay solid, and every other fight keeps its bar.

Two arms:

  scenes  oam_cap_apply on planted lines (test_oam_cap_pack's hooks), each
          for SCENE_BUILDS builds:
            rex12      the hero + the bar + a Rex row: 12, two cells off;
            rex11      the hero + the bar + a 5-cell Rex row: 11, one off;
            rexshots   rex12 + two shots: the shots go first, then two cells;
            nocinder   the hero + the bar + six pre-generic cells, no Cinder
                       fight: 12 kept (as before), the bar untouched;
            pack       the same in the Cinder pack phase: the bar untouched.
          Every build: no line over 10 in the Rex scenes, the hero and the
          Rex never hidden, never the whole bar, and no bar cell hidden two
          builds in a row; every bar cell shown on some build.
  fight   the real stage-3 Cinder fight (tmp/stage-states boss checkpoint,
          Wolfkin) sent into the Rex phase, for FIGHT_FRAMES, with the hero
          held on screen lines 2-9 and a hook at cinder_draw putting the
          Rex's top row there too. Judged on hardware OAM (0xFE00) after
          every frame, so a build that a loop overrun shows twice counts
          twice: no line over 10, the hero and the Rex never hidden by the
          cap, the bar never wholly hidden on any frame, no bar cell hidden
          by two builds in a row, each cell hidden on at most MAX_SHARE of
          the frames a cell is hidden at all (the turn is fair), no cell
          hidden for more frames in a row than two builds' screen time (a
          Rex-phase build is shown up to ~4 frames, and a short pass can
          end two builds in a frame, so the screen skips one and shows one
          set twice), and the bar flickering at all.
          The control runs it with the line pass off: its worst line must
          pass 10, or the arm proves nothing.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow --with numpy python scripts/test_oam_cap_bar.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_oam_cap_pack import (  # noqa: E402
    ALIVE, APPLY, BAR_ON, CDRAW, CINDER, C_END, C_LIMIT, CAM_X, CAM_Y, CLEAR, ENT, GEN_LO,
    GUARD_END, HERO, HID_Y, HIGH, HW_OAM, LINES_OFF, PHASE, PL, REX, ROM, ROOT, SHADOW, SHOT,
    STATE, addr, line_max)

SCENE_BUILDS = 40
FIGHT_FRAMES = 600
FIGHT_MIN_FLICKER = 100     # frames with a bar cell hidden: the case is live
MAX_SHARE = 0.6             # of the frames with a bar cell hidden, per cell

BAR_OAM, TIMER, BOSS = addr("_boss_bar_oam"), addr("_cinder_timer"), addr("_cinder_boss_index")
BAR_Y, BAR_X = 18, 132      # boss_bar.h
BAR = (245, 0x0C)
BAR_LO = 4                  # the bar's cells in the planted scenes
REX_STATE = {CINDER: 1, C_LIMIT: 16, C_END: 4, GEN_LO: 8, HIGH: 16, BAR_ON: 12, BAR_OAM: BAR_LO}


def cells(*groups) -> dict:
    out = {}
    for g in groups:
        out.update(g)
    return out


def at(slots, art, x0, y=BAR_Y, dx=8) -> dict:
    return {s: (y, x0 + dx * n, *art) for n, s in enumerate(slots)}


HERO_C = at((0, 1), HERO, 64)
BAR_C = at(range(BAR_LO, BAR_LO + 4), BAR, BAR_X)
SCENES = {
    "rex12": dict(state=REX_STATE, cells=cells(HERO_C, BAR_C, at(range(16, 22), REX, 16)),
                  keep=(0, 1, *range(16, 22))),
    "rex11": dict(state=REX_STATE, cells=cells(HERO_C, BAR_C, at(range(16, 21), REX, 16)),
                  keep=(0, 1, *range(16, 21))),
    "rexshots": dict(state=REX_STATE,
                     cells=cells(HERO_C, BAR_C, at(range(16, 22), REX, 16), at((8, 9), SHOT, 84)),
                     keep=(0, 1, *range(16, 22))),
    # Not the Rex phase: six pre-generic cells (a large boss, say) at 8..13.
    "nocinder": dict(state={CINDER: 0, C_LIMIT: 40, C_END: 4, GEN_LO: 14, HIGH: 40,
                            BAR_ON: 12, BAR_OAM: BAR_LO},
                     cells=cells(HERO_C, BAR_C, at(range(8, 14), REX, 16)),
                     keep=(0, 1, *range(4, 14)), solid=True),
    "pack": dict(state={CINDER: 1, C_LIMIT: 40, C_END: 4, GEN_LO: 14, HIGH: 40,
                        BAR_ON: 12, BAR_OAM: BAR_LO},
                 cells=cells(HERO_C, BAR_C, at(range(8, 14), REX, 16)),
                 keep=(0, 1, *range(4, 14)), solid=True),
}


class Bar:
    """Per-cell hidden runs of the bar's four cells, over builds or frames."""

    def __init__(self):
        self.run = [0] * 4
        self.max_run = [0] * 4
        self.shown = [False] * 4
        self.whole = 0
        self.flicker = 0
        self.hid = [0] * 4

    def judge(self, mem, base: int, lo: int) -> None:
        hidden = 0
        for k in range(4):
            if mem[base + (lo + k) * 4] == 0:
                hidden += 1
                self.hid[k] += 1
                self.run[k] += 1
                self.max_run[k] = max(self.max_run[k], self.run[k])
            else:
                self.run[k] = 0
                self.shown[k] = True
        self.whole += hidden == 4
        self.flicker += hidden > 0


def scene_run(sc: dict, pb) -> dict:
    mem = pb.memory
    saved: dict[int, int] = {}
    res = {"builds": 0, "worst": 0, "kept_hidden": 0}
    bar = Bar()

    def plant(_ctx):
        for a in set(CLEAR) | set(sc["state"]):
            saved.setdefault(a, mem[a])
        for a, v in {**CLEAR, **sc["state"]}.items():
            mem[a] = v
        for i in range(40):
            o = SHADOW + i * 4
            if i not in sc["cells"]:
                mem[o], mem[o + 1] = 0, 0
                continue
            y, x, tile, attr = sc["cells"][i]
            mem[o], mem[o + 1], mem[o + 2], mem[o + 3] = y, x, tile, attr

    def built(_ctx):
        if not saved:
            return
        res["builds"] += 1
        res["worst"] = max(res["worst"], line_max(mem, SHADOW))
        res["kept_hidden"] += sum(mem[SHADOW + i * 4] == 0 for i in sc["keep"])
        bar.judge(mem, SHADOW, BAR_LO)
        for a, v in saved.items():
            mem[a] = v
        saved.clear()

    pb.hook_register(APPLY >> 16, APPLY & 0xFFFF, plant, None)
    pb.hook_register(GUARD_END >> 16, GUARD_END & 0xFFFF, built, None)
    for _ in range(SCENE_BUILDS * 3):
        if res["builds"] >= SCENE_BUILDS:
            break
        pb.tick()
    pb.hook_deregister(APPLY >> 16, APPLY & 0xFFFF)
    pb.hook_deregister(GUARD_END >> 16, GUARD_END & 0xFFFF)
    for _ in range(4):
        pb.tick()
    res["bar"] = bar
    return res


def scenes_arm() -> tuple[list[str], str]:
    from test_performance import boot_room
    pb = boot_room()
    fails, notes = [], []
    for name, sc in SCENES.items():
        r = scene_run(sc, pb)
        b = r["bar"]
        notes.append(f"scene {name}: {r['builds']} builds, worst {r['worst']}, kept hidden "
                     f"{r['kept_hidden']}, bar cell runs {b.max_run}, builds with a bar cell "
                     f"hidden {b.flicker}, whole bar hidden {b.whole}")
        if r["builds"] < SCENE_BUILDS:
            fails.append(f"scene {name}: only {r['builds']} capped builds ran")
        if r["kept_hidden"]:
            fails.append(f"scene {name}: a kept cell was hidden {r['kept_hidden']} times")
        if sc.get("solid"):
            if b.flicker:
                fails.append(f"scene {name}: the bar flickered on {b.flicker} builds "
                             "outside the Rex phase")
            continue
        if r["worst"] > 10:
            fails.append(f"scene {name}: a build kept {r['worst']} OBJs on a line")
        if b.whole:
            fails.append(f"scene {name}: the whole bar was hidden on {b.whole} builds")
        if any(m > 1 for m in b.max_run):
            fails.append(f"scene {name}: a bar cell stayed hidden {max(b.max_run)} builds "
                         "in a row")
        if not all(b.shown):
            fails.append(f"scene {name}: bar cells {[k for k in range(4) if not b.shown[k]]} "
                         "were never shown")
    pb.stop(save=False)
    return fails, "\n  ".join(notes)


def put16(mem, a: int, v: int) -> None:
    mem[a], mem[a + 1] = v & 0xFF, (v >> 8) & 0xFF


def get16(mem, a: int) -> int:
    v = mem[a] | (mem[a + 1] << 8)
    return v - 0x10000 if v & 0x8000 else v


def fight_run(capped: bool) -> dict:
    import pyboy
    pb = pyboy.PyBoy(str(ROM), window="null", sound_emulated=False)
    with open(STATE, "rb") as f:
        pb.load_state(f)
    mem = pb.memory
    mem[LINES_OFF] = 0 if capped else 1
    # Into the Rex: the unfold (phase 1) runs 64 frames, then the Rex.
    mem[PHASE], mem[TIMER] = 1, 0
    res = {"rex_frames": 0, "worst": 0, "over": 0, "hero_hidden": 0, "rex_hidden": 0,
           "bar_drawn": 0}
    frames, builds = Bar(), Bar()
    live = [False]
    clock = {"frame": 0, "last": None, "longest": 0}

    def pin(_ctx):
        if mem[PHASE] != 2 or mem[BOSS] >= 32:
            return
        e = ENT + mem[BOSS] * 28
        # rex_by = y - 9; its top row's OAM y is rex_by - camera + 16.
        put16(mem, e + 7, mem[CAM_Y] + 2 + 9)

    def built(_ctx):
        if live[0] and mem[BAR_OAM] < 40:
            builds.judge(mem, SHADOW, mem[BAR_OAM])
        # Frames since the last build: how long that build stayed on screen.
        if clock["last"] is not None and live[0]:
            clock["longest"] = max(clock["longest"], clock["frame"] - clock["last"])
        clock["last"] = clock["frame"]

    pb.hook_register(CDRAW >> 16, CDRAW & 0xFFFF, pin, None)
    pb.hook_register(GUARD_END >> 16, GUARD_END & 0xFFFF, built, None)
    for n in range(FIGHT_FRAMES * 2):
        if res["rex_frames"] >= FIGHT_FRAMES:
            break
        clock["frame"] = n
        mem[PL + 15] = 60                          # i-frames
        mem[PL + 2] = mem[PL + 1]                  # HP
        # The hero's top row on the bar's line (OAM y 18).
        if mem[SHADOW] and mem[PHASE] == 2:
            put16(mem, PL + 11, get16(mem, PL + 11) + BAR_Y - mem[SHADOW])
        live[0] = bool(mem[CINDER] and mem[PHASE] == 2 and mem[C_LIMIT] == 16
                       and mem[SHADOW] == BAR_Y)
        pb.tick()
        if not live[0]:
            continue
        res["rex_frames"] += 1
        w = line_max(mem, HW_OAM)
        res["worst"] = max(res["worst"], w)
        res["over"] += w > 10
        res["hero_hidden"] += any(mem[HID_Y + i] for i in range(4))
        res["rex_hidden"] += any(mem[HID_Y + i] for i in range(16, 40))
        lo = mem[BAR_OAM]
        if lo < 40:
            res["bar_drawn"] += 1
            frames.judge(mem, HW_OAM, lo)
    pb.stop(save=False)
    res["frames"], res["builds"], res["longest"] = frames, builds, clock["longest"]
    return res


def fight_arm() -> tuple[list[str], str]:
    if not STATE.exists():
        return [f"missing {STATE.relative_to(ROOT)}: run make all"], ""
    fails = []
    r, c = fight_run(True), fight_run(False)
    f, b = r["frames"], r["builds"]
    note = (f"fight (Rex phase): {r['rex_frames']} frames, bar drawn on {r['bar_drawn']}, worst "
            f"{r['worst']}, {r['over']} over 10, {f.flicker} with a bar cell hidden, whole bar "
            f"hidden {f.whole}; bar cell runs: frames {f.max_run}, builds {b.max_run} (a build "
            f"shown up to {r['longest']} frames); frames each cell hidden {f.hid}; hero "
            f"hidden {r['hero_hidden']}, Rex hidden {r['rex_hidden']}; control (pass off): "
            f"worst {c['worst']}, {c['over']} over 10")
    if c["worst"] <= 10:
        fails.append(f"control: worst line {c['worst']} with the pass off; the pinned Rex "
                     "no longer crowds the bar's line")
    if r["rex_frames"] < FIGHT_FRAMES:
        fails.append(f"only {r['rex_frames']} of {FIGHT_FRAMES} frames had the Rex phase "
                     "with the hero on the bar's line")
    if r["bar_drawn"] < FIGHT_FRAMES * 9 // 10:
        fails.append(f"the bar was drawn on only {r['bar_drawn']} frames")
    if f.flicker < FIGHT_MIN_FLICKER:
        fails.append(f"a bar cell was hidden on only {f.flicker} frames (< {FIGHT_MIN_FLICKER})")
    if r["over"]:
        fails.append(f"{r['over']} frames over 10 OBJs on a line (worst {r['worst']})")
    if r["hero_hidden"] or r["rex_hidden"]:
        fails.append(f"the cap hid the hero on {r['hero_hidden']} frames, the Rex on "
                     f"{r['rex_hidden']}")
    if f.whole:
        fails.append(f"the whole bar was hidden on {f.whole} frames")
    if any(m > 1 for m in b.max_run):
        fails.append(f"a bar cell stayed hidden {max(b.max_run)} builds in a row")
    if not r["longest"] or any(m > 2 * r["longest"] for m in f.max_run):
        fails.append(f"a bar cell stayed hidden {max(f.max_run)} frames in a row, longer "
                     f"than two builds are shown ({2 * r['longest']})")
    if f.flicker and max(f.hid) > MAX_SHARE * f.flicker:
        fails.append(f"a bar cell was hidden on {max(f.hid)} of {f.flicker} frames "
                     f"(> {MAX_SHARE:.0%}): the turn is not fair")
    if not all(f.shown):
        fails.append("a bar cell was never shown")
    return fails, note


def main() -> int:
    fails, notes = [], []
    for arm in (scenes_arm, fight_arm):
        f, n = arm()
        fails += f
        notes.append(n)
    print("[oam-cap-bar]\n  " + "\n  ".join(notes))
    if fails:
        for f in fails:
            print(f"[oam-cap-bar] FAIL {f}")
        return 1
    print("[oam-cap-bar] PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
