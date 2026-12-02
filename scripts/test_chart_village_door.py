#!/usr/bin/env python3
"""A Chart queued before a village survives the village (#333).

A Wild Chart (a den reward) queues the whole next dungeon while the hero is
still in the Riftwild. Before stages 4 and 7 the hero reaches that dungeon
through a village: the Riftwild gate opens on the village, and the village's
north gate opens on the dungeon. The village door used to spend the queued
route, and the north gate then began the dungeon with nothing queued, so the
Chart was lost.

Checked here on the real ROM, from a fresh run:
- queue a full Chart in the Riftwild, as the den reward does;
- walk through the Riftwild gate into the village: the route is still
  queued, no Chart is active, and the village map shows the dim CHART tag;
- walk out of the north gate into stage 4: the whole map is seen,
  chart_flags is set and the queue is spent;
- control: the same trip with nothing queued enters an unrevealed dungeon
  (only the entry room is seen), so the village does not leak a stale map.
"""
from test_chart_indicator import (
    FULL, PAL_QUEUED, RS, RS_CHART_FLAGS, RS_QUEUED, RS_SEEN, TAG_Y,
    assert_tag, boot_new_run, close_compass, enter_dungeon, enter_village,
    open_compass,
)


def read(pb, offsets):
    return tuple(pb.memory[RS + off] for off in offsets)


def queue_wild_chart(pb):
    # The same four writes riftwild_den.c makes for a Wild Chart reward.
    for off, value in zip(RS_QUEUED, FULL):
        pb.memory[RS + off] = value


def charted_trip():
    pb = boot_new_run()
    try:
        queue_wild_chart(pb)
        enter_village(pb)
        assert read(pb, RS_QUEUED) == FULL, \
            f"the village door spent the queued Chart (queued " \
            f"{read(pb, RS_QUEUED)})"
        assert pb.memory[RS + RS_CHART_FLAGS] == 0, \
            "a Chart is marked active inside the village"
        open_compass(pb)
        assert_tag(pb, TAG_Y, PAL_QUEUED, "village with a Wild Chart queued")
        close_compass(pb)

        enter_dungeon(pb)
        seen = read(pb, RS_SEEN)
        assert seen == FULL, \
            f"stage 4 opened unrevealed after the village (seen {seen})"
        assert pb.memory[RS + RS_CHART_FLAGS] == 1, \
            "stage 4 did not mark its Chart active"
        assert read(pb, RS_QUEUED) == (0,) * 4, \
            "the Chart stayed queued after it was spent"
    finally:
        pb.stop(save=False)


def uncharted_trip():
    pb = boot_new_run()
    try:
        # Leave stale knowledge behind in the current dungeon's map.
        for off, value in zip(RS_SEEN, FULL):
            pb.memory[RS + off] = value
        enter_village(pb)
        assert read(pb, RS_QUEUED) == (0,) * 4
        enter_dungeon(pb)
        seen = read(pb, RS_SEEN)
        cells = sum(bin(byte).count("1") for byte in seen)
        assert cells == 1, \
            f"stage 4 without a Chart opened with {cells} rooms seen " \
            f"(expected only the entry room; seen {seen})"
        assert pb.memory[RS + RS_CHART_FLAGS] == 0, \
            "stage 4 without a Chart marked a Chart active"
    finally:
        pb.stop(save=False)


def main():
    charted_trip()
    uncharted_trip()
    print("[chart-village-door] PASS a Wild Chart queued before the village "
          "reveals stage 4; no Chart, no stale map")


if __name__ == "__main__":
    main()
