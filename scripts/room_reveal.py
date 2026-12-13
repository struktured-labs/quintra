"""Boot helpers: wait for the first room to come out from behind the veil.

The class-select boots used to tick a fixed count after the A press, which
silently measured how long room_enter took to paint the Stage 1 foyer. #1071
made that wide paint ~16 frames faster, so every fixed wait ran 16 more
frames of live play (an enemy got a hit in before a test cleared the room,
Will ticked further, ...). Waiting for the veil to drop and then a fixed
number of frames keeps a boot's post-reveal play the same whatever the
paint costs. Each caller passes the post-reveal count its old fixed wait had
on main 62eafef1, so its test sees the room it always saw.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCREEN_ROOM = 5


def _sym(name: str) -> int:
    noi = (ROOT / "rom/working/quintra.noi").read_text()
    return int(re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", noi).group(1), 16) & 0xFFFF


def wait_room_shown(pb, after: int = 0, limit: int = 600, each=None) -> int:
    """Tick until a room screen raises and then drops the LCD veil, then
    `after` more frames. `each(pb)` runs after every tick. Returns the frames
    ticked before the reveal."""
    screen, veil = _sym("_loop_current_screen"), _sym("_palette_veil")
    raised = False
    for n in range(1, limit + 1):
        pb.tick()
        if each:
            each(pb)
        m = pb.memory
        if m[screen] == SCREEN_ROOM and m[veil]:
            raised = True
        elif raised and m[screen] == SCREEN_ROOM and not m[veil]:
            for _ in range(after):
                pb.tick()
                if each:
                    each(pb)
            return n
    raise AssertionError(f"no room came out from behind the veil in {limit} frames")
