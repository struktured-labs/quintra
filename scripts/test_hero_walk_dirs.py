#!/usr/bin/env python3
"""Every hero walks with the view for its direction (hero-walk plan).

For all five classes, in an empty court, walking up, right, down and left:

  * every visible frame draws the active hero's view for that facing:
    idle or one of the two stride beats, from the slot hero_dir.c assigns
    (quintra_hero_dir.slot), never another view or hero;
  * both stride beats appear while walking;
  * the metasprite is mirrored (X-flip, columns swapped) exactly when the
    hero faces west and its side view is real art (HERO_SIDE_ART_MASK);
  * after release the hero settles on that view's idle pose and keeps
    facing the way it walked.
"""
from quintra_hero_dir import FACE_E, FACE_N, FACE_S, FACE_W, side_art, slot
from test_will_max import PLAYER, boot, clear_arena, put16

CLASSES = ("wolfkin", "sauran", "corvin", "picsean", "vespine")
IDLE, WALK_A, WALK_B = 0, 82, 160
STRIDE, S_FLIPX = 4, 0x20
DIRECTIONS = (("up", FACE_N), ("right", FACE_E), ("down", FACE_S),
              ("left", FACE_W))
# Start far from the wall the hero walks toward.
START = {"up": (72, 110), "down": (72, 30), "left": (130, 72),
         "right": (20, 72)}


def hero_oam(pb):
    return [tuple(pb.memory[0xFE00 + s * 4 + k] for k in range(4))
            for s in range(4)]


def pose(pb):
    """(first tile of the drawn metasprite, mirrored) or None if hidden."""
    oam = hero_oam(pb)
    if not all(y and x for y, x, _t, _p in oam):
        return None
    flips = {bool(p & S_FLIPX) for _y, _x, _t, p in oam[:2]}
    assert len(flips) == 1, f"upper OAM pair disagrees on mirroring: {oam}"
    flip = flips.pop()
    t0, t1 = oam[0][2], oam[1][2]
    assert t1 == (t0 - 1 if flip else t0 + 1), (
        f"columns not {'swapped' if flip else 'in order'}: {oam}")
    return (t0 - 1 if flip else t0), flip


def check_class(class_id):
    name = CLASSES[class_id]
    mirrored_west = class_id in side_art()
    pb = boot(class_id)
    frames = 0
    for direction, facing in DIRECTIONS:
        clear_arena(pb)
        x, y = START[direction]
        put16(pb, PLAYER + 9, x)
        put16(pb, PLAYER + 11, y)
        pb.tick(4)
        off = slot(class_id, facing) * STRIDE
        want_flip = facing == FACE_W and mirrored_west
        where = f"{name} walking {direction}"
        beats = set()
        pb.button_press(direction)
        for f in range(40):
            pb.memory[PLAYER + 15] = 0          # no i-frame blink
            pb.tick()
            if f < 4 or pb.memory[PLAYER + 13] != facing:
                continue                        # input not polled yet
            p = pose(pb)
            if p is None:
                continue
            base, flip = p
            assert base in (IDLE + off, WALK_A + off, WALK_B + off), (
                f"{where}: tile {base} is not the {direction} view "
                f"(slot {off // STRIDE})")
            assert flip == want_flip, (
                f"{where}: mirrored={flip}, expected {want_flip}")
            if base != IDLE + off:
                beats.add(base)
            frames += 1
        pb.button_release(direction)
        assert beats == {WALK_A + off, WALK_B + off}, (
            f"{where}: stride beats seen {sorted(beats)}")
        for _ in range(20):
            pb.tick()
        assert pb.memory[PLAYER + 13] == facing, (
            f"{name}: facing {pb.memory[PLAYER + 13]} after walking {direction}")
        p = pose(pb)
        assert p == (IDLE + off, want_flip), (
            f"{name}: idle after walking {direction} drew {p}, "
            f"expected ({IDLE + off}, {want_flip})")
    pb.stop(save=False)
    print(f"{name}: 4 directions, {frames} walk frames on their view")


def main():
    for class_id in range(5):
        check_class(class_id)
    print("PASS test_hero_walk_dirs")


if __name__ == "__main__":
    main()
