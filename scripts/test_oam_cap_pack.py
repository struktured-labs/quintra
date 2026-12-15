#!/usr/bin/env python3
"""#1202: the Cinder pack's bodies flicker in turn on a line over 10 OBJs.

The pack's Kilnbacks are 16x16 bodies (four cells each, OAM 4 up) drawn
before the generic entity pass, so the line cap (oam_cap.c) kept them like
any body. The hero plus five Kilnbacks on one line is 12, and the hardware
dropped the same two cells on every frame for as long as the row held: the
stage 1-4 QA sweep's last lines over 10 (#1175). The cap now hides whole
Kilnbacks, round robin, after the enemies and shots and before the FX, only
while the pack is up and the Rex is not. Never the hero, the Rex or a shot.

Two arms:

  scenes  oam_cap_apply on planted lines (a hook at its entry plants the
          cells and the state it reads; another at oam_guard_end judges the
          build and puts the state back), each for SCENE_BUILDS builds:
            pack      the hero + five Kilnbacks on two lines (12 each);
            shots2    + two shots on the top line (14: two bodies off);
            shots4    + four shots (16: three of five bodies off);
            fx        + four FX on the top line (hidden before any body);
            rex       the Rex phase: the hero, six generic enemies and a Rex
                      row (16..21) on one line: the Rex is kept, the enemies
                      rotate, no Kilnback tier;
            other     pre-generic 16x16 art that is not the pack (pack flag
                      off): kept, as before.
          Every build: no line over 10 (but in 'other'), no kept cell hidden,
          a body hidden whole or not at all. Every hideable body shown on
          some build, and none hidden more than MAX_RUN builds in a row.
  fight   the real stage-3 Cinder pack fight (tmp/stage-states boss
          checkpoint, Wolfkin) for FIGHT_FRAMES, the hero held on its spot
          with i-frames, and a hook at cinder_draw putting the five
          Kilnbacks on the hero's two rows every build. Judged on hardware
          OAM (0xFE00) after every frame, so a build that a loop overrun
          shows for two frames counts twice: no line over 10, the hero
          never hidden by the cap (oam_cap_hid_y: it blinks in i-frames),
          a body hidden whole or not at all, and none hidden for more than
          MAX_RUN frames in a row. Twice: with the pack's shots retired every
          frame (the sweep's case, hero + five Kilnbacks), and with them,
          where shots keep their priority and up to four bodies are over,
          so the run bound alone is not asserted. The control runs it with
          the line pass off (_oam_cap_lines_off): its worst line must pass
          10, or the arm proves nothing.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow --with numpy python scripts/test_oam_cap_pack.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()
STATE = ROOT / "tmp/stage-states/quintra-stage-03-boss-wolfkin.pyboy"
SCENE_BUILDS = 40
FIGHT_FRAMES = 600
FIGHT_MIN_HIDES = 100      # frames with a Kilnback hidden: the case is live
MAX_RUN = 2                # the most builds / frames a body stays hidden


def sym(name: str) -> int:
    found = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not found:
        raise SystemExit(f"missing symbol {name}")
    return int(found.group(1), 16)


def addr(name: str) -> int:
    return sym(name) & 0xFFFF


SHADOW, HIGH, GEN_LO = addr("_shadow_OAM"), addr("_entity_oam_high"), addr("_oam_cap_gen_lo")
CINDER, C_END, C_LIMIT = addr("_cinder_pack_active"), addr("_cinder_oam_end"), \
    addr("_cinder_oam_limit")
PACK_X, PACK_Y, ALIVE = addr("_cinder_pack_x"), addr("_cinder_pack_y"), addr("_cinder_pack_alive")
PHASE = addr("_cinder_phase")
CAM_X, CAM_Y = addr("_room_camera_x"), addr("_room_camera_y")
LINES_OFF, PL = addr("_oam_cap_lines_off"), addr("_player")
ENT = addr("_entities")
HID_Y = addr("_oam_cap_hid_y")   # y of each OBJ the cap hid (0: shown)
VORTEX, WILL_LIVE, SERPENT = addr("_picsean_vortex_ticks"), addr("_will_maxfx_live"), \
    addr("_serpent_tail_active")
BOSS_LO, BOSS_HI = addr("_oam_cap_boss_lo"), addr("_oam_cap_boss_hi")
BAR_ON, REWARD = addr("_boss_bar_on"), addr("_room_major_reward_pending")
NEWM, WATER = addr("_new_monsters_in_room"), addr("_water_ride_mode")
APPLY, GUARD_END, CDRAW = sym("_oam_cap_apply"), sym("_oam_guard_end"), sym("_cinder_draw")
HW_OAM = 0xFE00

LINE_Y = 80                 # the top row's OAM y; the bottom row is LINE_Y + 8
HERO, BODY, SHOT, FX, REX = (0, 0x01), (40, 0x06), (20, 0x03), (33, 0x15), (64, 0x0E)
BODIES = [range(4 + 4 * i, 8 + 4 * i) for i in range(5)]
CLEAR = {VORTEX: 0, WILL_LIVE: 0, SERPENT: 0, BOSS_LO: 0, BOSS_HI: 0, BAR_ON: 0,
         REWARD: 0, NEWM: 0, WATER: 0}
PACK = {CINDER: 1, C_LIMIT: 40, C_END: 24, GEN_LO: 28, HIGH: 40}


def pack_cells() -> dict:
    """Slot -> (y, x, tile, attr): the hero and five Kilnbacks, two rows."""
    cells = {}
    for i, (y, x) in enumerate(((LINE_Y, 144), (LINE_Y, 152), (LINE_Y + 8, 144),
                                (LINE_Y + 8, 152))):
        cells[i] = (y, x, *HERO)
    for b, slots in enumerate(BODIES):
        x = 16 + 24 * b
        for k, s in enumerate(slots):
            cells[s] = (LINE_Y + 8 * (k >> 1), x + 8 * (k & 1), *BODY)
    return cells


def row(slots, art, x0=20) -> dict:
    return {s: (LINE_Y, x0 + 6 * n, *art) for n, s in enumerate(slots)}


SCENES = {
    "pack": dict(state=PACK, cells=pack_cells(), keep=range(4), bodies=BODIES),
    "shots2": dict(state=PACK, cells={**pack_cells(), **row(range(28, 30), SHOT)},
                   keep=(*range(4), 28, 29), bodies=BODIES),
    "shots4": dict(state=PACK, cells={**pack_cells(), **row(range(28, 32), SHOT)},
                   keep=(*range(4), *range(28, 32)), bodies=BODIES),
    "fx": dict(state=PACK, cells={**pack_cells(), **row(range(28, 32), FX)},
               keep=range(4), bodies=BODIES),
    # Rex phase (cinder_oam_limit 16): the generic pass draws 4..15 and the
    # Rex owns 16..39. Six enemies and a Rex row beside the hero: 14.
    "rex": dict(state={CINDER: 1, C_LIMIT: 16, C_END: 4, GEN_LO: 4, HIGH: 16},
                cells={**{0: (LINE_Y, 144, *HERO), 1: (LINE_Y, 152, *HERO)},
                       **row(range(4, 10), SHOT), **row(range(16, 22), REX, x0=70)},
                keep=(0, 1, *range(16, 22)), free=range(4, 10)),
    # Pre-generic 16x16 art that is not the pack keeps its cells, as before.
    "other": dict(state={CINDER: 0, C_LIMIT: 40, C_END: 4, GEN_LO: 28, HIGH: 40},
                  cells=pack_cells(), keep=range(24), over_ok=True),
}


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


class Bodies:
    """Per-body hidden runs over builds or frames. A cell the cap hid has
    y 0 and keeps its x; a parked cell has x 0."""

    def __init__(self, bodies):
        self.bodies = [list(b) for b in bodies]
        self.run = [0] * len(self.bodies)
        self.max_run = [0] * len(self.bodies)
        self.shown = [False] * len(self.bodies)
        self.split = 0
        self.hides = 0

    def judge(self, mem, base: int) -> None:
        any_hidden = False
        for n, slots in enumerate(self.bodies):
            drawn = [s for s in slots if mem[base + s * 4 + 1]]
            if not drawn:
                self.run[n] = 0
                continue
            hidden = [s for s in drawn if mem[base + s * 4] == 0]
            if hidden and len(hidden) != len(drawn):
                self.split += 1
            if len(hidden) == len(drawn):
                any_hidden = True
                self.run[n] += 1
                self.max_run[n] = max(self.max_run[n], self.run[n])
            else:
                self.run[n] = 0
                self.shown[n] = True
        self.hides += any_hidden


def scene_run(sc: dict, pb) -> dict:
    mem = pb.memory
    saved: dict[int, int] = {}
    res = {"builds": 0, "worst": 0, "kept_hidden": 0, "free_shown": set()}
    bodies = Bodies(sc.get("bodies", ()))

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
        for i in sc["keep"]:
            res["kept_hidden"] += mem[SHADOW + i * 4] == 0
        for i in sc.get("free", ()):
            if mem[SHADOW + i * 4]:
                res["free_shown"].add(i)
        bodies.judge(mem, SHADOW)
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
    res["bodies"] = bodies
    return res


def scenes_arm() -> tuple[list[str], str]:
    from test_performance import boot_room
    pb = boot_room()
    fails, notes = [], []
    for name, sc in SCENES.items():
        r = scene_run(sc, pb)
        b = r["bodies"]
        notes.append(f"scene {name}: {r['builds']} builds, worst {r['worst']}, kept "
                     f"hidden {r['kept_hidden']}, body runs {b.max_run}, split {b.split}")
        if r["builds"] < SCENE_BUILDS:
            fails.append(f"scene {name}: only {r['builds']} capped builds ran")
        if r["worst"] > 10 and not sc.get("over_ok"):
            fails.append(f"scene {name}: a build kept {r['worst']} OBJs on a line")
        if r["kept_hidden"]:
            fails.append(f"scene {name}: a cell the cap must keep was hidden "
                         f"{r['kept_hidden']} times")
        if b.split:
            fails.append(f"scene {name}: {b.split} builds hid part of a Kilnback")
        if any(m > MAX_RUN for m in b.max_run):
            fails.append(f"scene {name}: a Kilnback stayed hidden {max(b.max_run)} "
                         f"builds in a row (> {MAX_RUN})")
        if b.bodies and not all(b.shown):
            fails.append(f"scene {name}: Kilnbacks {[n for n, s in enumerate(b.shown) if not s]} "
                         "were never shown")
        never = sorted(set(sc.get("free", ())) - r["free_shown"])
        if never:
            fails.append(f"scene {name}: cells {never} were never shown (no rotation)")
    pb.stop(save=False)
    return fails, "\n  ".join(notes)


def hold_hero(mem, home) -> None:
    mem[PL + 15] = 60                        # i-frames
    mem[PL + 2] = mem[PL + 1]                # HP
    mem[PL + 9:PL + 13] = home


def clear_shots(mem) -> None:
    """Retire hostile projectiles (type 1 without EF_PLAYER_PROJ)."""
    for i in range(32):
        e = ENT + i * 28
        if mem[e] == 1 and not mem[e + 1] & 0x10:
            mem[e], mem[e + 1] = 0, 0


def fight_run(capped: bool, shots: bool) -> dict:
    import pyboy
    pb = pyboy.PyBoy(str(ROM), window="null", sound_emulated=False)
    with open(STATE, "rb") as f:
        pb.load_state(f)
    mem = pb.memory
    home = bytes(mem[PL + 9:PL + 13])
    mem[LINES_OFF] = 0 if capped else 1
    frames, builds = Bodies(BODIES), Bodies(BODIES)
    live = [False]

    def pin(_ctx):
        # The hero's top row is at OAM y 76 in this state; put each
        # Kilnback's top row there, 24 px apart, left of the hero.
        cam_x, cam_y, hy = mem[CAM_X], mem[CAM_Y], mem[SHADOW]
        for i in range(5):
            mem[PACK_X + i] = (cam_x + 8 + 24 * i) & 0xFF
            mem[PACK_Y + i] = (cam_y + hy - 16) & 0xFF

    def built(_ctx):
        if live[0]:
            builds.judge(mem, SHADOW)

    pb.hook_register(CDRAW >> 16, CDRAW & 0xFFFF, pin, None)
    pb.hook_register(GUARD_END >> 16, GUARD_END & 0xFFFF, built, None)
    res = {"worst": 0, "over": 0, "hero_hidden": 0, "pack_frames": 0}
    for _ in range(FIGHT_FRAMES):
        hold_hero(mem, home)
        if not shots:
            clear_shots(mem)
        live[0] = bool(mem[CINDER] and mem[PHASE] == 0 and mem[ALIVE] == 5)
        pb.tick()
        if not live[0]:
            continue
        res["pack_frames"] += 1
        w = line_max(mem, HW_OAM)
        res["worst"] = max(res["worst"], w)
        res["over"] += w > 10
        # The hero blinks in its held i-frames, so ask the cap, not OAM.
        res["hero_hidden"] += any(mem[HID_Y + i] for i in range(4))
        frames.judge(mem, HW_OAM)
    pb.stop(save=False)
    res["frames"], res["builds"] = frames, builds
    return res


def fight_arm() -> tuple[list[str], str]:
    if not STATE.exists():
        return [f"missing {STATE.relative_to(ROOT)}: run make all"], ""
    fails, notes = [], []
    for shots in (False, True):
        tag = "fight+shots" if shots else "fight"
        r, c = fight_run(True, shots), fight_run(False, shots)
        f, b = r["frames"], r["builds"]
        notes.append(f"{tag}: {r['pack_frames']} pack frames, worst {r['worst']}, {r['over']} "
                     f"over 10, {f.hides} with a Kilnback hidden; hidden runs: frames "
                     f"{f.max_run}, builds {b.max_run}; split {f.split + b.split}, hero "
                     f"hidden {r['hero_hidden']}; control (pass off): worst {c['worst']}, "
                     f"{c['over']} over 10")
        if c["worst"] <= 10:
            fails.append(f"{tag} control: worst line {c['worst']} with the pass off; the "
                         "pinned pack no longer crowds a line")
        if r["pack_frames"] < FIGHT_FRAMES * 9 // 10:
            fails.append(f"{tag}: only {r['pack_frames']} of {FIGHT_FRAMES} frames in the "
                         "pack phase with five Kilnbacks")
        if f.hides < FIGHT_MIN_HIDES:
            fails.append(f"{tag}: a Kilnback was hidden on only {f.hides} frames "
                         f"(< {FIGHT_MIN_HIDES}): the pack tier is not running")
        if r["over"]:
            fails.append(f"{tag}: {r['over']} frames over 10 OBJs on a line "
                         f"(worst {r['worst']})")
        if r["hero_hidden"]:
            fails.append(f"{tag}: the hero was hidden on {r['hero_hidden']} frames")
        if f.split or b.split:
            fails.append(f"{tag}: part of a Kilnback was hidden ({f.split} frames, "
                         f"{b.split} builds)")
        if not all(f.shown):
            fails.append(f"{tag}: a Kilnback was never shown")
        # The run bound only without shots (the sweep's case: one body over).
        # Shots go back before the pack, so with k of the five bodies over
        # some body stays hidden about k / (5 - k) builds (the scenes pin
        # k = 1..3); the pinned pack's own shots on its row reach k = 4.
        if not shots and any(m > MAX_RUN for m in f.max_run):
            fails.append(f"{tag}: a Kilnback stayed hidden {max(f.max_run)} frames in a "
                         f"row (> {MAX_RUN})")
    return fails, "\n  ".join(notes)


def main() -> int:
    fails, notes = [], []
    for arm in (scenes_arm, fight_arm):
        f, n = arm()
        fails += f
        notes.append(n)
    print("[oam-cap-pack]\n  " + "\n  ".join(notes))
    if fails:
        for f in fails:
            print(f"[oam-cap-pack] FAIL {f}")
        return 1
    print("[oam-cap-pack] PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
