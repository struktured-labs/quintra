#!/usr/bin/env python3
"""Fail when a test script pokes the MBC cart-RAM registers (#550).

Writing 0x0000 (RAM enable) or 0x4000 (RAM bank) from a PyBoy test changes
the cartridge under the running game and can truncate a suspend save it is
writing. Use scripts/quintra_sram.py, which reads and writes cart RAM through
PyBoy's banked view, pb.memory[bank, addr].
"""
import re
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
# memory[0x0000] = ..., m[0x4000] = ..., memory[0x2000] = ... (ROM bank too)
POKE = re.compile(r"\[\s*0x(0{1,4}|[0-7][0-9a-fA-F]{3})\s*\]\s*=[^=]")


def main():
    bad = []
    for path in sorted(SCRIPTS.rglob("*.py")):
        if path.name in (Path(__file__).name,):
            continue
        for n, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
            code = line.split("#", 1)[0]
            if "memory" in code or re.search(r"\bm\[", code):
                if POKE.search(code):
                    bad.append(f"{path.relative_to(SCRIPTS.parent)}:{n}: {line.strip()}")
    if bad:
        print("[mbc-pokes] FAIL: test scripts write MBC registers (use quintra_sram):")
        print("\n".join("  " + b for b in bad))
        sys.exit(1)
    print("[mbc-pokes] PASS no script writes 0x0000-0x7FFF")


main()
