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
# The demo index is a static in intro.c (no .noi symbol). Each demo starts a
# different class, so the hero's class byte (player.class_id) names the demo.
CLASS = PL + 0
DEMO_FRAMES = int(re.search(r"#define ATTRACT_DEMO_FRAMES (\d+)u",
                            (ROOT / "src/game/attract_demo_data.h").read_text()).group(1))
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

    recs = [json.loads((ROOT / r).read_text()) for r in DEMOS]
    traces = [[tuple(p[:2]) for p in d["trace"]] for d in recs]
    by_class = {d["class"]: i for i, d in enumerate(recs)}
    assert len(by_class) == len(DEMOS), "demos must start distinct classes"
    plays = []                 # per demo play: dict(idx, still_max, at, polls, drift)
    cur = {"polls": []}

    def on_poll(_ctx):
        # Sampled like the recorder: input_poll entry, once ROOM/DIALOG began.
        if not m[DEMO]:
            return
        cur["all"] = cur.get("all", 0) + 1      # every call ATTRACT_DEMO_FRAMES counts
        if m[SCR] in (ROOM, 10) and not cur.get("started"):
            cur["started"] = True
            cur["class"] = m[CLASS]
        if cur.get("started"):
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
            play = {"idx": None, "still_max": 0, "at": None, "start": frame}
            cur.clear(); cur["polls"] = []
            still, last = 0, None
        elif in_demo and not demo:
            n = len(cur["polls"])
            play["idx"] = by_class.get(cur.get("class"))
            want = traces[play["idx"]] if play["idx"] is not None else []
            play["polls"], play["all"], play["want"] = n, cur.get("all", 0), len(want)
            # Playback is the recording's prefix: the frame budget also spends
            # the RUN_INIT polls before the first room poll.
            play["expect"] = DEMO_FRAMES - (play["all"] - n)
            play["drift"] = next((i for i in range(min(n, len(want))) if cur["polls"][i] != want[i]),
                                 None if n <= len(want) else len(want))
            plays.append(play)
            print(f"demo {play['idx']} play {len(plays)}: frames {play['start']}..{frame}, "
                  f"{n} room polls of {play['all']} (recording {len(want)}), longest still {play['still_max']} frames"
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
    order = [p["idx"] for p in plays]
    if order != [k % len(DEMOS) for k in range(len(plays))]:
        fail.append(f"demos played in order {order}, expected them to alternate from demo 0")
    for k, p in enumerate(plays):
        if p["still_max"] > STILL_MAX:
            fail.append(f"play {k + 1} (demo {p['idx']}): hero still {p['still_max']} frames "
                        f"(> {STILL_MAX}) ending at frame {p['at']}")
        if p["drift"] is not None:
            fail.append(f"play {k + 1} (demo {p['idx']}): drifted off its recording at poll "
                        f"{p['drift']} (state leaked from an earlier demo)")
        if p["all"] != DEMO_FRAMES or p["polls"] != p["expect"]:
            fail.append(f"play {k + 1} (demo {p['idx']}): ran {p['all']} polls ({p['polls']} in the "
                        f"room), expected the full {DEMO_FRAMES} (ended early?)")
        if p["polls"] > p["want"]:
            fail.append(f"play {k + 1} (demo {p['idx']}): {p['polls']} room polls but the "
                        f"recording has only {p['want']}")
    worst = max((p["still_max"] for p in plays), default=0)
    print(f"longest still over {len(plays)} plays: {worst} frames (limit {STILL_MAX})")
    for f in fail:
        print("FAIL " + f)
    if fail:
        sys.exit(1)
    print("attract never stuck OK")


if __name__ == "__main__":
    main()
