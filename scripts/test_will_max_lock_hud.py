#!/usr/bin/env python3
"""The Will lane shows the MAX recast lock (#2060).

Carmelo, beta261: the bar was full and the lane said "A MAX", he pressed A and
got an ordinary attack; a later A did the MAX. will_fire_max() refuses while
the shared recast lock (will_maxfx_locked) is live, but the lane looked ready:
a tier that banked during the lock filled the bar and brought up "A MAX".

On the live ROM, for Wolfkin (both MAX forms: neutral A is the Whirlwind,
a direction with A the Sword Dive) and Sauran:
- after a MAX, a tier that banks inside the lock leaves the lane not ready:
  the padlock on every frame (the bank's strobe included), and no "A MAX";
- A there (either form for Wolfkin) is an ordinary attack: the tier stays;
- when the lock ends the padlock gives way to the digit, a ting plays (the
  ready cue, not the bank arpeggio), "A MAX" comes up, and A fires the MAX.

  QUINTRA_SHOT_DIR=dir python scripts/test_will_max_lock_hud.py
"""
import os

from test_will_bar import A_MAX
from test_will_mastery_hud import LOCKED, shown
from test_will_max import LEVEL_OFFSET, PLAYER, WILL_MAX, WILL_OFFSET, addr, boot, clear_arena
from test_will_max_v2 import get16, press_max

LIVE = addr("_will_maxfx_live")
SLOW = addr("_picsean_vortex_slow_charge")
READY = addr("_picsean_vortex_ready_at")
CLOCK = addr("_loop_frame_counter")
OWED = addr("_hud_will_hint_owed")
WINDOW = 0x9C00
NR10 = 0xFF10
NAMES = {0: "Wolfkin", 1: "Sauran"}
SHOT_DIR = os.environ.get("QUINTRA_SHOT_DIR")


def check(label, ok, detail=""):
    assert ok, f"{label}: {detail}"
    print(f"[will-max-lock-hud] ok   {label}{' ' + str(detail) if detail else ''}")


def hint_up(pb):
    return tuple(pb.memory[0, WINDOW + 10 + i] for i in range(6)) == A_MAX


def hold(pb, n=1):
    for _ in range(n):
        pb.memory[PLAYER + 2] = pb.memory[PLAYER + 1]
        pb.tick()


def bank_in_lock(pb):
    """What will_bank_charge leaves behind: tier 1, a full gauge, the words owed."""
    pb.memory[PLAYER + WILL_OFFSET] = WILL_MAX
    pb.memory[PLAYER + LEVEL_OFFSET] = 1
    pb.memory[OWED] = 1


def press(pb, *buttons):
    for b in buttons:
        pb.button_press(b)
    hold(pb, 8)
    for b in buttons:
        pb.button_release(b)
    hold(pb, 4)


def shot(pb, name):
    if SHOT_DIR:
        os.makedirs(SHOT_DIR, exist_ok=True)
        pb.screen.image.save(os.path.join(SHOT_DIR, f"{name}.png"))


def hero(cid):
    name = NAMES[cid]
    pb = boot(cid)
    try:
        clear_arena(pb)
        pb.memory[PLAYER + 8] = 0
        pb.memory[PLAYER + 13] = 1
        pb.memory[PLAYER + WILL_OFFSET] = WILL_MAX
        pb.memory[PLAYER + LEVEL_OFFSET] = 1
        pb.memory[SLOW] = 0
        hold(pb, 12)
        check(f"{name}: the first MAX fires", press_max(pb))
        check(f"{name}: it arms the recast lock", pb.memory[SLOW] == 1)
        for _ in range(140):            # let the art finish
            hold(pb)
            if not pb.memory[LIVE]:
                break
        clear_arena(pb)
        bank_in_lock(pb)
        # Long enough for every notice, the lane's slow beat and a hint.
        unlocked, padlocked, words = [], 0, False
        for _ in range(90):
            pb.memory[PLAYER + WILL_OFFSET] = WILL_MAX
            hold(pb)
            words |= hint_up(pb)
            glyph = (shown(pb) or (None,))[0]
            padlocked += glyph == LOCKED
            if glyph not in (LOCKED, None):     # None: a notice has the lane
                unlocked.append(glyph)
        check(f"{name}: still locked", pb.memory[SLOW] == 1
              and (get16(pb, READY) - get16(pb, CLOCK)) & 0xFFFF < 0x8000)
        check(f"{name}: no A MAX during the lock", not words)
        check(f"{name}: the padlock holds every frame", padlocked and not unlocked,
              f"{padlocked} padlocked, else {unlocked[:8]}")
        shot(pb, f"{name.lower()}_locked")
        # A in the lock: an ordinary attack, the tier kept. Wolfkin's two forms.
        forms = (("a",), ("right", "a")) if cid == 0 else (("right", "a"),)
        for form in forms:
            press(pb, *form)
            check(f"{name}: {'+'.join(form).upper()} in the lock is an ordinary attack",
                  pb.memory[PLAYER + LEVEL_OFFSET] == 1 and not pb.memory[LIVE],
                  f"level {pb.memory[PLAYER + LEVEL_OFFSET]} live {pb.memory[LIVE]}")
            clear_arena(pb)
        # The lock ends: the digit, the ting, the words, the MAX.
        pb.memory[READY] = pb.memory[CLOCK]
        pb.memory[READY + 1] = pb.memory[CLOCK + 1]
        ting = words = False
        digit = None
        for _ in range(90):
            pb.memory[PLAYER + WILL_OFFSET] = WILL_MAX
            hold(pb)
            ting |= pb.memory[NR10] == 0x95        # 0x15 written; bit 7 reads 1
            words |= hint_up(pb)
            s = shown(pb)
            if s and s[0] != LOCKED:
                digit = s
                shot(pb, f"{name.lower()}_ready") if not words else None
        check(f"{name}: the lock's end shows the digit", digit and digit[0] == 1, digit)
        check(f"{name}: and plays the ready ting", ting)
        check(f"{name}: then says A MAX", words)
        check(f"{name}: no bank happened", pb.memory[PLAYER + LEVEL_OFFSET] == 1)
        clear_arena(pb)
        check(f"{name}: A now fires the MAX", press_max(pb))
    finally:
        pb.stop(save=False)


def main():
    for cid in NAMES:
        hero(cid)
    print("[will-max-lock-hud] PASS the lane shows the lock, A MAX waits for it")


if __name__ == "__main__":
    main()
