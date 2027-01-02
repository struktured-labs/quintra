#!/usr/bin/env python3
"""Link gate for the Sun Lattice / Prism Toggle overlay (#1499).

Three Sun Lattice bitmaps (sl_fixbits, sl_occ, old_h) live inside the Prism
Toggle's class map, prism_class (sun_lattice.h has the offsets). That is safe
only while the two puzzles never hold live data at once: a room is one
room_puzzle_kind or the other, each side's prepare rewrites its bytes on
room entry before anything reads them, and every reader outside the prepare
runs behind its own room_puzzle_kind. This checks that from the listings of
the build just linked and from the C source, so a later change that breaks
it fails the link instead of corrupting a puzzle:

  1. The overlay fits the class map, and the Sun Lattice modules reference
     prism_class only at the declared offsets.
  2. Only known modules reference prism_class. A module outside the two
     puzzles may read it only through a line that tests
     room_puzzle_kind == PUZZLE_PRISM_TOGGLE (or PUZZLE_ATTR_OVERRIDE, whose
     definition does).
  3. Every function of either puzzle that is called from outside it (or
     named in a data table) and can reach an overlay byte is guarded: its
     own body starts with `if (room_puzzle_kind != PUZZLE_<kind>) return`;
     or it never touches the overlay itself and its body tests the kind
     before each line that can; or each call site, in a .c or a header, is
     governed by `room_puzzle_kind == PUZZLE_<kind>` within six lines. That
     means the test is a condition of the `if`/`while`/`&&`/`?` that holds
     the call (not negated, no `||` beside it, no `;`, `}` or `:` between),
     or the call is inside the block `if (... test ...) {` opens and that
     block has not closed. A call through a static wrapper counts when every call of the
     wrapper is governed by the same kind.
  4. Neither puzzle calls through a pointer, so 3 sees every path.

usage: check_puzzle_overlay.py OBJDIR [SRCDIR]
"""
import collections
import os
import re
import sys

GROUPS = {
    "PUZZLE_PRISM_TOGGLE": ("game/prism_toggle", "game/prism_layout", "game/prism_flavor",
                            "game/prism_spawner"),
    "PUZZLE_SUN_LATTICE": ("game/sun_lattice_gen", "game/sun_lattice", "game/sun_lattice_art"),
}
SUN = "PUZZLE_SUN_LATTICE"
# Modules outside the puzzles that read prism_class, all through a guarded
# macro (2 verifies the guard in their source).
READERS = ("game/fold_bloom", "game/fold_laser", "game/room_render", "render/tiles_area",
           "game/room_breakables", "game/sword_touch_tiles", "game/strike_guard")
ACCESSORS = re.compile(r"\b(prism_class|PRISM_CLASS|PRISM_ATTR_AT|PRISM_IS_ORB)\b")
# Inside the puzzles, the overlay is also reached through these names.
BODY_ACCESSORS = re.compile(r"\b(prism_class|PRISM_CLASS|PRISM_ATTR_AT|PRISM_IS_ORB|"
                            r"prism_cls|prism_marked|prism_mark|sl_overlay|sl_fixbits|"
                            r"sl_occ|old_h)\b")
TABLE = re.compile(r"\.dw\s+_(\w+)\b")
GLOBL = re.compile(r"\.globl\s+_(\w+)\b")

FUNC = re.compile(r";\s*Function\s+(\w+)")
CALL = re.compile(r"\b(?:call|jp)\s+(?:\w+,\s*)?_(\w+)\b")
ADDR = re.compile(r"\bld\s+(?:hl|de|bc),\s*#_(\w+)\b")
INDIRECT = re.compile(r"___sdcc_call_hl|___sdcc_call_iy")
INSN = re.compile(r"^\s+[0-9A-F]{8}\s+\S+\s+\[\s*\d+\]\s+\d+\s+([^;]*)")


def pointer_jump(insns, i):
    """True when insns[i] jumps through a pointer: `push rr; ret` (not a
    `pop rr; push rr; ret` return) or `jp (hl)` (not a switch's local table,
    `ld hl, #NNN$`, nor a callee-cleanup return, `pop hl`)."""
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
PREF = re.compile(r"_prism_class\b\s*(?:\+\s*(0x[0-9a-fA-F]+|\d+))?")
LABEL = re.compile(r"^\s+[0-9A-F]{8}\s+(?:\d+\s+)?_(\w+)::?")
CDEF = re.compile(r"^(?:static\s+)?(?:const\s+)?\w[\w\s\*]*?\b(\w+)\s*\([^;]*$")

failures = []


def fail(msg):
    failures.append(msg)


def listings(objdir):
    root = os.path.join(objdir, "src")
    for dirpath, _, files in os.walk(root):
        for f in sorted(files):
            if f.endswith(".lst"):
                path = os.path.join(dirpath, f)
                yield os.path.relpath(path, root)[:-4], path


def load(objdir):
    defs = collections.defaultdict(set)
    labels = collections.defaultdict(set)    # module -> every _name: it defines
    globls = collections.defaultdict(set)    # module -> names it exports
    tables = collections.defaultdict(set)    # module -> names in its .dw tables
    raw, indirect = {}, set()
    prefs = collections.defaultdict(set)      # module -> offsets
    touch = set()                             # (module, fn) referencing prism_class
    for mod, path in listings(objdir):
        cur, insns = None, []
        with open(path, errors="replace") as fh:
            for line in fh:
                m = INSN.match(line)
                if m and cur is not None:
                    insns.append(re.sub(r"\s+", " ", m.group(1).strip()).replace(" ,", ","))
                    if pointer_jump(insns, len(insns) - 1):
                        indirect.add(cur)
                m = FUNC.search(line)
                if m:
                    cur, insns = (mod, m.group(1)), []
                    defs[m.group(1)].add(mod)
                    raw.setdefault(cur, [])
                    continue
                code = line.split(";")[0]
                lm = LABEL.match(code)
                if lm:
                    labels[mod].add(lm.group(1))
                for g in GLOBL.findall(code):
                    globls[mod].add(g)
                tables[mod].update(TABLE.findall(code))
                # ... == _boss_overlay + n gives the map its place (boss_overlay.c).
                if ".globl" in code or ".ds" in code or "==" in code:
                    continue
                for m in PREF.finditer(code):
                    prefs[mod].add(int(m.group(1), 0) if m.group(1) else 0)
                    if cur is not None:
                        touch.add(cur)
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
            if c in labels[mod] and mod not in (mods or ()):
                continue    # the module's own data of that name, not a function
            if mods:
                out.add((mod, c) if mod in mods else (resolve(c, mods, globls), c))
        graph[(mod, fn)] = out
    ext_tables = {}
    for mod, names in tables.items():
        for c in names:
            mods = defs.get(c)
            if mods and mod not in mods:
                ext_tables[(resolve(c, mods, globls), c)] = mod
    return graph, indirect, prefs, touch, ext_tables


def resolve(name, mods, globls):
    """Another module's call reaches the copy that is exported, not a static
    of the same name elsewhere."""
    exported = sorted(m for m in mods if name in globls[m])
    return exported[0] if exported else sorted(mods)[0]


def header_int(src, path, name):
    text = open(os.path.join(src, path)).read()
    m = re.search(rf"#define\s+{name}\s+(.+?)(?://.*)?$", text, re.M)
    if not m:
        fail(f"{path}: no #define {name}")
        return None
    return m.group(1).strip()


def c_files(src, headers=False):
    for dirpath, _, files in sorted(os.walk(src)):
        for f in sorted(files):
            if f.endswith(".c") or (headers and f.endswith(".h")):
                path = os.path.join(dirpath, f)
                yield os.path.relpath(path, src).rsplit(".", 1)[0], path


def guarded(lines, i, kinds, name):
    """`name` on line i is governed by a kind test (see 3): the nearest
    `room_puzzle_kind == K` before it, on that line or the three before, is
    a condition of the if/while/&&/? that holds it."""
    lo = max(0, i - 6)
    parts = [l.split("//")[0] for l in lines[lo:i + 1]]
    text = "\n".join(parts)
    start = len(text) - len(parts[-1])
    m = re.search(rf"\b{name}\b", text[start:])
    if not m:
        return False
    pos = start + m.start()
    best = None
    for k in kinds:
        for g in re.finditer(rf"room_puzzle_kind\s*==\s*{k}\b", text[:pos]):
            if best is None or g.start() > best.start():
                best = g
    if best is None:
        return False
    between = text[best.end():pos]
    if re.search(r"[;}:]|\|\|", between):
        # Or the call is inside the block that the test opens: the
        # condition closes with `) {` and that block is still open.
        m = re.match(r"^[^;{}|:]*\)\s*\{", between)
        if not m:
            return False
        depth = 1
        for ch in between[m.end():]:
            depth += {"{": 1, "}": -1}.get(ch, 0)
            if depth < 1:
                return False
    stmt = re.split(r"[;{}]", text[:best.start()])[-1]
    if "||" in stmt or re.search(r"!\s*\(*\s*$", stmt):
        return False
    return bool(re.search(r"\b(?:if|while)\s*\(|\?|&&|^\s*\(+\s*$|\(\s*$", stmt))


def enclosing(lines, i):
    for j in range(i, -1, -1):
        m = CDEF.match(lines[j])
        if m and not lines[j].startswith((" ", "\t")):
            return m.group(1)
    return None


def call_sites(src, fn, skip_mods):
    pat = re.compile(rf"\b{fn}\s*\(")
    decl = re.compile(rf"^\s*(?!return\b|else\b)(?:extern\s+|static\s+|const\s+)*\w+[\s\*]+{fn}\s*\(")
    for mod, path in c_files(src, headers=True):
        if mod in skip_mods:
            continue
        lines = open(path, errors="replace").read().split("\n")
        for i, line in enumerate(lines):
            code = line.split("//")[0]
            if pat.search(code) and not CDEF.match(line) and not decl.match(code):
                yield mod, path, lines, i


def site_ok(src, fn, kinds, skip_mods, depth=0):
    """Every call of fn outside skip_mods is guarded (3), through at most one
    static wrapper. Returns the unguarded sites."""
    bad, found = [], 0
    for mod, path, lines, i in call_sites(src, fn, skip_mods):
        found += 1
        if guarded(lines, i, kinds, fn):
            continue
        wrap = enclosing(lines, i)
        text = "\n".join(lines)
        if depth == 0 and wrap and re.search(rf"^static\s[^;]*\b{wrap}\s*\(", text, re.M):
            sub = [s for s in site_ok(src, wrap, kinds, set(), 1)
                   if s.startswith(path)]
            if not sub and any(True for _ in call_sites(src, wrap, set())):
                continue
            bad += sub
            continue
        bad.append(f"{path}:{i + 1}")
    if not found and depth == 0:
        bad.append(f"(no call of {fn} found in the source, though the listings have one)")
    return bad


def self_guard(src, kind, fn, only=None):
    for mod in ([only] if only else GROUPS[kind]):
        path = os.path.join(src, mod + ".c")
        text = open(path).read()
        m = re.search(rf"^\w[^;{{]*\b{fn}\s*\([^)]*\)[^{{;]*\{{((?:\s*(?:u8|u16|i8|i16|entity_t)\b[^;]*;)*)\s*if\s*\(\s*room_puzzle_kind\s*!=\s*{kind}\s*\)\s*return\b",
                      text, re.M)
        if m:
            return True
    return False


def body_guarded(src, kind, mods, fn, reaching_names):
    """fn's own body tests the kind before every line that can reach an
    overlay byte: a call to a reaching function of the same puzzle, or an
    accessor. The caller has ruled out an fn that touches the overlay
    itself."""
    for mod in mods:
        path = os.path.join(src, mod + ".c")
        lines = open(path, errors="replace").read().split("\n")
        for i, line in enumerate(lines):
            m = CDEF.match(line)
            if not (m and m.group(1) == fn and not line.startswith((" ", "\t"))):
                continue
            depth, j, ok = 0, i, True
            while j < len(lines):
                code = lines[j].split("//")[0]
                if j > i:
                    hits = [mm.group(1) for mm in BODY_ACCESSORS.finditer(code)]
                    hits += [r for r in reaching_names if re.search(rf"\b{r}\s*\(", code)]
                    for name in hits:
                        ok = ok and guarded(lines, j, (kind,), name)
                depth += code.count("{") - code.count("}")
                if "{" in "".join(lines[i:j + 1]) and depth <= 0:
                    break
                j += 1
            return ok
    return False


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    objdir = argv[1]
    src = argv[2] if len(argv) > 2 else "src"
    graph, indirect, prefs, touch, ext_tables = load(objdir)

    # 1. Fit and offsets.
    bits = int(header_int(src, "game/sun_lattice.h", "SL_BITS") or 0)
    w = int(header_int(src, "game/prism_toggle.h", "PRISM_W") or 0)
    h = int(header_int(src, "game/prism_toggle.h", "PRISM_H") or 0)
    offs = {}
    for name in ("FIXBITS", "OCC", "OLD_H", "END"):
        expr = header_int(src, "game/sun_lattice.h", f"SL_OVERLAY_{name}")
        if expr is not None:
            offs[name] = eval(expr.replace("SL_BITS", str(bits)), {})
    if offs.get("END", 0) > w * h:
        fail(f"the overlay ends at byte {offs['END']}, past prism_class's {w * h}")
    starts = sorted(v for k, v in offs.items() if k != "END")
    for a, b in zip(starts, starts[1:] + [offs.get("END", 0)]):
        if b - a < bits:
            fail(f"overlay ranges at {a} and {b} overlap ({bits} bytes each)")
    allowed = set(starts)
    for mod in GROUPS[SUN]:
        extra = prefs.get(mod, set()) - allowed
        if extra:
            fail(f"{mod} references prism_class at {sorted(extra)}, not an SL_OVERLAY_* offset")

    # 2. Who reads prism_class.
    owners = {m for mods in GROUPS.values() for m in mods}
    for mod in sorted(prefs):
        if mod in owners:
            continue
        if mod not in READERS:
            fail(f"{mod} references prism_class; it is not a puzzle module or a "
                 "known reader (review its room_puzzle_kind guard, then add it to READERS)")
    for mod, path in c_files(src):
        if mod in owners or not mod.startswith(("game/", "render/")):
            continue
        lines = open(path, errors="replace").read().split("\n")
        for i, line in enumerate(lines):
            hit = ACCESSORS.search(line.split("//")[0])
            if hit and not guarded(lines, i, ("PUZZLE_PRISM_TOGGLE",), hit.group(1)):
                fail(f"{path}:{i + 1} reads prism_class without testing "
                     "room_puzzle_kind == PUZZLE_PRISM_TOGGLE")
    hdr = open(os.path.join(src, "game/puzzle.h")).read()
    if not re.search(r"define PUZZLE_ATTR_OVERRIDE[^\n]*\\\n\s*\(\(room_puzzle_kind == PUZZLE_PRISM_TOGGLE\)\s*\?\s*PRISM_ATTR_AT",
                     hdr):
        fail("PUZZLE_ATTR_OVERRIDE no longer tests room_puzzle_kind == PUZZLE_PRISM_TOGGLE "
             "before PRISM_ATTR_AT")

    # 3. Entries into each puzzle that can reach an overlay byte.
    entries_seen = 0
    for kind, mods in GROUPS.items():
        inside = {n for n in graph if n[0] in mods}
        touchers = {n for n in touch if n[0] in mods}
        reach_cache = {}

        def reaches(n, seen=None):
            if n in reach_cache:
                return reach_cache[n]
            seen = seen or set()
            if n in seen:
                return False
            seen.add(n)
            r = n in touchers or any(reaches(c, seen) for c in graph.get(n, ()) if c in inside)
            reach_cache[n] = r
            return r

        entries = set()
        for caller, callees in graph.items():
            if caller in inside:
                continue
            for c in callees:
                if c in inside and reaches(c):
                    entries.add(c)
        for node, tmod in sorted(ext_tables.items()):
            if node in inside and reaches(node) and not self_guard(src, kind, node[1], node[0]):
                fail(f"{tmod} names {node[1]} in a data table ({kind}'s overlay bytes); "
                     f"a pointer call must reach a function that tests room_puzzle_kind itself")
        for mod, fn in sorted(entries):
            entries_seen += 1
            if self_guard(src, kind, fn, mod):
                continue
            names = {n[1] for n in inside if reaches(n) and n[1] != fn}
            if (mod, fn) not in touchers and body_guarded(src, kind, mods, fn, names):
                continue
            bad = site_ok(src, fn, (kind,), set(mods))
            for site in bad:
                fail(f"{site} calls {fn} ({kind}'s overlay bytes) without testing "
                     f"room_puzzle_kind == {kind}")

    # 4. No pointer calls inside the puzzles.
    for mod, fn in sorted(indirect):
        if mod in owners:
            fail(f"{mod}:{fn} calls through a pointer; 3 cannot see its callees")

    if failures:
        for f in failures:
            print(f"[puzzle-overlay] FAIL: {f}")
        return 1
    print(f"[puzzle-overlay] OK: Sun Lattice bytes {starts} + {bits} in prism_class "
          f"({w * h} B); {entries_seen} guarded entries; readers {len(READERS)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
