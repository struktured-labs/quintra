#!/usr/bin/env python3
"""Lint the compiled C for the SDCC 4.5.1 HL-reuse miscompile (#444).

SDCC 4.5.1 (GBDK-2020 4.5.0) compiled

    while (i < N && score[i].step == jingle_step) emit(&score[i]);

so that HL held &score[i], was reused for the compare operand
(`ld hl, #_jingle_step`), and was then copied into DE as the call argument:
emit() received &jingle_step. Nothing fails at build time, and the bug only
shows up as wrong behaviour at run time.

This scans every SDCC listing (`obj/src/**/*.asm`) for that shape. It flags
a call whose 16-bit DE argument was copied from HL (`ld e, l` / `ld d, h`)
when HL was last written, inside the same C line, by `ld hl, #_sym`, and
the C source line does not name `sym`. In that case the argument is the
address of a global the C code never passed. A string literal (`___str_N`)
is fine when the C line contains a quote.

Workaround when this fires: pass the index (or a pointer computed into a
local before the compare) and take `&array[i]` inside the callee.

Usage:
    python3 scripts/check_sdcc_hl_reuse.py [OBJDIR]   # default obj
    python3 scripts/check_sdcc_hl_reuse.py --self-test

Exit status 1 when a candidate is found (or the self-test fails).
"""
import re
import sys
from pathlib import Path

SRC_LINE = re.compile(r";(src/[^:]+):(\d+): (.*)")
CALL = re.compile(r"\s*call\s+(_\w+)")
COPY_E = re.compile(r"\s*ld\s+e,\s*l\s*$")
COPY_D = re.compile(r"\s*ld\s+d,\s*h\s*$")
HL_WRITE = re.compile(
    r"\s*(ld\s+hl,|add\s+hl,|inc\s+hl|dec\s+hl|pop\s+hl|ld\s+l,|ld\s+h,"
    r"|ldhl\s|ld\s+\(hl\+\)|ld\s+a,\s*\(hl\+\)|ld\s+\(hl-\)|ld\s+a,\s*\(hl-\)"
    r"|ex\s+de,\s*hl)")
HL_GLOBAL = re.compile(r"\s*ld\s+hl,\s*#(_\w+)\s*(;.*)?$")
LOOKBACK = 6     # instructions between the DE copy and the call

# The miscompile quoted in #444 (src/audio/jingle.c before the workaround).
FIXTURE = """\
;src/audio/jingle.c:40: while (jingle_next < SCORE_LEN && score[jingle_next].step == jingle_step) {
00103$:
\tld\ta, (#_jingle_next)
\tsub\ta, #0x0c
\tjr\tNC, 00113$
\tld\tbc, #_score+0
\tld\thl, #_jingle_next
\tld\tl, (hl)
\tld\th, #0x00
\tadd\thl, hl
\tadd\thl, hl
\tadd\thl, bc
\tld\ta, (hl)
\tld\thl, #_jingle_step
\tsub\ta, (hl)
\tjr\tNZ, 00113$
;src/audio/jingle.c:41: emit(&score[jingle_next]);
\tld\te, l
\tld\td, h
\tcall\t_emit
"""

# The same loop after the workaround (index argument, A reloaded).
FIXED = """\
;src/audio/jingle.c:41: emit(jingle_next);
\tld\ta, (#_jingle_next)
\tcall\t_emit
;src/game/x.c:9: f(&g_state);
\tld\thl, #_g_state
\tld\te, l
\tld\td, h
\tcall\t_f
;src/game/y.c:3: hud_text(ok ? name : "?");
\tld\thl, #___str_66
\tld\te, l
\tld\td, h
\tcall\t_hud_text
"""


def scan_text(name, text):
    """Return (asm, line, symbol, c_source, call) for each suspect call."""
    hits = []
    lines = text.split("\n")
    c_line, c_start = "", 0
    for i, line in enumerate(lines):
        m = SRC_LINE.match(line)
        if m:
            c_line = f"{m.group(1)}:{m.group(2)}: {m.group(3).strip()}"
            c_start = i
            continue
        call = CALL.match(line)
        if not call:
            continue
        # A DE argument copied from HL just before the call.
        copy = None
        for j in range(i - 1, max(c_start, i - LOOKBACK) - 1, -1):
            if COPY_E.match(lines[j]) or COPY_D.match(lines[j]):
                copy = j
            elif CALL.match(lines[j]):
                break
        if copy is None:
            continue
        # The last HL write before that copy: search back through this
        # statement and the one before it, because the compare that clobbers
        # HL belongs to the loop/if condition on the previous C line.
        k = copy - 1
        src_lines_seen = 0
        while k >= 0:
            if SRC_LINE.match(lines[k]):
                src_lines_seen += 1
                if src_lines_seen > 1:
                    break
            elif HL_WRITE.match(lines[k]) or CALL.match(lines[k]):
                break
            k -= 1
        if k < 0:
            continue
        g = HL_GLOBAL.match(lines[k])
        if not g:
            continue
        sym = g.group(1)
        source = c_line.split(": ", 1)[-1] if c_line else ""
        if sym.startswith("___str_") and '"' in source:
            continue
        name_in_c = sym[1:]
        if re.search(rf"\b{re.escape(name_in_c)}\b", source):
            continue
        hits.append((name, i + 1, sym, c_line, line.strip()))
    return hits


def self_test():
    bad = scan_text("fixture-miscompile.asm", FIXTURE)
    good = scan_text("fixture-fixed.asm", FIXED)
    ok = len(bad) == 1 and bad[0][2] == "_jingle_step" and not good
    print(("ok   " if ok else "FAIL ")
          + f"self-test: miscompile flagged {len(bad)} (want 1 _jingle_step), "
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
        print(f"check_sdcc_hl_reuse: no SDCC listings under {objdir}/src", file=sys.stderr)
        return 1
    if not self_test():
        return 1
    hits = []
    for f in files:
        hits += scan_text(str(f), f.read_text(errors="replace"))
    for f, n, sym, c_line, call in hits:
        print(f"FAIL {f}:{n}: {call} gets &{sym[1:]} ({c_line})")
    if hits:
        print(f"check_sdcc_hl_reuse: {len(hits)} suspect call(s); see #444 for "
              "the workaround (pass the index, take &array[i] in the callee)")
        return 1
    print(f"check_sdcc_hl_reuse: {len(files)} listings, no #444 HL-reuse calls")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
