#!/usr/bin/env python3
"""Link gate for borrowed spawn-flood queue bytes (#1499).

`reach_queue` (spawn_reach.c, 680 bytes) is lent to code that never runs at
the same time as the flood or as each other (spawn_reach.h has the table).
This checks the Law Lock generator's lease (law_lock_gen.c) from the
listings of the build just linked, so a later change that breaks an
assumption fails the link instead of corrupting a room:

  1. law_lock_gen.c reads the queue at exactly the LL_SCRATCH_* offsets
     spawn_reach.h declares, and those ranges do not overlap each other.
  2. No range touches a byte kept between frames on the two screens where
     the generator runs (the Compass, the pack, the title pulse, every room
     lease from byte 608). The modules that own those bytes still reference only them.
  3. Everything ll_generate and ll_route_first can call is in
     law_lock_gen.c, so the generator cannot start another borrower.
  4. Only SCREEN_ROOM, SCREEN_MAP and SCREEN_RUN_INIT can reach the generator, and no
     single-call borrower (the flood, a reward snap, the Riftwild fit maps,
     the shot sweep, the Mire escape search, a boss volley) or interrupt
     handler can.
  5. The only calls through a pointer are loop.c's screen dispatch (the
     screens[] table 4 reads), so the call graph in 3 and 4 is complete.
     SDCC emits a pointer call as ___sdcc_call_hl, `push rr; ret` or
     `jp (hl)`; a `jp (hl)` from a switch's local jump table (`ld hl, #NNN$`)
     or a callee-cleanup return (`pop hl`), and a `pop rr; push rr; ret`
     return, are not pointer calls.

It also checks the trap placers' floor map (trap_hazards.h, #1499 part 2),
reach_queue bytes 364..518, a cache rebuilt on every use:

  6. trap_hazards.h declares the offsets and row count this check
     expects, the two arrays fit the range without meeting, the range
     misses every byte ROOM and MAP keep, the floor modules name the queue
     inside it only at those two offsets, and no module but them and the
     known borrowers in FLOOR_SHARERS names a byte in it.
  7. Every function that names the floor map is reachable from a screen,
     the main loop or an interrupt only through stage_event_prepare_room.
     (The placement writers also test trap_floor_bits_live, which
     stage_event_prepare_room leaves at 0, as a second guard; the gate
     does not rely on it.)
  8. stage_event_prepare_room reaches no other borrower of those bytes (the
     single-call ones above, the Law Lock generator, the vignette) and no
     other function that names a queue byte in 364..518; none of them
     reaches stage_event_prepare_room.

It also checks the two arrays law_lock_gen.c lays over its own leases
(#1499 item 3): ll_alt shares LL_SCRATCH_PATH with ll_path, and ll_depth
the first 30 bytes of LL_SCRATCH_DIST with ll_dist:

  9. The functions naming each shared lease are exactly the two declared
     users, and neither user reaches the other. For ll_dist, every function
     in the module is traced in listing order, callees expanded to any
     depth: a search (ll_bfs), a labelling (ll_label) or a read (an
     instruction naming ll_dist). No read may follow a labelling without
     a search in between. Listing order is not control flow, so a loop
     whose next pass reads after it labelled would slip by;
     law_lock_parity (cargo) runs the generator itself on 27,000 host
     cases against the Rust reference.

It also checks two screen leases (#1499 item 4), bytes live only while
their own screens run:

 10. Class select's BG palette cache (bg_pal_cache, 0..63, SCREEN_CLASS_SELECT)
     and the intro's palette set, which the Compass slideshow borrows
     (intro_pal, 64..127, SCREEN_INTRO and SCREEN_MAP). For each: the
     functions of the owner modules that name the range are reachable only
     from their screens; from those screens no other function that names
     the range or any lower byte (it may index up into the range) is
     reachable, apart from the owner modules' own bytes (the intro's fade
     buffer at 0..63) and the Law Lock generator when its declared spans
     miss the range, and neither is any single-call borrower (the flood
     indexes the whole queue); and no interrupt handler reaches a function
     that names the range. Not checked here: that each screen's entry
     rewrites its bytes before they are read (intro_enter clears the set,
     map_marks_begin resets the slideshow, class select fills all eight
     palettes before arming); test_screen_palette_leases.py and the
     Compass tests cover that.

usage: check_queue_leases.py OBJDIR [SRCDIR]
"""
import collections
import os
import re
import sys

QUEUE_BYTES = 680

# Bytes the ROOM and MAP screens keep between frames, with the modules that
# own them (spawn_reach.h's table).
KEPT = {
    "Compass view": ((184, 194), ("game/map_view", "game/map_frame", "game/map_marks")),
    "Compass frame row": ((278, 280), ("game/map_view", "game/map_frame", "game/map_marks")),
    "pack cursor": ((262, 264), ("game/inventory_slots",)),
    "title pulse": ((281, 281), ("game/title",)),
    "room leases": ((608, QUEUE_BYTES - 1), ()),
}

# Screen leases (rule 10): name -> ((lo, hi), owner screens, owner modules).
SCREEN_LEASES = {
    "class select BG palette cache": ((0, 63), {"SCREEN_CLASS_SELECT"},
                                      ("game/class_select", "game/class_select_dress",
                                       "render/palette_vblank")),
    "intro palette set": ((64, 127), {"SCREEN_INTRO", "SCREEN_MAP"},
                          ("game/intro", "render/intro_title", "render/intro_busts",
                           "render/intro_valley", "render/intro_shrine",
                           "render/intro_chosen", "render/intro_cliff",
                           "game/map_slides")),
}

# (name, bytes) for each LL_SCRATCH_* lease.
LAW_LEASES = {"DIST": 60, "FROM": 60, "QUEUE": 60, "BLOCK": 60,
              "PAR": 30, "PATH": 30, "CAND": 30, "COMP": 30}
LAW_ENTRIES = ("ll_generate", "ll_route_first")
LAW_MODULE = "game/law_lock_gen"
# SCREEN_RUN_INIT (#1926): the Rift Index's gear page plans the run's rifts while
# it is up. Class select, before it, is done with its bytes; the room, after it,
# solves its own maze over them first. A demo or a Boss Rush has no such page.
LAW_SCREENS = {"SCREEN_ROOM", "SCREEN_MAP", "SCREEN_RUN_INIT"}
# Leases law_lock_gen.c shares between two of its own arrays: (the user
# that lays its array over the lease, the lease's own users). Neither side
# may reach the other (rule 9).
LAW_SHARED = {
    "PATH": ({"ll_bfs"}, {"ll_find_candidates"}),          # ll_alt over ll_path
    "DIST": ({"ll_label"}, {"ll_bfs", "ll_reached", "ll_tour", "ll_route_first"}),
}
LAW_LABEL, LAW_SEARCH = "ll_label", "ll_bfs"
# Borrowers whose bytes are live only inside one call.
ONE_CALL = ("mark_spawn_reachable", "mark_enemy_spawn_reachable",
            "spawn_reachable_enemy", "snap_reward_to_reachable",
            "snap_major_pickup_to_reachable", "riftwild_setpiece_apply",
            "combat_player_shots", "escape_ok", "boss_projectile_batch",
            "oam_cap_exact")
ISRS = ("obj_band_isr", "loop_vbl_isr")

# The trap placers' floor map (trap_hazards.h).
FLOOR = {"BITS": (364, 124), "BUILT": (488, 31)}
FLOOR_SPAN = (364, 518)
FLOOR_MODULES = ("game/trap_hazards", "game/trap_holes", "game/trap_wheel")
FLOOR_ENTRY = "stage_event_prepare_room"
# Other borrowers of bytes in FLOOR_SPAN, live only on their own screen.
FLOOR_OTHERS = ("vignette_enter",)
# The other modules that may name bytes in FLOOR_SPAN, each a borrower
# already in ONE_CALL, LAW_ENTRIES or FLOOR_OTHERS (spawn_reach.h's table).
# Rule 8 keeps every function of theirs that names the span out of the window.
FLOOR_SHARERS = {
    "game/riftwild_setpiece": "the Riftwild fit maps",
    "game/combat": "the shot sweep's cut list",
    "game/combat_cut": "the melee cut list",
    "game/law_lock_gen": "the Law Lock search scratch",
    "game/vignette": "the stage vignette",
    "game/oam_cap_exact": "the line cap's counts, live inside one oam_cap_end",
}
DISPATCH = {("game/loop", "loop_run"), ("game/loop", "loop_switch"),
            ("game/loop", "loop_init")}

FUNC = re.compile(r";\s*Function\s+(\w+)")
CALL = re.compile(r"\b(?:call|jp)\s+(?:\w+,\s*)?_(\w+)\b")
ADDR = re.compile(r"\bld\s+(?:hl|de|bc),\s*#_(\w+)\b")
INDIRECT = re.compile(r"___sdcc_call_hl|___sdcc_call_iy")
INSN = re.compile(r"^\s+[0-9A-F]{8}\s+\S+\s+\[\s*\d+\]\s+\d+\s+([^;]*)")


def pointer_jump(insns, i):
    """True when insns[i] jumps through a pointer (see the docstring, 5)."""
    op = insns[i]
    if op == "ret" and i:
        m = re.match(r"push\s+(hl|de|bc)$", insns[i - 1])
        return bool(m) and not (i > 1 and re.match(rf"pop\s+{m.group(1)}$", insns[i - 2]))
    if re.match(r"jp\s+\(hl\)$", op):
        for prev in reversed(insns[max(0, i - 12):i]):
            if re.match(r"pop\s+hl$", prev):
                return False
            if re.match(r"ld\s+hl,\s*#\d+\$$", prev):
                return False
            if re.match(r"ld\s+hl,", prev):
                return True
        return True
    return False
QREF = re.compile(r"_reach_queue\b\s*(?:\+\s*(0x[0-9a-fA-F]+|\d+))?")

failures = []


def fail(msg):
    failures.append(msg)


def listings(objdir):
    for dirpath, _, files in os.walk(os.path.join(objdir, "src")):
        for f in sorted(files):
            if f.endswith(".lst"):
                path = os.path.join(dirpath, f)
                yield os.path.relpath(path, os.path.join(objdir, "src"))[:-4], path


def load(objdir):
    defs = collections.defaultdict(set)
    raw, indirect, qrefs = {}, set(), collections.defaultdict(set)
    fqrefs = collections.defaultdict(set)
    for mod, path in listings(objdir):
        cur, insns = None, []
        with open(path, errors="replace") as fh:
            for line in fh:
                m = INSN.match(line)
                if m and cur is not None:
                    insns.append(re.sub(r"\s+", " ", m.group(1).strip()).replace(" ,", ","))
                    if pointer_jump(insns, len(insns) - 1):
                        indirect.add(cur)
                code = line.split(";")[0]
                if ".globl" not in code and ".ds" not in code:
                    for m in QREF.finditer(code):
                        off = int(m.group(1), 0) if m.group(1) else 0
                        qrefs[mod].add(off)
                        if cur is not None:
                            fqrefs[cur].add(off)
                m = FUNC.search(line)
                if m:
                    cur = (mod, m.group(1))
                    insns = []
                    defs[m.group(1)].add(mod)
                    raw.setdefault(cur, [])
                    continue
                if cur is None:
                    continue
                raw[cur] += CALL.findall(code) + ADDR.findall(code)
                if INDIRECT.search(code):
                    indirect.add(cur)
    graph = {}
    for (mod, fn), callees in raw.items():
        out = set()
        for c in callees:
            mods = defs.get(c)
            if mods:
                out.add((mod, c) if mod in mods else (sorted(mods)[0], c))
        graph[(mod, fn)] = out
    return graph, defs, indirect, qrefs, fqrefs


def named(graph, names):
    return {k for k in graph if k[1] in names}


def reach(graph, start):
    seen, todo = set(start), list(start)
    while todo:
        for n in graph.get(todo.pop(), ()):
            if n not in seen:
                seen.add(n)
                todo.append(n)
    return seen


def path(graph, start, goal):
    prev = {n: None for n in start}
    todo = list(start)
    while todo:
        n = todo.pop(0)
        if n in goal:
            out = []
            while n is not None:
                out.append(n[1])
                n = prev[n]
            return " > ".join(out[::-1])
        for m in graph.get(n, ()):
            if m not in prev:
                prev[m] = n
                todo.append(m)
    return None


def law_offsets(srcdir):
    text = open(os.path.join(srcdir, "game/spawn_reach.h")).read()
    got = {k: int(v) for k, v in re.findall(r"#define\s+LL_SCRATCH_(\w+)\s+(\d+)", text)}
    if set(got) != set(LAW_LEASES):
        fail(f"spawn_reach.h declares LL_SCRATCH_{sorted(got)}, expected {sorted(LAW_LEASES)}")
    return got


def screens(srcdir):
    text = open(os.path.join(srcdir, "game/loop.c")).read()
    out = {}
    for scr, body in re.findall(r"\[(SCREEN_\w+)\]\s*=\s*\{([^}]*)\}", text):
        out[scr] = [w for w in re.findall(r"\b([a-z_]\w*)\b", body) if w != "BANK"]
    if "SCREEN_ROOM" not in out or "SCREEN_MAP" not in out:
        fail("could not read the screens[] table in loop.c")
    return out


def floor_offsets(srcdir):
    """The floor map's (offset, bytes) per array, as trap_hazards.h has them."""
    text = open(os.path.join(srcdir, "game/trap_hazards.h")).read()
    got = {k: int(v) for k, v in re.findall(r"#define\s+TRAP_FLOOR_(BITS|BUILT)_OFS\s+(\d+)", text)}
    rows = re.search(r"#define\s+TRAP_FLOOR_ROWS\s+(\d+)", text)
    want = {k: o for k, (o, _) in FLOOR.items()}
    if got != want or not rows:
        fail(f"trap_hazards.h declares the floor map at {got}, this check expects {want}")
        return FLOOR
    n = int(rows.group(1))
    return {"BITS": (got["BITS"], 4 * n), "BUILT": (got["BUILT"], n)}


def without(graph, node):
    return {k: {c for c in v if c != node} for k, v in graph.items() if k != node}


def check_floor(graph, srcdir, qrefs, fqrefs):
    lo, hi = FLOOR_SPAN
    arrays = floor_offsets(srcdir)
    for name, (o, n) in arrays.items():
        if not (lo <= o and o + n - 1 <= hi):
            fail(f"the floor map's {name} ({o}..{o + n - 1}) leaves {lo}..{hi}")
    (b0, bn), (r0, rn) = arrays["BITS"], arrays["BUILT"]
    if b0 <= r0 + rn - 1 and r0 <= b0 + bn - 1:
        fail(f"the floor map's BITS ({b0}..{b0 + bn - 1}) and BUILT ({r0}..{r0 + rn - 1}) meet")
    # 6. Clear of the kept bytes; the floor modules use the declared offsets.
    for name, ((k0, k1), _) in KEPT.items():
        if lo <= k1 and k0 <= hi:
            fail(f"the floor map ({lo}..{hi}) overlaps the {name} ({k0}..{k1})")
    bases = {o for o, _ in FLOOR.values()}
    for mod in FLOOR_MODULES:
        inside = {o for o in qrefs.get(mod, ()) if lo <= o <= hi}
        if inside - bases:
            fail(f"{mod} names queue bytes {sorted(inside - bases)} inside the floor map, "
                 f"not at its declared offsets {sorted(bases)}")
    for mod, offs in sorted(qrefs.items()):
        if mod in FLOOR_MODULES or mod in FLOOR_SHARERS:
            continue
        inside = sorted(o for o in offs if lo <= o <= hi)
        if inside:
            fail(f"{mod} names queue bytes {inside} inside the floor map's {lo}..{hi}: "
                 f"a new user or sharer; add it to FLOOR_MODULES or FLOOR_SHARERS "
                 f"with its lifetime")
    users = {fn for fn, offs in fqrefs.items() if fn[0] in FLOOR_MODULES and offs & bases}
    if not any(u[1] == "trap_floor_row" for u in users):
        fail("trap_floor_row no longer names the floor map: the offsets moved; update this check")
    entry = named(graph, {FLOOR_ENTRY})
    if len(entry) != 1:
        fail(f"{FLOOR_ENTRY} is not in the listings")
        return
    (entry,) = entry
    # 7. Reachable only through stage_event_prepare_room.
    cut = without(graph, entry)
    roots = DISPATCH & set(cut)
    for fns in screens(srcdir).values():
        roots |= named(cut, set(fns))
    roots |= named(cut, set(ISRS))
    outside = reach(cut, roots)
    for u in sorted(users):
        if u in outside:
            fail(f"{u[0]}:{u[1]} names the floor map and is reachable without "
                 f"{FLOOR_ENTRY}: {path(cut, roots, {u})}")
    if not users & reach(graph, {entry}):
        fail(f"{FLOOR_ENTRY} reaches no floor map user: the check is vacuous")
    # 8. No other borrower of the bytes inside the window, in either direction.
    inner = reach(graph, {entry})
    others = named(graph, set(ONE_CALL) | set(LAW_ENTRIES) | set(FLOOR_OTHERS))
    for o in sorted(others):
        if o in inner:
            fail(f"{FLOOR_ENTRY} reaches {o[1]}, which borrows the floor map's bytes: "
                 f"{path(graph, {entry}, {o})}")
        p = path(graph, {o}, {entry})
        if p:
            fail(f"{o[1]} reaches {FLOOR_ENTRY}: {p}")
    for fn in sorted(inner):
        clash = sorted(off for off in fqrefs.get(fn, ()) if lo <= off <= hi) if fn not in users else []
        if clash:
            fail(f"{fn[0]}:{fn[1]} runs inside {FLOOR_ENTRY} and names queue bytes {clash}")
    print(f"[queue-leases] trap floor map {lo}..{hi}: {len(users)} users, "
          f"reachable only through {FLOOR_ENTRY}")


def ordered_calls(objdir, module, dist):
    """{function: [callee or "<dist>", ...]} in listing order for one module;
    "<dist>" marks an instruction naming queue byte `dist`."""
    out, cur = {}, None
    with open(os.path.join(objdir, "src", module + ".lst"), errors="replace") as fh:
        for line in fh:
            m = FUNC.search(line)
            if m:
                cur = m.group(1)
                out[cur] = []
                continue
            if cur is None:
                continue
            code = line.split(";")[0]
            if ".globl" not in code and ".ds" not in code:
                for q in QREF.finditer(code):
                    if (int(q.group(1), 0) if q.group(1) else 0) == dist:
                        out[cur].append("<dist>")
            out[cur] += CALL.findall(code)
    return out


def check_law_overlay(graph, fqrefs, offs, objdir):
    """Rule 9: the arrays law_lock_gen.c lays over its own leases."""
    mod = LAW_MODULE
    fns = {k[1]: k for k in graph if k[0] == mod}
    for lease, (over, own) in LAW_SHARED.items():
        off = offs.get(lease)
        if off is None:
            fail(f"LL_SCRATCH_{lease} is not declared: update LAW_SHARED")
            continue
        users = {f for (m, f), o in fqrefs.items() if m == mod and off in o}
        # ll_reached and the like read the lease too; every one must be named.
        if users != over | own:
            fail(f"LL_SCRATCH_{lease} is named by {sorted(users)}, LAW_SHARED "
                 f"declares {sorted(over | own)}: classify the change")
        for a, b in ((over, own), (own, over)):
            for fa in sorted(a):
                if fa not in fns:
                    fail(f"{fa} is not in {mod}'s listing: update LAW_SHARED")
                    continue
                p = path(graph, {fns[fa]}, {fns[f] for f in b if f in fns})
                if p:
                    fail(f"LL_SCRATCH_{lease} is shared, but {fa} reaches its other "
                         f"user: {p}")
    calls = ordered_calls(objdir, mod, offs.get("DIST"))
    if LAW_LABEL not in calls or LAW_SEARCH not in calls:
        fail(f"{LAW_LABEL} or {LAW_SEARCH} is missing from {mod}: update rule 9")
        return
    memo = {}

    def events(fn, stack=()):
        """ll_dist's history through fn, in listing order: S a search, L a
        labelling, R a read, with callees expanded to any depth."""
        if fn == LAW_SEARCH:
            return "S"
        if fn == LAW_LABEL:
            return "L"
        if fn in memo:
            return memo[fn]
        if fn in stack or fn not in calls:
            return ""
        out = ""
        for tok in calls[fn]:
            e = "R" if tok == "<dist>" else events(tok, stack + (fn,))
            for ch in e:
                if not out or out[-1] != ch:
                    out += ch
        memo[fn] = out
        return out

    checked = 0
    for fn in sorted(calls):
        if fn in (LAW_LABEL, LAW_SEARCH):
            continue
        ev = events(fn)
        if "S" not in ev or "R" not in ev[ev.index("S"):]:
            continue
        checked += 1
        # After a search, a labelling must be followed by a new search
        # before ll_dist is read again.
        last = None
        for ch in ev:
            if ch in "SL":
                last = ch
            elif ch == "R" and last == "L":
                fail(f"{fn} reads ll_dist after region labelling with no search "
                     f"between ({ev}): ll_depth over ll_dist would clobber the "
                     f"distances")
                break
    if not checked:
        fail("rule 9 checked no ll_dist reader: the check is vacuous")
    print(f"[queue-leases] law overlay: ll_alt over PATH, ll_depth over DIST; "
          f"{checked} search-then-read functions keep labelling first")


def check_screen_leases(graph, srcdir, fqrefs, law_spans):
    """Rule 10: bytes live only while their own screens run."""
    scr = screens(srcdir)
    isrs = named(graph, set(ISRS))
    one_call = named(graph, set(ONE_CALL))
    for name, ((lo, hi), own_screens, owners) in SCREEN_LEASES.items():
        namers = {f for f, offs in fqrefs.items() if any(lo <= o <= hi for o in offs)}
        users = {f for f in namers if f[0] in owners}
        if not users:
            fail(f"no owner of the {name} ({lo}..{hi}) names it: update rule 10")
            continue
        own_roots, other_roots = set(), set(DISPATCH & set(graph))
        for s_, fns in scr.items():
            (own_roots if s_ in own_screens else other_roots).update(named(graph, set(fns)))
        other_roots -= own_roots
        other_roots |= isrs
        # Owner functions only from their screens.
        outside = reach(graph, other_roots - own_roots)
        for u in sorted(users):
            if u in outside:
                fail(f"{u[0]}:{u[1]} names the {name} ({lo}..{hi}) but is reachable "
                     f"off {sorted(own_screens)}: {path(graph, other_roots, {u})}")
        # Nothing else on those screens can write the range. A function that
        # names any byte at or below hi may index up into it from there, so
        # it counts too; the Law Lock generator is exempt only when its
        # declared spans (rules 1 and 2) all miss the range.
        inner = reach(graph, own_roots)
        law_clear = all(s1 < lo or s0 > hi for s0, s1 in law_spans)
        low = {f for f, offs in fqrefs.items() if any(o <= hi for o in offs)}
        for f in sorted((low - users) & inner):
            if f[0] in owners or (f[0] == LAW_MODULE and law_clear):
                continue    # owners lay out their own bytes (intro's in_cur)
            fail(f"{f[0]}:{f[1]} names queue bytes at or below {hi} and runs on "
                 f"{sorted(own_screens)}, over the {name} ({lo}..{hi}): "
                 f"{path(graph, own_roots, {f})}")
        for f in sorted(one_call & inner):
            fail(f"{f[1]} borrows the whole queue and runs on {sorted(own_screens)}: "
                 f"{path(graph, own_roots, {f})}")
        # No interrupt handler touches the range.
        for f in sorted(namers & reach(graph, isrs)):
            fail(f"an interrupt handler reaches {f[0]}:{f[1]}, which names the {name}")
        print(f"[queue-leases] {name} {lo}..{hi}: {len(users)} users, only on "
              f"{sorted(own_screens)}")


def main():
    objdir = sys.argv[1] if len(sys.argv) > 1 else "obj"
    srcdir = sys.argv[2] if len(sys.argv) > 2 else "src"
    graph, defs, indirect, qrefs, fqrefs = load(objdir)
    if not graph:
        fail(f"no listings under {objdir}/src")

    # 1. Declared offsets, used offsets, no overlap.
    offs = law_offsets(srcdir)
    spans = {k: (o, o + LAW_LEASES[k] - 1) for k, o in offs.items() if k in LAW_LEASES}
    used = qrefs.get(LAW_MODULE, set())
    if used != set(offs.values()):
        fail(f"{LAW_MODULE} reads the queue at {sorted(used)}, "
             f"spawn_reach.h declares {sorted(offs.values())}")
    order = sorted(spans.items(), key=lambda kv: kv[1])
    for (a, (_, a1)), (b, (b0, _)) in zip(order, order[1:]):
        if b0 <= a1:
            fail(f"LL_SCRATCH_{a} and LL_SCRATCH_{b} overlap")

    # 2. Clear of the bytes ROOM and MAP keep, whose owners stay inside them.
    for name, ((lo, hi), owners) in KEPT.items():
        for k, (s0, s1) in spans.items():
            if s0 <= hi and lo <= s1:
                fail(f"LL_SCRATCH_{k} ({s0}..{s1}) overlaps the {name} ({lo}..{hi})")
        for mod in owners:
            outside = sorted(o for o in qrefs.get(mod, ()) if not lo <= o <= hi
                             and not any(l2 <= o <= h2 for (l2, h2), ow in KEPT.values()
                                         if mod in ow)
                             and not any(l2 <= o <= h2 for (l2, h2), _, ow in
                                         SCREEN_LEASES.values() if mod in ow))
            if outside:
                fail(f"{mod} now reads queue bytes {outside}, outside its lease: "
                     "update spawn_reach.h and this check")
    for k, (s0, s1) in spans.items():
        if s1 >= QUEUE_BYTES:
            fail(f"LL_SCRATCH_{k} ends past the queue")

    # 3. The generator stays in its own file.
    law = named(graph, LAW_ENTRIES)
    if len(law) != len(LAW_ENTRIES):
        fail(f"missing {LAW_ENTRIES} in the listings")
    for n in sorted(reach(graph, law)):
        if n[0] != LAW_MODULE:
            fail(f"the Law Lock generator calls {n[0]}:{n[1]}, which may borrow the queue")

    # 4. Who can reach the generator.
    for scr, fns in screens(srcdir).items():
        for fn in fns:
            p = path(graph, named(graph, {fn}), law)
            if p and scr not in LAW_SCREENS:
                fail(f"{scr} reaches the Law Lock generator: {p}")
    for fn in ONE_CALL + ISRS:
        start = named(graph, {fn})
        if not start:
            fail(f"{fn} is not in the listings: update this check")
            continue
        p = path(graph, start, law)
        if p:
            fail(f"{fn} reaches the Law Lock generator: {p}")
    p = path(graph, DISPATCH & set(graph), law)
    if p:
        fail(f"the main loop reaches the Law Lock generator outside a screen: {p}")

    check_floor(graph, srcdir, qrefs, fqrefs)
    check_law_overlay(graph, fqrefs, offs, objdir)
    check_screen_leases(graph, srcdir, fqrefs, list(spans.values()))

    # 5. Completeness.
    others = sorted(f"{m}:{f}" for m, f in indirect if (m, f) not in DISPATCH)
    if others:
        fail(f"calls through a pointer outside loop.c's screen dispatch "
             f"({others}): the call graph this check relies on is incomplete")

    if failures:
        for f in failures:
            print(f"[queue-leases] FAIL: {f}")
        return 1
    print(f"[queue-leases] OK: Law Lock scratch {sorted(spans.values())} "
          f"clear of every kept byte; {len(graph)} functions, generator on "
          f"{sorted(LAW_SCREENS)} only")
    return 0


if __name__ == "__main__":
    sys.exit(main())
