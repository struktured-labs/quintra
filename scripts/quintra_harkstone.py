"""Harkstone (stage 1's Colossus, #1445) for tests that use it as "a boss".

Harkstone's core is shut except in the 34-tick window after each landing, so
a shot on the shut stone does nothing (harkstone_shot). Tests of other
systems (damage caps, rewards, Convergence, Flag hooks) that shoot the stage-1
Colossus where it stands call hold_open() each frame: the core stays open and
takes hits exactly as an unarmoured Colossus would. Armour itself is pinned by
test_harkstone.py.

The Frost Wyrm (stage 4's, #1505) is armoured the same way: its head opens
only when a bite misses, a throat shot chokes it, or it surfaces. With stage 3
the same helpers hold its head open (wy_open); test_frost_wyrm.py pins the
armour.
"""
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc"))
PUNISH_TICKS = None                      # HK_PUNISH_TICKS, set below from harkstone.h


def _window_addr(rom=ROM):
    noi = Path(rom).with_suffix(".noi").read_text()
    match = re.search(r"DEF _hk_window 0x([0-9A-Fa-f]+)", noi)
    return int(match.group(1), 16) if match else None


HK_WINDOW = _window_addr()


def _wyrm_addr(rom=ROM):
    noi = Path(rom).with_suffix(".noi").read_text()
    match = re.search(r"DEF _wy_open 0x([0-9A-Fa-f]+)", noi)
    return int(match.group(1), 16) if match else None


WY_OPEN = _wyrm_addr()
WYRM_STAGE = 3


def _bog_addr(rom=ROM):
    noi = Path(rom).with_suffix(".noi").read_text()
    match = re.search(r"DEF _bog_open 0x([0-9A-Fa-f]+)", noi)
    return int(match.group(1), 16) if match else None


BOG_OPEN = _bog_addr()     # #1575: Bogheart's valve (stage 5)
BOG_STAGE = 4


def _hydra_heads(rom=ROM):
    noi = Path(rom).with_suffix(".noi").read_text()
    match = re.search(r"DEF _reach_queue 0x([0-9A-Fa-f]+)", noi)
    src = ROOT / "src/game/hydra_huge.c"
    if not match or not src.exists() or "_hh_depth" not in noi:
        return None, None
    # Act IV's shorter tell: until it a head still drifts, shut (#1909), so a
    # head held here is open in every act.
    tell = re.search(r"#define HH_TELL_RAGE\s+(\d+)", src.read_text())
    return int(match.group(1), 16) + 646, int(tell.group(1))


# #1659: the Blood Hydra's idle heads are shut; a head is open from its aim
# through its draw back. HYDRA_HEADS is hydra_huge.c's scratch
# (SCRATCH_GOLEM, 4 bytes a head: x, y, state, timer); a head held at its
# tell's first frame aims, open and still, and never lunges.
HYDRA_HEADS, HYDRA_TELL = _hydra_heads()
# #1909: hits in a row make him furious, and furious he snaps his scales shut.
# Held off, or a test of plain hits meets a guard of its own.
_NOI = Path(ROM).with_suffix(".noi")
HYDRA_FURY = [int(v, 16) & 0xFFFF for v in re.findall(
    r"DEF _hy_(?:streak|fury|guard|took) 0x([0-9A-Fa-f]+)", _NOI.read_text())] if _NOI.exists() else []
HYDRA_STAGE = 7
HH_AIM, HH_DEAD = 1, 5


def _require():
    if HK_WINDOW is None:
        raise RuntimeError(f"{ROM}: no _hk_window symbol; this ROM has no Harkstone")


def hold_open(pb, stage=0):
    """Keep Harkstone's core (or, stage 3, the Frost Wyrm's head; stage 4, Bogheart's valve) open this
    frame (a no-op on other stages)."""
    if stage == WYRM_STAGE and WY_OPEN is not None:
        pb.memory[WY_OPEN] = 60
    if stage == BOG_STAGE and BOG_OPEN is not None:
        pb.memory[BOG_OPEN] = 60
    if stage == 0:
        _require()
        pb.memory[HK_WINDOW] = PUNISH_TICKS


def keep_open(pb, stage=0):
    """Hold the core open on every later pb.tick() of this PyBoy instance."""
    if stage == WYRM_STAGE and WY_OPEN is not None:
        addr, value = WY_OPEN, 60
    elif stage == BOG_STAGE and BOG_OPEN is not None:
        addr, value = BOG_OPEN, 60
    elif stage == HYDRA_STAGE and HYDRA_HEADS is not None:
        tick = pb.tick

        def heads_tick(*args, **kwargs):
            for at in HYDRA_FURY:
                pb.memory[at] = 0
            for k in range(3):
                h = HYDRA_HEADS + k * 4
                if pb.memory[h + 2] != HH_DEAD:
                    pb.memory[h + 2] = HH_AIM
                    pb.memory[h + 3] = HYDRA_TELL
            return tick(*args, **kwargs)

        pb.tick = heads_tick
        return pb
    elif stage != 0:
        return pb
    else:
        _require()
        addr, value = HK_WINDOW, PUNISH_TICKS
    tick = pb.tick

    def open_tick(*args, **kwargs):
        pb.memory[addr] = value
        return tick(*args, **kwargs)

    pb.tick = open_tick
    return pb


def _header_int(name):
    h = (Path(__file__).resolve().parent.parent / "src/game/harkstone.h").read_text()
    return int(re.search(rf"#define {name}\s+(\d+)", h).group(1))


BREATH_EVERY = _header_int("HK_BREATH_EVERY")
PUNISH_TICKS = _header_int("HK_PUNISH_TICKS")      # #1657: 90 (was a stale 34)


def _beat_addr(rom=ROM):
    noi = Path(rom).with_suffix(".noi").read_text()
    match = re.search(r"DEF _hk_beat 0x([0-9A-Fa-f]+)", noi)
    if not match:
        raise RuntimeError(f"{rom}: no _hk_beat symbol")
    return int(match.group(1), 16)


def breathe_next(pb):
    """Make the next decided landing (its cracks, HK_CRACK_TICKS out) a breath
    landing: the core opens. Call before the crack tick."""
    pb.memory[_beat_addr()] = BREATH_EVERY - 1


def guard_next(pb):
    """Make the next decided landing a guard landing: the core stays shut."""
    pb.memory[_beat_addr()] = 0
