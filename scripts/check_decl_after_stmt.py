#!/usr/bin/env python3
"""Reject C99 declarations after statements in the cartridge C (#553).

SDCC 4.5.1 (GBDK-2020 4.5.0) miscompiled a burrow `case` block in
enemy_odd.c that declared a local after statements:

    case BUR_UNDER: {
        i16 dx = ..., dy = ...;
        shadow_at(owner, ex, ey + 10);
        u16 dist = (u16)(iabs(dx) + iabs(dy));   // declared after a call
        ...

The buried body never moved. Moving the declaration to the top of the block
fixed it with no other change, and the #444 HL-reuse lint did not see it.
Mixed declarations are legal C99, so SDCC accepts them silently. This gate
treats every one in src/ as suspect: declare locals at the top of their block.

SDCC has no warning for this, so the check parses each file with the host
clang (`-Wdeclaration-after-statement`) under a 16-bit target (AVR: 2-byte
int and pointers, so the code's size static-asserts hold). Inline
`__asm ... __endasm;` regions are blanked first, keeping line numbers, and
scripts/clang_shim/gb/gb.h replaces GBDK's asm-bodied BANKREF() and
its link-time BANK() (a constant here, so static screen tables parse).

A parse error also fails the gate: a file clang cannot read is a file this
lint cannot see, and it must not pass by going blind.

Usage:
    python3 scripts/check_decl_after_stmt.py [SRCDIR]   # default src
    python3 scripts/check_decl_after_stmt.py --self-test

Exit 1 on any finding or parse error. Without clang it prints SKIP and exits
0 locally, but fails when CI is set.
"""
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHIM = ROOT / "scripts" / "clang_shim"
GBDK = Path(os.environ.get("GBDK") or os.environ.get("GBDK_HOME") or Path.home() / "gbdk")
ASM = re.compile(r"__asm\b(?!__).*?__endasm\s*;", re.S)
WARN = re.compile(r"<stdin>:(\d+):(\d+): warning: mixing declarations and code")
ERR = re.compile(r"<stdin>:(\d+):(\d+): error: (.*)")
# SDCC keywords and storage classes that mean nothing to a syntax check.
DEFINES = [
    "-D__PORT_sm83", "-D__TARGET_gb", "-D__SDCC", "-D__SDCC_VERSION_MAJOR=4",
    "-DBANKED=", "-DNONBANKED=", "-D__banked=", "-D__nonbanked=",
    "-D__critical=", "-D__interrupt=", "-D__at(x)=", "-D__sfr=unsigned char",
    "-D__reentrant=", "-D__nonreentrant=", "-D__naked=", "-D__wparam=",
    "-D__sdcccall(x)=", "-D__preserves_regs(...)=", "-D__z88dk_fastcall=",
    "-D__z88dk_callee=", "-D__trap=", "-D__smallc=",
]


def blank_asm(text):
    return ASM.sub(lambda m: "\n" * m.group(0).count("\n"), text)


def clang_cmd(src_root, file_dir):
    return [
        "clang", "--target=avr", "-mmcu=atmega328p", "-fsyntax-only",
        "-std=c99", "-ffreestanding", "-Wno-everything", "-Wdeclaration-after-statement",
        "-ferror-limit=0", "-x", "c",
        "-I", str(SHIM), "-I", str(src_root), "-I", str(src_root / "generated"),
        "-I", str(GBDK / "include"), "-iquote", str(file_dir),
        "-include", "gb/gb.h", *DEFINES, "-",
    ]


def check_text(text, src_root, file_dir):
    proc = subprocess.run(
        clang_cmd(src_root, file_dir), input=blank_asm(text),
        capture_output=True, text=True)
    lines = text.splitlines()
    warns = [(int(m.group(1)), lines[int(m.group(1)) - 1].strip())
             for m in WARN.finditer(proc.stderr)]
    errs = [(int(m.group(1)), m.group(3)) for m in ERR.finditer(proc.stderr)]
    return warns, errs


def self_test():
    src = ROOT / "src"
    bad = ('#include "core/types.h"\n'
           "void f(u8 x) BANKED {\n"
           "    switch (x) {\n"
           "    case 1: {\n"
           "        u8 a = x;\n"
           "        a++;\n"
           "        u16 dist = a;\n"
           "        (void)dist;\n"
           "    } break;\n"
           "    }\n"
           "}\n")
    good = bad.replace("        u8 a = x;\n        a++;\n        u16 dist = a;\n",
                       "        u8 a = x;\n        u16 dist;\n        a++;\n"
                       "        dist = a;\n")
    asm = ('#include "core/types.h"\n'
           "void g(void) BANKED {\n"
           "    __asm\n        ld a, #1\n    __endasm;\n"
           "}\n")
    w, e = check_text(bad, src, src)
    assert [n for n, _ in w] == [7] and not e, ("bad case missed", w, e)
    w, e = check_text(good, src, src)
    assert not w and not e, ("good case flagged", w, e)
    w, e = check_text(asm, src, src)
    assert not w and not e, ("asm block not blanked", w, e)
    print("[decl-after-stmt] self-test OK")


def main(argv):
    if not shutil.which("clang"):
        if os.environ.get("CI"):
            print("[decl-after-stmt] FAIL: clang not found (required in CI)")
            return 1
        print("[decl-after-stmt] SKIP: clang not found on this host")
        return 0
    if argv[1:] == ["--self-test"]:
        self_test()
        return 0
    src_root = Path(argv[1]).resolve() if len(argv) > 1 else ROOT / "src"
    files = sorted(src_root.rglob("*.c"))

    def run(path):
        return path, check_text(path.read_text(), src_root, path.parent)

    findings = errors = 0
    with ThreadPoolExecutor(max_workers=os.cpu_count() or 4) as pool:
        for path, (warns, errs) in pool.map(run, files):
            rel = path.relative_to(ROOT) if path.is_relative_to(ROOT) else path
            for line, code in warns:
                print(f"{rel}:{line}: declaration after a statement: {code}")
                findings += 1
            for line, msg in errs[:3]:
                print(f"{rel}:{line}: clang could not parse: {msg}")
            errors += bool(errs)
    if findings or errors:
        print(f"[decl-after-stmt] FAIL: {findings} declaration(s) after "
              f"statements, {errors} file(s) unparsed, in {len(files)} files. "
              "Declare locals at the top of their block (#553).")
        return 1
    print(f"[decl-after-stmt] OK: {len(files)} files, no declarations after statements")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
