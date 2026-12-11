#!/usr/bin/env python3
"""Link gate for #760: no bare HIDE_SPRITES, and the STAT vector is ours.

game/loop.c turns OBJ off for the bottom HUD band each frame and its VBlank
handler turns it back on. A bare HIDE_SPRITES that lands inside the band is
undone by that restore, so every hide goes through OBJ_HIDE()
(render/obj_band.h), which clears the band's cut flag in the same critical
section.

Given the ROM base path (rom/working/quintra), it also checks that the STAT
vector at 0x48 is `jp _obj_band_isr`. The ISR is a raw vector (gb/isr.h);
any GBDK module that pulls in the LCD dispatcher (add_LCD, remove_LCD)
writes its own jump there, and the linker only warns about the double write.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
bad = []
for p in sorted((ROOT / "src").rglob("*.[ch]")):
    if "generated" in p.parts or p.name == "obj_band.h":
        continue
    text = p.read_text(errors="replace")
    # Blank out /* */ comments, keeping line numbers.
    text = re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=re.S)
    for n, line in enumerate(text.splitlines(), 1):
        code = line.split("//", 1)[0]
        if re.search(r"\bHIDE_SPRITES\b", code):
            bad.append(f"{p.relative_to(ROOT)}:{n}: {line.strip()}")
if len(sys.argv) > 1:
    base = Path(sys.argv[1])
    m = re.search(r"DEF _obj_band_isr 0x([0-9A-Fa-f]+)", base.with_suffix(".noi").read_text())
    vec = base.with_suffix(".gbc").read_bytes()[0x48:0x4B]
    if not m:
        bad.append("no _obj_band_isr symbol in the .noi")
    else:
        isr = int(m.group(1), 16)
        want = bytes((0xC3, isr & 0xFF, (isr >> 8) & 0xFF))
        if isr > 0x3FFF or vec != want:
            bad.append(f"STAT vector 0x48 is {vec.hex()}, not jp _obj_band_isr ({want.hex()}): "
                       "something linked GBDK's LCD dispatcher (add_LCD/remove_LCD)")
if bad:
    print("[obj-band] FAIL (#760; a bare HIDE_SPRITES must be OBJ_HIDE(), render/obj_band.h):")
    print("\n".join("  " + b for b in bad))
    sys.exit(1)
print("[obj-band] OK no bare HIDE_SPRITES" + ("; STAT vector -> obj_band_isr" if len(sys.argv) > 1 else ""))
