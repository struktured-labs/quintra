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
input keyed to loop passes (quintra_pass_input; the hero is kept alive),
so every ROM plays the same game whatever a pass costs. At pass T the
Colossus is set to 1 HP, so the next hero hit kills it. Then hardware OAM
(0xFE00) is read on every frame of the POST_PASSES passes after the fall.
Each T runs twice:

  capped    the ROM as built. A frame whose build ran the line pass may not
            exceed 10. A frame whose build skipped it for time (an overrun
            pass: _oam_cap_late moved within LOOKBACK samples) is held to the
            documented OVERRUN_LEVEL for that T;
  control   _oam_cap_lines_off = 1 (the any-line pass off). At least one T
            must exceed 10 here, or the scenario no longer crowds the defeat
            and proves nothing; pick new KILL_AT passes.

Each run must also retire the Colossus: _large_boss_index back to 255 and
run_state.bosses_beaten advanced.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow python scripts/test_oam_post_defeat.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_boss_identity import enter_boss, ROM, PL, addr  # noqa: E402
from quintra_pass_input import PassInput  # noqa: E402

KILL_AT = (800, 1000)    # loop passes into the fight; both crowd a line uncapped
POST_PASSES = 250        # loop passes read after the kill (every frame in them)
KILL_WITHIN = 600        # the 1-HP Colossus must fall this many passes after T
LBI = addr("_large_boss_index")
LINES_OFF = addr("_oam_cap_lines_off")
LATE = addr("_oam_cap_late")
LOOKBACK = 3             # samples a skipped (late) build can still be on screen
RUN_STATE = addr("_run_state")
RS_BOSSES = 11
# Overrun passes (#1054, design call (c)): the stage-4 arena loop takes more
# than a frame a pass, so the line pass is skipped for time on most of these
# frames and the hardware drops the extras as before #1050. Per kill pass,
# the most frames over 10 and the worst line allowed on overrun frames.
# Measured with pass-keyed input (#1075) on main 8eca1518 / #1075's branch:
#   T=800:  6 / 5 frames, worst 11   (cap ran on 59 / 97 of the frames)
#   T=1000: 46 / 42 frames, worst 15 (cap ran on 32 / 32)
# This pins the branch's level; a worse window fails. When an arena pass
# fits one frame (#1075), these fall toward 0.
OVERRUN_LEVEL = {800: (5, 11), 1000: (42, 15)}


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
    st = {"killed": None}

    def on_pass(n):
        mem[PL + 15] = 60                       # i-frames: the hero stays alive
        mem[PL + 2] = mem[PL + 1]
        if n >= kill_at and st["killed"] is None and mem[LBI] != 255 \
                and mem[boss + 14] > 1:
            mem[boss + 14] = 1                  # the next hit kills it
        if st["killed"] is None and n > kill_at and mem[LBI] == 255:
            st["killed"] = n

    drive = PassInput(pb, ROM, on_pass)
    frame, post, hist = 0, [], []
    try:
        while frame < (kill_at + KILL_WITHIN + POST_PASSES) * 3:
            if not capped:
                mem[LINES_OFF] = 1
            pb.tick()
            frame += 1
            hist = (hist + [mem[LATE]])[-(LOOKBACK + 1):]
            if st["killed"] is not None:
                if drive.n > st["killed"] + POST_PASSES:
                    break
                post.append((worst_line(mem), len(set(hist)) > 1))
        killed = st["killed"]
        assert killed is not None and killed - kill_at <= KILL_WITHIN, (
            f"T={kill_at}: the 1-HP Colossus did not fall within {KILL_WITHIN} passes")
        assert drive.n > killed + POST_PASSES, (
            f"T={kill_at}: only {drive.n - killed} passes after the fall")
        assert mem[RUN_STATE + RS_BOSSES] == beaten + 1, (
            f"T={kill_at}: bosses_beaten {beaten} -> {mem[RUN_STATE + RS_BOSSES]}")
    finally:
        pb.stop(save=False)
    return killed, post


def main():
    fails = []
    control_crowded = False
    scan = os.environ.get("QUINTRA_POST_DEFEAT_SCAN")
    for t in (tuple(int(v) for v in scan.split(",")) if scan else KILL_AT):
        for capped in (False, True):
            killed, post = run(t, capped)
            ran = [w for w, late in post if not late]
            over_run = [w for w, late in post if late]
            if not capped:
                print(f"[post-defeat] T={t} control: down at pass {killed}; worst line "
                      f"{max(w for w, _ in post)}, "
                      f"{sum(w > 10 for w, _ in post)}/{len(post)} frames over 10", flush=True)
                control_crowded |= any(w > 10 for w, _ in post)
                continue
            print(f"[post-defeat] T={t} capped:  down at pass {killed}; "
                  f"cap ran {len(ran)} frames (worst {max(ran, default=0)}, "
                  f"{sum(w > 10 for w in ran)} over 10); "
                  f"overrun {len(over_run)} frames (worst {max(over_run, default=0)}, "
                  f"{sum(w > 10 for w in over_run)} over 10)", flush=True)
            bad = [w for w in ran if w > 10]
            if bad:
                fails.append(f"T={t}: {len(bad)} frames over 10 where the cap ran "
                             f"(worst {max(bad)})")
            over = [w for w in over_run if w > 10]
            most, worst = OVERRUN_LEVEL.get(t, (0, 10))
            if len(over) > most or max(over, default=0) > worst:
                fails.append(f"T={t}: overrun passes put {len(over)} frames over 10 "
                             f"(worst {max(over)}); the documented level is at most "
                             f"{most} frames at {worst}")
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
