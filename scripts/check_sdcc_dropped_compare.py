#!/usr/bin/env python3
"""Lint the compiled C for the SDCC 4.5.1 dropped-compare miscompile (#1303).

SDCC 4.5.1 (GBDK-2020 4.5.0, sm83) compiled the caster ring of #1279

    u8 hit = (u8)(e->hp < e->ai_data[6]);
    e->ai_data[6] = e->hp;

to a load of e->hp into `hit`'s stack slot and nothing else: no load of
ai_data[6], no compare and no store to the field. Every caster read as just
hit on every frame. Smaller functions compile it correctly, so the shape
alone is not enough. It depends on the rest of the function, as #444 did.

This scans every SDCC listing (`obj/src/**/*.asm`) for that shape: a C line
that assigns a relational result (`<`, `>`, `<=`, `>=`) to a variable,
whose next C line (n + 1, the next marker in the listing) assigns to an
lvalue that the comparison reads. It flags the pair when neither line's
code contains any instruction that can compare (`cp`, `sub`, `sbc`, `bit`,
rotates and shifts, or a `call` to a helper): the comparison was dropped.

Workaround when this fires (#1279): load into temporaries, store, then
compare in an `if`:

    u8 hp = e->hp, last = e->ai_data[6], hit = 0;
    e->ai_data[6] = hp;
    if (hp < last) hit = 1;

Usage:
    python3 scripts/check_sdcc_dropped_compare.py [OBJDIR]   # default obj
    python3 scripts/check_sdcc_dropped_compare.py --self-test

Exit status 1 when a candidate is found (or the self-test fails).
"""
import re
import sys
from pathlib import Path

SRC_LINE = re.compile(r";(\S+?\.[ch]):(\d+): (.*)")
REL = re.compile(r"(?<![<>=!\-])(<=|>=|<|>)(?![<>=])")
ASSIGN = re.compile(
    r"^\s*(?:(?:const\s+)?(?:u8|i8|u16|i16|u32|i32|bool|char|unsigned\s+char|"
    r"signed\s+char|int|unsigned)\s+)?([A-Za-z_][\w\[\]\.\->]*)\s*=(?!=)(.*)$")
COMPARES = re.compile(
    r"^\s*(cp|sub|sbc|bit|rl|rla|rlc|rlca|rr|rra|rrc|rrca|sla|sra|srl|call)\b")
CONTROL = ("if", "while", "for", "return", "switch", "case", "else", "do")

# The miscompile quoted in #1303 (min.c, `lcc -S`, SDCC 4.5.1 #15267).
FIXTURE = """\
;min.c:16: u8 hit = (u8)(e->hp < e->ai_data[6]);
\tld\thl, #0x000e
\tadd\thl, bc
\tld\te, (hl)
\tldhl\tsp,\t#6
;min.c:17: e->ai_data[6] = e->hp;
\tld\t(hl), e
;min.c:20: if (e->ai_data[4]) { e->ai_data[4]--; return 0; }
\tld\thl, #0x0015
"""

# The same shape compiled correctly (src/game/boss_bar.c on main), plus a
# relational assignment whose next line writes something else.
FIXED = """\
;src/game/boss_bar.c:72: u8 s = fill > 4 ? 4 : fill;
\tld\ta, #0x04
\tsub\ta, c
\tjr\tNC, 00110$
\tld\te, #0x04
\tjr\t00111$
00110$:
\tld\te, c
00111$:
;src/game/boss_bar.c:73: fill = (u8)(fill - s);
\tld\ta, c
\tsub\ta, e
\tld\tc, a
;src/game/dungeon_tools.c:220: tap = (drop_hold < DROP_HOLD_FRAMES);
;src/game/dungeon_tools.c:221: drop_armed = 0;
\txor\ta, a
"""


def blocks(text):
    cur = None
    for line in text.splitlines():
        m = SRC_LINE.match(line)
        if m:
            if cur:
                yield cur
            cur = (m.group(1), int(m.group(2)), m.group(3), [])
        elif cur is not None and line[:1] == "\t":
            cur[3].append(line)
    if cur:
        yield cur


def relational_assignment(c_line):
    code = c_line.split("//")[0].strip()
    if code.split("(")[0].split()[:1] and code.split("(")[0].split()[0] in CONTROL:
        return None
    m = ASSIGN.match(code)
    if not m or not REL.search(m.group(2)):
        return None
    return m.group(2)


def reads(rhs, lvalue):
    return re.search(r"(?<![\w.>])" + re.escape(lvalue) + r"(?![\w\[])", rhs) is not None


CHECKED = []


def scan_text(name, text):
    """[(file, line, C line, next C line)] for each suspect pair."""
    hits = []
    bl = list(blocks(text))
    for a, b in zip(bl, bl[1:]):
        if b[0] != a[0] or b[1] != a[1] + 1:
            continue
        rhs = relational_assignment(a[2])
        if rhs is None:
            continue
        m = ASSIGN.match(b[2].split("//")[0].strip())
        if not m or not reads(rhs, m.group(1)):
            continue
        CHECKED.append((a[0], a[1]))
        if any(COMPARES.match(i) for i in a[3] + b[3]):
            continue
        hits.append((a[0], a[1], a[2].strip(), b[2].strip()))
    return hits


def self_test():
    bad = scan_text("fixture-miscompile.asm", FIXTURE)
    good = scan_text("fixture-fixed.asm", FIXED)
    ok = len(bad) == 1 and bad[0][1] == 16 and not good
    print(("ok   " if ok else "FAIL ")
          + f"self-test: miscompile flagged {len(bad)} (want 1, min.c:16), "
            f"clean shapes flagged {len(good)} (want 0)")
    if not ok:
        for h in bad + good:
            print("     ", h)
    return ok


def main(argv):
    if "--self-test" in argv:
        return 0 if self_test() else 1
    objdir = Path(argv[1] if len(argv) > 1 else "obj")
    files = sorted(objdir.glob("src/**/*.asm"))
    if not files:
        print(f"check_sdcc_dropped_compare: no SDCC listings under {objdir}/src",
              file=sys.stderr)
        return 1
    if not self_test():
        return 1
    hits = []
    CHECKED.clear()
    for f in files:
        hits += scan_text(str(f), f.read_text(errors="replace"))
    for f, n, a, b in hits:
        print(f"FAIL {f}:{n}: no compare for `{a}` before `{b}`")
    if hits:
        print(f"check_sdcc_dropped_compare: {len(hits)} suspect pair(s); see #1303 "
              "for the workaround (temporaries, store, then compare in an if)")
        return 1
    # The shape occurs a handful of times in src/ (6 on 2026-12-15); none
    # at all means the parser stopped matching, not that the code is clean.
    if not CHECKED:
        print("check_sdcc_dropped_compare: matched no compare-then-overwrite "
              "pair at all; the listing format changed?", file=sys.stderr)
        return 1
    print(f"check_sdcc_dropped_compare: {len(files)} listings, "
          f"{len(CHECKED)} compare-then-overwrite pairs, all compare")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
