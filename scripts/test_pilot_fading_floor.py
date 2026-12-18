#!/usr/bin/env python3
"""#1227: the pilot keeps off Stage 6's fading-floor warning plates.

Stage 6's fading floor (STAGE_EVENT_FADING_FLOOR, stage_event_hazards.c)
turns its eight panels into gold BGT_SWITCH warning plates, holds them 60
frames (80 with the Gloam Lamp), then drops each to BGT_VOID; a hero whose
feet centre is on a panel falls, from any HP. Tile 33 is in the pilot's
WALKABLE (it is also the puzzle pressure plate), so lane1's QA sweep (main
acf64d43) saw the pilot walk onto plates during the warning and fall from
16 HP twice:

  normal-picsean-s6-court   room 116, frame 501, panel (4, 10)
  normal-vespine-s6-entry   room 124, frame 4497, panel (12, 10)

The pilot now reads a live plate as HAZARD_FLOOR (observation_grid) and
steps off one under its feet (fading_escape). Three arms:

  unit     a compact room with one live plate: observation_grid reads it as
           HAZARD_FLOOR, fading_escape takes the nearest safe edge, and with
           the event not live, the feet elsewhere or the panel plain floor
           nothing changes.
  fixture  the pilot's real observations before both falls, recorded on the
           sweep's ROM (scripts/pilot_fixtures/normal-*-s6-*.jsonl: one
           JSON line a beat, obs + the event phase, the beats before each
           death). Replayed through controller_action, no beat may move the
           feet centre onto a live plate (2 px lookahead), and on a plate the
           action must head for an edge whose neighbour is safe floor. The
           pilot as it was (fading_plate_cells/fading_escape stubbed) steps
           onto (12, 10) in both recordings.
  live     on this ROM, qa_sweep's pilot plays each task and, on the first
           beat a fading-floor room's plates appear (event phase 1), the
           hero is put with its feet centre on the sweep's fatal panel. It
           must see the drop (phase 4) and not die from the plant to
           FALL_WINDOW frames after the drop; the run stops there (#1485).
           A death later on the route is not the panel's: on #1454's merge
           the entry task died ~2,300 frames after a clean drop, at 2 HP.
           A start phase whose route never reaches the plates (main died to
           attrition in rooms 126/125 at phase_ticks 9 and 22) or leaves
           the room before the drop proves nothing either way, so the arm
           tries the next of START_PHASES and needs one proven run. The pilot acts per
           frame, so its route moves with the ROM's speed (#1166: a faster
           build took 126 -> 127 -> 128 -> 117, never 124), so the panel is
           the sweep's by index, in the first fading-floor room reached:
           stage_event_prepare_fading's layout, which only the room's width
           changes.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow --with numpy python scripts/test_pilot_fading_floor.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import run_pyboy_checkpoints as rp  # noqa: E402
from quintra_tmp import tmp_path  # noqa: E402

ROM = ROOT / "rom/working/quintra.gbc"
STATES = ROOT / "tmp/stage-states"
FIXTURES = ROOT / "scripts/pilot_fixtures"
# name, state file, kind, room, frames, the sweep's fatal panel, and that
# panel's column index in PANEL_COLS (room 116 is one screen wide, room 124
# wider: (12, 10) is the second column there). The entry task's budget
# covers a long route: the first fading floor came at frame ~3550 on one
# build, ~2540 (room 117) on a faster one, and ~9710 (room 124, by way of
# 130 and 129) on that build merged with #1116's Tidewell (#1166).
TASKS = (
    ("normal-picsean-s6-court", "quintra-stage-06-court-picsean.pyboy", "court",
     116, 420, (4, 10), 0),
    ("normal-vespine-s6-entry", "quintra-stage-06-entry-vespine.pyboy", "entry",
     124, 12000, (12, 10), 1),
)
PHASE_PLATES, PHASE_DROPPED = 1, 4          # tick_fading
# Frames after the drop in which a fall would land: the hero falls on the
# drop tick and qa_sweep sees the death on the next. Ninety is ample.
FALL_WINDOW = 90
# phase_ticks to try, in order, until one run reaches the plates and sees the
# drop (#1485). Over phases 0-23 the entry route failed to get there 2-3
# times in 24, so four tries leave about 1 in 10,000 unproven.
START_PHASES = (0, 1, 2, 3)


class PanelJudged(Exception):
    """Ends a sweep task once the panel window is over (the run is done)."""
# stage_event_prepare_fading: the panel columns, one room wide / wider.
PANEL_COLS = ((4, 7, 12, 15), (4, 12, 20, 27))
ROOM_VIEW_W_PX = 160
LOOKAHEAD = 2                               # px a beat, the hero's top speed
STEP = {rp.ACTION_UP: (0, -1), rp.ACTION_DOWN: (0, 1),
        rp.ACTION_LEFT: (-1, 0), rp.ACTION_RIGHT: (1, 0)}


def unit_arm() -> list[str]:
    fails = []
    tiles = [1] * (20 * 17)
    tiles[10 * 20 + 4] = rp.BGT_SWITCH                 # panel (4, 10), warning
    obs = {"tiles": tiles, "world_width": 160, "world_height": 136,
           "stage_event_kind": rp.STAGE_EVENT_FADING_FLOOR,
           "x": 4 * 8 - 8 + 3, "y": 10 * 8 - 12 + 2}   # feet centre (35, 82)
    grid, w, _h = rp.observation_grid(obs)
    if grid[10 * w + 4] not in rp.HAZARD_FLOOR:
        fails.append(f"unit: a live plate reads as tile {grid[10 * w + 4]}")
    walkable = rp.move_walkable(obs, set())
    esc = rp.fading_escape(obs, walkable)
    if esc != rp.ACTION_UP:                            # 3 px up beats 4, 5, 6
        fails.append(f"unit: escape {esc:#x}, not the nearest safe edge (up)")
    blocked = list(tiles)
    blocked[9 * 20 + 4] = 21                           # a pillar north
    esc = rp.fading_escape({**obs, "tiles": blocked}, walkable)
    if esc != rp.ACTION_LEFT:                          # then 4 px left
        fails.append(f"unit: escape {esc:#x} with a pillar north, not left")
    idle = {**obs, "stage_event_kind": 0}
    if rp.observation_grid(idle)[0][10 * 20 + 4] != rp.BGT_SWITCH:
        fails.append("unit: a pressure plate outside the event was remapped")
    if rp.fading_escape(idle, walkable):
        fails.append("unit: escape fired with no fading floor")
    if rp.fading_escape({**obs, "x": 9 * 8, "y": 9 * 8}, walkable):
        fails.append("unit: escape fired with the feet off the plate")
    beside = {**obs, "x": 5 * 8 - 8 + 1, "y": 10 * 8 - 12 + 2}   # feet (41, 82)
    if not rp.onto_fading_plate(beside, rp.ACTION_LEFT):
        fails.append("unit: a step left onto the live plate was not flagged")
    if rp.onto_fading_plate(beside, rp.ACTION_RIGHT):
        fails.append("unit: a step away from the plate was flagged")
    if rp.onto_fading_plate(obs, rp.ACTION_LEFT):
        fails.append("unit: feet already on the plate were held in place")
    floor = {**obs, "tiles": [1] * (20 * 17)}
    if rp.observation_grid(floor)[0][10 * 20 + 4] != 1:
        fails.append("unit: a panel showing plain floor was remapped")
    return fails


def fixture_arm() -> tuple[list[str], list[str]]:
    fails, notes = [], []
    for name, *_rest in TASKS:
        path = FIXTURES / f"{name}.jsonl"
        if not path.exists():
            fails.append(f"missing {path.relative_to(ROOT)}")
            continue
        rp.reset_pilot()
        onto, held, beats = [], [], 0
        for line in path.read_text().splitlines():
            row = json.loads(line)
            obs = row["obs"]
            action = rp.controller_action(obs, row["elapsed"])
            beats += 1
            tiles = obs["world_tiles"]
            width = max(rp.ROOM_W, obs["world_width"] // 8)
            live = {(x, y) for x, y in rp.fading_panel_cells(obs["world_width"])
                    if tiles[y * width + x] & 0x7F == rp.BGT_SWITCH}
            fx, fy = obs["x"] + 8, obs["y"] + 12
            here = (fx // 8, fy // 8)
            dx = sum(STEP[b][0] for b in STEP if action & b)
            dy = sum(STEP[b][1] for b in STEP if action & b)
            there = ((fx + dx * LOOKAHEAD) // 8, (fy + dy * LOOKAHEAD) // 8)
            if here not in live and there in live:
                onto.append(row["elapsed"])
            elif here in live:
                nxt = (here[0] + dx, here[1] + dy)
                tile = tiles[nxt[1] * width + nxt[0]] & 0x7F if (dx or dy) else None
                if tile is None or tile not in rp.WALKABLE or nxt in live:
                    held.append(row["elapsed"])
        notes.append(f"fixture {name}: {beats} beats, onto a plate {onto}, "
                     f"on a plate without heading off {held}")
        if onto:
            fails.append(f"fixture {name}: stepped onto a live plate at beats {onto}")
        if held:
            fails.append(f"fixture {name}: held on a live plate at beats {held}")
    return fails, notes


def live_run(name, state, kind, room, frames, panel, col, phase=0) -> dict:
    """One sweep task, `phase` frames late, with the hero put on `panel` as
    its room's plates appear. Stops FALL_WINDOW frames after the drop."""
    import qa_sweep
    import quintra_pyboy_env as env_mod

    noi = ROM.with_suffix(".noi").read_text()

    def sym(n):
        return int(re.search(rf"DEF {n} 0x([0-9A-Fa-f]+)", noi).group(1), 16)

    phase_a, pl = sym("_room_stage_event_phase"), sym("_player")
    width_a = sym("_room_world_width")
    seen = {"planted": None, "dropped": False, "room": None, "left": False,
            "after_drop": 0}
    orig = env_mod.QuintraPyBoyEnv.observe

    def observe(self, *a, **k):
        obs = orig(self, *a, **k)
        if seen["dropped"]:
            seen["after_drop"] += 1
            if seen["after_drop"] >= FALL_WINDOW:
                raise PanelJudged
            return obs
        if seen["room"] is not None and obs.get("room") != seen["room"]:
            seen["left"] = True        # walked out before the drop: unproven
            raise PanelJudged
        if obs.get("stage_event_kind") != rp.STAGE_EVENT_FADING_FLOOR \
                or obs.get("screen") != rp.SCREEN_ROOM:
            return obs
        mem = self.pb.memory
        phase_now = mem[phase_a]
        if seen["planted"] is None and phase_now == PHASE_PLATES:
            tx = (panel[0] if obs.get("room") == room
                  else PANEL_COLS[mem[width_a] > ROOM_VIEW_W_PX][col])
            x, y = tx * 8 + 4 - 8, panel[1] * 8 + 4 - 12   # feet mid-panel
            seen["room"] = obs.get("room")
            seen["panel"] = (tx, panel[1])
            mem[pl + 9], mem[pl + 10] = x & 0xFF, x >> 8
            mem[pl + 11], mem[pl + 12] = y & 0xFF, y >> 8
            seen["planted"] = (x, y)
            obs = orig(self, *a, **k)
        elif seen["planted"] is not None and phase_now == PHASE_DROPPED:
            seen["dropped"] = True
        return obs

    env_mod.QuintraPyBoyEnv.observe = observe
    try:
        task = dict(rom=str(ROM), state=str(STATES / state), kind=kind,
                    name=f"{name}-p{panel[0]}-{panel[1]}-t{phase}", run_seed=None,
                    frames=frames, shot_every=10 ** 9, phase_ticks=phase,
                    out=str(tmp_path("pilot-fading-floor")))
        try:
            r = qa_sweep.run_task(task)
            seen["deaths"] = [e["frame"] for e in r["events"] if e["kind"] == "death"]
        except PanelJudged:
            seen["deaths"] = []        # stopped alive at the end of the window
    finally:
        env_mod.QuintraPyBoyEnv.observe = orig
    # A death before the window closed is the panel's: the plant, the
    # warning, the drop or the fall. One after it cannot happen (the run
    # stops), and one before the plant is the route's.
    if seen["planted"] is None:
        seen["verdict"] = "unreached"
    elif seen["deaths"]:
        seen["verdict"] = "fell"
    elif seen["dropped"]:
        seen["verdict"] = "proven"
    else:
        seen["verdict"] = "left" if seen["left"] else "no drop"
    return seen


def live_arm() -> tuple[list[str], list[str]]:
    fails, notes = [], []
    for name, state, kind, room, frames, panel, col in TASKS:
        if not (STATES / state).exists():
            fails.append(f"missing tmp/stage-states/{state}: run make")
            continue
        tried = []
        for phase in START_PHASES:
            seen = live_run(name, state, kind, room, frames, panel, col, phase)
            tried.append(f"t{phase} {seen['verdict']}")
            notes.append(f"live {name} t{phase} (sweep: room {room} panel {panel}): "
                         f"put in room {seen['room']} on {seen.get('panel')} at "
                         f"{seen['planted']}, drop seen {seen['dropped']}, "
                         f"deaths {seen['deaths']}: {seen['verdict']}")
            if seen["verdict"] in ("proven", "fell"):
                break
        if seen["verdict"] == "fell":
            fails.append(f"live {name}: died on the panel at {seen['deaths']}")
        elif seen["verdict"] != "proven":
            fails.append(f"live {name}: no start phase reached the drop ({', '.join(tried)}): "
                         "nothing proven")
    return fails, notes


def main() -> int:
    fails = unit_arm()
    for arm in (fixture_arm, live_arm):
        arm_fails, notes = arm()
        for n in notes:
            print(f"  {n}")
        fails += arm_fails
    for f in fails:
        print(f"  FAIL {f}")
    print(f"[pilot-fading-floor] {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
