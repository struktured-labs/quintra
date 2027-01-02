#!/usr/bin/env python3
"""Record which sound calls a live ROM makes, in order (#2092).

listen(pb, addr) hooks sfx_play (the SFX id), sfx_play_rune (the note's
degree), sfx_play_step and sfx_play_buzz, and returns the list they append
to: ("sfx", id), ("rune", degree), ("step", None), ("buzz", None). A BANKED
function's A register is not its argument at the hook, so only the
unbanked calls carry one. sfx_id(name) reads an SFX_ id from sfx.h.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def sfx_id(name):
    body = (ROOT / "src/audio/sfx.h").read_text().split("enum {", 1)[1].split("};", 1)[0]
    return re.findall(r"^\s*(SFX_[A-Z_0-9]+)", body, re.M).index(name)


def listen(pb, addr):
    heard = getattr(pb, "_quintra_heard", None)
    if heard is not None:
        return heard
    heard = []
    for name, tag, arg in (("_sfx_play", "sfx", True), ("_sfx_play_rune", "rune", True),
                           ("_sfx_play_step", "step", False),
                           ("_sfx_play_buzz", "buzz", False)):
        at = addr(name)
        pb.hook_register(at >> 16, at & 0xFFFF,
                         lambda ctx, tag=tag, arg=arg: heard.append(
                             (tag, pb.register_file.A if arg else None)), None)
    pb._quintra_heard = heard
    return heard
