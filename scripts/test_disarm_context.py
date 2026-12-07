#!/usr/bin/env python3
"""DISARM locks the weapon, not the hands (#226 item 4).

While Disarmed, A beside a resident still opens dialogue, but A with no
contextual target in reach still fires nothing. (The law-altar half of the
rule is pinned in test_law_lock.py's altar probe.)
"""
from test_dialogue import EN, PL, SCREEN, SCREEN_DIALOG, SCREEN_ROOM, boot_waypoint
from test_dialogue_radius import FACE_E, place, press_a, speaker_xy
from test_will_max import addr

STATUS_KIND = addr("_player_status_kind")
STATUS_TICKS = addr("_player_status_ticks")
QSTATUS_DISARM = 14


def disarm(pb):
    pb.memory[STATUS_KIND] = QSTATUS_DISARM
    pb.memory[STATUS_TICKS] = 30


def main():
    pb, speaker = boot_waypoint(0)
    try:
        x, y = speaker_xy(pb, speaker)
        place(pb, x - 26, y, FACE_E)
        disarm(pb)
        assert not press_a(pb), "a Disarmed hero still fired with nothing to talk to"
        assert pb.memory[SCREEN] == SCREEN_ROOM, "far A opened dialogue"
        assert pb.memory[STATUS_KIND] == QSTATUS_DISARM

        place(pb, x - 16, y, FACE_E)
        disarm(pb)
        press_a(pb)
        assert pb.memory[SCREEN] == SCREEN_DIALOG, (
            "a Disarmed hero could not talk to the resident beside them")
    finally:
        pb.stop(save=False)
    print("[disarm-context] PASS Disarmed A fires nothing but still talks")


if __name__ == "__main__":
    main()
