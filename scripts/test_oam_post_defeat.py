#!/usr/bin/env python3
"""#1054: no line holds more than 10 OBJs just after a Colossus falls.

When the stage-4 Colossus dies, combat_defeat_enemy spawns its spoils
(hearts, coins, the class relic, the heart container) and a ring of five
impact FX around the body, beside the hero and any shots still in flight.
#1028's body cap stops at that moment, since no body is drawn any more. A
QA sweep logged 11-12 OBJs on one line for 8-16 frames in that window
(#1054). #1038's any-line pass (oam_cap.c, FX and pickups rotate out
first) covers it where it runs; this test pins that window.

The fight is entered from test_boss_identity.enter_boss(3) and played with
the probe's fixed inputs (the hero is kept alive). At frame T the Colossus
is set to 1 HP, so the next hero shot kills it. Then hardware OAM (0xFE00)
is read for POST frames. Each T runs twice:

  capped    the ROM as built. A frame whose build ran the line pass may not
            exceed 10. A frame whose build skipped it for time (an overrun
            pass: _oam_cap_late moved within LOOKBACK samples) is held to the
            documented level, OVERRUN_OVER_MAX frames at OVERRUN_WORST_MAX;
  control   _oam_cap_lines_off = 1 (the any-line pass off). At least one T
            must exceed 10 here, or the scenario no longer crowds the defeat
            and proves nothing; pick new KILL_AT frames.

Each run must also retire the Colossus: _large_boss_index back to 255 and
run_state.bosses_beaten advanced.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow python scripts/test_oam_post_defeat.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_boss_identity import enter_boss, PL, addr  # noqa: E402

KILL_AT = (600, 1500)    # frames into the fight; uncapped, 600 puts 11 on a line (3cab1a53)
POST = 300               # frames read after the kill
KILL_WITHIN = 900        # the 1-HP Colossus must fall this soon after T
PATTERN = ["left", "up", "right", "down"]
LBI = addr("_large_boss_index")
LINES_OFF = addr("_oam_cap_lines_off")
LATE = addr("_oam_cap_late")
LOOKBACK = 3             # samples a skipped (late) build can still be on screen
RUN_STATE = addr("_run_state")
RS_BOSSES = 11
# Overrun passes (#1054, design call (c)): the stage-4 arena loop takes about
# two frames a pass, so the line pass is skipped for time on most of these
# frames and the hardware drops the extras as before #1050. Measured on
# 3cab1a53: 3 frames at 11 for each kill time (T=600: 254 of 300 frames
# overrun; T=1500: 181). This pins that level; a worse window fails. Making
# the arena loop fit one frame is #1075.
OVERRUN_OVER_MAX = 3
OVERRUN_WORST_MAX = 11


def worst_line(mem):
    tall = 16 if mem[0xFF40] & 0x04 else 8
    rows = [0] * 144
    for i in range(40):
        y, x = mem[0xFE00 + i * 4], mem[0xFE00 + i * 4 + 1]
        if y == 0 or y >= 160 or x == 0 or x >= 168:
            continue
        for ly in range(max(0, y - 16), min(144, y - 16 + tall)):
            rows[ly] += 1
    return max(rows)


def run(kill_at, capped):
    pb, boss = enter_boss(3, keep_open=True)
    mem = pb.memory
    beaten = mem[RUN_STATE + RS_BOSSES]
    frame, killed, post, hist = 0, None, [], []
    try:
        while frame < kill_at + KILL_WITHIN + POST:
            if not capped:
                mem[LINES_OFF] = 1
            mem[PL + 15] = 60                   # i-frames: the hero stays alive
            mem[PL + 2] = mem[PL + 1]
            if frame % 90 == 0:
                for b in PATTERN:
                    pb.button_release(b)
                pb.button_press(PATTERN[(frame // 90) % 4])
            if frame % 12 == 0:
                pb.button_press("a")
            elif frame % 12 == 4:
                pb.button_release("a")
            if frame >= kill_at and killed is None and mem[boss + 14] > 1:
                mem[boss + 14] = 1
            pb.tick()
            frame += 1
            if killed is None and frame > kill_at and mem[LBI] == 255:
                killed = frame
            hist = (hist + [mem[LATE]])[-(LOOKBACK + 1):]
            if killed is not None:
                post.append((worst_line(mem), len(set(hist)) > 1))
                if len(post) >= POST:
                    break
        assert killed is not None and killed - kill_at <= KILL_WITHIN, (
            f"T={kill_at}: the 1-HP Colossus did not fall within {KILL_WITHIN} frames")
        assert mem[RUN_STATE + RS_BOSSES] == beaten + 1, (
            f"T={kill_at}: bosses_beaten {beaten} -> {mem[RUN_STATE + RS_BOSSES]}")
    finally:
        pb.stop(save=False)
    return killed, post


def main():
    fails = []
    control_crowded = False
    for t in KILL_AT:
        for capped in (False, True):
            killed, post = run(t, capped)
            ran = [w for w, late in post if not late]
            over_run = [w for w, late in post if late]
            if not capped:
                print(f"[post-defeat] T={t} control: killed f{killed}; worst line "
                      f"{max(w for w, _ in post)}, "
                      f"{sum(w > 10 for w, _ in post)}/{POST} frames over 10", flush=True)
                control_crowded |= any(w > 10 for w, _ in post)
                continue
            print(f"[post-defeat] T={t} capped:  killed f{killed}; "
                  f"cap ran {len(ran)} frames (worst {max(ran, default=0)}, "
                  f"{sum(w > 10 for w in ran)} over 10); "
                  f"overrun {len(over_run)} frames (worst {max(over_run, default=0)}, "
                  f"{sum(w > 10 for w in over_run)} over 10)", flush=True)
            bad = [w for w in ran if w > 10]
            if bad:
                fails.append(f"T={t}: {len(bad)} frames over 10 where the cap ran "
                             f"(worst {max(bad)})")
            over = [w for w in over_run if w > 10]
            if len(over) > OVERRUN_OVER_MAX or max(over, default=0) > OVERRUN_WORST_MAX:
                fails.append(f"T={t}: overrun passes put {len(over)} frames over 10 "
                             f"(worst {max(over)}); the documented level is at most "
                             f"{OVERRUN_OVER_MAX} frames at {OVERRUN_WORST_MAX}")
    if not control_crowded:
        fails.append("CONTROL: with the line pass off no kill time put more than 10 "
                     "OBJs on a line; the scenario no longer crowds, pick new KILL_AT")
    for f in fails:
        print("FAIL:", f)
    if fails:
        sys.exit(1)
    print("PASS: test_oam_post_defeat")


if __name__ == "__main__":
    main()
