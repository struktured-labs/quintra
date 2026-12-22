#!/usr/bin/env python3
"""#1054: no line holds more than 10 OBJs just after a Colossus falls.

When a Colossus dies, combat_defeat_enemy spawns its spoils
(hearts, coins, the class relic; the #207 heart container only in a Boss
Rush since #1276) and a ring of five
impact FX around the body, beside the hero and any shots still in flight.
#1028's body cap stops at that moment, since no body is drawn any more. A
QA sweep logged 11-12 OBJs on one line for 8-16 frames in that window
(#1054). #1038's any-line pass (oam_cap.c, FX and pickups rotate out
first) covers it where it runs; this test pins that window.

The fight was stage 4's until #1505 made that Colossus the BG-tile Frost
Wyrm, whose fall no longer crowds a line (control worst 9-10); it is now
stage 5's Mire Heart (control T=800 worst 11, capped 9) until #1575 made
that the BG-tile Bogheart. It is now stage 6's Duskharrow. After its
overhaul (#1582) the room leaves ~138 passes after the fall, so 120 are
read, and the crowded kill times moved: control T=500 worst 13, T=700
worst 12; capped 9 and 10. Duskharrow is not large_boss.c's grid: its fall is
read off the Colossus entity, not _large_boss_index.
The fight is entered from test_boss_identity.enter_boss(5) and played with
input keyed to loop passes (quintra_pass_input; the hero is kept alive),
so every ROM plays the same game whatever a pass costs. At pass T the
Colossus is set to 1 HP and a hero shot is planted on it (the overhauled
reaper stalks out of the scripted line of fire, and its Act IV Soul Link
turns shots back, so its wisps and the link are cleared): it falls within
a few passes, by the game's own kill. Then hardware OAM
(0xFE00) is read on every frame of the POST_PASSES passes after the fall.
Each T runs twice:

  capped    the ROM as built. No frame may exceed 10: since #1145 the line
            pass runs on every build, overrun passes included (it used to
            be skipped for time there, and #1054 pinned that level);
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

KILL_AT = (500, 700)     # loop passes into the fight; both crowd a line uncapped (#1582: 13, 12)
POST_PASSES = 120        # passes read after the kill; the overhauled Duskharrow's room leaves at ~138 (#1582)
KILL_WITHIN = 600        # the 1-HP Colossus must fall this many passes after T
LBI = addr("_large_boss_index")
LINK = addr("_boss_link_active")
EN = addr("_entities")
ENEMY_WISP = 5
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
    pb, boss = enter_boss(5, keep_open=True)
    mem = pb.memory
    beaten = mem[RUN_STATE + RS_BOSSES]
    st = {"killed": None}

    def alive():
        # #1575: Duskharrow is not large_boss.c's grid (_large_boss_index
        # stays 255), so the Colossus entity's own active flag is read.
        return mem[boss] == 2 and mem[boss + 1] & 1

    def on_pass(n):
        mem[PL + 15] = 60                       # i-frames: the hero stays alive
        mem[PL + 2] = mem[PL + 1]
        if n >= kill_at and st["killed"] is None and alive():
            if mem[boss + 14] > 1:
                mem[boss + 14] = 1              # the next hit kills it
            # #1582: 1 HP is Duskharrow's Act IV, whose Soul Link turns the
            # hero's shots back while a wisp lives: the wisps go, and the link.
            # And the overhauled reaper stalks out of the scripted input's
            # line of fire, so a hero shot is planted on it: the kill comes
            # on time, and the fall (what this test reads) is the game's own.
            for i in range(32):
                e = EN + i * 28
                if mem[e] == 2 and e != boss and mem[e + 17] == ENEMY_WISP:
                    mem[e] = mem[e + 1] = 0
            mem[LINK] = 0
            plant_shot(boss)
        if st["killed"] is None and n > kill_at and not alive():
            st["killed"] = n

    def plant_shot(boss):
        """A hero shot on the Colossus, from slot 31 down (PyBoy mid-frame)."""
        for i in range(31, -1, -1):
            e = EN + i * 28
            if mem[e + 1] & 1:
                continue
            for j in range(28):
                mem[e + j] = 0
            mem[e] = 1                           # ENT_PROJECTILE
            mem[e + 1] = 0x17                    # active | on screen | player-owned
            for off in (3, 7):
                v = (mem[boss + off] | mem[boss + off + 1] << 8) + 6
                mem[e + off], mem[e + off + 1] = v & 0xFF, v >> 8
            mem[e + 14] = 1
            mem[e + 16] = 120
            mem[e + 25] = 0xEE
            mem[e + 26] = 3
            return

    drive = PassInput(pb, ROM, on_pass)
    frame, post = 0, []
    try:
        while frame < (kill_at + KILL_WITHIN + POST_PASSES) * 8:   # Duskharrow passes run long
            if not capped:
                mem[LINES_OFF] = 1
            pb.tick()
            frame += 1
            if st["killed"] is not None:
                if drive.n > st["killed"] + POST_PASSES:
                    break
                post.append(worst_line(mem))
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
            if not capped:
                print(f"[post-defeat] T={t} control: down at pass {killed}; worst line "
                      f"{max(post)}, {sum(w > 10 for w in post)}/{len(post)} frames over 10",
                      flush=True)
                control_crowded |= any(w > 10 for w in post)
                continue
            bad = [w for w in post if w > 10]
            print(f"[post-defeat] T={t} capped:  down at pass {killed}; worst line "
                  f"{max(post)}, {len(bad)}/{len(post)} frames over 10", flush=True)
            if bad:
                fails.append(f"T={t}: {len(bad)} frames over 10 (worst {max(bad)})")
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
