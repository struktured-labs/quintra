#!/usr/bin/env python3
"""Live-ROM contract for the trap placers' borrowed floor map (#1499 part 2).

trap_floor_bits and trap_floor_row_built are reach_queue bytes 364..518
(trap_hazards.h, spawn_reach.h's table): a cache rebuilt from the tiles on
every use, live only inside stage_event_prepare_room. The bytes are shared
with other single-call borrowers (the Law Lock search, the melee cut list,
the Riftwild fit maps, the vignette), so a marker cannot show who wrote
them. check_queue_leases.py proves the call graph at link time; this
watches the same two claims on real rooms:

* every function that names the floor map (the gate's list, statics
  included) runs only inside a stage_event_prepare_room call: each banked
  call site in room.c is hooked just before and just after, which opens
  and closes the window;
* no other borrower of those bytes (the flood, the reward snaps, the fit
  maps, the shot sweep, the Mire escape search, a boss volley, the Law Lock
  generator and router, the vignette) runs inside the window;
* trap_floor_bits_live is 0 whenever the window is closed;
* it is not vacuous: in every case the floor map is used inside the window,
  and the hero's walk, a Pack and a Compass (which runs the Law Lock
  router, a borrower of the same bytes) run outside it. The harness enters
  each case's room through a door (room_tick's door crossing), and the last
  case also steps onto a planted portal (room_tick's in-place build), so
  both of room_tick's call sites open windows. (The third site,
  room_enter's, builds a run's first room or a CONTINUE, while the harness
  boots, before the hooks exist; the link gate covers it.)

Run: uv run --with pyboy python scripts/test_trap_floor_lease.py
"""
import re
from pathlib import Path

import check_queue_leases as gate
from test_stage_archetypes import ROM, generated_room

ROOT = Path(__file__).resolve().parent.parent
OBJ = ROOT / "obj"
NOI = ROM.with_suffix(".noi").read_text()

SCREEN_ROOM, SCREEN_MAP, SCREEN_INVENTORY = 5, 8, 9
# (stage index, local cell) on SEED: rooms whose placers build floor rows
# (a scan of six cells a stage found these; most rooms place no floor
# trap). Stages 4, 5, 6 and 8: the Frost Vault on, where the wheel sweep runs.
CASES = ((3, 2), (3, 11), (4, 18), (5, 2), (7, 3), (7, 9))
SEED = 0x5EED1234
OFF = re.compile(r"^\s+([0-9A-F]{8})\s")


def sym(name):
    m = re.search(rf"DEF _{name} 0x([0-9A-Fa-f]+)", NOI)
    return int(m.group(1), 16) if m else None


def listing(mod):
    return (OBJ / "src" / f"{mod}.lst").read_text(errors="replace").splitlines()


def labels(lines):
    """name -> listing offset of each function's label in one module (only
    names with a `; Function` header, not SDCC's ___func_* metadata)."""
    funcs = {m.group(1) for line in lines
             for m in [re.search(r";\s*Function\s+(\w+)", line)] if m}
    out = {}
    for line in lines:
        m = re.match(r"^\s+([0-9A-F]{8})\s+\d+\s+_(\w+)::?\s*$", line)
        if m and m.group(2) in funcs:
            out[m.group(2)] = int(m.group(1), 16)
    return out


def fn_addr(mod, fn):
    """(bank, address) of a function, static or not, from its module listing:
    a global in the same module gives the module's base."""
    labs = labels(listing(mod))
    if fn not in labs:
        raise AssertionError(f"{mod}:{fn} has no label in its listing")
    for g, off in labs.items():
        v = sym(g)
        if v is not None and (v & 0xFFFF) >= 0x100:
            base = (v & 0xFFFF) - off
            return v >> 16, base + labs[fn]
    raise AssertionError(f"no global function in {mod} to anchor its statics")


def call_sites(callee="stage_event_prepare_room", mod="game/room"):
    """(bank, before, after) for each banked call to callee in mod."""
    lines = listing(mod)
    labs = labels(lines)
    func, sites = None, []
    for i, line in enumerate(lines):
        m = re.search(r";\s*Function\s+(\w+)", line)
        if m:
            func = m.group(1)
            continue
        if not re.search(rf"\bld\s+e,\s*#b_{callee}\b", line):
            continue
        call = next(j for j in range(i + 1, i + 6) if "___sdcc_bcall_ehl" in lines[j])
        after = next(j for j in range(call + 1, len(lines)) if OFF.match(lines[j]))
        bank, at = fn_addr(mod, func)
        base = at - labs[func]
        sites.append((bank, base + int(OFF.match(line).group(1), 16),
                      base + int(OFF.match(lines[after]).group(1), 16)))
    assert sites, f"no banked call to {callee} in {mod}"
    return sites


def floor_users():
    _graph, _defs, _ind, _q, fqrefs = gate.load(str(OBJ))
    bases = {o for o, _ in gate.FLOOR.values()}
    users = sorted(fn for fn, offs in fqrefs.items() if fn[0] in gate.FLOOR_MODULES and offs & bases)
    assert any(f == "trap_floor_row" for _, f in users), users
    return users


def other_borrowers():
    graph, *_ = gate.load(str(OBJ))
    names = set(gate.ONE_CALL) | set(gate.LAW_ENTRIES) | set(gate.FLOOR_OTHERS)
    found = sorted(k for k in graph if k[1] in names)
    assert {f for _, f in found} == names, f"missing {names - {f for _, f in found}}"
    return found


LIVE = sym("trap_floor_bits_live")
SCREEN = sym("loop_current_screen")
VEIL = sym("palette_veil")
ROOM = sym("run_state") + 1          # run_state.room
PLAYER = sym("player")
TILEMAP = sym("room_tilemap")
ROOM_W, BGT_PORTAL = 20, 34


def menu(pb, open_button, screen):
    pb.button_press(open_button)
    for _ in range(120):
        pb.tick()
        if pb.memory[SCREEN] == screen:
            break
    pb.button_release(open_button)
    assert pb.memory[SCREEN] == screen, f"{open_button} did not open screen {screen}"
    pb.tick(10)
    pb.button_press("b")
    for _ in range(120):
        pb.tick()
        if pb.memory[SCREEN] == SCREEN_ROOM:
            break
    pb.button_release("b")
    assert pb.memory[SCREEN] == SCREEN_ROOM, "B did not return to the room"


def take_portal(pb):
    """Step onto a mission portal. A random walk used to find one or not,
    depending on frame timing."""
    before = pb.memory[ROOM]
    x, y = 72, 64
    for k, v in ((9, x), (10, 0), (11, y), (12, 0)):
        pb.memory[PLAYER + k] = v
    pb.memory[TILEMAP + ((y + 12) >> 3) * ROOM_W + ((x + 8) >> 3)] = BGT_PORTAL
    for _ in range(240):
        pb.memory[PLAYER + 2] = max(pb.memory[PLAYER + 2], 8)
        pb.tick()
        if pb.memory[ROOM] != before:
            pb.tick(90)
            return
    raise AssertionError(f"the portal did not leave room {before}")


def run_case(stage, cell, sites, users, others, opened_sites, portal=False):
    st = {"open": 0, "windows": 0, "in": 0, "out_others": 0, "bad": [], "live_bad": 0}

    def hooks(pb, _addrs):
        def opened(_c, k=None):
            st["open"] += 1
            st["windows"] += 1
            opened_sites.add(k)

        def closed(_c):
            st["open"] -= 1
            if not st["open"] and pb.memory[LIVE]:
                st["live_bad"] += 1

        for k, (bank, before, after) in enumerate(sites):
            pb.hook_register(bank, before, lambda c, k=k: opened(c, k), None)
            pb.hook_register(bank, after, closed, None)

        def user(_c, n=None):
            if st["open"]:
                st["in"] += 1
            else:
                st["bad"].append(f"{n} ran outside stage_event_prepare_room")

        def other(_c, n=None):
            if st["open"]:
                st["bad"].append(f"{n} ran inside stage_event_prepare_room")
            else:
                st["out_others"] += 1

        for mod, fn in users:
            bank, at = fn_addr(mod, fn)
            pb.hook_register(bank, at, lambda c, n=fn: user(c, n), None)
        for mod, fn in others:
            bank, at = fn_addr(mod, fn)
            pb.hook_register(bank, at, lambda c, n=fn: other(c, n), None)

    def probe(pb, _tiles):
        for _ in range(300):
            if pb.memory[SCREEN] == SCREEN_ROOM and pb.memory[0xFF40] & 0x80 \
                    and not pb.memory[VEIL]:
                break
            pb.tick()
        st["in_at_entry"] = st["in"]
        moves = ("right", "down", "left", "up")
        for k in range(12):
            pb.button_press(moves[k % 4])
            for _ in range(16):
                pb.memory[PLAYER + 2] = max(pb.memory[PLAYER + 2], 8)
                pb.tick()
            pb.button_release(moves[k % 4])
            if k == 3:
                menu(pb, "start", SCREEN_INVENTORY)
            if k == 6:
                menu(pb, "select", SCREEN_MAP)
        if portal:
            take_portal(pb)
        # Then walk on through doors: each crossing builds a room through
        # room_tick's door path (the second call site).
        for k in range(48):
            pb.button_press(moves[(k // 3) % 4])
            for _ in range(24):
                pb.memory[PLAYER + 2] = max(pb.memory[PLAYER + 2], 8)
                pb.tick()
            pb.button_release(moves[(k // 3) % 4])
            if pb.memory[SCREEN] not in (SCREEN_ROOM,):
                pb.tick(60)
        # The walk can end halfway through a room build: let it finish.
        for _ in range(120):
            if not st["open"]:
                break
            pb.tick()
        st["live_end"] = pb.memory[LIVE]

    generated_room(stage, SEED, local_room=cell, pre_cross=hooks, probe=probe)
    where = f"stage {stage + 1} cell {cell}"
    assert not st["bad"], f"{where}: {sorted(set(st['bad']))[:4]}"
    assert st["windows"] and not st["open"], f"{where}: windows {st['windows']}, still open {st['open']}"
    assert st["in_at_entry"] > 0, f"{where}: the floor map was not used in the room build (vacuous)"
    assert st["out_others"] > 0, f"{where}: no other borrower ran outside the window (vacuous)"
    assert not st["live_bad"] and st["live_end"] == 0, f"{where}: trap_floor_bits_live left set"
    print(f"[trap-floor-lease] {where}: {st['windows']} builds, {st['in']} floor-map calls all "
          f"inside them, {st['out_others']} other borrower calls all outside; live 0")


def main():
    sites, users, others = call_sites(), floor_users(), other_borrowers()
    print(f"[trap-floor-lease] {len(sites)} call sites, {len(users)} floor-map users, "
          f"{len(others)} other borrowers hooked")
    assert len(sites) == 3, f"room.c calls stage_event_prepare_room {len(sites)} times: update this test"
    opened_sites = set()
    for stage, cell in CASES:
        run_case(stage, cell, sites, users, others, opened_sites,
                 portal=(stage, cell) == CASES[-1])
    # Listing order = source order: room_enter's, then room_tick's portal
    # path, then room_tick's door crossing (room.c).
    assert {1, 2} <= opened_sites, f"call sites that opened a window: {sorted(opened_sites)}"
    print(f"[trap-floor-lease] call sites exercised: {sorted(opened_sites)} "
          f"(0 room_enter, 1 room_tick portal, 2 room_tick door)")
    print(f"[trap-floor-lease] PASS {len(CASES)} trap rooms: the floor map is used only "
          f"inside stage_event_prepare_room, and no other borrower runs there")


if __name__ == "__main__":
    main()
