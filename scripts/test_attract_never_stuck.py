#!/usr/bin/env python3
"""Attract demos never leave the hero standing still (issue #426).

Cold boot with no save, let the power-on intro play out, then leave the
title idle so attract cycles demo / intro replay / demo ... until every demo
has played at least twice. Demo 1 therefore runs after demo 0 and an intro
replay, so any state one demo leaks into the next is exercised.

While a demo owns the joypad and the game is on SCREEN_ROOM, the hero
position is read from RAM every PyBoy frame. The hero must never stay on the
same pixel for more than STILL_MAX frames (3 s). Frames on any other screen
(run init, stage card dialog, title) reset the count: those are legitimate
pauses, not a stuck hero.

Each play is also compared with its recorded trace: a second play of a demo
must match it exactly, or some state leaked in from the demo before it. A
play that ends early (the ROM's stuck safety net, or a death) fails too.
"""
import json
import os
import re
import sys
from pathlib import Path

os.environ["QUINTRA_KEEP_INTRO"] = "1"
from pyboy import PyBoy  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc"))
NOI = ROM.with_suffix(".noi").read_text()


def sym(name):
    return int(re.search(rf"DEF {name} 0x([0-9A-F]+)", NOI).group(1), 16)


SCR, DEMO, PL = sym("_loop_current_screen"), sym("_attract_demo"), sym("_player")
DEMO_IDX = None
ROOM = 5
STILL_MAX = 180            # PyBoy frames (3 s at 60 Hz)
PLAYS_EACH = 3
DEMOS = ["assets/attract/demo_wolfkin_crystal.json", "assets/attract/demo_picsean_verdant.json"]
LIMIT = 40000              # PyBoy frames (~11 min; 3+3 plays need ~26000)


def main():
    pb = PyBoy(str(ROM), window="null", sound_emulated=False, cgb=True)
    m = pb.memory

    def s16(a):
        v = m[a] | (m[a + 1] << 8)
        return v - 65536 if v & 0x8000 else v

    traces = [[tuple(p[:2]) for p in json.loads((ROOT / r).read_text())["trace"]] for r in DEMOS]
    plays = []                 # per demo play: dict(idx, still_max, at, polls, drift)
    cur = {"polls": []}

    def on_poll(_ctx):
        # Sampled like the recorder: input_poll entry, once ROOM/DIALOG began.
        if m[DEMO] and m[SCR] in (ROOM, 10):
            cur["started"] = True
        if cur.get("started") and m[DEMO]:
            cur["polls"].append((s16(PL + 9), s16(PL + 11)))

    pb.hook_register(0, sym("_input_poll"), on_poll, None)
    in_demo = False
    still = 0
    last = None
    frame = 0
    play = None
    while frame < LIMIT:
        pb.tick()
        frame += 1
        demo = m[DEMO]
        if demo and not in_demo:
            play = {"idx": len(plays) % len(DEMOS), "still_max": 0, "at": None, "start": frame}
            cur.clear(); cur["polls"] = []
            still, last = 0, None
        elif in_demo and not demo:
            n = len(cur["polls"])
            want = traces[play["idx"]]
            play["polls"] = n
            play["drift"] = next((i for i in range(min(n, len(want))) if cur["polls"][i] != want[i]), None)
            plays.append(play)
            print(f"demo {play['idx']} play {len(plays)}: frames {play['start']}..{frame}, "
                  f"{n} polls, longest still {play['still_max']} frames"
                  f"{'' if play['at'] is None else ' ending at frame ' + str(play['at'])}, "
                  f"first drift from recording {play['drift']}", flush=True)
            if len(plays) >= PLAYS_EACH * len(DEMOS):
                break
        in_demo = bool(demo)
        if not demo:
            continue
        if m[SCR] != ROOM:
            still, last = 0, None
            continue
        pos = (s16(PL + 9), s16(PL + 11))
        still = still + 1 if pos == last else 0
        last = pos
        if still > play["still_max"]:
            play["still_max"], play["at"] = still, frame
    pb.stop(save=False)

    fail = []
    if len(plays) < PLAYS_EACH * len(DEMOS):
        fail.append(f"only {len(plays)} demo plays in {LIMIT} frames")
    seen = {p["idx"] for p in plays}
    if seen != set(range(len(DEMOS))):
        fail.append(f"demos played: {sorted(seen)}")
    for k, p in enumerate(plays):
        if p["still_max"] > STILL_MAX:
            fail.append(f"play {k + 1} (demo {p['idx']}): hero still {p['still_max']} frames "
                        f"(> {STILL_MAX}) ending at frame {p['at']}")
        if p["drift"] is not None:
            fail.append(f"play {k + 1} (demo {p['idx']}): drifted off its recording at poll "
                        f"{p['drift']} (state leaked from an earlier demo)")
        if p["polls"] < 880:
            fail.append(f"play {k + 1} (demo {p['idx']}): ended early after {p['polls']} polls")
    worst = max((p["still_max"] for p in plays), default=0)
    print(f"longest still over {len(plays)} plays: {worst} frames (limit {STILL_MAX})")
    for f in fail:
        print("FAIL " + f)
    if fail:
        sys.exit(1)
    print("attract never stuck OK")


if __name__ == "__main__":
    main()
