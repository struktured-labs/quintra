#!/usr/bin/env python3
"""No torn metasprites on lag frames (#512).

On a lag frame, VBlank OAM DMA can land while room_draw is still building
shadow OAM. The screen then shows half of one frame's sprites and half of the
next: a 32x32 basilisk with two crowns, two poses, or a palette on one row
only. room_draw now holds DMA off while it builds (src/game/oam_guard.c).

This test does not look for one particular monster. At the start of
room_draw, and again when the loop reaches audio_tick right after it, the
test snapshots shadow OAM. Each snapshot is a state the game meant to show.
After every frame, the 160 bytes of live OAM must match one of the two
newest snapshots (a sprite that room_tick hid since then is allowed). A mix of
two snapshots is a torn frame.

One more state is legal, on one kind of frame only (#630). When that frame's
VBlank fell inside a build that then finished before the frame ended, the
VBlank showed the build before it, by design. That is the previous finished
build, which the two newest snapshots no longer hold.

The test also counts frames where VBlank actually fell inside room_draw.
Without that pressure a zero-tear result proves nothing, so it must be > 0.
The scenes are the three basilisk tiers, where lane 11 first saw the tear,
and a crowded court of mixed monsters.

  PYTHONPATH=scripts/quintra_sitecustomize:scripts \
    uv run --with pyboy --with pillow --with numpy python scripts/test_oam_no_tear.py
"""
import re
import sys
from collections import deque

from test_will_max import ROM
from quintra_new_monsters import (
    boot, spawn_arena, poke_enemy, put16, PLAYER,
    ENEMY_LEYBEAM, ENEMY_SUN_BASILISK, ENEMY_NOX_BASILISK,
    ENEMY_VEIL_MAGUS, ENEMY_HEX_WALKER, ENEMY_BANE_BRUTE, ENEMY_ZAG_DART,
    ENEMY_FUSE_HURLER,
)

SPR_ENEMY_LEYBEAM_CORE = 219  # as capture_basilisk_sheet.py / basilisk_setup


def symbols():
    out = {}
    for line in ROM.with_suffix(".noi").read_text().splitlines():
        m = re.match(r"DEF (_\w+) 0x([0-9A-Fa-f]+)", line)
        if m:
            out[m.group(1)] = int(m.group(2), 16)
    return out


S = symbols()
SHADOW = S["_shadow_OAM"]
EPOCH = S["_g_vbl_epoch"]
LOOPS = S["_loop_frame_counter"]
OG_STATE = 0xFF9E  # oam_guard.c: 0 idle, 0xFF skip, 0xD0 bank-2 page


def code_hook(pb, name, fn):
    v = S[name]
    bank, a = v >> 16, v & 0xFFFF
    pb.hook_register(0 if a < 0x4000 else bank, a, fn, None)


def matches(live, snap):
    """live is snap, except for slots that room_tick hid since: entity_kill
    parks a dead entity's sprite at once with move_sprite(n, 0, 0), which
    zeroes Y and X and keeps the tile and attributes."""
    if live == snap:
        return True
    for k in range(0, 160, 4):
        if live[k:k + 4] != snap[k:k + 4] and (
                live[k] or live[k + 1] or live[k + 2:k + 4] != snap[k + 2:k + 4]):
            return False
    return True


class Watch:
    def __init__(self, pb):
        self.pb = pb
        # Only the newest two: the build that last finished and the state
        # the current build started from. An older match is a stale frame.
        self.snaps = deque(maxlen=2)
        # The build before the newest finished one, and whether this frame's
        # VBlank fell inside the newest build (#630).
        self.prev_finished = None
        self.last_finished = None
        self.vbl_inside_finished = False
        self.draw_epoch = None
        self.in_draw = 0
        self.torn = 0
        self.held = 0   # frames that legally showed the previous build
        self.front = 0
        self.frames = 0
        self.loops0 = self.loops()
        code_hook(pb, "_room_draw", self.on_draw)
        code_hook(pb, "_audio_tick", self.on_after_draw)

    def loops(self):
        m = self.pb.memory
        return m[LOOPS] | m[LOOPS + 1] << 8

    def shadow(self):
        m = self.pb.memory
        return bytes(m[SHADOW + k] for k in range(160))

    def on_draw(self, _ctx):
        self.snaps.append(self.shadow())
        self.draw_epoch = self.pb.memory[EPOCH]

    def on_after_draw(self, _ctx):
        if self.draw_epoch is None:
            return
        inside = self.pb.memory[EPOCH] != self.draw_epoch
        if inside:
            self.in_draw += 1
        self.draw_epoch = None
        self.snaps.append(self.shadow())
        self.prev_finished, self.last_finished = self.last_finished, self.snaps[-1]
        self.vbl_inside_finished = inside

    def tick(self):
        self.vbl_inside_finished = False
        self.pb.tick()
        self.frames += 1
        # The frame ended inside a build that copied the last finished one to
        # WRAM bank 2: that VBlank's DMA read the bank-2 page (oam_guard.c).
        if self.pb.memory[OG_STATE] == 0xD0:
            self.front += 1
        if len(self.snaps) < 2:
            return
        m = self.pb.memory
        live = bytes(m[0xFE00 + k] for k in range(160))
        if any(matches(live, snap) for snap in self.snaps):
            return
        if (self.vbl_inside_finished and self.prev_finished is not None
                and matches(live, self.prev_finished)):
            self.held += 1
            return
        self.torn += 1


def done(w):
    w.loops_run = (w.loops() - w.loops0) & 0xFFFF
    w.pb.stop(save=False)
    return w


def basilisk(enemy_id, cool, frames_n=220):
    pb = boot(0)
    spawn_arena(pb)
    e = poke_enemy(pb, enemy_id, 48, 64, hp=60, timer=cool - 30)
    pb.memory[e + 12] = SPR_ENEMY_LEYBEAM_CORE
    pb.memory[e + 25] = 0xFF
    w = Watch(pb)
    for i in range(frames_n):
        hx = 128 if i < frames_n // 2 else 8
        put16(pb, PLAYER + 9, hx)
        put16(pb, PLAYER + 11, 64)
        pb.memory[PLAYER + 15] = 120
        w.tick()
    return done(w)


def crowd(frames_n=360, clock=None):
    pb = boot(0, clock=clock)
    spawn_arena(pb)
    kinds = (ENEMY_NOX_BASILISK, ENEMY_VEIL_MAGUS, ENEMY_HEX_WALKER,
             ENEMY_BANE_BRUTE, ENEMY_ZAG_DART, ENEMY_FUSE_HURLER,
             ENEMY_ZAG_DART, ENEMY_HEX_WALKER)
    for i, k in enumerate(kinds):
        poke_enemy(pb, k, 24 + (i % 4) * 32, 32 + (i // 4) * 56, hp=60, i=i)
    w = Watch(pb)
    for i in range(frames_n):
        pb.memory[PLAYER + 15] = 120
        put16(pb, PLAYER + 9, 40 + (i * 3) % 96)
        w.tick()
    return done(w)


def main():
    scenes = [("Ley", lambda: basilisk(ENEMY_LEYBEAM, 100)),
              ("Sun", lambda: basilisk(ENEMY_SUN_BASILISK, 96)),
              ("Nox", lambda: basilisk(ENEMY_NOX_BASILISK, 90)),
              ("crowd", crowd),
              # Clock 187 is a seed where VBlank lands inside a build that
              # then finishes in the same frame, so the previous-build case
              # above is exercised (#630).
              ("crowd@187", lambda: crowd(clock=187))]
    torn = in_draw = front = 0
    for name, run in scenes:
        w = run()
        print(f"[oam-tear] {name}: {w.frames} frames, VBlank inside room_draw "
              f"{w.in_draw}x (bank-2 page {w.front}x), previous build "
              f"{w.held}x, torn {w.torn}, "
              f"game loops {w.loops_run}", flush=True)
        torn += w.torn
        in_draw += w.in_draw
        front += w.front
    if in_draw == 0:
        print("[oam-tear] FAIL no VBlank ever fell inside room_draw: "
              "the scenes no longer exercise lag frames")
        sys.exit(1)
    if torn:
        print(f"[oam-tear] FAIL {torn} torn OAM frames "
              "(live OAM matched neither the last finished build nor the "
              "state the current build started from)")
        sys.exit(1)
    if front == 0:
        print("[oam-tear] FAIL no VBlank read the bank-2 page: the overrun "
              "path of oam_guard.c never ran")
        sys.exit(1)
    print(f"[oam-tear] PASS 0 torn frames across {in_draw} VBlanks "
          "inside room_draw")


if __name__ == "__main__":
    main()
