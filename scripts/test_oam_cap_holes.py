#!/usr/bin/env python3
"""#1175: holes in the 10-OBJs-a-line cap, where the beta110 stage 1-4 QA
sweep saw 11 to 18 OBJs on a line in boss arenas and sanctuaries.

  * The vortex hole (oam_cap.c). The Will MAX arts and the Tide Vortex set
    picsean_vortex_ticks, and oam_cap_apply clamped its hideable cells below
    them (OAM 24, or 32 for an art since #1183) as if they ended the generic
    cells. They end at PICSEAN_VORTEX_OAM_HI (36): the generic pass still
    draws 36 and up, which were never hidden, and the arms and art cels are
    cosmetic (their hits ride an inert carrier) yet were never hidden either.
    The hole is the cells the art draws: from arms_lo() (24, 32 beside a
    Serpent or Cinder Rex, after a boss bar in 24..27) to 36, under the
    fixed overlays, whatever entity_oam_high is; arms drawn over a Colossus
    body's tail are arms.
  * The tableau hole (room.c). The Sigil-claim tableau
    (room_major_reward_pending) redrew every frame outside the guarded,
    capped build, so a VBlank could show its coin and spark burst uncapped:
    18 OBJs on one line after the stage-4 boss with Sauran. So did
    room_enter's resume draw (back from dialogue or the Pack).

Two arms, each judged by hardware OAM (0xFE00) every frame, as the sweep was:

  vortex   qa_sweep's pilot replays four Picsean scenes, each until a Tide
           Vortex case recurs (counted at oam_guard_end, so a replay that
           drifts away fails rather than passing by missing it):
             live     stage-2 boss: the arms beside the hero (kept); the
                      stage-4 Spider fight's 6-wide row next to them made 14
                      before #1195, but since #1505 that Colossus is the BG
                      Frost Wyrm and the pilot never casts the vortex there
                      (nor at stages 6-9); main b30c7bfb5 reached it 71 times,
                      main f36e72857 43 (900 frames add none: the casts come
                      early), so the floor is 30;
             short    stage-2 boss: the entity pass ends inside the arms
                      (entity_oam_high 34), so a hole clipped to it kept the
                      last arms, 11;
             body     stage-1 sanctuary: the arms start inside a 4x4 Colossus
                      body (13..28) and draw over its tail, 13;
             serpent  stage-2 sanctuary (Easy, C0FFEE01): beside a Serpent the
                      arms start at 32, and a hole from 24 kept the generic FX
                      at 24..31, 11.
           No frame over 10 in any of them.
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
STATES = ROOT / "tmp/stage-states"
# The vortex arm's replay: (state, run seed or None, frames, case, min builds
# in that case). The other cases are planted (SCENES): their replays drift.
VORTEX_SCENES = [
    ("quintra-stage-02-boss-picsean.pyboy", None, 600, "live", 30),
]
SCENE_BUILDS = 40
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
HIGH, SERPENT = addr("_entity_oam_high"), addr("_serpent_tail_active")
BOSS_LO, BOSS_HI = addr("_oam_cap_boss_lo"), addr("_oam_cap_boss_hi")
WILL_LIVE = addr("_will_maxfx_live")
GEN_LO, CINDER = addr("_oam_cap_gen_lo"), addr("_cinder_pack_active")
BAR_ON, BAR_OAM = addr("_boss_bar_on"), addr("_boss_bar_oam")
NEWM, WATER = addr("_new_monsters_in_room"), addr("_water_ride_mode")
APPLY = sym("_oam_cap_apply")

# Planted scenes for the cap pass itself. Every listed cell sits on one line
# (OAM y = LINE_Y, screen lines 64..71); every other cell is parked. state:
# the variables oam_cap_apply reads, set at its entry and put back after the
# build. keep: cells the cap must never hide; free: cells it may, each of
# which must be shown on some build (the rotation). Enemies come back before
# FX and arms, so a scene's free cells share one tier wherever the enemies
# alone could fill the line.
LINE_Y = 80
ARM, FX, FOE, BODY, HERO = (200, 0x02), (33, 0x15), (20, 0x03), (60, 0x0C), (0, 0x01)


def cells(slots, art):
    return {i: art for i in slots}


SCENES = {
    # The entity pass ended inside the arms (entity_oam_high 34): a hole
    # clipped to it kept arms 34 and 35 (stage-2 Picsean boss, 11). Beside
    # nine kept cells (hero, pre-generic art) those two made 11.
    "short": dict(
        state={VORTEX: 40, HIGH: 34, GEN_LO: 20},
        line={**cells((0, 1), HERO), **cells(range(4, 11), BODY), **cells(range(24, 36), ARM)},
        keep=(0, 1, *range(4, 11)), free=range(24, 36)),
    # The arms start at 24 inside a 4x4 Colossus body (13..28) and draw over
    # its tail; the intact body cells on the line are kept (stage-1 Picsean
    # sanctuary, 13).
    "body": dict(
        state={VORTEX: 40, HIGH: 40, GEN_LO: 4, BOSS_LO: 13, BOSS_HI: 29},
        line={**cells((0, 1), HERO), **cells(range(21, 24), BODY), **cells(range(24, 36), ARM)},
        rows={LINE_Y - 16: range(13, 17), LINE_Y - 8: range(17, 21)},
        keep=(0, 1, 21, 22, 23), free=range(24, 36)),
    # Beside a Serpent (body before oam_cap_gen_lo, boss bar 16..19) the arms
    # start at 32; a hole from 24 kept the generic FX at 24..31 (stage-2
    # Picsean sanctuary, 11).
    "serpent": dict(
        state={VORTEX: 40, HIGH: 40, GEN_LO: 20, SERPENT: 1, BAR_ON: 7, BAR_OAM: 16},
        line={**cells((0, 1), HERO), **cells(range(4, 8), BODY), **cells(range(24, 32), FX),
              **cells(range(32, 36), ARM), **cells(range(36, 40), FX)},
        keep=(0, 1, 4, 5, 6, 7), free=range(24, 40)),
    # A Will MAX art (cels 32..35) with generic cells either side (#1183's
    # case, and 36 and up, which its clamp kept).
    "art": dict(
        state={VORTEX: 40, WILL_LIVE: 1, HIGH: 40, GEN_LO: 20},
        line={**cells((0, 1), HERO), **cells(range(20, 24), FOE), **cells(range(24, 32), FX),
              **cells(range(32, 36), ARM), **cells(range(36, 40), FX)},
        keep=(0, 1), free=range(20, 40)),
}
CLEAR = {VORTEX: 0, WILL_LIVE: 0, SERPENT: 0, CINDER: 0, BAR_ON: 0, BOSS_LO: 0,
         BOSS_HI: 0, REWARD: 0, NEWM: 0, WATER: 0}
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


def vortex_case(mem) -> set[str]:
    """The ways this build's vortex can open the hole (Tide Vortex, not an art)."""
    if not mem[VORTEX] or mem[WILL_LIVE]:
        return set()
    cases = {"live"}
    if mem[HIGH] < 36:
        cases.add("short")            # the entity pass ended inside the arms
    if mem[BOSS_HI] > 24 and mem[BOSS_LO] < 24:
        cases.add("body")             # the arms start inside a Colossus body
    if mem[SERPENT]:
        cases.add("serpent")          # the arms start at 32
    return cases


def vortex_run(state: str, seed: int | None, frames: int) -> dict:
    import pyboy
    import qa_sweep
    seen: dict[str, int] = {}
    real = pyboy.PyBoy

    class Hooked(real):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self.hook_register(GUARD_END >> 16, GUARD_END & 0xFFFF, self._built, None)

        def _built(self, _ctx):
            for c in vortex_case(self.memory):
                seen[c] = seen.get(c, 0) + 1

    pyboy.PyBoy = Hooked
    try:
        r = qa_sweep.run_task(dict(
            rom=str(ROM), state=str(STATES / state), kind="boss", name="oam-cap-holes",
            run_seed=seed, frames=frames, shot_every=10 ** 6,
            out=str(tmp_path("oam-cap-holes"))))
    finally:
        pyboy.PyBoy = real
    return dict(seen=seen, frames=r["frames"], oam_max=r["oam_max"], oam_frames=r["oam_frames"])


def vortex_arm() -> tuple[list[str], str]:
    fails, notes = [], []
    for state, seed, frames, case, min_builds in VORTEX_SCENES:
        tag = f"vortex {state.removeprefix('quintra-').removesuffix('.pyboy')}" \
              f"{'' if seed is None else f' seed {seed:#x}'}"
        if not (STATES / state).exists():
            fails.append(f"{tag}: missing tmp/stage-states/{state}: run make all")
            continue
        r = vortex_run(state, seed, frames)
        n = r["seen"].get(case, 0)
        notes.append(f"{tag}: {r['frames']} frames, worst line {r['oam_max']}, "
                     f"{r['oam_frames']} over 10; builds in case '{case}' {n}")
        if n < min_builds:
            fails.append(f"{tag}: only {n} builds in case '{case}' (< {min_builds}): "
                         "the replay no longer reaches it")
        if r["oam_frames"]:
            fails.append(f"{tag}: {r['oam_frames']} frames with more than 10 OBJs on a "
                         f"line (worst {r['oam_max']})")
    return fails, "\n  ".join(notes)


def scene_run(name: str, sc: dict, pb) -> dict:
    mem = pb.memory
    saved: dict[int, int] = {}
    res = {"builds": 0, "worst": 0, "kept_hidden": 0, "shown": set()}

    def plant(_ctx):
        for a in set(CLEAR) | set(sc["state"]):
            saved.setdefault(a, mem[a])
        for a, v in {**CLEAR, **sc["state"]}.items():
            mem[a] = v
        rows = {LINE_Y: list(sc["line"])}
        for y, slots in sc.get("rows", {}).items():
            rows[y] = list(slots)
        placed = {i: y for y, slots in rows.items() for i in slots}
        for i in range(40):
            o = SHADOW + i * 4
            if i not in placed:
                mem[o] = 0
                continue
            tile, attr = sc["line"].get(i, BODY)
            mem[o], mem[o + 1] = placed[i], 8 + 4 * i
            mem[o + 2], mem[o + 3] = tile, attr

    def built(_ctx):
        if not saved:
            return
        res["builds"] += 1
        res["worst"] = max(res["worst"], line_max(mem, SHADOW))
        for i in sc["keep"]:
            res["kept_hidden"] += mem[SHADOW + i * 4] == 0
        for i in sc["free"]:
            if mem[SHADOW + i * 4]:
                res["shown"].add(i)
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
    for _ in range(4):                       # let the room redraw itself
        pb.tick()
    res["never"] = sorted(set(sc["free"]) - res["shown"])
    return res


def scenes_arm() -> tuple[list[str], str]:
    from test_performance import boot_room
    pb = boot_room()
    fails, notes = [], []
    for name, sc in SCENES.items():
        r = scene_run(name, sc, pb)
        notes.append(f"scene {name}: {len(sc['line'])} on the line, {r['builds']} builds, "
                     f"worst {r['worst']}, kept cells hidden {r['kept_hidden']}, "
                     f"never shown {r['never']}")
        if r["builds"] < SCENE_BUILDS:
            fails.append(f"scene {name}: only {r['builds']} capped builds ran")
        if r["worst"] > 10:
            fails.append(f"scene {name}: a build kept {r['worst']} OBJs on a line")
        if r["kept_hidden"]:
            fails.append(f"scene {name}: a cell the cap must keep was hidden "
                         f"{r['kept_hidden']} times")
        if r["never"]:
            fails.append(f"scene {name}: cells {r['never']} were never shown in "
                         f"{r['builds']} builds (no rotation)")
    pb.stop(save=False)
    return fails, "\n  ".join(notes)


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
    fails = []
    for arm in (scenes_arm, tableau_arm, vortex_arm):
        f, note = arm()
        print(f"  {note}")
        fails += f
    for f in fails:
        print(f"  FAIL {f}")
    print(f"[oam-cap-holes] {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
