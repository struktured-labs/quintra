#!/usr/bin/env python3
"""#1395, #1429: a Vault Hand foyer warp leaves every room hazard and stage event behind.

A Vault Hand's grab ends in room_apply_foyer_warp, which rebuilds the
stage's entry cell in place. That build skips stage_event_prepare_room
(trap_prepare_room, the floor hazards) and the end of
procgen_repair_enemy_spawns (the drift lanes), which is where every hazard
drops the last room's state. So whatever the Hand pulled the hero out of
used to keep ticking in the foyer: presses and shears drew into its
tilemap at their old cells, a pendulum held OAM 34..39, a swell, wheel or
thorn kept its beat.

The test enters real generated rooms (mostly the hazard tests' own
fixtures; a room usually holds several kinds), records which hazard kinds
are live there, then fires the warp the way the Hand does
(pending_foyer_warp with new_monsters_in_room set, on room_tick) and runs
the foyer for 30 frames to let its build finish, then 600 more with the
hero at 20 HP and no i-frames. Per room it asserts:
  * exactly one warp, landing in the stage's foyer (the topology mirror's
    entry cell), which is never a boss room (boss arenas share the trap
    bytes);
  * every hazard's live state is zero: the pit and wall-slot counts, the
    pendulum and pivot flags, the entity OAM ceiling (40), the sentry
    count, the magma/wheel/thorn count, the Rift Sink seal and the drift
    lanes' live bit;
  * no hazard tick or draw runs in the foyer (hooks on each);
  * the foyer's tilemap never changes once built (a stale press or shear
    would put_live into it), no pendulum sprite stays up, and the hero
    takes no damage.

The same warp skipped prepare_events, the only place that clears a stage
event (#1429): out of a roots room, breaking a foyer crystal on an old root
cell paid the surge; out of a fading-floor room, foyer void fell as a
fading panel. test_stage_events.py's four event rooms are rows here too,
and the event's kind, phase and remaining count must be 0 in the foyer.

Coverage, both ways: every src/game/trap_*.c module must be claimed in
MODULES (so a new hazard cannot land without a kind here and a line in
trap_reset_room), and every kind in the build must be live in at least one
room (so a fixture that loses its hazard to a later change is caught). A
kind not in the build (its symbol absent from the .noi) is skipped, so the
test also runs on a tree with only part of the stack.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_stage_archetypes import ROM, generated_room  # noqa: E402
from test_stage_events import EN, PL, addr, clear_entities, world_tile  # noqa: E402
from quintra_topology import STAGE_START, dungeon_entry_cell, dungeon_size  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
NOI = ROM.with_suffix(".noi").read_text()
SEED = 0xCAFE1234
RUN_FRAMES = 600

TRAP_KIND_MASK = 0xB0
KIND_WALL, KIND_PRESS, KIND_SHEARS = 0x00, 0x10, 0x20
KIND_PENDULUM, KIND_PIVOT, KIND_FAULT = 0x30, 0x80, 0x90
WHEEL_MARK, THORN_MARK = 0x80, 0x81
DRIFT_LIVE = 0x80
PEND_OAM, PEND_TILES = range(34, 40), range(30, 36)   # bank-1 OBJ tiles

RS = addr("_run_state")
RS_ROOM_COUNTER, RS_BOSSES = 1, 11
RQ = addr("_reach_queue")
TRAP = RQ + 642                      # trap_state_t (trap_hazards.h)
PIT_COUNT, WALL_COUNT, WALL_STATE = TRAP + 4, TRAP + 5, TRAP + 14


def has(sym):
    """A symbol in the .noi, or `src/...:TOKEN` for a static-only hazard."""
    if ":" in sym:
        path, token = sym.split(":")
        f = ROOT / path
        return f.exists() and token in f.read_text()
    return re.search(rf"DEF {sym} ", NOI) is not None


def opt_addr(sym):
    return addr(sym) if has(sym) else None


def banked(sym):
    v = int(re.search(rf"DEF {sym} 0x([0-9A-Fa-f]+)", NOI).group(1), 16)
    return v >> 16, v & 0xFFFF


PEND_LIVE = opt_addr("_trap_pend_live")
PIVOT_LIVE = opt_addr("_trap_pivot_live")
SENTRY_COUNT = opt_addr("_trap_sentry_count")
HOLES = opt_addr("_trap_holes")
SINK = opt_addr("_trap_sink")
OAM_TOP = opt_addr("_entity_oam_top")   # with the pendulum (#1375)
SHADOW_OAM = addr("_shadow_OAM")
IS_BOSS = addr("_procgen_current_room_is_boss")
MAGMA_COUNT = RQ + 667
DRIFT_STATE = RQ + 641
WARP, FRESH = addr("_pending_foyer_warp"), addr("_new_monsters_in_room")
SE_KIND = addr("_room_stage_event_kind")
SE_PHASE = addr("_room_stage_event_phase")
SE_REMAINING = addr("_room_stage_event_remaining")
EVENT_ROOTS, EVENT_FURNACE, EVENT_ARROWS, EVENT_FADING = 1, 2, 3, 4   # stage_event.h


def slot_kinds(pb):
    return [pb.memory[WALL_STATE + i] & TRAP_KIND_MASK
            for i in range(pb.memory[WALL_COUNT])]


def magma(pb):
    return pb.memory[MAGMA_COUNT] if has("_trap_magma_prepare") else 0


def holes(pb):
    """Pit fields' moving cells (#1379): trap_holes_t.count, after 3 x 4."""
    return pb.memory[HOLES + 12] if HOLES is not None else 0


def drift_live(pb):
    return has("_trap_drift_prepare") and bool(pb.memory[DRIFT_STATE] & DRIFT_LIVE)


# Presses and shears (#1384) are static functions: no .noi symbol.
PRESSES = "src/game/trap_hazards.h:TRAP_KIND_PRESS"

# Every hazard kind: the build probe that says it exists (a .noi symbol, or
# a source token for the static-only presses and shears) and how to see it
# live in a room.
KINDS = {
    "pits": ("_trap_prepare_room", lambda pb: pb.memory[PIT_COUNT] > 0),
    "wall spikes": ("_trap_prepare_room", lambda pb: KIND_WALL in slot_kinds(pb)),
    "presses": (PRESSES, lambda pb: KIND_PRESS in slot_kinds(pb)),
    "shears": (PRESSES, lambda pb: KIND_SHEARS in slot_kinds(pb)),
    "pendulum": ("_trap_pendulum_place", lambda pb: pb.memory[PEND_LIVE] != 0),
    "pivot": ("_trap_pivot_place", lambda pb: pb.memory[PIVOT_LIVE] != 0),
    "fault lines": ("_trap_fault_place", lambda pb: KIND_FAULT in slot_kinds(pb)),
    "magma": ("_trap_magma_prepare", lambda pb: 0 < magma(pb) < WHEEL_MARK),
    "spike wheels": ("_trap_wheel_prepare", lambda pb: magma(pb) == WHEEL_MARK),
    "thorns": ("_trap_thorn_prepare", lambda pb: magma(pb) == THORN_MARK),
    "sentry": ("_trap_sentry_tick", lambda pb: pb.memory[SENTRY_COUNT] > 0),
    "rift sink": ("_trap_sink_tick", lambda pb: pb.memory[SINK] != 0),
    "drift lanes": ("_trap_drift_prepare", drift_live),
    "pit fields": ("_trap_holes_place", lambda pb: holes(pb) > 0),
    # Stage events (#1429): not hazards, but the warp skipped their reset too.
    "roots event": ("_room_stage_event_kind", lambda pb: pb.memory[SE_KIND] == EVENT_ROOTS),
    "furnace event": ("_room_stage_event_kind", lambda pb: pb.memory[SE_KIND] == EVENT_FURNACE),
    "wall arrows event": ("_room_stage_event_kind", lambda pb: pb.memory[SE_KIND] == EVENT_ARROWS),
    "fading floor event": ("_room_stage_event_kind", lambda pb: pb.memory[SE_KIND] == EVENT_FADING),
}

# Real generated rooms (stage index, seed, local cell), mostly the hazard
# tests' own fixtures. A room usually holds several kinds; together they
# must hold every kind in the build live (the test fails on a gap, so a
# fixture that loses its hazard to a later change is caught).
ROOMS = [
    (4, SEED, 8),          # pits
    (4, SEED, 2),          # wall spikes
    (6, SEED, 13),         # presses, a sentry and drift lanes
    (6, SEED, 8),          # shears
    (4, SEED, 9),          # pendulum
    (8, 0x1378BEEF, 5),    # pivot (test_trap_pivot.py's ROOM_A)
    (6, SEED, 5),          # fault lines
    (2, 0x1374BEEF, 2),    # magma swells
    (3, SEED, 11),         # a spike wheel (Frost Vault: no pivot or fault)
    (4, SEED, 8),          # thorns (Toxic Mire)
    (2, SEED, 8),          # a stone guardian
    (6, SEED, 16),         # the Rift Sink
    (6, SEED, 11),         # pits, wall spikes, fault lines and thorns together
    (4, 0xCAFE1234, 5),    # pit fields with crumble cells (test_trap_pit_fields)
    # test_stage_events.py's rooms: local 5 holds each biome's event.
    (1, SEED, 5),          # roots (Verdant Hollow)
    (2, SEED, 5),          # furnace (Ember Depths)
    (3, SEED, 5),          # wall arrows (Frost Vault)
    (5, SEED, 5),          # fading floor (Shadow Keep)
]
ROOMS = list(dict.fromkeys(ROOMS))

# Every hazard module and the rows that cover it.
MODULES = {
    "trap_hazards.c": ("pits", "wall spikes", "presses", "shears"),
    "trap_fall.c": ("pits",),              # the teeter and the fall (#1929)
    "trap_pendulum.c": ("pendulum",),
    "trap_pivot.c": ("pivot",),
    "trap_fault.c": ("fault lines",),
    "trap_magma.c": ("magma",),
    "trap_wheel.c": ("spike wheels",),
    "trap_thorn.c": ("thorns",),
    "trap_sentry.c": ("sentry",),
    "trap_sink.c": ("rift sink",),
    "trap_drift.c": ("drift lanes",),
    "trap_holes.c": ("pit fields",),
}

# Everything a live hazard runs in a room pass; none may run in the foyer.
TICKS = ("_trap_room_tick", "_trap_magma_tick", "_trap_wheel_tick",
         "_trap_thorn_tick", "_trap_sink_tick", "_trap_drift_tick",
         "_trap_sentry_tick", "_trap_sentry_draw", "_trap_pendulum_tick",
         "_trap_pivot_tick", "_trap_fault_tick", "_trap_holes_tick")


def live_state(pb):
    """Every hazard's live marker, by name (0 = nothing live)."""
    out = {"pits": pb.memory[PIT_COUNT], "wall slots": pb.memory[WALL_COUNT]}
    if OAM_TOP is not None:
        out["oam top"] = pb.memory[OAM_TOP] - 40
    if PEND_LIVE is not None:
        out["pendulum"] = pb.memory[PEND_LIVE]
    if PIVOT_LIVE is not None:
        out["pivot"] = pb.memory[PIVOT_LIVE]
    if SENTRY_COUNT is not None:
        out["sentries"] = pb.memory[SENTRY_COUNT]
    if has("_trap_magma_prepare"):
        out["magma/wheel/thorn"] = pb.memory[MAGMA_COUNT]
    if SINK is not None:
        out["sink"] = pb.memory[SINK]
    if has("_trap_drift_prepare"):
        out["drift"] = pb.memory[DRIFT_STATE] & DRIFT_LIVE
    if HOLES is not None:
        out["hole cells"] = holes(pb)
    out["event kind"] = pb.memory[SE_KIND]
    out["event phase"] = pb.memory[SE_PHASE]
    out["event remaining"] = pb.memory[SE_REMAINING]
    return {k: v for k, v in out.items() if v}


def foyer_tiles(pb):
    w = pb.memory[addr("_room_world_width")] >> 3
    h = pb.memory[addr("_room_world_height")] >> 3
    return [world_tile(pb, x, y) for y in range(h) for x in range(w)]


def pendulum_sprites(pb):
    up = []
    for n in PEND_OAM:
        y, _x, tile, prop = (pb.memory[SHADOW_OAM + 4 * n + k] for k in range(4))
        if y and prop & 0x08 and tile in PEND_TILES:
            up.append(n)
    return up


def check_coverage():
    on_disk = sorted(p.name for p in (ROOT / "src" / "game").glob("trap_*.c"))
    missing = [m for m in on_disk if m not in MODULES]
    named = set(KINDS)
    dangling = [r for rows in MODULES.values() for r in rows if r not in named]
    assert not missing, ("a hazard module has no foyer-warp kind "
                         "(add it to KINDS and MODULES, and to trap_reset_room)",
                         missing)
    assert not dangling, dangling
    # A module in the tree must show every one of its kinds in the build: a
    # renamed probe symbol would otherwise drop that kind silently (its state
    # unread, its tick unhooked) and the test would pass while it leaks.
    blind = [(m, k) for m in on_disk for k in MODULES[m] if not has(KINDS[k][0])]
    assert not blind, ("a hazard module is in the tree but its kind's probe "
                       "is not in the build; fix KINDS", blind)
    return on_disk


SETTLE_FRAMES = 30   # the foyer build finishes over ~15 frames after a warp


def run_room(room):
    stage, seed, cell = room
    rec = dict(room=list(room))

    def probe(pb, _tiles):
        rec["kinds"] = [k for k, (sym, live) in KINDS.items()
                        if has(sym) and live(pb)]
        rec["state_before"] = live_state(pb)

        armed, warps = [], []
        pb.hook_register(*banked("_new_monsters_foyer_warp"),
                         lambda _ctx: warps.append(1), None)

        def grab(_ctx):
            if not armed:
                pb.memory[FRESH] = 1
                pb.memory[WARP] = 1
                armed.append(1)
        bank, a = banked("_room_tick")
        pb.hook_register(bank, a, grab, None)
        for _ in range(60):
            pb.tick()
            if armed and pb.memory[WARP] == 0:
                break
        pb.hook_deregister(bank, a)
        foyer = STAGE_START[stage] + dungeon_entry_cell(
            dungeon_size(stage), seed, stage)

        calls = {}
        for sym in TICKS:
            if has(sym):
                def count(_ctx, sym=sym):
                    calls[sym] = calls.get(sym, 0) + 1
                pb.hook_register(*banked(sym), count, None)
        pb.memory[PL + 2] = 20
        hp_low = 20
        changed = 0
        sprites = set()
        before = None
        for f in range(SETTLE_FRAMES + RUN_FRAMES):
            pb.memory[PL + 15] = 0           # no i-frames: any hit lands
            pb.tick()
            clear_entities(pb)
            hp_low = min(hp_low, pb.memory[PL + 2])
            sprites.update(pendulum_sprites(pb))
            if f == SETTLE_FRAMES:
                before = foyer_tiles(pb)
            elif f > SETTLE_FRAMES and foyer_tiles(pb) != before:
                changed += 1
        # pending_foyer_warp drops a frame before the foyer is installed, so
        # the room is read after the run, with the warp counted on its call.
        rec.update(warps=len(warps), at=pb.memory[RS + RS_ROOM_COUNTER],
                   foyer=foyer, boss=pb.memory[IS_BOSS])
        rec.update(state_after=live_state(pb), ticks=calls, tile_changes=changed,
                   pendulum_sprites=sorted(sprites), hp_low=hp_low)

    generated_room(stage, seed=seed, local_room=cell, probe=probe)
    return rec


def main():
    out = ROOT / "builds" / "foyer-warp-traps"
    out.mkdir(parents=True, exist_ok=True)
    modules = check_coverage()
    present = [k for k, (sym, _live) in KINDS.items() if has(sym)]
    for k in KINDS:
        if k not in present:
            print(f"[foyer-warp-traps] {k}: not in this build", flush=True)
    records, failed, seen = [], [], set()
    for room in ROOMS:
        rec = run_room(room)
        records.append(rec)
        seen.update(rec["kinds"])
        bad = []
        if not (rec["warps"] == 1 and rec["at"] == rec["foyer"] and not rec["boss"]):
            bad.append("warp")
        if rec["state_after"]:
            bad.append("state")
        if rec["ticks"]:
            bad.append("ticks")
        if rec["tile_changes"]:
            bad.append("tiles")
        if rec["pendulum_sprites"]:
            bad.append("sprites")
        if rec["hp_low"] < 20:
            bad.append("damage")
        shown = {k: rec[k] for k in ("kinds", "state_after", "ticks",
                                     "tile_changes", "hp_low")}
        if "warp" in bad:
            shown.update(warps=rec["warps"], at=rec["at"], foyer=rec["foyer"],
                         boss=rec["boss"])
        print(f"[foyer-warp-traps] {'FAIL' if bad else 'ok  '} {room}: "
              f"{json.dumps(shown)}" + (f" <- {bad}" if bad else ""), flush=True)
        if bad:
            failed.append((room, bad))
    sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                         capture_output=True, text=True).stdout.strip()
    (out / f"capture-{sha or 'unknown'}.json").write_text(json.dumps(
        dict(modules=modules, present=present, seen=sorted(seen),
             records=records), indent=1))
    gap = [k for k in present if k not in seen]
    assert present, "no hazard in this build"
    assert not gap, ("no fixture room holds these kinds live; pick new rooms",
                     gap)
    assert not failed, failed
    print(f"[foyer-warp-traps] PASS a Vault Hand foyer warp leaves all "
          f"{len(present)} hazard and stage-event kinds in this build behind ({len(ROOMS)} rooms): "
          "no live state, no tick, no tile, no sprite, no damage in the foyer",
          flush=True)


if __name__ == "__main__":
    main()
