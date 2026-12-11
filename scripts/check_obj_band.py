#!/usr/bin/env python3
"""Link gate for #760: no bare HIDE_SPRITES in the C runtime.

game/loop.c turns OBJ off for the bottom HUD band each frame and its VBlank
handler turns it back on. A bare HIDE_SPRITES that lands inside the band is
undone by that restore, so every hide goes through OBJ_HIDE()
(render/obj_band.h), which clears the band's cut flag in the same critical
section.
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
if bad:
    print("[obj-band] FAIL bare HIDE_SPRITES (use OBJ_HIDE(), render/obj_band.h; #760):")
    print("\n".join("  " + b for b in bad))
    sys.exit(1)
print("[obj-band] OK no bare HIDE_SPRITES")
