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
  full clear still writes the plain tag, so test_room_respawn.py covers it;
* only the room's own bodies count: a body spawned after generation (a
  director wave, a return swarm, an Ooze split) carries no EF_ROOM_BODY tag,
  and felling it leaves the count alone.

Every kill here is a real one (a player shot through combat_defeat_enemy),
because that is where the count is taken.
"""
import test_room_respawn as rr
from test_stage_archetypes import addr, put16
from test_stage_archetypes import dungeon_predecessor, dungeon_size

OPP = {"up": "down", "down": "up", "left": "right", "right": "left"}
DIRS = ("up", "right", "down", "left")


EF_ACTIVE = 0x01
EF_ROOM_BODY = 0x08
RS_KILLS = 16          # run_state.enemies_killed (low byte)


def enemies(pb):
    return [rr.EN + i * rr.ENTITY_SIZE for i in range(32)
            if pb.memory[rr.EN + i * rr.ENTITY_SIZE] == 2
            and pb.memory[rr.EN + i * rr.ENTITY_SIZE + 1] & EF_ACTIVE]


def get16(pb, where):
    return pb.memory[where] | (pb.memory[where + 1] << 8)


def shoot_dead(pb, ep):
    """Fell the body at ep with a real player shot (combat_defeat_enemy)."""
    free = [rr.EN + i * rr.ENTITY_SIZE for i in range(32)
            if pb.memory[rr.EN + i * rr.ENTITY_SIZE] == 0]
    assert free, "no free slot for the shot"
    shot = free[0]
    pb.memory[ep + 14] = 1                       # one hit from down
    for n in range(rr.ENTITY_SIZE):
        pb.memory[shot + n] = 0
    pb.memory[shot] = 1                          # ENT_PROJECTILE
    pb.memory[shot + 1] = 0x17                   # active, alive, on screen, player's
    put16(pb, shot + 3, get16(pb, ep + 3) + 4)
    put16(pb, shot + 7, get16(pb, ep + 7) + 4)
    pb.memory[shot + 12] = 28
    pb.memory[shot + 14] = 1                     # pierce: this body only
    pb.memory[shot + 16] = 30
    pb.memory[shot + 25] = 0x77
    pb.memory[shot + 26] = 100
    pb.memory[rr.PL + 15] = 120                  # the hero sits it out


def kill_real(pb, n, bodies=None):
    """Shoot n bodies dead, one at a time; return how many fell."""
    killed = 0
    for ep in list(bodies if bodies is not None else enemies(pb))[:n]:
        before = pb.memory[rr.RS + RS_KILLS]
        shoot_dead(pb, ep)
        for _ in range(12):
            pb.tick()
            if not (pb.memory[ep] == 2 and pb.memory[ep + 1] & EF_ACTIVE):
                break
        if pb.memory[rr.RS + RS_KILLS] != before:
            killed += 1
    for _ in range(20):
        pb.tick()
    return killed


def spawn_untagged(pb):
    """Copy a live body into a free slot without the room tag (a wave body)."""
    src = enemies(pb)[0]
    free = [rr.EN + i * rr.ENTITY_SIZE for i in range(32)
            if pb.memory[rr.EN + i * rr.ENTITY_SIZE] == 0]
    dst = free[-1]
    for n in range(rr.ENTITY_SIZE):
        pb.memory[dst + n] = pb.memory[src + n]
    pb.memory[dst + 1] &= ~EF_ROOM_BODY & 0xFF
    pb.memory[dst + 27] = 4 + (dst - rr.EN) // rr.ENTITY_SIZE   # its own OAM slot
    count = addr("_entity_enemy_count")
    pb.memory[count] = pb.memory[count] + 1
    return dst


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

    tagged = [ep for ep in enemies(pb) if pb.memory[ep + 1] & EF_ROOM_BODY]
    print(f"[partial-respawn] room bodies tagged: {len(tagged)} of {pack}")
    assert len(tagged) == pack, "generation did not tag the room's own bodies"

    # A body that is not the room's own (a wave, swarm or split) is not counted.
    extra = spawn_untagged(pb)
    assert kill_real(pb, 1, [extra]) == 1, "the untagged body did not fall"
    stamps = [t for t, i in ring(pb) if i == home and t]
    print(f"[partial-respawn] after an untagged kill: ring {ring(pb)}")
    assert not stamps, f"a body the room did not generate was counted: {stamps}"

    assert kill_real(pb, 2) == 2
    stamps = [t for t, i in ring(pb) if i == home and t]
    print(f"[partial-respawn] after 2 down: ring {ring(pb)}")
    assert stamps == [1 | (2 << 2)], f"2 kills not stamped: {stamps}"
    bounce(pb, addrs, dirs)
    n = rr.count_enemies(pb)
    print(f"[partial-respawn] quick return: {n} of {pack}")
    assert n == pack - 2, f"quick return restored the pack ({n} of {pack})"

    assert kill_real(pb, 1) == 1
    bounce(pb, addrs, dirs)
    n = rr.count_enemies(pb)
    stamps = [t for t, i in ring(pb) if i == home and t]
    print(f"[partial-respawn] after 1 more: {n} of {pack}, ring {ring(pb)}")
    assert n == pack - 3, f"the kill count did not carry ({n} of {pack})"
    assert stamps == [1 | (3 << 2)], stamps
    pb.stop(save=False)
    print("[partial-respawn] PASS felled bodies stay down on a quick return, "
          "the count carries across visits, and only the room's own bodies count")


if __name__ == "__main__":
    main()
