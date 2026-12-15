#!/usr/bin/env python3
"""Live-ROM contract for the Blind rework (#1294).

While the hero is Blind about half the enemies hide and wink back into view;
a boss-class body stays drawn but drops out briefly; shots always show; the
bodies still hurt; and the frame Blind ends everything is drawn again.

Twelve enemies (eleven 8x8 Skeletons through the SM83 run scan and one
16x16 Orc), an elite Skeleton and a still hostile shot are planted round the
hero and pinned in place. Blind lands through the game's own request byte
(status_apply_req -> status_player_apply). The test samples every finished
OAM build (a hook on oam_cap_end; a crowded room lags, so screen frames would
stretch every duration) and asks which bodies have a sprite on their spot.
Checks, in builds:

  * before Blind every body is in every build;
  * between a sixth and five sixths of the twelve hide (the half is random);
  * a hidden body winks in for 4-7 builds, every 33-95 builds, and is never
    drawn otherwise;
  * the other bodies are in every build;
  * the elite is in at least 85% of builds and never gone for more than
    three in a row;
  * the hostile shot is in every build;
  * the room's BG palettes are not darkened;
  * a Blue Crawler hurts on contact both shown (the control) and hidden;
  * once Blind ends every body is in every build.

With --gif PATH it also saves a GIF of the flicker.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_fold_star_depth as D  # noqa: E402
from test_boss_identity import EN, PL, addr  # noqa: E402

SHADOW_OAM = addr("_shadow_OAM")
ANIM = addr("_entity_anim_counter")
# Sampled once per finished build: entity_draw_all is always followed by
# oam_cap_end (room.c), so its entry sees the whole build in shadow_OAM,
# before the line cap thins it. A crowded test room lags, so screen frames
# would stretch every duration; builds are the game's own frames.
OAM_CAP_END = addr("_oam_cap_end")
CAM_X, CAM_Y = addr("_room_camera_x"), addr("_room_camera_y")
APPLY_REQ = addr("_status_apply_req")
KIND = addr("_player_status_kind")
TICKS = addr("_player_status_ticks")
BLIND = 5
ENT_ENEMY, ENT_PROJECTILE = 2, 1
# Skeletons: a Blue Crawler's own AI drops it out of whole builds now and
# then, which would read as a wink. The Orc is the 16x16 body.
SKELETON, ORC, CONTACT = 3, 4, 0
SPR_SKELETON, SPR_ORC = 22, 23
SAURAN = 1
IFRAMES = 15          # player.iframes
SHIELD = 20           # player.shield_timer
FRAMES = 600
# One body per 9-px band, so no scanline crowds past the OAM line cap
# (#1145 would otherwise thin a row on its own and read as a wink).
OFFSETS = [((-56, -28, 28, 56)[k % 4], -58 + 9 * k) for k in range(12)]
ELITE_SLOT, SHOT_SLOT = 12, 13
failures = []


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        failures.append(msg)


def r16(pb, a):
    return pb.memory[a] | (pb.memory[a + 1] << 8)


def w16(pb, a, v):
    pb.memory[a], pb.memory[a + 1] = v & 0xFF, (v >> 8) & 0xFF


def slot_addr(slot):
    return EN + slot * D.ENTITY_SIZE


def plant(pb, slot, kind, x, y, eid=SKELETON, tile=SPR_SKELETON, flags=0):
    a = slot_addr(slot)
    for k in range(D.ENTITY_SIZE):
        pb.memory[a + k] = 0
    pb.memory[a] = kind
    pb.memory[a + 1] = D.EF_ACTIVE | D.EF_ALIVE | flags | (
        D.EF_ON_SCREEN if kind == ENT_ENEMY else 0)
    w16(pb, a + 3, x)
    w16(pb, a + 7, y)
    pb.memory[a + 12] = tile
    pb.memory[a + 13] = 2
    pb.memory[a + 14] = 50
    if kind == ENT_ENEMY:
        pb.memory[a + D.AI] = eid
    else:
        pb.memory[a + 16] = 90             # a long-lived, still shot
    pb.memory[a + 25] = 0x77
    pb.memory[a + 26] = 1


class Room:
    def __init__(self, pb):
        self.pb = pb
        D.clear_entities(pb)
        self.hx, self.hy = D.hero_xy(pb)
        pb.memory[PL] = SAURAN
        self.spots = {}
        for slot, (dx, dy) in enumerate(OFFSETS):
            orc = slot == 3
            plant(pb, slot, ENT_ENEMY, self.hx + dx, self.hy + dy,
                  ORC if orc else SKELETON, SPR_ORC if orc else SPR_SKELETON)
            self.spots[slot] = (self.hx + dx, self.hy + dy)
        plant(pb, ELITE_SLOT, ENT_ENEMY, self.hx, self.hy - 72,
              flags=D.EF_ELITE)
        self.spots[ELITE_SLOT] = (self.hx, self.hy - 72)
        plant(pb, SHOT_SLOT, ENT_PROJECTILE, self.hx, self.hy + 72,
              tile=SPR_SKELETON)
        self.spots[SHOT_SLOT] = (self.hx, self.hy + 72)

    def pin(self):
        pb = self.pb
        for slot, (x, y) in self.spots.items():
            a = slot_addr(slot)
            w16(pb, a + 3, x)
            w16(pb, a + 7, y)
            pb.memory[a + 14] = 50
            if slot == SHOT_SLOT:
                pb.memory[a + 16] = 90
        w16(pb, PL + 9, self.hx)
        w16(pb, PL + 11, self.hy)
        pb.memory[PL + 2] = pb.memory[PL + 1]
        pb.memory[PL + SHIELD] = 0          # a raised Sauran guard stops contact

    def cells(self):
        """(x, y, tile) of every OBJ in the buffer just written, in room px."""
        pb = self.pb
        cx, cy = r16(pb, CAM_X), r16(pb, CAM_Y)
        out = []
        for k in range(40):
            y, x = pb.memory[SHADOW_OAM + 4 * k], pb.memory[SHADOW_OAM + 4 * k + 1]
            if 0 < y < 160 and 0 < x < 168:
                out.append((x - 8 + cx, y - 16 + cy, pb.memory[SHADOW_OAM + 4 * k + 2]))
        return out

    def tiles_on(self, slot, cells):
        x, y = self.spots[slot]
        return {t for ox, oy, t in cells if x - 8 <= ox <= x + 16 and y - 8 <= oy <= y + 16}

    def drawn(self):
        """Slots with an OBJ on their spot in the buffer just written."""
        pb = self.pb
        cx, cy = r16(pb, CAM_X), r16(pb, CAM_Y)
        objs = []
        for k in range(40):
            y, x = pb.memory[SHADOW_OAM + 4 * k], pb.memory[SHADOW_OAM + 4 * k + 1]
            if 0 < y < 160 and 0 < x < 168:
                objs.append((x - 8, y - 16))
        out = set()
        for slot, (x, y) in self.spots.items():
            sx, sy = x - cx, y - cy
            if any(sx - 8 <= ox <= sx + 16 and sy - 8 <= oy <= sy + 16
                   for ox, oy in objs):
                out.add(slot)
        return out

    def step(self, n=1):
        for _ in range(n):
            self.pin()
            D.tick(self.pb, 1)


def runs(seq, value):
    """(start, length) of every maximal run of `value` in seq."""
    out, start = [], None
    for i, v in enumerate(seq + [not value]):
        if v == value and start is None:
            start = i
        elif v != value and start is not None:
            out.append((start, i - start))
            start = None
    return out


def bg_palettes(pb):
    keep = pb.memory[0xFF68]
    out = []
    for i in range(16):
        pb.memory[0xFF68] = i
        out.append(pb.memory[0xFF69])
    pb.memory[0xFF68] = keep
    return out


class Builds:
    """Every finished build's drawn set, taken at oam_cap_end's entry."""

    def __init__(self, pb, room):
        self.room, self.log, self.raw = room, [], []
        v = OAM_CAP_END
        pb.hook_register(v >> 16, v & 0xFFFF, self._hook, None)

    def _hook(self, _ctx):
        self.log.append(self.room.drawn())
        self.raw.append(self.room.cells())

    def take(self):
        out, self.log, self.raw = self.log, [], []
        return out

    def take_tiles(self, slot):
        """(drawn set, tiles on the slot's spot) per build since the last take."""
        out = [(d, self.room.tiles_on(slot, c)) for d, c in zip(self.log, self.raw)]
        self.log, self.raw = [], []
        return out


def hurts(pb, room, slot, want_hidden, builds):
    """Stand on `slot` and report whether a contact hit lands (HP lost or
    i-frames started) on a build where the body is hidden (want_hidden) or
    drawn. The hero then covers the spot, so visibility on the hit frame is
    read by the body's own tiles, learned while the hero stands away; a
    hit on the wrong visibility is discarded and the wait goes on (a
    Crawler only bites in some phases of its own AI)."""
    tiles = set()
    for _ in range(200):
        pb.memory[TICKS] = 60
        room.step()
        for d, t in builds.take_tiles(slot):
            tiles |= t
    hp = pb.memory[PL + 1]
    home = room.hx, room.hy
    # The hero's hurt box is 6x6 at (x+5, y+9): stand so the body covers it
    # (as test_balance_hit_source does).
    room.hx, room.hy = room.spots[slot][0] - 4, room.spots[slot][1] - 8
    lost = False
    pb.memory[PL + IFRAMES] = 0
    for _ in range(900):
        pb.memory[TICKS] = 60
        room.pin()
        pb.memory[PL + 2] = hp
        D.tick(pb, 1)
        got = builds.take_tiles(slot)
        # A hit that lands starts i-frames even when DEF takes it to 0.
        if pb.memory[PL + 2] < hp or pb.memory[PL + IFRAMES]:
            shown = bool(got) and bool(got[-1][1] & tiles)
            if got and shown != want_hidden:
                lost = True
                break
            for _ in range(40):          # let the i-frames run out
                room.pin()
                pb.memory[PL + 2] = hp
                D.tick(pb, 1)
            builds.take()
            pb.memory[PL + IFRAMES] = 0
    room.hx, room.hy = home
    room.step(30)
    builds.take()
    check(bool(tiles), f"slot {slot}: learned its tiles {sorted(tiles)}")
    return lost


def blind_case(pb, gif):
    room = Room(pb)
    builds = Builds(pb, room)
    room.step(20)
    base = builds.take()
    missing = sorted({s for d in base for s in set(room.spots) - d})
    check(not missing, f"before Blind every body is in every build (missing {missing})")
    pal_before = bg_palettes(pb)
    pb.memory[APPLY_REQ] = BLIND
    room.step(4)
    check(pb.memory[KIND] == BLIND, f"Blind landed (kind {pb.memory[KIND]})")
    check(bg_palettes(pb) == pal_before, "the room's BG palettes are not darkened")
    builds.take()
    images = []
    for f in range(FRAMES):
        pb.memory[TICKS] = 60              # keep Blind live for the window
        room.step()
        if gif and f % 2 == 0 and f < 240:
            images.append(pb.screen.image.copy())
    log = builds.take()
    n = len(log)
    print(f"  {n} builds in {FRAMES} frames")
    seen = {slot: [slot in d for d in log] for slot in room.spots}
    hidden = [s for s in range(12) if sum(seen[s]) < n // 2]
    shown = [s for s in range(12) if s not in hidden]
    print(f"  hidden {hidden}, shown {shown}")
    check(2 <= len(hidden) <= 10, f"about half the twelve hide ({len(hidden)})")
    check(all(all(seen[s]) for s in shown),
          f"the others are in every build {[s for s in shown if not all(seen[s])]}")
    for s in hidden:
        winks = runs(seen[s], True)
        inner = [w for w in winks if w[0] > 0 and w[0] + w[1] < n]
        lens = sorted({w[1] for w in inner})
        gaps = [b[0] - a[0] for a, b in zip(inner, inner[1:])]
        check(len(inner) >= 2 and all(4 <= k <= 7 for k in lens),
              f"slot {s}: {len(inner)} winks of {lens} builds")
        check(bool(gaps) and all(33 <= g <= 95 for g in gaps),
              f"slot {s}: winks every {min(gaps or [0])}-{max(gaps or [0])} builds")
    elite = seen[ELITE_SLOT]
    gone = [k for _, k in runs(elite, False)]
    check(sum(elite) >= n * 85 // 100 and all(k <= 3 for k in gone),
          f"the elite stays drawn ({sum(elite)}/{n}, gone runs {sorted(set(gone))})")
    check(all(seen[SHOT_SLOT]), f"the hostile shot is in every build "
          f"({sum(seen[SHOT_SLOT])}/{n})")
    if hidden and shown:
        # Skeletons do no contact damage; a Blue Crawler does. Which slots
        # hide depends on the slot and seed only, not on the enemy.
        for slot in (shown[0], hidden[0]):
            pb.memory[slot_addr(slot) + D.AI] = CONTACT
        check(hurts(pb, room, shown[0], False, builds),
              f"control: a shown body hurts on contact (slot {shown[0]})")
        check(hurts(pb, room, hidden[0], True, builds),
              f"a hidden body still hurts on contact (slot {hidden[0]})")
        # Re-plant them whole: a Crawler's AI state would linger in a
        # Skeleton and can drop it out of builds.
        for slot in (shown[0], hidden[0]):
            orc = slot == 3
            x, y = room.spots[slot]
            plant(pb, slot, ENT_ENEMY, x, y, ORC if orc else SKELETON,
                  SPR_ORC if orc else SPR_SKELETON)
    # End it: the next status beat clears Blind.
    pb.memory[TICKS] = 1
    for _ in range(12):
        room.step()
        if pb.memory[KIND] != BLIND:
            break
    check(pb.memory[KIND] != BLIND, "Blind ended")
    builds.take()
    room.step(60)
    after = builds.take()
    missing = sorted({s for d in after for s in set(room.spots) - d})
    check(bool(after) and not missing,
          f"after Blind every body is in every build (missing {missing})")
    if gif and images:
        Path(gif).parent.mkdir(parents=True, exist_ok=True)
        big = [im.resize((im.width * 3, im.height * 3), 0) for im in images]
        big[0].save(gif, save_all=True, append_images=big[1:], duration=33, loop=0)
        print(f"  GIF: {gif} ({len(big)} frames)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gif")
    args = ap.parse_args()
    pb = D.start_run()
    try:
        blind_case(pb, args.gif)
    finally:
        pb.stop(save=False)
    if failures:
        print(f"FAIL: {len(failures)} check(s)")
        return 1
    print("PASS: Blind hides enemies and winks them back")
    return 0


if __name__ == "__main__":
    sys.exit(main())
