#!/usr/bin/env python3
"""Headless QA sweep: play stage states and Boss Rushes, capture, flag oddities.

Each task loads a manifest stage state (make writes tmp/stage-states) or boots
a Boss Rush from the title, and lets the maintained pilot
(run_pyboy_checkpoints.controller_action) play for --frames. Along the way it
saves screenshots (every --shot-every frames, on every screen/room change and
on every flagged event), a contact sheet per task, and these detectors:

  hang          loop_frame_counter frozen 180 frames on a play screen
  pos_stall     hero within 4 px of where it stood 600 frames ago, inside a
                24 px box, same room, hostiles alive (catches 1-3 px shuttles);
                the window restarts during a major-item ceremony (#1146) and
                on any frame that deals real damage (a melee Colossus fight)
  no_progress   room unchanged 4000 frames with no damage dealt, not counting
                Colossus-fight frames
  in_wall       hero pose overlaps solid tiles 30 frames running
  enemy_in_wall hostile centre on a solid tile 120 frames running (a wide
                court: its hitbox centre on the world map, holding one pose)
  enemy_oob     hostile outside the room/world box
  oam_overflow  more than 10 OBJs on one scanline (hardware drops the rest)
  silence       audio exactly silent 300 frames running on a play screen
  seed_regen_blank  an lcd_blank run that started while only the --seeds
                rewrite had left the law-lock cache cold (a rebuild no run
                pays); kept out of blank_max
  lcd_blank     a play screen shows nothing for LCD_BLANK_FRAMES running: the
                LCD is off (LCDC bit 7) or the frame is one flat colour. Room
                builds blank briefly by design; a second is too long (CGB
                shows white while the LCD is off, #1029/#1040). summary.csv's
                blank_max is each task's longest run
  clip          audio samples pinned at full scale
  hp_over       hero HP above max
  unknown_tile  a room tile id the pilot's WALKABLE/solid tables do not know
  (pos_stall and no_progress end with "puzzle <kind> locked <0/1> sealed <0/1>")
  screen        every screen change (title, game over, ... are notable)
  room          every room change, "old->new" as (room, world_screen,
                world_mode): the room timeline, for comparing runs and seeds
  hand_grab     a Vault Hand closed on the hero (_vault_hand_holding rose)
  hand_carry    a finished grab queued the foyer carry (_pending_foyer_warp)

  uv run --with pyboy python scripts/qa_sweep.py --out tmp/qa \
      --heroes wolfkin --difficulty normal easy --stages 1-5 \
      --kinds entry court boss sanctuary riftwild --rush-seeds 2 --jobs 4

--seeds 0x1234ABCD 0x2 ... runs every state task once per run seed: after the
state loads, run_state.run_seed is rewritten, so the room on screen stays as
built and every later room and field follows that seed (#1031). Task names
gain a "-seed<hex>" suffix. Without --seeds, tasks keep the state's pinned
seed and their old names.

Every run also adds one task per --rime-seeds seed and difficulty that starts
beside Verdant's Rime chamber (the stage-state seed has none, #1035), and
one per --tone-seeds seed and difficulty inside Golden Temple's Tone Path
(#1013). Pass either flag bare to skip those tasks.

events.csv and summary.csv land in --out; per task, OUT/<task>/ holds the
PNGs, events.json and sheet.png. Read the sheets, not every frame.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

CHAMPIONS = ("wolfkin", "sauran", "corvin", "picsean", "vespine")
TITLE, CLASS_SELECT, ROOM, BOSS, DIALOG, GAMEOVER, VICTORY = 1, 2, 5, 7, 10, 11, 12
PLAY = (ROOM,)
# 71 is the bomb wall until it opens (#1880).
# 124 is BGT_SPAWN_LIVE (#1838). Only the dormant source (123) is walkable.
# 125 is BGT_ARROW_TRAP (render/tiles.h). 97-99 and 108-110 are the solid
# Riftwild terrain pieces (BGT_WILD_WATER/STONE/STUMP/HOLE/MOUNTAIN/REEDS):
# without them every Riftwild task flagged unknown_tile (85 of lane 2's
# Normal sweep events).
KNOWN_SOLID = {0, 2, 4, 5, 6, 8, 21, 22, 24, 25, 26, 27, 28, 29, 30, 32, 37, 38, 39,
               71, 97, 98, 99, 108, 109, 110, 124, 125}
# Bit 7 of a room_tilemap cell is procgen's temporary reachability mark
# (mark_spawn_reachable). It stays set for the frames a room build takes and
# the cart's collision masks it (room_collision.c), so the detectors do too:
# otherwise floor 19 reads as tile 147 mid-build (#891).


# WAYGEAR_TILE_PASSABLE (game/waygear.h), shared with the pilot
# (run_pyboy_checkpoints.passable_gates). The detector reads the gates the
# hero playing may cross as floor (#892).
PLAYER_WAYGEAR = 44  # player.waygear_owned: bit 0 Glove, 1 Raft, 2 Hook

# Pits (BGT_PIT 5) and live magma (BGT_MAGMA_GLOW 4, BGT_MAGMA_MOLTEN 6) are
# hazards, not walls: the cart judges a fall or a burn by the feet tile
# alone, and the pilot's WALKABLE leaves them out only so it routes round
# them. A hero beside one with a box corner over its edge is free to move,
# so the in_wall test reads them as floor (#1440: all six in_wall events of
# a stage 3-8 sweep on main were a hero beside a pit).
OPEN_HAZARD = {4, 5, 6}


def hero_pose_open(pose_open, obs: dict, px: int, py: int, gates: set[int]) -> bool:
    """pose_open, with the gates this hero may cross read as floor, and spikes
    too: the cart walks them; only the pilot's own movement avoids them
    (HAZARD_FLOOR, #1062), so a hero knocked onto one is not in a wall.
    Pits and live magma likewise (OPEN_HAZARD, #1440). It judges the
    cart's collision without the pilot's keep-out overlays (the Kiln King's
    body, the Hydra coil, Hexa's limbs): a hero thrown into one stands on
    floor (#1595)."""
    if pose_open(obs, px, py, overlays=False):
        return True
    from run_pyboy_checkpoints import HAZARD_FLOOR
    passable = gates | HAZARD_FLOOR | OPEN_HAZARD
    floor = lambda ts: [1 if (t & 0x7F) in passable else t for t in ts]
    return pose_open(dict(obs, tiles=floor(obs["tiles"]),
                          world_tiles=floor(obs.get("world_tiles", []))), px, py,
                     overlays=False)


NO_PROGRESS_FRAMES = 4000


def no_progress_count(count: int, giant: bool, hurt: bool = False) -> int:
    """The room's no_progress count after this frame (``count`` includes it).

    #980: a Colossus fight is not loitering. Counting its frames flagged
    every arena whose fight ran past 4000 frames a few frames after the kill
    (stage 1, 2 and 4 sanctuary states), and the boss's drops on the floor
    read as a hero idling over uncollected pickups. While a giant is alive
    the count holds at 0, so it measures only the time after the fight.

    #1037: nor is a long fight that is still landing hits. Ten Fold Stars
    (hit only while contracted) took Easy Sauran 3,400 frames in a stage-3
    court, killed one by one; the room was flagged no_progress at 4000
    frames, mid-exit, and read as "a cleared court never exited". ``hurt``
    (progress_step: a hostile reached a new low or died) restarts the
    count, so it measures time since the last damage that stuck.
    """
    return 0 if giant or hurt else count


PROGRESS_SETTLE = 2  # frames a body's HP reads before it sets its low


def progress_step(hp_low: dict, live: list, new_room: bool) -> bool:
    """True when this frame dealt real damage: a hostile fell below the
    lowest HP it has shown in this room, or one is gone (a kill). A body
    that regrows and is chipped back down to its old low is no progress, so
    a pilot trading hits with a regenerating enemy still counts as stalled.
    ``hp_low`` (slot -> [lowest HP, frames seen]) is the caller's per-room
    memory.

    A body's first PROGRESS_SETTLE frames only record its HP. The stage-7
    golem reads 50 on its first frame in room 162, before the Colossus init
    writes 230; taken as its low, nothing short of HP < 50 was progress, and
    Corvin's 230 -> 107 fight still read as a pos_stall (#1487, lane 4).
    """
    slots = {h.get("slot", i): h.get("hp", 0) for i, h in enumerate(live)}
    if new_room:
        hp_low.clear()
        hp_low.update({slot: [hp, 1] for slot, hp in slots.items()})
        return False
    hurt = any(slot not in slots for slot in hp_low)
    for slot, hp in slots.items():
        low, seen = hp_low.get(slot, [hp, 0])
        seen += 1
        if seen <= PROGRESS_SETTLE:
            low = hp
        elif hp < low:
            hurt, low = True, hp
        hp_low[slot] = [low, seen]
    for slot in [slot for slot in hp_low if slot not in slots]:
        del hp_low[slot]
    return hurt


ENEMY_WALL_FRAMES = 120


def enemy_wall_step(counts: dict, poses: dict, obs: dict, h: dict):
    """Count one frame of hostile ``h`` sitting in a wall; return the tile id
    on the frame its run reaches ENEMY_WALL_FRAMES, else None.

    #1059: a wide court (up to 31x31 tiles) is checked on its world map; the
    compact 20x17 view alone missed a Rift Ooze fragment frozen in a hedge
    for 6,500 frames. There the body's own hitbox centre counts (a 6x6
    fragment's sprite-box centre, +8, sat on open floor beside it), and the
    body must hold one pose: fliers cross hedges, and a Flutterbat perches
    over one, so flyers are exempt. A body asleep off camera holds still by
    design (entity_visibility.c): sleeping Bombers whose 13x13 box overlaps a
    hedge were flagged in the stage-2 Ember courts (#1063), so it is skipped.
    Compact rooms keep the old rule.

    #1097: ground walkers (ground_walker) are placed and moved by the hero's
    rule, so in a wide court they are judged by it: a 3/4-view pose whose
    feet are on floor while its top overlaps the law crystal row in front of
    it is legal, and the hitbox centre named it a wall.

    #1461: a hovering body (HOVERERS) over a hole (HOLE_TILES) is open.

    #1675: a latched Gloam Leech is pinned to the hero at (+4, +1), so beside
    a wall its centre is over the wall cell. It is skipped."""
    hx, hy = h["x"], h["y"]
    ww, wh = obs.get("world_width") or 160, obs.get("world_height") or 136
    tiles, tw, th = obs["tiles"], 20, 17
    cx, cy = (hx + 8) // 8, (hy + 8) // 8
    hb = h.get("hitbox") or 0
    wide = ww > 160 or wh > 136
    if wide:
        tw, th = ww // 8, wh // 8
        tiles = [t & 0x7F for t in obs.get("world_tiles") or []]
        if hb & 0x0F and hb >> 4:
            cx = (hx + (hb >> 4) // 2) // 8
            cy = (hy + (hb & 0x0F) // 2) // 8
    if (obs.get("world_mode") or len(tiles) != tw * th
            or not (0 <= cx < tw and 0 <= cy < th)):
        return None
    slot = h.get("slot", -1)
    # enemy_odd.c leap_tick stores the lifted sprite position during
    # phase 2. It can pause above a pillar for the whole window (#1880).
    if h.get("kind") == 45 and h.get("pattern") == 2:
        counts[slot] = 0
        return None
    if h.get("latched"):
        counts[slot] = 0        # #1675: a Gloam Leech riding the hero
        return None
    if wide and not h.get("on_screen", True):
        counts[slot] = 0        # #1063: asleep off camera, frozen by design
        return None
    t = tiles[cy * tw + cx]
    if wide and ground_walker(h.get("kind")):
        t = ground_pose_blocked(tiles, tw, th, hx, hy)
    held = poses.get(slot) == (hx, hy)
    poses[slot] = (hx, hy)
    flyer = h.get("kind") in WALL_FLYERS
    hover_hole = h.get("kind") in HOVERERS and t in HOLE_TILES
    from run_pyboy_checkpoints import WALKABLE   # run_task imports it lazily
    if t is not None and t not in WALKABLE and t != 3 and not hover_hole \
            and (not wide or (held and not flyer)):
        counts[slot] = counts.get(slot, 0) + 1
        return t if counts[slot] == ENEMY_WALL_FRAMES else None
    counts[slot] = 0
    return None


def ground_walker(kind) -> bool:
    """enemy_ai.c ground_navigation_enemy and procgen_spawn.c
    enemy_spawn_position_clear: Blue Crawler, Hornet, Skeleton, Gloam Leech,
    Rift Cantor, and every id from Facet Ram (33) on walk by the hero's rule."""
    return kind is not None and (kind in (0, 2, 3, 13, 32) or kind >= 33)


def ground_pose_blocked(tiles, tw, th, x, y):
    """room_player_position_clear, the 12 probes at x+2/8/13: the feet rows
    (y+8, y+15) must be walkable, the body rows (y, y+7) may not be a pillar
    or a block. Returns the first offending tile, else None. Off the map
    counts as wall (BGT_WALL), as the C refuses it."""
    from run_pyboy_checkpoints import FULL_BODY_BLOCKERS, WALKABLE

    def at(px, py):
        tx, ty = px // 8, py // 8
        return tiles[ty * tw + tx] if 0 <= tx < tw and 0 <= ty < th else 2

    cols = (x + 2, x + 8, x + 13)
    for py in (y + 8, y + 15):
        for px in cols:
            t = at(px, py)
            if t not in WALKABLE and t != 3:
                return t
    for py in (y, y + 7):
        for px in cols:
            t = at(px, py)
            if t in FULL_BODY_BLOCKERS:
                return t
    return None


# content/src/ids.rs flyers: a Flutterbat rests in place, perched over a
# hedge in a wide court, so a held pose on a solid tile is not stuck there.
WALL_FLYERS = (2, 12)   # Hornet, Flutterbat
# Bodies that hover: the Flutterbat (12) and the Fold Star (11), both moved
# by enemy_try_step's non-ground branch. Over a hole they are not in a wall
# (#1461: a Fold Star drifting over a fading-floor hole in a stage-6 court
# held still on it 120 frames). A hole is BGT_VOID (0, a faded floor or
# chasm) or BGT_PIT (5). Over a wall, pillar or hedge they keep their old
# rule. The Hornet is not one: for all its "flyer" note it walks by the
# hero's rule (enemy_ai.c ground_navigation_enemy), and a ground walker over
# a pit is still flagged (#1415: a monster never walks onto one).
HOVERERS = (12, 11)
HOLE_TILES = (0, 5)


POS_STALL_FRAMES = 600
LCD_BLANK_FRAMES = 60


BOSSES_BEATEN_OFFSET = 11  # run_state.bosses_beaten


def seed_forced_regen(law_seed: int, law_tag: int, run_seed: int, bosses_beaten: int,
                      reseeded: bool) -> bool:
    """True when only qa_sweep's --seeds rewrite left the law-lock cache cold.

    law_lock_cache_hit (law_lock_gen.c) keys the gate/altar graph on
    run_seed and on a tag of bosses_beaten + 1. A run never changes its seed
    mid-stage, but a reseeded task does: the next room that asks for the
    graph rebuilds it under the veil. On main 973686898 that put 58-88 black
    frames on the stage-8 court state's first crossing (room 168) for every
    hero and seed, against 27 with the state's own seed. A stale tag is a
    real stage change, which pays the rebuild in play too (Riftwild ->
    dungeon entries, #1071), so that case still counts.
    """
    return reseeded and law_seed != run_seed and law_tag == ((bosses_beaten + 1) & 0xFF)


def lcd_blank(mem, screen) -> bool:
    """True when the hero sees nothing: LCD off or one flat colour."""
    if not mem[0xFF40] & 0x80:
        return True
    arr = screen.ndarray
    return bool((arr == arr[0, 0]).all())
POS_STALL_NET = 4    # px between the window's first and last pose
POS_STALL_BOX = 24   # px; a wider loop is a route, not a stall


def pos_stall_step(trail: list, frame: int, pose: tuple[int, int]) -> bool:
    """Feed one frame's pose; True when the pose has stalled (#1027).

    The old detector needed 600 frames of one exact pose, so a pilot
    shuttling 1-3 px (stage-5 room 87, seed 0x5EED1234: 2,000+ frames between
    x 175 and 178) never tripped it. A stall is now a POS_STALL_FRAMES window
    whose last pose is within POS_STALL_NET px of its first and which stays
    inside a POS_STALL_BOX px box. ``trail`` is the caller's (frame, x, y)
    list; it is cleared on a hit so each stall is reported once per window.
    """
    trail.append((frame, *pose))
    while frame - trail[0][0] > POS_STALL_FRAMES:
        trail.pop(0)
    if frame - trail[0][0] < POS_STALL_FRAMES:
        return False
    xs, ys = [p[1] for p in trail], [p[2] for p in trail]
    net = abs(trail[0][1] - pose[0]) + abs(trail[0][2] - pose[1])
    if net > POS_STALL_NET or max(xs) - min(xs) > POS_STALL_BOX \
            or max(ys) - min(ys) > POS_STALL_BOX:
        return False
    trail.clear()
    return True


def pos_stall_hold(trail: list, held: bool) -> bool:
    """Restart the pos_stall window while the cart holds the hero (#1146).

    The major-item ceremony (room.c room_major_reward_pending, 120 frames)
    freezes every actor and input, then a dialog and the room reload follow:
    about 175 frames the pilot cannot move. After a Riftwild Warden fight on
    one spot of screen 3 (stage-4 sanctuary, Picsean, seed C0FFEE01) those
    frames carried the window to 600 and flagged a pos_stall. ``held`` is
    that flag; while it is set the window is cleared, as on a room change.
    Returns ``held``.
    """
    if held:
        trail.clear()
    return held


def pos_stall_progress(trail: list, hurt: bool) -> bool:
    """Restart the pos_stall window when this frame dealt real damage.

    A melee hero holds its lane beside a Colossus for the whole fight: the
    stage-7 golem pinned Wolfkin's pose inside the 24 px box for 600+
    frames while its HP fell, a pos_stall on every seed (lane 5's QA soak of
    973686898), though the fight went on to the kill. ``hurt`` is
    progress_step's verdict (a hostile reached a new low or died), the same
    rule that restarts no_progress (#1037). Returns ``hurt``.
    """
    if hurt:
        trail.clear()
    return hurt


PUZZLE_NAMES = {0: "none", 1: "push", 2: "rune", 3: "phase-switch", 4: "phase-gate",
                5: "sun", 6: "prism", 7: "pocket"}  # game/puzzle.h


def stall_context(puzzle_kind: int, locked: int, sealed: int) -> str:
    """The room state a stall event carries (#1064).

    A locked Trial puzzle room (Prism Toggle above all) keeps its doors shut
    while the pilot, which solves none of them, waits: ~42 of 57 no_progress
    in lane3's seeded stage 1-3 sweep (#1061). Saying so in the event splits
    pilot puzzle gaps from real stalls without an emulator replay.
    """
    name = PUZZLE_NAMES.get(puzzle_kind, str(puzzle_kind))
    return f"puzzle {name} locked {int(bool(locked))} sealed {int(bool(sealed))}"


RUN_SEED_OFFSET = 2  # run_state.run_seed, a u32 after biome_id and room_counter
# Detectors that record what happened rather than flag an oddity. The summary
# and the progress line leave them out, as they always left out "screen".
TIMELINE_KINDS = {"screen", "room"}


def parse_seed(text: str) -> int:
    """A run seed from the command line: hex with or without 0x, as u32."""
    value = int(text, 16)
    if not 0 <= value <= 0xFFFFFFFF:
        raise argparse.ArgumentTypeError(f"run seed {text} is not a u32")
    return value


def seed_run(mem, run_state: int, seed: int) -> None:
    """Rewrite run_state.run_seed (little-endian u32) in WRAM."""
    for i in range(4):
        mem[run_state + RUN_SEED_OFFSET + i] = (seed >> (8 * i)) & 0xFF


def room_key(obs: dict) -> tuple:
    """The room a frame is in, for the room timeline and the per-room
    detectors: (room, world_screen, world_mode), plus the street in a
    village. A village's nine streets share one room counter, so without
    the street no_progress counted a whole walk through the village as one
    room's loitering (#1597: Wolfkin crossing streets for 4,900 frames)."""
    key = (obs["room"], obs["world_screen"], obs["world_mode"])
    town = obs.get("town_screen")
    return key if town is None else key + (town,)


def room_event_detail(last_room, key) -> str | None:
    """The room event's detail when the room key changed, else None."""
    if last_room is None or key == last_room:
        return None
    return f"{last_room}->{key}"


def parse_stages(spec: str) -> list[int]:
    out: list[int] = []
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-")
            out.extend(range(int(a), int(b) + 1))
        elif part:
            out.append(int(part))
    return out


def scanline_max(mem) -> int:
    tall = 16 if mem[0xFF40] & 0x04 else 8
    rows = [0] * 144
    for i in range(40):
        y, x = mem[0xFE00 + i * 4], mem[0xFE00 + i * 4 + 1]
        if y == 0 or y >= 160 or x == 0 or x >= 168:
            continue
        top = y - 16
        for ly in range(max(0, top), min(144, top + tall)):
            rows[ly] += 1
    return max(rows)


# Verdant Hollow's Rime chamber is absent on the stage-state seed 0x51A6D00D
# (an ambient Law altar owns its cell, #1035), so no stage-state task ever
# meets it. Each --rime-seeds task instead starts beside the chamber on a
# seed known to have one. 0xCAFE1234 is test_rime_room's CI seed.
RIME_SEEDS = ("0xCAFE1234", "0x0BADF00D")
RIME_STAGE = 1  # bosses_beaten
# Golden Temple's Tone Path (#1013), an optional pocket, is likewise met only
# on a seed whose scan picks it; --tone-seeds tasks start inside it. A seed
# with no candidate cell (about one in 200) has no Tone Path. 0xCAFE1234 is
# test_tone_room's CI seed.
TONE_SEEDS = ("0xCAFE1234",)
TONE_STAGE = 6  # bosses_beaten
POCKET_LIVE_TONE = 7  # rime_live while the Tone Path is up


def pocket_cell(kind: str, seed: int) -> tuple[int, int]:
    """(stage, cell) of a rime or tone task's pocket, as the cart picks it."""
    from quintra_topology import crux_cell_candidates, rime_cell_candidates
    if kind == "tone":
        cands = crux_cell_candidates(seed, TONE_STAGE)
        assert cands, f"seed {seed:08X} has no Tone Path cell"
        return TONE_STAGE, cands[0]
    return RIME_STAGE, rime_cell_candidates(seed, RIME_STAGE)[0]


def rime_start(task: dict, out: Path) -> Path:
    """Build a seeded Rime-chamber (or Tone Path) start and save it as a state file."""
    import test_stage_archetypes as tsa
    seed = task["seed"]
    stage, cell = pocket_cell(task["kind"], seed)
    pb = tsa.generated_room(stage, seed, local_room=cell, keep_running=True,
                            difficulty=task["difficulty"])
    real = pb.memory[tsa.addr("_rime_cell")]
    assert real == cell, f"seed {seed:08X} has no {task['kind']} pocket (cell {real})"
    if task["kind"] == "tone":
        live = pb.memory[tsa.addr("_rime_live")]
        assert live == POCKET_LIVE_TONE, f"seed {seed:08X}: rime_live {live}, not the Tone Path"
    path = out / "start.state"
    with open(path, "wb") as f:
        pb.save_state(f)
    pb.stop(save=False)
    return path


# #1610: events --stop-on may end a task on. The stall detectors only
# reported: a task idle beside one body ran on to its frame cap (~5,000
# frames in Void room 191), and its 6 pos_stall + 1 no_progress read as a
# slow fight. Opt-in; a soak that wants the full picture leaves it off.
STOP_KINDS = ("no_progress", "pos_stall", "in_wall", "hang")


def stop_rule(task: dict):
    """The task's stop callback: an explicit ``stop`` callable, else one
    built from its ``stop_on`` kinds (a list, so a task still pickles into
    the process pool), else None."""
    if task.get("stop") is not None:
        return task["stop"]
    kinds = frozenset(task.get("stop_on") or ())
    if not kinds:
        return None
    return lambda e: e["kind"] in kinds


def run_task(task: dict) -> dict:
    from PIL import Image
    from pyboy import PyBoy
    from quintra_pyboy_env import QuintraPyBoyEnv
    from run_pyboy_checkpoints import (WALKABLE, controller_action, passable_gates,
                                       pose_open)

    out = Path(task["out"]) / task["name"]
    out.mkdir(parents=True, exist_ok=True)
    env = QuintraPyBoyEnv(Path(task["rom"]))
    # Same emulator, with sound, so the audio detectors have samples.
    env.pb.stop(save=False)
    env._ram_file = io.BytesIO(bytes(len(env._ram_file.getvalue())))
    env.pb = PyBoy(task["rom"], window="null", cgb=True, ram_file=env._ram_file,
                   sound_emulated=True)
    env._held = 0
    events: list[dict] = []
    shots: list[tuple[int, str]] = []
    pb, mem = env.pb, env.pb.memory
    tiles_seen: set[int] = set()

    def shot(frame, tag):
        p = out / f"f{frame:05d}-{tag}.png"
        pb.screen.image.convert("RGB").save(p)
        shots.append((frame, tag))

    stop = stop_rule(task)          # optional: event dict -> True ends the run
    halted = []

    def event(frame, kind, detail="", snap=True):
        events.append(dict(task=task["name"], frame=frame, kind=kind, detail=str(detail)))
        if stop is not None and stop(events[-1]):
            halted.append(events[-1])
        if snap:
            shot(frame, kind)

    try:
        if task["kind"] == "rush":
            for _ in range(3000):
                pb.tick()
                if mem[env.addrs["_loop_current_screen"]] == TITLE:
                    break
            pb.tick(30)
            lfc = env.addrs["_loop_frame_counter"]
            pb.button_press("b")
            for _ in range(4):
                mem[lfc], mem[lfc + 1] = task["seed"] & 0xFF, (task["seed"] >> 8) & 0xFF
                pb.tick()
            pb.button_release("b")
        elif task["kind"] in ("rime", "tone"):
            # Built just now from this ROM: no manifest to pin it against.
            env.load_state(rime_start(task, out), require_manifest=False)
        else:
            env.load_state(task["state"])
            # A caller can start the sweep a few frames late: the pilot is
            # frame-driven, so a repro can check more than one phase (#1121).
            for _ in range(task.get("phase_ticks", 0)):
                pb.tick()
            if task.get("run_seed") is not None:
                seed_run(mem, env.addrs["_run_state"], task["run_seed"])
        frame = 0
        last_counter = None
        frozen = room_still = wall = 0
        stall_trail: list = []
        enemy_wall: dict[int, int] = {}
        enemy_wall_pose: dict[int, tuple] = {}
        last_room = last_screen = None
        hp_low: dict = {}
        silent = 0
        clip = 0
        flagged: set[str] = set()
        osc_max = osc_frames = 0
        blank = blank_max = 0
        noi = Path(task["rom"]).with_suffix(".noi").read_text()

        def sym(name):
            import re
            found = re.search(rf"DEF {re.escape(name)} 0x([0-9A-Fa-f]+)", noi)
            return int(found.group(1), 16) if found else None
        hold_at = sym("_vault_hand_holding")
        ctx_at = [sym(n) for n in ("_room_puzzle_kind", "_room_puzzle_locked",
                                   "_room_combat_sealed")]

        def context() -> str:
            return stall_context(*(mem[a] if a is not None else 0 for a in ctx_at))
        warp_at = sym("_pending_foyer_warp")
        reward_at = sym("_room_major_reward_pending")
        law_at, tag_at = sym("_law_lock_seed"), sym("_law_lock_tag")
        regen_run = False

        def u32(addr):
            return mem[addr] | mem[addr + 1] << 8 | mem[addr + 2] << 16 | mem[addr + 3] << 24
        was_holding = was_warp = 0
        while frame < task["frames"] and not halted:
            scr = mem[env.addrs["_loop_current_screen"]]
            if scr != last_screen:
                event(frame, "screen", f"{last_screen}->{scr}")
                last_screen = scr
                if scr in (GAMEOVER, VICTORY, TITLE) and frame > 0:
                    pb.tick(90)
                    shot(frame + 90, f"screen{scr}")
                    if scr != VICTORY:
                        break
            if scr == ROOM:
                obs = env.observe()
                action = controller_action(obs, frame)
                env._set_action(action)
                if obs["tiles"]:
                    obs["tiles"] = [t & 0x7F for t in obs["tiles"]]
                key = room_key(obs)
                moved = room_event_detail(last_room, key)
                if moved is not None:
                    event(frame, "room", moved)  # same f*-room.png as before
                    room_still = 0
                    stall_trail.clear()
                last_room = key
                room_still += 1
                pose = (obs["x"], obs["y"])
                live = [h for h in obs["hostiles"]]
                held = reward_at is not None and bool(mem[reward_at])
                hurt = progress_step(hp_low, live, moved is not None)
                if (not pos_stall_hold(stall_trail, held)
                        and not pos_stall_progress(stall_trail, hurt)
                        and pos_stall_step(stall_trail, frame, pose) and live):
                    event(frame, "pos_stall",
                          f"pose {pose} room {key} hostiles {len(live)} {context()}")
                giant = any(h.get("giant") for h in live)
                room_still = no_progress_count(room_still, giant, hurt)
                if room_still == NO_PROGRESS_FRAMES:
                    event(frame, "no_progress", f"room {key} {context()}")
                gates = passable_gates(obs["class_id"],
                                       mem[env.addrs["_player"] + PLAYER_WAYGEAR])
                if not hero_pose_open(pose_open, obs, *pose, gates):
                    wall += 1
                    if wall == 30:
                        event(frame, "in_wall", f"pose {pose} room {key}")
                else:
                    wall = 0
                ww, wh = obs["world_width"] or 160, obs["world_height"] or 136
                for h in live:
                    hx, hy = h["x"], h["y"]
                    if h.get("giant"):
                        continue
                    if hx < -16 or hy < -16 or hx > ww + 8 or hy > wh + 8:
                        tag = f"oob{h.get('kind')}"
                        if tag not in flagged:
                            flagged.add(tag)
                            event(frame, "enemy_oob", f"kind {h.get('kind')} at {(hx, hy)} world {ww}x{wh}")
                    t = enemy_wall_step(enemy_wall, enemy_wall_pose, obs, h)
                    if t is not None:
                        event(frame, "enemy_in_wall",
                              f"kind {h.get('kind')} at {(hx, hy)} tile {t} room {key}")
                if not obs["world_mode"]:
                    tiles_seen.update(obs["tiles"])
                if obs["hp"] > obs["hp_max"]:
                    event(frame, "hp_over", f"{obs['hp']}/{obs['hp_max']}")
                counter = obs["loop_counter"]
                frozen = frozen + 1 if counter == last_counter else 0
                last_counter = counter
                if frozen == 180:
                    event(frame, "hang", f"loop counter {counter} room {key}")
            else:
                env._set_action(0)
                if scr == DIALOG and frame % 16 < 4:
                    env._set_action(0x10)
                if scr == BOSS and task["kind"] == "rush" and frame % 40 == 0:
                    # #1915: on NEXT ? ? ? (page 3) B stops at Hexa, unless --rush-solmar.
                    env._set_action(0x20 if mem[3, 0xA000] == 3 and not task.get("solmar") else 0x10)
                if scr == TITLE and task["kind"] != "rush":
                    break
            pb.tick()
            frame += 1
            if hold_at is not None:
                holding = mem[hold_at]
                if holding and not was_holding:
                    event(frame, "hand_grab", f"room {last_room}", snap=False)
                was_holding = holding
            if warp_at is not None:
                warp = mem[warp_at]
                if warp and not was_warp:
                    event(frame, "hand_carry", f"room {last_room}", snap=True)
                was_warp = warp
            sm = scanline_max(mem)
            osc_max = max(osc_max, sm)
            if sm > 10:
                osc_frames += 1
                if "oam" not in flagged:
                    flagged.add("oam")
                    event(frame, "oam_overflow", f"{sm} OBJs on one line")
            if scr in PLAY and lcd_blank(mem, pb.screen):
                if blank == 0:
                    regen_run = law_at is not None and tag_at is not None and seed_forced_regen(
                        u32(law_at), mem[tag_at], u32(env.addrs["_run_state"] + RUN_SEED_OFFSET),
                        mem[env.addrs["_run_state"] + BOSSES_BEATEN_OFFSET],
                        task.get("run_seed") is not None)
                blank += 1
                if not regen_run:
                    blank_max = max(blank_max, blank)
                if blank == LCD_BLANK_FRAMES:
                    event(frame, "seed_regen_blank" if regen_run else "lcd_blank",
                          f"{blank} blank frames room {last_room}")
            else:
                blank = 0
            snd = pb.sound.ndarray
            if scr in PLAY:
                if snd.size and not snd.any():
                    silent += 1
                    if silent == 300:
                        event(frame, "silence", "300 frames of exact silence")
                else:
                    silent = 0
                if snd.size:
                    peak = int(abs(snd).max())
                    if peak >= 127 and snd.dtype.itemsize == 1 or peak >= 32767:
                        clip += 1
            if frame % task["shot_every"] == 0:
                shot(frame, "t")
            if mem[env.addrs["_player"] + 2] == 0 and scr == ROOM:
                event(frame, "death", "", snap=True)
                pb.tick(120)
                shot(frame + 120, "after-death")
                break
        if halted:
            # #1610: say so, or a stopped task reads as one that ran clean.
            cause = halted[0]
            stop = None
            event(cause["frame"], "stopped", f"on {cause['kind']} ({cause['detail']})", snap=False)
        unknown = sorted(t for t in tiles_seen if t not in WALKABLE and t not in KNOWN_SOLID)
        if unknown:
            event(frame, "unknown_tile", " ".join(map(str, unknown)), snap=False)
        if clip:
            event(frame, "clip", f"{clip} frames with a full-scale sample", snap=False)
        # Contact sheet: up to 40 frames, 8 across.
        pics = sorted(out.glob("f*.png"))
        pick = pics if len(pics) <= 40 else [pics[i * len(pics) // 40] for i in range(40)]
        if pick:
            cols = 8
            rows = (len(pick) + cols - 1) // cols
            sheet = Image.new("RGB", (cols * 162, rows * 146), (40, 40, 40))
            for i, p in enumerate(pick):
                sheet.paste(Image.open(p), ((i % cols) * 162 + 1, (i // cols) * 146 + 1))
            sheet.save(out / "sheet.png")
        (out / "events.json").write_text(json.dumps(events, indent=1))
        return dict(task=task["name"], frames=frame, events=events, oam_max=osc_max,
                    oam_frames=osc_frames, blank_max=blank_max, shots=len(shots))
    finally:
        env.close()


def state_tasks(args) -> list[dict]:
    """One task per (difficulty, hero, stage, kind) state, times each --seeds seed."""
    tasks = []
    for diff in args.difficulty:
        suf = "-easy" if diff == "easy" else ""
        for hero in args.heroes:
            for st in parse_stages(args.stages):
                for kind in args.kinds:
                    if kind == "riftwild":
                        name = f"quintra-riftwild-after-stage-{st:02d}-{hero}{suf}.pyboy"
                    elif kind == "village":
                        name = f"quintra-village-after-stage-{st:02d}-{hero}{suf}.pyboy"
                    else:
                        name = f"quintra-stage-{st:02d}-{kind}-{hero}{suf}.pyboy"
                    state = args.state_dir / name
                    if not state.exists():
                        print(f"[qa] missing {state.name}", flush=True)
                        continue
                    base = f"{diff}-{hero}-s{st}-{kind}"
                    for seed in args.seeds or [None]:
                        tasks.append(dict(
                            rom=str(args.rom), state=str(state), kind=kind,
                            name=base if seed is None else f"{base}-seed{seed:08x}",
                            run_seed=seed,
                            frames=args.boss_frames if kind == "boss" else args.frames,
                            shot_every=args.shot_every, out=str(args.out)))
    return tasks


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rom", type=Path, default=ROOT / "rom/working/quintra.gbc")
    ap.add_argument("--state-dir", type=Path, default=ROOT / "tmp/stage-states")
    ap.add_argument("--heroes", nargs="+", default=list(CHAMPIONS), choices=CHAMPIONS)
    ap.add_argument("--difficulty", nargs="+", default=["normal", "easy"])
    ap.add_argument("--stages", default="1-5")
    ap.add_argument("--kinds", nargs="+", default=["entry", "court", "boss", "sanctuary", "riftwild"])
    ap.add_argument("--frames", type=int, default=7200)
    ap.add_argument("--boss-frames", type=int, default=10800)
    ap.add_argument("--seeds", nargs="+", type=parse_seed, default=[],
                    help="run each state task once per run seed (hex u32)")
    ap.add_argument("--rush-seeds", type=int, default=0)
    ap.add_argument("--rime-seeds", nargs="*", default=list(RIME_SEEDS),
                    help="Rime-chamber seeds, one task per seed and difficulty "
                         "(pass the flag bare to skip them)")
    ap.add_argument("--tone-seeds", nargs="*", default=list(TONE_SEEDS),
                    help="Tone Path seeds (Golden Temple), one task per seed and "
                         "difficulty (pass the flag bare to skip them)")
    ap.add_argument("--rush-frames", type=int, default=60000)
    ap.add_argument("--rush-solmar", action="store_true",
                    help="#1915: go in on NEXT ? ? ? (Solmar unlocked); default stops at Hexa")
    ap.add_argument("--shot-every", type=int, default=300)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--out", type=Path, default=ROOT / "tmp/qa")
    ap.add_argument("--stop-on", nargs="+", default=[], choices=STOP_KINDS,
                    help="end a task at the first of these events, logging a 'stopped' "
                         "event (#1610); by default every task runs to its frame cap")
    args = ap.parse_args()
    tasks = state_tasks(args)
    for diff in args.difficulty:
        for seed in args.rime_seeds:
            seed = int(seed, 0)
            tasks.append(dict(rom=str(args.rom), kind="rime", seed=seed, difficulty=diff,
                              name=f"{diff}-rime-{seed:08X}", frames=args.frames,
                              shot_every=args.shot_every, out=str(args.out)))
        for seed in args.tone_seeds:
            seed = int(seed, 0)
            tasks.append(dict(rom=str(args.rom), kind="tone", seed=seed, difficulty=diff,
                              name=f"{diff}-tone-{seed:08X}", frames=args.frames,
                              shot_every=args.shot_every, out=str(args.out)))
    for i in range(args.rush_seeds):
        seed = 1 + i * 7919
        tasks.append(dict(rom=str(args.rom), kind="rush", seed=seed, name=f"rush-{seed}",
                          frames=args.rush_frames, shot_every=args.shot_every * 2,
                          out=str(args.out), solmar=args.rush_solmar))
    for t in tasks:
        t["stop_on"] = list(args.stop_on)
    args.out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    results = []
    with ProcessPoolExecutor(args.jobs) as pool, \
            open(args.out / "events.csv", "w", newline="") as fe:
        we = csv.DictWriter(fe, fieldnames=["task", "frame", "kind", "detail"])
        we.writeheader()
        futs = {pool.submit(run_task, t): t for t in tasks}
        for n, f in enumerate(as_completed(futs), 1):
            try:
                r = f.result()
            except Exception as exc:
                print(f"[qa] {futs[f]['name']} failed: {exc!r}", flush=True)
                we.writerow(dict(task=futs[f]["name"], frame=-1, kind="task_error", detail=repr(exc)))
                continue
            results.append(r)
            for e in r["events"]:
                we.writerow(e)
            fe.flush()
            kinds = sorted({e["kind"] for e in r["events"]} - TIMELINE_KINDS)
            print(f"[qa] {n}/{len(tasks)} {r['task']} {r['frames']}f oam_max {r['oam_max']} "
                  f"{' '.join(kinds)} ({time.time() - t0:.0f}s)", flush=True)
    with open(args.out / "summary.csv", "w", newline="") as fs:
        w = csv.DictWriter(fs, fieldnames=["task", "frames", "oam_max", "oam_frames", "blank_max",
                                                "shots", "events"])
        w.writeheader()
        for r in sorted(results, key=lambda r: r["task"]):
            w.writerow(dict(task=r["task"], frames=r["frames"], oam_max=r["oam_max"],
                            oam_frames=r["oam_frames"], blank_max=r["blank_max"],
                            shots=r["shots"],
                            events=" ".join(sorted({e["kind"] for e in r["events"]} - TIMELINE_KINDS))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
