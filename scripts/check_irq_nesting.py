#!/usr/bin/env python3
"""Link gate: nothing that turns interrupts back on runs while they are held.

SDCC's __critical and GBDK's CRITICAL / enable_interrupts() end with a plain
`ei`, whatever the state was before. Called inside another held section, or
from an interrupt handler, they switch interrupts on in the middle of it: the
outer section loses its protection and an ISR can nest. palette_obj_load and
palette_bg_load work that way since #1713, and a comment in palette.h is easy
to miss.

From the SDCC listings:
  1. inside every held span (from `di` or disable_interrupts() to the next
     `ei` or enable_interrupts(), in listing order), no call reaches a
     function with an `ei` of its own;
  2. no interrupt handler reaches one.

Listing order is not control flow: a branch that leaves a held span early is
not followed. Calls into GBDK's own library are not in the listings and are
not checked, apart from the two interrupt switches.

usage: check_irq_nesting.py OBJDIR
       check_irq_nesting.py --selftest
"""
import re
import sys
import tempfile
from pathlib import Path

from check_queue_leases import (ADDR, CALL, FUNC, INSN, ISRS, listings, load, named,
                                path)

HOLD = re.compile(r"^di\b|\bcall\s+_disable_interrupts\b")
FREE = re.compile(r"^ei\b|\bcall\s+_enable_interrupts\b")
# These must be seen as enabling, or the listing format changed under us.
ANCHORS = ("lcd_veil_up", "lcd_veil_down")
LOADERS = ("palette_obj_load", "palette_bg_load")


def scan(objdir):
    """({function: listing line of its first ei}, [(function, line, callee)])
    for calls made while interrupts are held."""
    enables, held_calls, spans = {}, [], 0
    for module, lst in listings(objdir):
        cur, held = None, False
        with open(lst, errors="replace") as fh:
            for no, line in enumerate(fh, 1):
                m = FUNC.search(line)
                if m:
                    cur, held = (module, m.group(1)), False
                    continue
                m = INSN.match(line)
                if not m or cur is None:
                    continue
                code = m.group(1).strip()
                if HOLD.search(code):
                    held = True
                    spans += 1
                elif FREE.search(code):
                    held = False
                    enables.setdefault(cur, no)
                elif held:
                    # A banked call loads the function's address first.
                    held_calls += [(cur, no, c)
                                   for c in CALL.findall(code) + ADDR.findall(code)]
    return enables, held_calls, spans


def check(objdir):
    """(problems, summary line)"""
    graph = load(objdir)[0]
    enables, held_calls, spans = scan(objdir)
    bad = []
    goal = set(enables)
    for name in ANCHORS + LOADERS:
        fns = named(graph, {name})
        if not fns or not path(graph, fns, goal):
            bad.append(f"{name} is not seen to enable interrupts: update this check")
    for fn, line, callee in held_calls:
        targets = {t for t in named(graph, {callee})}
        # A static helper shares its name across modules: prefer the caller's.
        targets = {t for t in targets if t[0] == fn[0]} or targets
        p = path(graph, targets, goal) if targets else None
        if p:
            bad.append(f"{fn[0]}:{fn[1]} (listing line {line}) holds interrupts "
                       f"and calls {p}, which turns them on")
    isrs = named(graph, set(ISRS))
    if len(isrs) < len(ISRS):
        bad.append(f"interrupt handlers {ISRS} not all found: update ISRS")
    p = path(graph, isrs, goal)
    if p:
        bad.append(f"an interrupt handler turns interrupts on: {p}")
    if spans < 10:
        bad.append(f"only {spans} held spans found: the listing format changed")
    return bad, (f"{spans} held spans reach none of the {len(enables)} functions "
                 f"that turn interrupts on; handlers clean")


def selftest():
    """A small listing that passes, then one break per rule."""
    from quintra_tmp import tmp_root

    def fn(name, *ops):
        return [f"; Function {name}"] + [
            f"    {n:08X} 00               [ 4]  {n + 1} \t{op}" for n, op in enumerate(ops)]
    veil = fn("lcd_veil_up", "di", "nop", "ei") + fn("lcd_veil_down", "di", "nop", "ei")
    pal = fn("palette_obj_load", "di", "nop", "ei") + fn("palette_bg_load", "di", "nop", "ei")
    good = {"far": fn("wrap", "call\t_palette_obj_load") + fn("leaf", "nop"),
            "near": fn("held", "di", "call\t_leaf", "ei", "call\t_wrap")
            + fn("gbdk", "call\t_disable_interrupts", "nop", "call\t_enable_interrupts"),
            "isr": fn("obj_band_isr", "call\t_leaf") + fn("loop_vbl_isr", "nop"),
            "veil": veil, "pal": pal, "pad": sum((fn(f"p{n}", "di", "ei") for n in range(9)), [])}
    cases = [
        ("clean listing", {}, None),
        ("held call, one step away", {"near": fn("held", "di", "call\t_wrap", "ei")}, "held (listing"),
        ("held banked call", {"near": fn("held", "di", "ld\thl, #_wrap",
                                         "call\t___sdcc_bcall_ehl", "ei")}, "held (listing"),
        ("held by disable_interrupts()", {"near": fn(
            "held", "call\t_disable_interrupts", "call\t_wrap", "call\t_enable_interrupts")},
         "held (listing"),
        ("handler reaches a loader", {"isr": fn("obj_band_isr", "call\t_wrap")
                                      + fn("loop_vbl_isr", "nop")}, "interrupt handler turns"),
        ("handler renamed", {"isr": fn("obj_band_isr", "nop")}, "not all found"),
        ("loader no longer enables", {"pal": fn("palette_obj_load", "nop")
                                      + fn("palette_bg_load", "nop")}, "is not seen to enable"),
    ]
    failed = 0
    for name, change, want in cases:
        with tempfile.TemporaryDirectory(dir=tmp_root()) as d:
            (Path(d) / "src").mkdir()
            for mod, lines in {**good, **change}.items():
                (Path(d) / "src" / f"{mod}.lst").write_text("\n".join(lines) + "\n")
            bad = check(d)[0]
        ok = not bad if want is None else any(want in b for b in bad)
        failed += not ok
        if not ok:
            print(f"[irq-nesting] FAIL selftest: {name} -> {bad}")
    if not failed:
        print(f"[irq-nesting] selftest OK: {len(cases)} cases")
    return 1 if failed else 0


def main():
    if sys.argv[1:] == ["--selftest"]:
        return selftest()
    bad, summary = check(sys.argv[1])
    for b in bad:
        print(f"[irq-nesting] FAIL: {b}")
    if bad:
        return 1
    print(f"[irq-nesting] OK: {summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
