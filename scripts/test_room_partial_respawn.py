#!/usr/bin/env python3
"""An uncleared room keeps its fallen bodies on a quick return (#1087).

Only a full clear stamped the #162 cooldown ring, so leaving an ordinary
room with part of its pack down and stepping straight back regenerated the
whole pack. Now the ring also remembers, for a room left uncleared, how many
bodies fell there (in the tag byte's high bits, so the suspend layout is
unchanged):

* kill 2 of the pack, leave, come back: the pack is 2 short;
* kill 1 more on that visit, leave, come back: 3 short (the count carries);
* the stamp still lives in the #162 ring (area tag 1, kill bits 3), and a
  full clear still writes the plain tag, so test_room_respawn.py covers it.
"""
import test_room_respawn as rr
from test_stage_archetypes import dungeon_predecessor, dungeon_size

OPP = {"up": "down", "down": "up", "left": "right", "right": "left"}
DIRS = ("up", "right", "down", "left")


def kill_some(pb, n):
    killed = 0
    for i in range(32):
        ep = rr.EN + i * rr.ENTITY_SIZE
        if killed < n and pb.memory[ep] == 2 and pb.memory[ep + 1] & 1:
            pb.memory[ep] = pb.memory[ep + 1] = pb.memory[ep + 14] = 0
            killed += 1
    for _ in range(20):
        pb.tick()
    return killed


def ring(pb):
    return [(pb.memory[rr.RS + rr.RS_CLEAR_TAG + i], pb.memory[rr.RS + rr.RS_CLEAR_ID + i])
            for i in range(6)]


def bounce(pb, addrs, dirs):
    """Leave by the first open direction and step straight back."""
    home = rr.room_of(pb)
    for d in dirs:
        if rr.go_to_neighbor(pb, addrs, d) != home:
            back = rr.go_to_neighbor(pb, addrs, OPP[d])
            assert back == home, f"did not return to {home}, now {back}"
            for _ in range(20):
                pb.tick()
            return d
    raise AssertionError("could not leave the room")


def main():
    pb, addrs, local = rr.pick_combat_room()
    home = rr.room_of(pb)
    for _ in range(20):
        pb.tick()
    pack = rr.count_enemies(pb)
    print(f"[partial-respawn] room {home} pack {pack}")
    assert pack >= 3, pack

    _, direction_id = dungeon_predecessor(local, dungeon_size(0), 0xCAFE1234, 0)
    first = OPP[DIRS[direction_id]]
    dirs = (first,) + tuple(d for d in DIRS if d != first)

    assert kill_some(pb, 2) == 2
    stamps = [t for t, i in ring(pb) if i == home and t]
    print(f"[partial-respawn] after 2 down: ring {ring(pb)}")
    assert stamps == [1 | (2 << 2)], f"2 kills not stamped: {stamps}"
    bounce(pb, addrs, dirs)
    n = rr.count_enemies(pb)
    print(f"[partial-respawn] quick return: {n} of {pack}")
    assert n == pack - 2, f"quick return restored the pack ({n} of {pack})"

    assert kill_some(pb, 1) == 1
    bounce(pb, addrs, dirs)
    n = rr.count_enemies(pb)
    stamps = [t for t, i in ring(pb) if i == home and t]
    print(f"[partial-respawn] after 1 more: {n} of {pack}, ring {ring(pb)}")
    assert n == pack - 3, f"the kill count did not carry ({n} of {pack})"
    assert stamps == [1 | (3 << 2)], stamps
    pb.stop(save=False)
    print("[partial-respawn] PASS felled bodies stay down on a quick return, "
          "and the count carries across visits")


if __name__ == "__main__":
    main()
