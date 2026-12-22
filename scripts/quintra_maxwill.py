"""Shared PyBoy helper: start a Wolfkin fixture at full max-Will mastery.

A new run starts at L1, where Wolfkin (levelled since #1682) banks his first
Will pip in about 1.2 s instead of 3. In a fixture that is not about
Will, that turns an A press into the MAX, or puts the MAX hint on the HUD row
under test. pin_full_art() gives the run the L4 clock and art those contracts
were written against. scripts/test_will_max_levels.py owns L1-L4.
"""
import re
from functools import lru_cache
from pathlib import Path

MAXWILL_OFFSET = 49      # player.maxwill_level; maxwill_xp (u16) follows
MAXWILL_MAX = 4
CLASS_WOLFKIN = 0


@lru_cache(maxsize=None)
def _player(rom):
    noi = Path(rom).with_suffix(".noi").read_text()
    return int(re.search(r"DEF _player 0x([0-9A-Fa-f]+)", noi).group(1), 16)


def settle_full_art(pb, rom, ticks):
    """Tick, holding the pin on every frame: run_init may still overwrite the
    first ones, and Will charges from the room's first frame."""
    for _ in range(ticks):
        pin_full_art(pb, rom)
        pb.tick()
    pin_full_art(pb, rom)


def pin_full_art(pb, rom):
    """Call once run_init has filled the player; a later pin keeps whatever
    Will the L1 clock already banked (settle_full_art avoids that). Only Wolfkin is pinned: he is the default hero, and
    the fixtures that pick another one already run on that hero's L1 clock."""
    player = _player(rom)
    if pb.memory[player] != CLASS_WOLFKIN:
        return
    pb.memory[player + MAXWILL_OFFSET] = MAXWILL_MAX
    pb.memory[player + MAXWILL_OFFSET + 1] = 0
    pb.memory[player + MAXWILL_OFFSET + 2] = 0
