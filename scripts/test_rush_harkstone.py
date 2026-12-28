#!/usr/bin/env python3
"""Boss Rush fight 1: Harkstone's hits cost HP and its stone opens (#1642).

A playtester on beta124 found Boss Rush fight 1 (stage-1 Harkstone) both
"invincible" and harmless. Both came from the #1445 overhaul, tuned for the
campaign fight: a 17% hit share that soaks a 1-damage Harkstone hit to 0
five times in six (it still flashes, sounds and grants i-frames), and a
shut stone that opens on one landing in seven. Boss Rush now takes its own
share (RUSH_HARKSTONE_PCT, fight_relief.c) and cadence
(HK_BREATH_EVERY_RUSH, harkstone.h); the campaign fight keeps both.

Live ROM, the stage-1 arena with rush_state poked live (as
test_colossus_relief does for the stage-7 rush share):

  1. Hit share, measured per hero (test_colossus_relief.measure): Boss
     Rush takes RUSH_HARKSTONE_PCT with each hero's stage-1 cut; the
     campaign control keeps 17 (17, 22, 9, 17, 12).
  2. Cadence: from a known beat, the stone opens on every
     HK_BREATH_EVERY_RUSH-th landing in Boss Rush, and on none of the
     same landings in the campaign (one in HK_BREATH_EVERY).

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_rush_harkstone.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import test_colossus_relief as cr  # noqa: E402
from quintra_harkstone import _header_int  # noqa: E402
from test_boss_identity import PL, addr, enter_boss  # noqa: E402

RELIEF = (ROOT / "src/game/fight_relief.c").read_text()


def relief_int(name):
    return int(re.search(rf"#define {name} +(\d+)", RELIEF).group(1))


RUSH_PCT = relief_int("RUSH_HARKSTONE_PCT")
CAMPAIGN_PCT = relief_int("HARKSTONE_PCT")      # #1657: the table's first entry
CUTS = {2: relief_int("CORVIN_CRYSTAL_PCT"), 1: relief_int("SAURAN_HARK_PCT"),
        0: relief_int("WOLFKIN_HARK_PCT")}
RUSH_EVERY = _header_int("HK_BREATH_EVERY_RUSH")
CAMPAIGN_EVERY = _header_int("HK_BREATH_EVERY")
HK_BEAT, HK_WINDOW, HK_NOISE = addr("_hk_beat"), addr("_hk_window"), addr("_hk_noise")
LANDINGS = 2 * RUSH_EVERY
failures = 0


def check(ok, msg):
    global failures
    print(("PASS " if ok else "FAIL ") + msg)
    failures += not ok


def share(cls, base):
    """fight_colossus_soak's stage-1 share for class_id `cls`."""
    v = base
    if cls in (2, 4):                      # Corvin and Vespine: 3/4
        v = (v * 3) >> 2
    if cls in CUTS:                        # hero_stage_cut, stage 0
        v = v * CUTS[cls] // 100
    return v


def measured(pb, cls):
    """The share one planted shot keeps. A stone landing can carry the hero
    off the shot's line mid-flight: then plant again (a few tries)."""
    home = pb.memory[PL]
    pb.memory[PL] = cls
    try:
        for attempt in range(4):
            try:
                raw, lost, carry = cr.measure(pb)
                return (100 * lost + carry) / raw
            except AssertionError:
                if attempt == 3:
                    raise
                for _ in range(30):
                    pb.tick()
    finally:
        pb.memory[PL] = home


def hold(pb):
    mem = pb.memory
    mem[PL + 15] = 60                      # i-frames: the probe must not die
    mem[PL + 2] = mem[PL + 1]              # full HP
    mem[HK_NOISE] = 0                      # a full meter jumps at the hero


def wait_jump(pb, boss, limit=400):
    start = pb.memory[boss + 15]
    for f in range(limit):
        hold(pb)
        pb.tick()
        if pb.memory[boss + 15] != start:
            return
    raise AssertionError("the stone never jumped")


def opened(pb, boss):
    """From a fresh beat, which of the next LANDINGS landings open."""
    wait_jump(pb, boss)
    pb.memory[HK_BEAT] = 0                 # the next decided landing is beat 1
    out = []
    for _ in range(LANDINGS):
        wait_jump(pb, boss)
        pb.tick()
        out.append(pb.memory[HK_WINDOW] > 0)
    return out


def real_rush_spawn_beat():
    """hk_beat as a real Boss Rush (title B, reveal A) spawns fight 1.

    The other checks poke rush_state into a campaign arena; this one boots
    the rush itself, so it also pins rush_active being set before
    harkstone_spawn seeds hk_beat = BREATH_EVERY() - 1 (the first decided
    landing opens). The beat only moves at a crack tick, long after the
    giant appears, so the frame after it reads the spawn value."""
    import test_boss_rush as tb
    e = tb.Emu()
    try:
        assert tb.start_rush(e) is not False, "the Boss Rush did not start"
        if e.until(lambda: e.giant() is not None, 1200) < 0:
            raise AssertionError("no fight-1 giant after the reveal page")
        # PyBoy's frame can end between the giant's first bytes and the line
        # that seeds the beat: read it a frame later. It is a crack tick, long
        # after, that moves it.
        e.pb.tick()
        return e.m[tb.RUSH_STATE], e.m[HK_BEAT]
    finally:
        e.pb.stop(save=False)


def main():
    rush, beat = real_rush_spawn_beat()
    check(rush != 0 and beat == RUSH_EVERY - 1,
          f"a real Boss Rush spawns Harkstone at beat {beat} (want {RUSH_EVERY - 1}, "
          f"rush_state {rush}): its first landing opens")
    # The share formula reproduces the campaign's pinned per-hero values.
    assert tuple(share(c, CAMPAIGN_PCT) for c in range(5)) == cr.CLASS_PCT[0], (
        "share() no longer mirrors fight_colossus_soak's stage-1 cuts")
    pb, boss = enter_boss(0, keep_open=True)
    try:
        for cls in range(5):
            pb.memory[cr.RUSH_STATE] = cr.RUSH_LIVE
            got = measured(pb, cls)
            pb.memory[cr.RUSH_STATE] = 0
            want = share(cls, RUSH_PCT)
            check(got == want, f"Boss Rush, class {cls}: a Harkstone hit keeps {got:g}% "
                               f"(want {want}%)")
            got = measured(pb, cls)
            want = share(cls, CAMPAIGN_PCT)
            check(got == want, f"campaign, class {cls}: keeps {got:g}% (want {want}%)")
    finally:
        pb.stop(save=False)
    for rush in (True, False):
        pb, boss = enter_boss(0, keep_open=True)
        try:
            pb.memory[cr.RUSH_STATE] = cr.RUSH_LIVE if rush else 0
            got = opened(pb, boss)
            pb.memory[cr.RUSH_STATE] = 0
        finally:
            pb.stop(save=False)
        if rush:
            want = [(n + 1) % RUSH_EVERY == 0 for n in range(LANDINGS)]
            check(got == want, f"Boss Rush: the stone opens on one landing in {RUSH_EVERY} "
                               f"({got})")
        else:
            # #1657: the campaign opens on one landing in HK_BREATH_EVERY
            # too (3 since #1657; it was 7).
            want = [(n + 1) % CAMPAIGN_EVERY == 0 for n in range(LANDINGS)]
            check(got == want, f"campaign: the stone opens on one landing in "
                               f"{CAMPAIGN_EVERY} ({got})")
    print(f"test_rush_harkstone: {'PASS' if not failures else 'FAIL'} ({failures} failure(s))")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
