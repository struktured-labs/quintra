#!/usr/bin/env python3
"""A boss floor patch never puts the hero into a wall (#1825).

A void, lava or wall-spike patch (boss_floor.c) hurts the hero and puts them
back on their last safe spot. It kept that spot as a tile and used the tile's
middle: against a side wall the body then stood two pixels inside the wall, and
no input moved the hero until they died (The Unnamer, Sauran, 508 frames).

In every arena that has floor patches, on Normal and Easy, with a patch from
the game's own boss_floor_add:

  1. the hero stands still at the right wall (x 200..202), the left wall
     (x 6, 7), and the top and bottom edges, as a patch opens under them. They
     lose health once, and are on clear ground;
  2. from there every direction that was open before still walks;
  3. a hero who steps onto an open patch from beside the wall goes back to
     where they stood, to the pixel;
  4. if a body or wall has come to stand on that spot, the hero stays where
     they are.

  uv run --with pyboy python scripts/test_boss_floor_wall.py
"""
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_boss_identity import EN, PL, addr, enter_boss, put16  # noqa: E402
from test_enemy_shot_shapes import Caller  # noqa: E402
import test_kiln_king as kiln  # noqa: E402

LIVE = addr("_boss_floor_live")
KIND, PAINTED = addr("_bf_kind"), addr("_bf_painted")
CLEAR, ADD = addr("_room_player_position_clear"), addr("_boss_floor_add")
TM = addr("_room_tilemap")
LAVA, VOID, WALL = 1, 3, 5
PILLAR = 21
OPEN = 2                        # bf_painted: the patch is live
NAMES = {0: "Harkstone", 2: "Kiln King", 3: "Rimeweaver", 4: "Bogheart", 5: "Duskharrow",
         6: "Sun Golem", 7: "Blood Hydra", 8: "The Unnamer"}
# The patches that put the hero back, by who uses them; void elsewhere, so a
# boss that is given one later is covered.
KINDS = {7: (LAVA, WALL)}
STEPS = {"left": (-1, 0), "right": (1, 0), "up": (0, -1), "down": (0, 1)}
fails, stepped = [], set()


def check(ok, what):
    if not ok:
        fails.append(what)
        print("FAIL", what)
    return ok


class Arena:
    def __init__(self, stage, easy):
        self.pb, self.core = enter_boss(stage, keep_open=True, clock=777, easy=easy)
        self.m = self.pb.memory
        if stage == 2:                    # his floor comes with the fused King
            kiln.fuse(self.pb, self.core, (16, 112))
        self.call = Caller(self.pb)
        for _ in range(600):
            if self.m[LIVE]:
                break
            self.tick()

    def tick(self, n=1, safe=True):
        """n frames with nothing but the floor to hurt the hero."""
        for _ in range(n):
            for i in range(32):
                e = EN + i * 28
                if self.m[e] == 1 or (self.m[e] == 2 and e != self.core):
                    self.m[e] = self.m[e + 1] = 0
            if safe:
                self.m[PL + 15] = 30
                self.m[PL + 2] = self.m[PL + 1]
            self.pb.tick()

    def at(self):
        return self.m[PL + 9], self.m[PL + 11]

    def stand(self, x, y):
        put16(self.pb, PL + 9, x)
        put16(self.pb, PL + 11, y)

    def clear(self, x, y):
        return self.call.call(CLEAR, (x, 2), (y, 2)) & 0xFF

    def save(self):
        out = io.BytesIO()
        self.pb.save_state(out)
        return out

    def load(self, state):
        state.seek(0)
        self.pb.load_state(state)

    def patch(self, kind, tx, ty, w=2, h=2):
        for k in range(4):
            self.m[KIND + k] = self.m[PAINTED + k] = 0
        return self.call.call(ADD, (kind, 1), (tx, 1), (ty, 1), (w, 1), (h, 1), (40, 1),
                              (200, 1)) & 0xFF

    def opened(self, slot, hold):
        """Until the patch is live, the hero on `hold`: the frames it took."""
        for n in range(1, 121):
            self.stand(*hold)
            self.tick()
            if self.m[PAINTED + slot] == OPEN:
                return n
        return 0

    def quiet(self, hold, frames):
        """The same wait with no patch: is `hold` still clear ground? A boss
        can walk or land there on its own."""
        for _ in range(frames):
            self.stand(*hold)
            self.tick()
        self.tick(4)
        return self.at() == hold and self.clear(*hold)

    def fall(self):
        """The floor may hurt now: True once it did. Its i-frames tell, not
        the health: a boss's soak can take a hit down to 0."""
        for _ in range(60):
            self.m[PL + 15] = 0
            self.tick(safe=False)
            if self.m[PL + 15] >= 40:
                return True
        return False

    def walks(self, key, frames=24):
        start = self.at()
        self.pb.button_press(key)
        self.tick(frames)
        self.pb.button_release(key)
        self.tick(2)
        end = self.at()
        dx, dy = STEPS[key]
        return (end[0] - start[0]) * dx + (end[1] - start[1]) * dy


def cell(x, y):
    return (x + 8) >> 3, (y + 12) >> 3


def arena(stage, easy):
    a = Arena(stage, easy)
    who = f"{NAMES[stage]}, {'Easy' if easy else 'Normal'}"
    if not check(a.m[LIVE] == 1, f"{who}: the arena has no floor patches"):
        a.pb.stop(save=False)
        return
    fresh, done = a.save(), 0
    for kind in KINDS.get(stage, (VOID,)):
        for x, y in ((200, 104), (201, 104), (202, 104), (6, 104), (7, 104), (6, 60),
                     (202, 60), (40, 0), (184, 0), (40, 112), (184, 112)):
            a.load(fresh)
            a.stand(x, y)
            a.tick(2)
            if a.at() != (x, y) or not a.clear(x, y):
                continue                  # a body or a wall stands there here
            tx, ty = cell(x, y)
            tx, ty = min(max(tx - 1, 1), 25), min(max(ty - 1, 1), 14)
            before = a.save()
            slot = a.patch(kind, tx, ty)
            where = f"{who}, patch {kind}, hero {x},{y}"
            waited = slot < 4 and a.opened(slot, (x, y))
            if not check(waited, f"{where}: no patch opened"):
                continue
            check(a.fall(), f"{where}: the patch did not hurt")
            now, after = a.at(), a.save()
            inside = not a.clear(*now)
            a.load(before)                # the control
            if not a.quiet((x, y), waited):
                continue
            check(not inside, f"{where}: put back inside a wall at {now}")
            open_ways = a.save()
            for key in STEPS:
                a.load(open_ways)
                free = a.walks(key)
                if free < 8:
                    continue
                a.load(after)
                got = a.walks(key)
                check(got >= 6, f"{where}: {key} walks {got} px after, {free} without a patch")
            done += 1
    check(done >= 6, f"{who}: only {done} spots tried")
    print(f"ok   {who}: {done} spots" if not fails else f"     {who}: {done} spots")
    # Stepping onto an open patch: back to the pixel, or left alone if a wall
    # has closed over that spot.
    for (x, y), taken in (((201, 72), False), ((36, 72), False), ((36, 72), True)):
        a.load(fresh)
        a.stand(x, y)
        a.tick(2)
        if a.at() != (x, y) or not a.clear(x, y) or not a.clear(x, y + 24):
            continue
        tx, ty = cell(x, y + 24)
        before = a.save()
        if not a.quiet((x, y), 50) or not a.clear(x, y + 24):
            continue
        a.load(before)
        slot = a.patch(VOID, min(tx, 25), ty)
        what = f"{who}: onto a patch from {x},{y}{', since walled up' if taken else ''}"
        if not check(slot < 4 and a.opened(slot, (x, y)), f"{what}: it never opened"):
            continue
        a.stand(x, y)
        a.tick(2)
        if taken:
            for col in range((x + 2) >> 3, ((x + 13) >> 3) + 1):
                a.m[TM + ((y + 8) >> 3) * 20 + col] = PILLAR
        a.stand(x, y + 24)
        want = (x, y + 24) if taken else (x, y)
        check(a.fall() and a.at() == want, f"{what}: the hero is at {a.at()}, not {want}")
        stepped.add(taken)
    a.pb.stop(save=False)


def main():
    for stage in NAMES:
        for easy in (False, True):
            arena(stage, easy)
    check(stepped == {False, True}, f"the step-on cases ran: {stepped}")
    if fails:
        sys.exit(f"[boss-floor-wall] FAIL {len(fails)}")
    print("[boss-floor-wall] PASS every hero put back can walk away")


if __name__ == "__main__":
    main()
