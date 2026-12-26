#!/usr/bin/env python3
"""Max-Will mastery on the HUD: the 4-pip strip and the recast-lock cue (#1683).

Spec: docs/superpowers/specs/2026-11-21-max-will-levels.md §3.5, §3.8.

The Will digit's window cell also holds four stacked pips, one per mastery
level (player.maxwill_level). Checks on the live ROM:
- a new run shows one pip; Continue at L3 shows three, with no blink;
- a kill at the XP threshold carries the cap up, L1 to L4; each cap-up blinks
  only the newest pip, then leaves it lit, and plays SFX_WILL;
- the digit still reads the stored tier beside any number of pips;
- while the recast lock holds, a padlock replaces the digit and the full bars
  are drawn dark, with the pips still lit; both lift when the lock ends;
- in the Harkstone arena, whose body owns the lane's palette, the padlock and
  the pips still read, and the lock never repaints that palette;
- the lock does not come back when the 16-bit frame counter wraps;
- a lane with no tier stored uploads the tile zero times, and the strip owns no OAM;
- the strip survives SELECT (the Compass overwrites its tile slot).

  QUINTRA_SHOT_DIR=dir python scripts/test_will_mastery_hud.py
"""
import io
import os

from pyboy import PyBoy

from quintra_vignettes import reach_title
from test_picsean_tide_vortex import COUNT, arm, boot, fire_max, make_crawler
from test_will_max import (
    LEVEL_OFFSET, MAXWILL_OFFSET, MAXWILL_XP_OFFSET, PLAYER, ROM, SCREEN,
    WILL_OFFSET, addr, clear_arena, press, put16,
)
from test_will_max_levels import dump_sram, forge

LEVEL = PLAYER + MAXWILL_OFFSET
XP = PLAYER + MAXWILL_XP_OFFSET
FRAME = addr("_loop_frame_counter")
READY = addr("_picsean_vortex_ready_at")
SLOW = addr("_picsean_vortex_slow_charge")
LANE = 0x9C00 + 12
TILE = 123                       # HUD_WILL_TIER, bank 0
TILE_DATA = 0x9000 + TILE * 16
XP_NEED = {1: 80, 2: 160, 3: 280}
SCREEN_MAP = 8                   # game/screen.h
SHOT_DIR = os.environ.get("QUINTRA_SHOT_DIR")
# hud_tiles.c digits 0..4, one byte per row.
DIGIT = {
    0: (0, 0x38, 0x44, 0x44, 0x44, 0x44, 0x38, 0),
    1: (0, 0x10, 0x30, 0x10, 0x10, 0x10, 0x38, 0),
    2: (0, 0x38, 0x44, 0x04, 0x18, 0x20, 0x7C, 0),
    3: (0, 0x38, 0x44, 0x18, 0x04, 0x44, 0x38, 0),
    4: (0, 0x08, 0x18, 0x28, 0x7C, 0x08, 0x08, 0),
}
LOCKED = 5
PADLOCK = (0x70, 0x88, 0x88, 0xF8, 0xD8, 0xD8, 0xF8, 0)


def check(label, ok, detail=""):
    assert ok, f"{label}: {detail}"
    print(f"[will-mastery-hud] ok   {label}{' ' + detail if detail else ''}")


LENT = addr("_hud_lent")


def tile(pb):
    return tuple(pb.memory[0, TILE_DATA + i] for i in range(16))


def expect(tier, pips, style="plain"):
    """The digit cell. A stored tier hops a pixel up over a glowing line and
    a bank inverts it (#1740); the pips never move."""
    out = []
    rows = PADLOCK if tier == LOCKED else [r << 1 for r in DIGIT[tier]]
    for y, row in enumerate(rows):
        lo = hi = row
        if style == "hop":
            hi = rows[y + 1] if y < 7 else 0
            lo = 0xF8 if y == 7 else hi
        elif style == "invert":
            lo = hi = row ^ 0xF8
        pip = 3 if y in (6, 4, 2, 0) and (6 - y) // 2 < pips else 0
        out += [lo | (0 if tier == LOCKED else pip), hi | pip]
    return tuple(out)


def gold(t, tier):
    """The same cell with its ink in colour 2."""
    out = []
    for lo, hi in zip(t[::2], t[1::2]):
        ink = lo & hi | (hi if tier == LOCKED else 0)
        out += [lo & ~ink, ink]
    return tuple(out)


def shown(pb):
    """(tier, pips) on the glass, or None when the lane is not the meter."""
    # Beside a boss that wears palette 5 the lane is on 7, in gold (#1842).
    lent = pb.memory[LENT] & 1
    if pb.memory[0, LANE] != TILE or pb.memory[1, LANE] != (7 if lent else 5):
        return None
    t = tile(pb)
    ink = gold if lent else lambda t, _: t
    for tier in range(6):
        for pips in range(5):
            if t == ink(expect(tier, pips), tier) or tier != LOCKED and t in (
                    ink(expect(tier, pips, "hop"), tier), ink(expect(tier, pips, "invert"), tier)):
                return tier, pips
    return None


def rgb(pb, x0, x1):
    return [p[:3] for p in pb.screen.image.crop((x0, 136, x1, 144)).getdata()]


def brightest(pb):
    """The three charge bars (window columns 13..15)."""
    return max(sum(p) for p in rgb(pb, 104, 128))


def pip_colour(pb):
    return set(rgb(pb, 102, 104)) - {(0, 0, 0)}


def hold(pb, n=1):
    for _ in range(n):
        pb.memory[PLAYER + 2] = pb.memory[PLAYER + 1]
        pb.memory[PLAYER + 15] = 200
        pb.tick()


def settle(pb, want, frames=240):
    for _ in range(frames):
        if shown(pb) == want:
            return True
        hold(pb)
    return False


def shot(pb, name):
    if SHOT_DIR:
        os.makedirs(SHOT_DIR, exist_ok=True)
        pb.screen.image.resize((640, 576), 0).save(
            os.path.join(SHOT_DIR, f"{name}.png"))


def quiet(pb, tier=0, charge=0):
    """A flat empty court with the lane owned by the meter."""
    pb.tick(30)
    clear_arena(pb)
    pb.memory[COUNT] = 0
    pb.memory[SLOW] = 0
    pb.memory[PLAYER + WILL_OFFSET] = charge
    pb.memory[PLAYER + LEVEL_OFFSET] = tier


def new_run_and_cap_ups():
    pb = boot(3, maxwill=None)
    try:
        quiet(pb)
        check("a new run shows one pip", settle(pb, (0, 1)), f"{shown(pb)}")
        shot(pb, "l1")
        for level in (1, 2, 3):
            # The cast pays +2 XP and the kill +1: the kill is the crossing.
            quiet(pb)
            put16(pb, XP, XP_NEED[level] - 3)
            assert settle(pb, (0, level)), shown(pb)
            make_crawler(pb, 10, 96, 60, hp=1)
            pb.memory[COUNT] = 1
            pb.memory[PLAYER + WILL_OFFSET] = 90
            pb.memory[PLAYER + LEVEL_OFFSET] = 1
            put16(pb, PLAYER + 9, 72)
            put16(pb, PLAYER + 11, 60)
            fire_max(pb)
            seen = []
            for _ in range(200):
                hold(pb)
                now = shown(pb)
                if now and (not seen or seen[-1] != now[1]):
                    seen.append(now[1])
            check(f"L{level} -> L{level + 1} cap", pb.memory[LEVEL] == level + 1,
                  f"level={pb.memory[LEVEL]}")
            blinks = seen.count(level + 1)
            check(f"L{level + 1} blinks only its own pip and stays lit",
                  set(seen) == {level, level + 1} and seen[-1] == level + 1
                  and blinks >= 3, f"pips over time {seen}")
            shot(pb, f"l{level + 1}")
    finally:
        pb.stop(save=False)


def cap_up_sound():
    """SFX_WILL plays with the pip: hook sfx_play and read its argument."""
    import re
    from test_will_max import NOI
    m = re.search(r"DEF _sfx_play 0x([0-9A-Fa-f]+)", NOI)
    full = int(m.group(1), 16)
    bank, at = full >> 16, full & 0xFFFF
    header = open(os.path.join(os.path.dirname(__file__), "..", "src",
                               "audio", "sfx.h")).read()
    body = re.search(r"enum[^{]*\{([^}]*SFX_WILL,[^}]*)\}", header).group(1)
    names = [n.strip() for n in re.sub(r"//[^\n]*|/\*.*?\*/", "", body,
                                       flags=re.S).split(",") if n.strip()]
    assert not any("=" in n for n in names[1:]), "sfx enum has explicit values"
    want = [n.split("=")[0].strip() for n in names].index("SFX_WILL")
    pb = boot(3, maxwill=1)
    played = []
    try:
        quiet(pb)
        put16(pb, XP, 79)
        settle(pb, (0, 1))

        def on_play(_):
            played.append(pb.register_file.A)    # home call, u8 id in A
        pb.hook_register(bank, at, on_play, None)
        pb.memory[PLAYER + WILL_OFFSET] = 90
        pb.memory[PLAYER + LEVEL_OFFSET] = 1
        fire_max(pb)
        hold(pb, 4)
        check("the cap-up plays SFX_WILL",
              want in played, f"SFX_WILL={want} played={played}")
    finally:
        pb.stop(save=False)


def digits():
    pb = boot(3, maxwill=2)
    try:
        for tier in range(5):
            quiet(pb, tier=tier)
            pb.memory[PLAYER + 44] = 0x07        # Waygear: cap 4 tiers
            check(f"tier {tier} reads beside two pips", settle(pb, (tier, 2)),
                  f"{shown(pb)}")
    finally:
        pb.stop(save=False)


def lock_cue():
    pb = boot(3, maxwill=4)
    try:
        quiet(pb, tier=1, charge=90)
        assert settle(pb, (1, 4))
        hold(pb, 70)     # past the blink of the fixture's cap poke
        ready, pips = brightest(pb), pip_colour(pb)
        shot(pb, "ready")
        # Hold the lock 60 frames out with the bar still full.
        put16(pb, READY, (pb.memory[FRAME] | pb.memory[FRAME + 1] << 8) + 60)
        pb.memory[SLOW] = 1
        hold(pb, 6)
        locked = brightest(pb)
        pips_locked = pip_colour(pb)
        shot(pb, "locked")
        check("a held lock dims a full bar", locked < ready * 0.7,
              f"brightest {ready} -> {locked}")
        check("a padlock replaces the digit and the pips stay bright",
              shown(pb) == (LOCKED, 4) and pips and pips_locked
              and min(map(sum, pips_locked)) > 2 * locked,
              f"{shown(pb)} {pips_locked}")
        n = 0
        while brightest(pb) != ready and n < 120:
            hold(pb)
            n += 1
        check("the lane brightens when the lock ends", 40 <= n <= 66,
              f"after {n} frames")
        check("the digit is back", settle(pb, (1, 4), 4), f"{shown(pb)}")
        # Nine minutes on, the 16-bit compare flips. SLOW is the ROM's own
        # here (never poked back to 0), so a flag left armed would lock again.
        put16(pb, READY, (pb.memory[FRAME] | pb.memory[FRAME + 1] << 8)
              - 0x8010)
        hold(pb, 10)
        check("a wrapped counter does not lock the MAX again",
              shown(pb) == (1, 4) and brightest(pb) == ready
              and pb.memory[SLOW] == 0, f"{shown(pb)} {brightest(pb)}")

        # A real cast: empty gauge, lock armed, lane dark.
        arm(pb)
        settle(pb, (1, 4))
        fire_max(pb)
        hold(pb, 6)
        check("a real MAX locks the lane", pb.memory[SLOW] == 1
              and shown(pb) == (LOCKED, 4) and brightest(pb) < ready * 0.7,
              f"{shown(pb)} {brightest(pb)}")
    finally:
        pb.stop(save=False)


def boss_arena():
    """Harkstone's body re-asserts BG palette 5 every 8 ticks."""
    from test_boss_identity import enter_boss
    pb, _ = enter_boss(0, keep_open=True)
    try:
        pb.memory[LEVEL] = 3
        pb.memory[SLOW] = 0
        for _ in range(600):
            pb.memory[PLAYER + WILL_OFFSET] = 90
            pb.memory[PLAYER + LEVEL_OFFSET] = 1
            hold(pb)
            if _ > 120 and shown(pb) == (1, 3):
                break
        lit = pip_colour(pb)
        check("the pips read in a BG-Colossus arena", shown(pb) == (1, 3)
              and len(lit) == 1 and min(map(sum, lit)) > 300,    # gold on black
              f"{shown(pb)} {lit}")
        put16(pb, READY, (pb.memory[FRAME] | pb.memory[FRAME + 1] << 8) + 90)
        pb.memory[SLOW] = 1
        hold(pb, 8)
        locked, dim = 0, 0
        bars = brightest(pb)
        for _ in range(40):
            hold(pb)
            locked += shown(pb) == (LOCKED, 3)
            dim += brightest(pb) < 300
        shot(pb, "boss-locked")
        check("the padlock holds there and the body keeps its palette",
              locked == 40 and dim == 0, f"locked {locked}/40 dim {dim} "
              f"bars {bars}")
    finally:
        pb.stop(save=False)


def resume_blink():
    """A cap-up owed a blink keeps it across the Compass."""
    pb = boot(0, maxwill=1)          # Wolfkin: the strip is for every hero
    try:
        quiet(pb)
        assert settle(pb, (0, 1)), shown(pb)
        press(pb, "select")
        for _ in range(240):
            pb.tick()
            if pb.memory[SCREEN] == SCREEN_MAP:
                break
        pb.tick(60)
        pb.memory[LEVEL] = 2
        for _ in range(20):
            if pb.memory[SCREEN] == 5:
                break
            press(pb, "select")
            pb.tick(10)
        seen = []
        for _ in range(240):
            hold(pb)
            now = shown(pb)
            if now and (not seen or seen[-1] != now[1]):
                seen.append(now[1])
        check("a cap-up behind another screen still blinks (Wolfkin)",
              seen.count(2) >= 2 and seen[-1] == 2, f"{seen}")
    finally:
        pb.stop(save=False)


def idle_cost():
    import re
    from test_will_max import NOI
    m = re.search(r"DEF _hud_will_tile 0x([0-9A-Fa-f]+)", NOI)
    full = int(m.group(1), 16)
    pb = boot(3, maxwill=3)
    calls = []
    try:
        # Nothing stored and nothing charging: a stored tier hops (#1740).
        def still(n):
            for _ in range(n):
                pb.memory[PLAYER + WILL_OFFSET] = 0
                hold(pb)
        quiet(pb)
        settle(pb, (0, 3))
        still(70)        # the fixture's own L1 -> L3 poke blinks 48 ticks
        pb.hook_register(full >> 16, full & 0xFFFF,
                         lambda _: calls.append(1), None)
        still(180)
        check("an idle empty lane uploads no tile in 180 frames", not calls,
              f"{len(calls)}")
        pb.memory[LEVEL] = 4
        still(70)
        # 48 ticks from an unlit phase (same tile as before): on, off, on,
        # off, on.
        check("control: a new pip uploads the tile once per blink edge",
              len(calls) == 5, f"{len(calls)}")
        objs = [pb.memory[0xFE00 + k * 4] for k in range(40)]
        band = [y for y in objs if 144 <= y < 160]
        check("no OBJ sits on the HUD row", not band, f"{band}")
    finally:
        pb.stop(save=False)


def continue_and_compass():
    pb = boot(3, maxwill=None)
    try:
        pb.tick(30)
        sram = dump_sram(pb)
    finally:
        pb.stop(save=False)
    pb = PyBoy(str(ROM), window="null", cgb=True,
               ram_file=io.BytesIO(forge(sram, 3, 100)))
    try:
        reach_title(pb, ROM)
        press(pb, "a")
        seen, frames = set(), 0
        for _ in range(900):
            # hold() keeps the idle hero alive in the resumed room.
            if pb.memory[SCREEN] == 5 and pb.memory[LEVEL] == 3:
                hold(pb)
            else:
                pb.tick()
            if pb.memory[SCREEN] == 5 and shown(pb):
                seen.add(shown(pb)[1])
                frames += 1
                if frames >= 120:
                    break
        check("Continue at L3 shows three pips and does not blink",
              seen == {3} and frames >= 120,
              f"pips seen {sorted(seen)} over {frames} frames")
        press(pb, "select")
        for _ in range(240):
            pb.tick()
            if pb.memory[SCREEN] != 5:
                break
        assert pb.memory[SCREEN] == SCREEN_MAP, (
            f"SELECT opened screen {pb.memory[SCREEN]}, not the Compass")
        pb.tick(60)
        for _ in range(20):
            if pb.memory[SCREEN] == 5:
                break
            press(pb, "select")
            pb.tick(40)
        assert pb.memory[SCREEN] == 5, "the Compass did not close"
        ok = False
        for _ in range(240):
            pb.tick()
            s = shown(pb)
            if s:
                ok = s[1] == 3
                break
        check("the strip returns after the Compass", ok,
              f"{shown(pb)}")
    finally:
        pb.stop(save=False)


def main():
    new_run_and_cap_ups()
    cap_up_sound()
    digits()
    lock_cue()
    boss_arena()
    resume_blink()
    idle_cost()
    continue_and_compass()
    print("[will-mastery-hud] PASS four pips follow the cap L1-L4 and "
          "Continue, the newest one blinks, and a held recast lock dims "
          "the lane")


if __name__ == "__main__":
    main()
