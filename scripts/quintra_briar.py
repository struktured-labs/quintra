"""Briar Crown (stage 2's Colossus, #1467) for tests that use it as "a boss".

The crown is shut (briar_crown.c) except while it blooms, so a hit on the
shut crown does nothing. Tests of other systems that kill or damage the
stage-2 Colossus call hold_open() each frame, or keep_open() once: the crown
then takes hits as the unarmoured Serpent's hood did. The armour itself is
pinned by test_serpent_tail_shield.py and test_briar_crown.py.
"""
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc"))
BRIAR_STAGE = 1
OPEN_TICKS = 60


def _addr(name, rom=ROM):
    noi = Path(rom).with_suffix(".noi").read_text()
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", noi)
    return int(match.group(1), 16) if match else None


BR_BLOOM = _addr("_br_bloom")


def _require():
    if BR_BLOOM is None:
        raise RuntimeError(f"{ROM}: no _br_bloom symbol; this ROM has no Briar Crown")


def hold_open(pb, stage=BRIAR_STAGE):
    """Keep Briar Crown's crown open this frame (a no-op off stage 2)."""
    if stage == BRIAR_STAGE:
        _require()
        pb.memory[BR_BLOOM] = OPEN_TICKS


def hold_shut(pb):
    _require()
    pb.memory[BR_BLOOM] = 0


def keep_open(pb, stage=BRIAR_STAGE):
    """Hold the crown open on every later pb.tick() of this PyBoy instance."""
    if stage != BRIAR_STAGE:
        return pb
    _require()
    tick = pb.tick

    def open_tick(*args, **kwargs):
        pb.memory[BR_BLOOM] = OPEN_TICKS
        return tick(*args, **kwargs)

    pb.tick = open_tick
    return pb
