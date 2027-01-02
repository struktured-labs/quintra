#!/usr/bin/env python3
"""Stage entry: the walk-in ditty first, then the stage song once (#2095).

Carmelo (beta261, Verdant Hollow): the stage song started, the new-stage
ditty played over it, and the song started again. Room entry selects the
stage track before the stage picture loads, so about nine rows played under
the picture's art load; the ditty then froze the sequencer mid-phrase and
the song resumed from there once it ended.

For every dungeon picture a Riftwild gate leads into (Verdant Hollow to Void
Sanctum, one run, in order), and for the new-game foyer into Crystal
Caverns, on the live ROM:
  * the ditty plays (PLAYING, then IDLE at its full length);
  * no stage-track row plays from the picture's start until the ditty ends
    (music_row, the pattern row and the form step all stay at 0);
  * once it ends (the foyer: once its room picks the track) the stage
    track plays from its top: row 0 first, then rows
    in order with no second restart, for 300 frames.
Any stage track row before the ditty ends fails the contract.
"""
import os
import sys
from pathlib import Path

os.environ["QUINTRA_KEEP_VIGNETTES"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_stage_vignettes as sv  # noqa: E402
from test_walkin_jingle import sym  # noqa: E402

TRACK, ROW = sym("_music_track_id"), sym("_music_row")
PROW, FORM = sym("_music_pattern_row"), sym("_music_form_step")
JSTATE, JT = sym("_jingle_state"), sym("_jingle_t")
IDLE, PLAYING = 0, 1
JINGLE_FRAMES = 144
STAGE_COUNT = 9
NAMES = ("Crystal Caverns", "Verdant Hollow", "Ember Depths", "Frost Vault",
         "Toxic Mire", "Shadow Keep", "Golden Temple", "Bloodmoon",
         "Void Sanctum")
FAIL = []


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


def position(pb):
    return (pb.memory[ROW], pb.memory[PROW], pb.memory[FORM])


def watch(pb, label):
    """From a picture's first frame: the ditty, then the song from row 0."""
    m = pb.memory
    played = ended = False
    early = []
    frames = 0
    # The picture, and the room after it, until the ditty is over.
    while frames < 600:
        state = m[JSTATE]
        if state == PLAYING:
            played = True
        if played and state == IDLE:
            ended = True
            break
        if m[TRACK] < STAGE_COUNT and position(pb) != (0, 0, 0):
            early.append((frames, m[sv.SCREEN], state, position(pb)))
        m[sv.PL + 15] = 200      # HP: nothing in the room may end the run
        pb.tick()
        frames += 1
    check(played and ended and m[JT] == JINGLE_FRAMES,
          f"{label}: the ditty plays to its end (state {m[JSTATE]}, "
          f"t {m[JT]}, {frames} frames)")
    check(not early, f"{label}: no stage-song row before the ditty ends"
          + (f" (first {early[0]}, {len(early)} frames)" if early else ""))
    # The foyer has no room yet: its room entry picks the track after.
    for _ in range(240):
        if m[TRACK] < STAGE_COUNT:
            break
        m[sv.PL + 15] = 200
        pb.tick()
    track = m[TRACK]
    check(track < STAGE_COUNT, f"{label}: a stage track is chosen ({track})")
    # Then the song once from its top: rows in order, no restart.
    first = position(pb)
    rows = [m[ROW]]
    restarts = []
    prev = first
    for f in range(300):
        m[sv.PL + 15] = 200
        pb.tick()
        now = position(pb)
        if m[TRACK] != track:
            restarts.append((f, "track", m[TRACK]))
            break
        if now[2] < prev[2] or (now[2] == prev[2] and now[0] < prev[0]
                                and prev[0] - now[0] < 8):
            restarts.append((f, prev, now))
        if now[0] != prev[0]:
            rows.append(now[0])
        prev = now
    check(first == (0, 0, 0), f"{label}: the song starts at its top {first}")
    check(len(rows) >= 10 and not restarts,
          f"{label}: it then plays once, {len(rows)} rows in order"
          + (f", restart {restarts[0]}" if restarts else ""))


def foyer():
    pb = sv.boot(consume_start=False)
    try:
        if pb.memory[sv.SCREEN] != sv.SCREEN_VIGNETTE:
            check(False, f"new game: no foyer picture ({pb.memory[sv.SCREEN]})")
            return
        watch(pb, "New game, " + NAMES[0])
    finally:
        pb.stop(save=False)


def gates():
    pb = sv.boot()
    try:
        for stage in range(1, STAGE_COUNT):
            sv.portal_into_stage(pb, stage)
            got = sv.wait_screen(pb, (sv.SCREEN_VIGNETTE, sv.SCREEN_DIALOG),
                                 240)
            label = "Riftwild gate, " + NAMES[stage]
            if got != sv.SCREEN_VIGNETTE:
                check(False, f"{label}: no stage picture (screen {got})")
                continue
            watch(pb, label)
            pb.tick(30)
    finally:
        pb.stop(save=False)


def main():
    foyer()
    gates()
    if FAIL:
        print(f"FAIL: {len(FAIL)} check(s)")
        sys.exit(1)
    print("PASS: every stage entry plays the ditty, then its song once")


if __name__ == "__main__":
    main()
