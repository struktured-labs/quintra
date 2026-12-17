#!/usr/bin/env python3
"""#1229, #1241: beside a large boss row, the boss bar's excess cells flicker in turn.

The boss HP bar is four cells at OAM y 18 (screen lines 2-9), drawn before
the generic entity pass, so the line cap kept it. The hero plus the bar plus
one 6-wide row of a large body on those lines is 12 OBJs, and the hardware
dropped the same two cells every frame: the Cinder Rex (#1229, the stage-3 QA
sweep) and the stage-8 Colossus's 6x4 grid (#1241, lane6's stage 7-9 sweep).
The cap now hides only the excess bar cells, round robin (0 and 2, then 1
and 3), while a large body is drawn: the Rex phase, or a 6x4 / 4x6 large
boss. The hero and the body stay solid, and a fight without one keeps its
bar. #1452 (lane3's stage 2-8 sweep): a late miniboss's 32x32 ring row and
a wind-up marker, drawn after the generic cells so never hidden, put 11 on
the bar's lines in stage 8 room 173 (seed 0x2); bar_turn now runs beside a
live late miniboss too. Its ring and markers are the fight's tell and stay.

Two arms:

  scenes  oam_cap_apply on planted lines (test_oam_cap_pack's hooks), each
          for SCENE_BUILDS builds:
            rex12      the hero + the bar + a Rex row: 12, two cells off;
            rex11      the hero + the bar + a 5-cell Rex row: 11, one off;
            rexshots   rex12 + two shots: the shots go first, then two cells;
            colossus12 the hero + the bar + the top row of a 6x4 large boss
                       grid (OAM 4..27, the bar at 28): 12, two cells off;
            nocinder   the hero + the bar + six pre-generic cells, no large
                       body: 12 kept (as before), the bar untouched;
            pack       the same in the Cinder pack phase: the bar untouched;
            latemb11   the hero + the bar + a late miniboss ring row and a
                       marker a line lower, after the generic cells: 11, one
                       bar cell off, the ring and marker kept;
            latemb12   the same with two markers: 12, two cells off;
            latemb_off latemb11 with no late miniboss live: the bar untouched.
          Every build: no line over 10 in the large-body scenes, the hero and
          the body never hidden, never the whole bar, and no bar cell hidden
          two builds in a row; every bar cell shown on some build.
  fight   two real fights, each for FIGHT_FRAMES with the hero held on
          screen lines 2-9 and a hook putting the body's top row there too:
            rex       the stage-3 Cinder fight (Wolfkin boss checkpoint)
                      sent into the Rex phase, pinned at cinder_draw;
            colossus  the stage-5 Colossus (Vespine boss checkpoint, the
                      4x6 Mire Heart; the 6x4 Frost Spider until #1505),
                      pinned at large_boss_draw.
          Judged on hardware OAM (0xFE00) after
          every frame, so a build that a loop overrun shows twice counts
          twice: no line over 10, the hero and the body never hidden by the
          cap, the bar never wholly hidden on any frame, no bar cell hidden
          by two builds in a row, each cell hidden on at most MAX_SHARE of
          the frames a cell is hidden at all (the turn is fair), no cell
          hidden for more frames in a row than two builds' screen time plus
          one frame (a boss-fight build is shown up to ~4 frames, and a
          short pass can end two builds in a frame, so the screen skips one
          and shows one set twice), and the bar flickering at all.
          Each fight's control runs it with the line pass off: its worst
          line must pass 10, or the arm proves nothing.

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
LATE_LIVE = addr("_late_mb_live")
LB_INDEX, LB_BASE, LB_ROWS = addr("_large_boss_index"), addr("_large_boss_oam_base"), \
    addr("_large_boss_oam_rows")
# The Mire Heart (stage 5): since #1306 the Blood Hydra (stage 8) is a BG
# coil with sprite heads far below the bar, and since #1505 the Frost
# Spider (stage 4) is the BG-tile Frost Wyrm, so Mire's 4x6 is the body.
STATE4 = ROOT / "tmp/stage-states/quintra-stage-05-boss-vespine.pyboy"
LB = (40, 0x0E)             # a large boss grid cell (lane6: tiles 40-45, attr 0x8/0xE)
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


from test_oam_cap_pack import sym  # noqa: E402
LB_DRAW = sym("_large_boss_draw")
NO_LB = {LB_INDEX: 255, LB_BASE: 255}
REX_STATE.update(NO_LB)
COL_STATE = {**NO_LB, CINDER: 0, C_LIMIT: 40, C_END: 4, GEN_LO: 32, HIGH: 40, BAR_ON: 12,
             BAR_OAM: 28, LB_INDEX: 0, LB_BASE: 4, LB_ROWS: 4}


def grid(lo, x0=16, y0=BAR_Y, w=6, h=4) -> dict:
    return {lo + r * w + c: (y0 + 8 * r, x0 + 8 * c, *LB) for r in range(h) for c in range(w)}


LATE_STATE = {**NO_LB, CINDER: 0, C_LIMIT: 40, C_END: 4, GEN_LO: 8, HIGH: 8, BAR_ON: 12,
              BAR_OAM: BAR_LO, LATE_LIVE: 1}
LATE_ROW = at(range(13, 17), (68, 0x0C), 73, BAR_Y + 1)    # ring tiles, bank 1
MARKER = (33, 0x03)                                         # SPR_FX_IMPACT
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
    # A 6x4 large boss (the Frost Spider): OAM 4..27, the bar at 28..31.
    "colossus12": dict(state=COL_STATE,
                       cells=cells(HERO_C, grid(4), at(range(28, 32), BAR, BAR_X)),
                       keep=(0, 1, *range(4, 28)), bar_lo=28),
    # No large body: six pre-generic cells at 8..13 that are not one.
    "nocinder": dict(state={**NO_LB, CINDER: 0, C_LIMIT: 40, C_END: 4, GEN_LO: 14, HIGH: 40,
                            BAR_ON: 12, BAR_OAM: BAR_LO},
                     cells=cells(HERO_C, BAR_C, at(range(8, 14), REX, 16)),
                     keep=(0, 1, *range(4, 14)), solid=True),
    "pack": dict(state={**NO_LB, CINDER: 1, C_LIMIT: 40, C_END: 4, GEN_LO: 14, HIGH: 40,
                        BAR_ON: 12, BAR_OAM: BAR_LO},
                 cells=cells(HERO_C, BAR_C, at(range(8, 14), REX, 16)),
                 keep=(0, 1, *range(4, 14)), solid=True),
    # #1452, stage 8 room 173: a late miniboss's 32x32 ring row and wind-up
    # markers, drawn after the generic cells (none here: 8..8), a line below
    # the bar: 11 and 12 on lines 3-9. They are the fight's tell and stay;
    # one, then two bar cells go. Without a live late miniboss the bar keeps.
    "latemb11": dict(state=LATE_STATE,
                     cells=cells(HERO_C, BAR_C, LATE_ROW, at((25,), MARKER, 60, BAR_Y + 1)),
                     keep=(0, 1, *range(13, 17), 25)),
    "latemb12": dict(state=LATE_STATE,
                     cells=cells(HERO_C, BAR_C, LATE_ROW,
                                 at((25, 26), MARKER, 60, BAR_Y + 1, dx=-12)),
                     keep=(0, 1, *range(13, 17), 25, 26)),
    "latemb_off": dict(state={**LATE_STATE, LATE_LIVE: 0},
                       cells=cells(HERO_C, BAR_C, LATE_ROW, at((25,), MARKER, 60, BAR_Y + 1)),
                       keep=(0, 1, *range(4, 8), *range(13, 17), 25), solid=True),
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
        bar.judge(mem, SHADOW, sc.get("bar_lo", BAR_LO))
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
                             "with no large body beside it")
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


# Each fight: its checkpoint, the hook that pins the body's top row to the
# bar's lines, and the test that the body is up.
def rex_setup(mem):
    mem[PHASE], mem[TIMER] = 1, 0          # the unfold runs 64 frames, then the Rex


def rex_pin(mem):
    if mem[PHASE] == 2 and mem[BOSS] < 32:
        # rex_by = y - 9; its top row's OAM y is rex_by - camera + 16.
        put16(mem, ENT + mem[BOSS] * 28 + 7, mem[CAM_Y] + 2 + 9)


def rex_up(mem) -> bool:
    return bool(mem[CINDER] and mem[PHASE] == 2 and mem[C_LIMIT] == 16)


def col_pin(mem):
    i = mem[LB_INDEX]
    if i < 32:
        # large_boss_draw: top OAM y = y - (8 if 4x6) - camera + 16.
        tall = 8 if mem[ENT + i * 28 + 19] == 4 else 0
        put16(mem, ENT + i * 28 + 7, mem[CAM_Y] + 2 + tall)


def col_up(mem) -> bool:
    return mem[LB_INDEX] < 32 and 4 <= mem[LB_BASE] <= 16


# Fights whose pinned body row is wide enough that the bar must share its
# line. #1505: Mire's 4-wide row + the hero + the bar is exactly 10 OBJs, so
# in its fight the bar fits and is never turned (the 6-wide case is the
# colossus12 scene's); the arm still pins no line over 10 and the body and
# hero never hidden, with shots crowding the control past 10.
BAR_SHARE_FIGHTS = {"rex"}
FIGHTS = {
    # name: (state, setup, pin hook symbol, pin, body is up, body OAM cells)
    "rex": (STATE, rex_setup, CDRAW, rex_pin, rex_up, lambda mem: range(16, 40)),
    "colossus": (STATE4, lambda mem: None, LB_DRAW, col_pin, col_up,
                 lambda mem: range(mem[LB_BASE], mem[LB_BASE] + 24)),
}


def fight_run(name: str, capped: bool) -> dict:
    import pyboy
    state, setup, hook, pin_body, body_up, body_cells = FIGHTS[name]
    pb = pyboy.PyBoy(str(ROM), window="null", sound_emulated=False)
    with open(state, "rb") as f:
        pb.load_state(f)
    mem = pb.memory
    mem[LINES_OFF] = 0 if capped else 1
    setup(mem)
    res = {"body_frames": 0, "worst": 0, "over": 0, "hero_hidden": 0, "body_hidden": 0,
           "bar_drawn": 0}
    frames, builds = Bar(), Bar()
    live = [False]
    clock = {"frame": 0, "last": None, "longest": 0}

    def built(_ctx):
        if live[0] and mem[BAR_OAM] < 40:
            builds.judge(mem, SHADOW, mem[BAR_OAM])
        # Frames since the last build: how long that build stayed on screen.
        if clock["last"] is not None and live[0]:
            clock["longest"] = max(clock["longest"], clock["frame"] - clock["last"])
        clock["last"] = clock["frame"]

    pb.hook_register(hook >> 16, hook & 0xFFFF, lambda _c: pin_body(mem), None)
    pb.hook_register(GUARD_END >> 16, GUARD_END & 0xFFFF, built, None)
    for n in range(FIGHT_FRAMES * 2):
        if res["body_frames"] >= FIGHT_FRAMES:
            break
        clock["frame"] = n
        mem[PL + 15] = 60                          # i-frames
        mem[PL + 2] = mem[PL + 1]                  # HP
        # The hero's top row on the bar's line (OAM y 18).
        if mem[SHADOW] and body_up(mem):
            put16(mem, PL + 11, get16(mem, PL + 11) + BAR_Y - mem[SHADOW])
        live[0] = body_up(mem) and mem[SHADOW] == BAR_Y
        pb.tick()
        if not live[0]:
            continue
        res["body_frames"] += 1
        w = line_max(mem, HW_OAM)
        res["worst"] = max(res["worst"], w)
        res["over"] += w > 10
        res["hero_hidden"] += any(mem[HID_Y + i] for i in range(4))
        res["body_hidden"] += any(mem[HID_Y + i] for i in body_cells(mem) if i < 40)
        lo = mem[BAR_OAM]
        if lo < 40:
            res["bar_drawn"] += 1
            frames.judge(mem, HW_OAM, lo)
    pb.stop(save=False)
    res["frames"], res["builds"], res["longest"] = frames, builds, clock["longest"]
    return res


def fight_arm() -> tuple[list[str], str]:
    fails, notes = [], []
    for name, spec in FIGHTS.items():
        if not spec[0].exists():
            fails.append(f"missing {spec[0].relative_to(ROOT)}: run make all")
            continue
        r, c = fight_run(name, True), fight_run(name, False)
        f, b = r["frames"], r["builds"]
        notes.append(
            f"fight {name}: {r['body_frames']} frames, bar drawn on {r['bar_drawn']}, worst "
            f"{r['worst']}, {r['over']} over 10, {f.flicker} with a bar cell hidden, whole bar "
            f"hidden {f.whole}; bar cell runs: frames {f.max_run}, builds {b.max_run} (a build "
            f"shown up to {r['longest']} frames); frames each cell hidden {f.hid}; hero "
            f"hidden {r['hero_hidden']}, body hidden {r['body_hidden']}; control (pass off): "
            f"worst {c['worst']}, {c['over']} over 10")
        tag = f"fight {name}"
        if c["worst"] <= 10:
            fails.append(f"{tag} control: worst line {c['worst']} with the pass off; the "
                         "pinned body no longer crowds the bar's line")
        if r["body_frames"] < FIGHT_FRAMES:
            fails.append(f"{tag}: only {r['body_frames']} of {FIGHT_FRAMES} frames had the "
                         "body up with the hero on the bar's line")
        if r["bar_drawn"] < FIGHT_FRAMES * 9 // 10:
            fails.append(f"{tag}: the bar was drawn on only {r['bar_drawn']} frames")
        if name in BAR_SHARE_FIGHTS and f.flicker < FIGHT_MIN_FLICKER:
            fails.append(f"{tag}: a bar cell was hidden on only {f.flicker} frames "
                         f"(< {FIGHT_MIN_FLICKER})")
        if r["over"]:
            fails.append(f"{tag}: {r['over']} frames over 10 OBJs on a line "
                         f"(worst {r['worst']})")
        if r["hero_hidden"] or r["body_hidden"]:
            fails.append(f"{tag}: the cap hid the hero on {r['hero_hidden']} frames, the body "
                         f"on {r['body_hidden']}")
        if f.whole:
            fails.append(f"{tag}: the whole bar was hidden on {f.whole} frames")
        if any(m > 1 for m in b.max_run):
            fails.append(f"{tag}: a bar cell stayed hidden {max(b.max_run)} builds in a row")
        # Two builds' screen time, plus the frame a skipped build adds: a
        # frame that ends two builds never shows the first, so the builds
        # either side of it (each hiding the cell at most once in a row,
        # checked above) can meet on screen (#1166: once a faster arena
        # build is shown at most 1 frame, main's 3-frame runs read as 2x1).
        limit = 2 * r["longest"] + 1
        if not r["longest"] or any(m > limit for m in f.max_run):
            fails.append(f"{tag}: a bar cell stayed hidden {max(f.max_run)} frames in a row, "
                         f"longer than two builds are shown plus a skipped one ({limit})")
        if f.flicker and max(f.hid) > MAX_SHARE * f.flicker:
            fails.append(f"{tag}: a bar cell was hidden on {max(f.hid)} of {f.flicker} frames "
                         f"(> {MAX_SHARE:.0%}): the turn is not fair")
        if name in BAR_SHARE_FIGHTS and not all(f.shown):
            fails.append(f"{tag}: a bar cell was never shown")
    return fails, "\n  ".join(notes)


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
