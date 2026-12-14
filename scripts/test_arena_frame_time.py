#!/usr/bin/env python3
"""#1075: the stage-4 Colossus arena's loop pass, in frames, does not regress.

The arena loop takes more than one frame a pass, so #1050's line cap is
skipped there (test_oam_post_defeat carves those passes out). This pins
how long a pass takes, so a change that slows the arena fails here.

Inputs are keyed to loop passes, not frames (quintra_pass_input), and the
hero's i-frames are held per pass. A faster or slower ROM therefore plays
exactly the same game, pass for pass, and frames per pass is a pure cost
measure. Phases, from test_boss_identity.enter_boss(3):

  fight  FIGHT_PASSES passes with the Colossus up;
  post   at pass KILL_PASS the Colossus drops to 1 HP, so the next hit
         kills it; POST_PASSES passes after it falls.

Measured on main 183768f4: fight 1.71, post 1.21 frames a pass. #1075's
cuts (boss shots past column 19 stay in the SM83 edge scan, the wide-floor
tile lookup without a far call, the spiral row pointer) give 1.44 / 1.18.
#1158's every-build line cap takes main to 1.48 / 1.20; the SM83 spiral
step and room_tick's hostile sweep in bank 38 (#1159) give 1.35 / 1.18,
and room_tile_at_px in SM83 1.32 / 1.16. #1075 closed there: the rest is a
long tail of already-tuned code (see its follow-up issue). FIGHT_MAX is the
best measurement rounded up to the printed precision, so a slowdown fails
it; lower it as cuts land.
When a fight pass fits one frame, tighten test_oam_post_defeat's carve-out.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow python scripts/test_arena_frame_time.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_boss_identity import enter_boss, ROM, PL, addr  # noqa: E402
from quintra_pass_input import PassInput  # noqa: E402

LBI = addr("_large_boss_index")
FIGHT_PASSES = 600
KILL_PASS = 700
POST_PASSES = 300
FIGHT_MAX = 1.33          # frames a fight pass (main 1.71, #1158 1.48, #1075 1.32)
POST_MAX = 1.24           # frames a pass after the kill (main 1.21, #1075 1.18)


def main():
    pb, boss = enter_boss(3, keep_open=True)
    mem = pb.memory
    st = {"frame": 0, "frame_at": {}, "down": None}

    def on_pass(n):
        mem[PL + 15] = 60                      # i-frames, per pass
        if st["down"] is None and n > KILL_PASS and mem[LBI] == 255:
            st["down"] = n
        if n >= KILL_PASS and mem[LBI] != 255 and mem[boss + 14] > 1:
            mem[boss + 14] = 1                 # the next hit kills it
        st["frame_at"][n] = st["frame"]

    drive = PassInput(pb, ROM, on_pass)
    limit = (KILL_PASS + 900 + POST_PASSES) * 4
    while st["frame"] < limit:
        if st["down"] is not None and drive.n > st["down"] + POST_PASSES:
            break
        pb.tick()
        st["frame"] += 1
    pb.stop(save=False)

    fails = []
    fa = st["frame_at"]
    if st["down"] is None or drive.n <= st["down"] + POST_PASSES:
        print(f"FAIL: the 1-HP Colossus did not fall and leave {POST_PASSES} passes "
              f"(down at pass {st['down']}, {drive.n} passes)")
        sys.exit(1)
    fight = (fa[FIGHT_PASSES] - fa[0]) / FIGHT_PASSES
    post = (fa[st["down"] + POST_PASSES] - fa[st["down"]]) / POST_PASSES
    print(f"[arena-frame-time] fight {fight:.2f} frames a pass ({FIGHT_PASSES} passes), "
          f"post {post:.2f} ({POST_PASSES} passes after the fall at pass {st['down']})")
    if fight > FIGHT_MAX:
        fails.append(f"fight passes take {fight:.2f} frames (max {FIGHT_MAX})")
    if post > POST_MAX:
        fails.append(f"post-defeat passes take {post:.2f} frames (max {POST_MAX})")
    for f in fails:
        print("FAIL:", f)
    if fails:
        sys.exit(1)
    print("PASS: test_arena_frame_time")


if __name__ == "__main__":
    main()
