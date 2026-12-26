#!/usr/bin/env python3
"""The Will bar on the glass is the real charge, in a straight line (#1814).

Carmelo saw the bar "go to like 50 percent then fill up". The fill used to
ease one pixel a beat after the charge, and a bank's strobe and the A MAX
words hid it while the next tier was already filling.

Every frame of a charge is read from VRAM and set beside player.will_charge:
- the fill never goes down while the charge climbs;
- it is charge * 21 / max within one pixel, and never climbs more than one
  pixel for one pixel's worth of charge;
- a stored tier flashes the bar for a moment, and the bar is back near empty;
- the A MAX words never cover a bar that is filling.
Slowest and fastest charger, mastery 1 and 4, one tier and four; then the
refill under the recast padlock, a MAX fired while A MAX is up, and a resume
from the Pack and from the Compass.

  QUINTRA_WILL_CSV=file python scripts/test_will_bar_linear.py --measure
"""
import os
import sys

from test_picsean_tide_vortex import boot, fire_max
from test_will_bar import cells, check, fill, solid
from test_will_mastery_hud import LANE, LOCKED, hold, quiet, shown
from test_will_max import (
    LEVEL_OFFSET, MAXWILL_OFFSET, PLAYER, SCREEN, WILL_OFFSET, addr, press,
)

STEPS = 21
CHARGE, LEVEL = PLAYER + WILL_OFFSET, PLAYER + LEVEL_OFFSET
MASTERY, OWNED, SPD = PLAYER + MAXWILL_OFFSET, PLAYER + 44, PLAYER + 7
SCREEN_PLAY = 5
A_MAX = (84, 8, 87, 84, 66, 8)
LAG = 5                 # frames between a new charge and its pixels
FLASH_FRAMES = 12       # a bank may hide the bar this long
MEASURE = "--measure" in sys.argv
CSV = os.environ.get("QUINTRA_WILL_CSV")
rows_out = []


class Row:
    def __init__(self, pb):
        self.charge, self.level = pb.memory[CHARGE], pb.memory[LEVEL]
        self.top = 90 + 30 * self.level
        cap = 1 + bin(pb.memory[OWNED] & 7).count("1")
        self.real = (STEPS if self.level >= cap
                     else self.charge * STEPS / self.top)
        words = tuple(pb.memory[0, LANE - 2 + i] for i in range(6))
        self.locked = (shown(pb) or (0,))[0] == LOCKED
        self.fill = None
        if words == A_MAX:
            self.cover = "words"
        elif cells(pb) is None:
            self.cover = "other"
        elif solid(pb):
            self.cover = "flash"
        else:
            self.cover, self.fill = "bar", fill(pb)


def record(pb, name, frames, until=None):
    rows = []
    for _ in range(frames):
        hold(pb)
        rows.append(Row(pb))
        if until and until(rows):
            break
    for i, r in enumerate(rows):
        rows_out.append((name, i, r.level, r.charge, r.top, f"{r.real:.2f}",
                         "" if r.fill is None else r.fill, r.cover,
                         int(r.locked)))
    return rows


def tiers(rows):
    """The rows split where a tier is stored or spent."""
    out = [[rows[0]]]
    for a, b in zip(rows, rows[1:]):
        if b.level != a.level or b.charge < a.charge:
            out.append([])
        out[-1].append(b)
    return out


def judge(name, rows, cap):
    bad = []
    split = tiers(rows)
    before_level = split[0][0].level
    for part in split:
        level = part[0].level
        filling = level < cap
        if part is not split[0] and level > before_level:
            at = next((i for i, r in enumerate(part)
                       if r.cover == "flash"), 99)
            n = sum(r.cover == "flash" for r in part[:40])
            if at > LAG or n < 6:
                bad.append(f"{name} tier {level}: stored, flashed at +{at} "
                           f"for {n} frames")
        before_level = level
        covered = [r for r in part if r.fill is None]
        off = [0.0]
        jump = 0
        last = None
        for i, r in enumerate(part):
            if r.fill is None:
                continue
            if i >= LAG:            # the lane has had its turn since the bank
                near = [q.real for q in part[i - LAG:i + 1]]
                off.append(max(min(near) - r.fill, r.fill - max(near), 0))
            elif filling and r.fill > r.real + 1 and last is not None:
                off.append(r.fill - r.real)
            if last is not None and i >= LAG:
                j, before = last
                gained = r.real - part[max(0, j - LAG)].real
                jump = max(jump, r.fill - before - gained)
                if r.fill < before:
                    bad.append(f"{name} tier {level}: fell {before} to "
                               f"{r.fill}")
            if i >= LAG:
                last = (i, r.fill)
        first = next((r for r in part[LAG:] if r.fill is not None), None)
        words = sum(r.cover == "words" for r in part)
        print(f"[will-linear]      {name:28s} tier {level}: {len(part):3d} "
              f"frames to {part[-1].charge}/{part[0].top}, hidden "
              f"{len(covered)} (words {words}), first seen at "
              f"{first.fill if first else '-'} (real "
              f"{first.real if first else 0:.1f}), off by {max(off):.1f} px")
        if max(off) > 1:
            bad.append(f"{name} tier {level}: {max(off):.1f} px from the "
                       "charge")
        if jump > 1:
            bad.append(f"{name} tier {level}: jumped {jump:.1f} px more than "
                       "the charge did")
        if filling and words > 1:
            bad.append(f"{name} tier {level}: words hid a filling bar for "
                       f"{words} frames")
        if filling and len(covered) - words > FLASH_FRAMES:
            bad.append(f"{name} tier {level}: a flash hid a filling bar for "
                       f"{len(covered) - words} frames")
    if MEASURE:
        for b in bad:
            print(f"[will-linear] BAD  {b}")
    else:
        assert not bad, "\n".join(bad)
        check(f"{name}: a straight line", True)
    return bad


def full(cap):
    count = [0]

    def done(rows):
        count[0] += rows[-1].level >= cap
        return count[0] > 60
    return done


def start(pb, spd, mastery, owned):
    pb.memory[OWNED], pb.memory[SPD] = owned, spd
    pb.memory[MASTERY] = mastery
    pb.memory[LEVEL] = 0
    for _ in range(200):          # empty, and nothing left over the lane
        pb.memory[CHARGE] = 0
        hold(pb)
    return 1 + bin(owned & 7).count("1")


def fills(pb):
    bad = []
    for label, spd in (("slowest", 4), ("fastest", 12)):
        for mastery in (1, 4):
            for owned in (0, 7):
                cap = start(pb, spd, mastery, owned)
                rows = record(pb, f"{label} L{mastery}, {cap} tier"
                              f"{'s' * (cap > 1)}", 3000, full(cap))
                assert rows[-1].level == cap, "the gauge never filled"
                bad += judge(f"{label} L{mastery}, {cap} tier"
                             f"{'s' * (cap > 1)}", rows, cap)
    return bad


def padlock(pb):
    """Fire the MAX: the lane refills while the recast padlock is up."""
    bad = []
    for mastery in (1, 4):
        cap = start(pb, 12, mastery, 0)
        record(pb, "-", 3000, lambda r: r[-1].level == cap)
        for _ in range(240):
            hold(pb)
        fire_max(pb)
        rows = record(pb, f"padlock L{mastery}", 3000, full(cap))
        assert any(r.locked for r in rows), "the padlock never showed"
        bad += judge(f"padlock L{mastery}", rows, cap)
        for _ in range(400):
            hold(pb)
    return bad


def fired_under_words(pb):
    cap = start(pb, 12, 1, 0)
    record(pb, "-", 3000, lambda r: r[-1].cover == "words")
    fire_max(pb)
    assert pb.memory[LEVEL] == 0, "the MAX did not fire"
    rows = record(pb, "fired under A MAX", 3000, full(cap))
    bad = judge("fired under A MAX", rows, cap)
    for _ in range(400):
        hold(pb)
    return bad


def resume(pb, button):
    """Open and close a page with the bar half full."""
    cap = start(pb, 4, 4, 0)
    rows = record(pb, "-", 3000, lambda r: r[-1].charge >= 45)
    press(pb, button)
    for _ in range(240):
        pb.tick()
        if pb.memory[SCREEN] != SCREEN_PLAY:
            break
    assert pb.memory[SCREEN] != SCREEN_PLAY, f"{button} opened nothing"
    pb.tick(60)
    for _ in range(20):
        if pb.memory[SCREEN] == SCREEN_PLAY:
            break
        press(pb, button)
        pb.tick(40)
    assert pb.memory[SCREEN] == SCREEN_PLAY, f"{button} did not close"
    for _ in range(240):
        if cells(pb):
            break
        hold(pb)
    pb.tick(4)
    rows = record(pb, f"after {button}", 3000, full(cap))
    return judge(f"after {button}", rows, cap)


def main():
    pb = boot(3, maxwill=1)
    bad = []
    try:
        quiet(pb)
        bad += fills(pb)
        bad += padlock(pb)
        bad += fired_under_words(pb)
        for button in ("start", "select"):
            bad += resume(pb, button)
    finally:
        pb.stop(save=False)
        if CSV:
            with open(CSV, "w") as f:
                f.write("case,frame,tier,charge,max,real_px,shown_px,cover,"
                        "locked\n")
                f.writelines(",".join(map(str, r)) + "\n"
                             for r in rows_out if r[0] != "-")
    if MEASURE:
        print(f"[will-linear] {len(bad)} faults")
        return
    print("[will-linear] PASS the bar is the charge, in a straight line")


if __name__ == "__main__":
    main()
