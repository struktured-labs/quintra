#!/usr/bin/env python3
"""#1054: no line holds more than 10 OBJs just after a Colossus falls.

When the stage-4 Colossus dies, combat_defeat_enemy spawns its spoils
(hearts, coins, the class relic, the heart container) and a ring of five
impact FX around the body, beside the hero and any shots still in flight.
#1028's body cap stops at that moment, since no body is drawn any more. A
QA sweep logged 11-12 OBJs on one line for 8-16 frames in that window
(#1054). #1038's any-line pass (oam_cap.c, FX and pickups rotate out
first) covers it; this test pins that window.

The fight is entered from test_boss_identity.enter_boss(3) and played with
the probe's fixed inputs (the hero is kept alive). At frame T the Colossus
is set to 1 HP, so the next hero shot kills it. Then hardware OAM (0xFE00)
is read for POST frames. Each T runs twice:

  capped    the ROM as built: no line may exceed 10 on any frame;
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

KILL_AT = (600, 1500)    # frames into the fight; 1500 put 15 on a line uncapped
POST = 300               # frames read after the kill
KILL_WITHIN = 900        # the 1-HP Colossus must fall this soon after T
PATTERN = ["left", "up", "right", "down"]
LBI = addr("_large_boss_index")
LINES_OFF = addr("_oam_cap_lines_off")
RUN_STATE = addr("_run_state")
RS_BOSSES = 11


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
    frame, killed, post = 0, None, []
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
            if killed is not None:
                post.append(worst_line(mem))
                if len(post) >= POST:
                    break
        assert killed is not None and killed - kill_at <= KILL_WITHIN, (
            f"T={kill_at}: the 1-HP Colossus did not fall within {KILL_WITHIN} frames")
        assert mem[RUN_STATE + RS_BOSSES] == beaten + 1, (
            f"T={kill_at}: bosses_beaten {beaten} -> {mem[RUN_STATE + RS_BOSSES]}")
    finally:
        pb.stop(save=False)
    return killed, max(post), sum(v > 10 for v in post)


def main():
    fails = []
    control_crowded = False
    for t in KILL_AT:
        for capped in (False, True):
            killed, worst, over = run(t, capped)
            arm = "capped " if capped else "control"
            print(f"[post-defeat] T={t} {arm}: killed f{killed}, worst line {worst}, "
                  f"{over}/{POST} frames over 10", flush=True)
            if capped and over:
                fails.append(f"T={t}: {over} frames over 10 after the defeat (worst {worst})")
            if not capped and over:
                control_crowded = True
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
