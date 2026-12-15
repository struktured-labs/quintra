#!/usr/bin/env python3
"""Fail when a test writes the CGB VRAM bank register itself (#1307).

A test that selects VBK to read attributes, then writes 0 back, can leave
the game on the wrong bank: if a frame ended mid-upload with VBK=1, the
game's next attribute write lands in the tile map (#572's trap, made by the
test; it turned #1288's CI red). Read and write VRAM banks with
scripts/quintra_vram.py instead, which never touches VBK.

A test that sets VBK on purpose, to model a hardware state the game must
survive, says so on that line: `# vbk-intent: <why>`.

    python3 scripts/check_vbk_pokes.py           # gate
    python3 scripts/check_vbk_pokes.py --selftest
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP = {Path(__file__).name, "quintra_vram.py"}
VBK_LIT = r"0[xX][fF][fF]4[fF]"
ALIAS = re.compile(r"^\s*([A-Za-z_]\w*)\s*=\s*" + VBK_LIT + r"\b")
INTENT = "vbk-intent:"


def write_re(names):
    alts = [VBK_LIT] + [re.escape(n) for n in sorted(names)]
    # x[0xFF4F] = v, x[VBK] = v, x[0, 0xFF4F] = v; not == comparisons.
    return re.compile(r"\[\s*(?:\w+\s*,\s*)?(?:" + "|".join(alts)
                      + r")\s*\]\s*=(?!=)")


def scan(name, text):
    lines = text.splitlines()
    names = {m.group(1) for line in lines
             for m in [ALIAS.match(line.split("#", 1)[0])] if m}
    pat = write_re(names)
    for n, line in enumerate(lines, 1):
        code, _, comment = line.partition("#")
        if pat.search(code) and INTENT not in comment:
            yield f"{name}:{n}: {line.strip()}"


def files():
    for path in sorted((ROOT / "scripts").rglob("*.py")):
        if "__pycache__" in path.parts or path.name in SKIP:
            continue
        yield path


def selftest():
    bad = [
        "pb.memory[0xFF4F] = 1",
        "pb.memory[0xff4f]=0",
        "VBK = 0xFF4F\npb.memory[VBK] = 1",
        "m[0xFF4F] = keep",
        "pb.memory[0, 0xFF4F] = 1",
    ]
    good = [
        "x = pb.memory[0xFF4F]",
        "assert pb.memory[0xFF4F] & 1 == 0",
        "if pb.memory[0xFF4F] == 1: pass",
        "pb.memory[0xFF4F] = 1  # vbk-intent: leave the attr bank selected",
        "# pb.memory[0xFF4F] = 1",
        "vram_write(pb, 1, 0x9800, 5)",
    ]
    ok = True
    for src in bad:
        if not list(scan("bad", src)):
            print(f"selftest: missed {src!r}")
            ok = False
    for src in good:
        if list(scan("good", src)):
            print(f"selftest: false alarm on {src!r}")
            ok = False
    print("selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main():
    if "--selftest" in sys.argv[1:]:
        return selftest()
    hits = []
    for path in files():
        hits += scan(path.relative_to(ROOT), path.read_text(errors="replace"))
    if hits:
        print("check_vbk_pokes: tests write VBK (0xFF4F) themselves; use "
              "scripts/quintra_vram.py, or mark a deliberate write "
              "'# vbk-intent: <why>' (#1307):")
        for hit in hits:
            print("  " + hit)
        print(f"check_vbk_pokes: FAIL ({len(hits)})")
        return 1
    print("check_vbk_pokes: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
