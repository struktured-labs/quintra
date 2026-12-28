#!/usr/bin/env python3
"""Glarestone and Cragmortar sound their attacks, each at its moment (#1977, #1978).

In a live room with each guardian (trap_sentry.c, guardian_sfx.c), the sound
registers read every frame beside the guardian's own phase and clock:

  Glarestone   two clicks as it locks on; the zap from the first tick of the beam,
               whether the hero is hit or has walked away;
  Cragmortar   four bell strokes a quarter of the flight apart, each lower than
               the last (channel 1 alone, measured), the boom on the tick the ball
               lands, its note the lowest of all; hit or not;
  both         no tone above 600 Hz;
               two guardians at once: one bell, one boom, never a second start;
               one off screen is silent unless its shot can reach the hero;
               the low-health blip, the low-health heartbeat, a sound that claimed
               the channel for longer and the hero's own hurt keep their channel;
               the claims run out, so the music has both channels back.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy --with pillow --with numpy python scripts/test_guardian_sounds.py
"""
import sys

import numpy as np

from test_stage_archetypes import generated_room
from test_stage_events import PL, addr, world_tile
from test_trap_guardians import FIRE, LASER, LOBBER, LOCK, REST, num, ready, stand_spot
from test_trap_sentry import S, hero, quiet, sentry

NR12, NR42, NR51 = 0xFF12, 0xFF21, 0xFF25
CH1, CH4, HOLD = addr("_sfx_ch1_busy"), addr("_ch4_busy_frames"), addr("_music_drum_hold")
COUNT, PEND = addr("_trap_sentry_count"), addr("_pend_kind")
LAYERS = addr("_music_layers")
LOCK_NOTE, ZAP, BELL, BOOM = 0xC1, 0xF1, 0xD3, 0xF3
CLICK, CRACK, RUMBLE = 0xA1, 0xF1, 0xF3
fails = []


def ok(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        fails.append(what)


def follow(pb, spot, each=None, solo=False, stay=True):
    """From the lock to well into the rest, a frame at a time: [(phase, timer,
    NR12, ch1 claim, NR42, ch4 claim)], and channel 1's own wave with solo."""
    log, wave = [], []
    rest = 0
    while rest < 40 and len(log) < 300:
        if stay:
            hero(pb, *spot)
        if each:
            each(pb, len(log))
        elif sentry(pb)["phase"] == LOCK and sentry(pb)["timer"] > 12:
            # The room's own sounds (a rift, an event) are not this test's.
            pb.memory[CH1] = pb.memory[CH4] = pb.memory[PEND] = 0
        if solo:
            pb.memory[NR51] = 0x11
        pb.tick()
        quiet(pb)
        m, s = pb.memory, sentry(pb)
        log.append((s["phase"], s["timer"], m[NR12], m[CH1], m[NR42], m[CH4]))
        wave.append(pb.sound.ndarray[:, 0].astype(float).copy())
        rest += s["phase"] == REST
    return log, wave


def starts(log, env, col=2):
    """Frames where a claim for this envelope begins or is renewed."""
    out = []
    for k in range(len(log)):
        if log[k][col] == env and (not k or log[k][col + 1] > log[k - 1][col + 1]):
            out.append(k)
    return out


def alone(pb):
    """One guardian, no monster and no other trap; the fanfare for the emptied room is over."""
    pb.memory[COUNT] = 0
    pb.memory[addr("_trap_sink")] = 0          # a Rift Sink there would carry the hero off
    for _ in range(240):
        quiet(pb)
        pb.tick()
    pb.memory[COUNT] = 1


def clock(log, k):
    return log[k][0], log[k][1]


def pitch(wave, k, frames=4):
    x = np.concatenate(wave[k + 1:k + 1 + frames])
    x = x - np.median(x)
    up = np.flatnonzero((x[1:] > 0) & (x[:-1] <= 0))
    return 48000 / np.diff(up).mean() if len(up) > 1 else 0


def laser(pb, _tiles):
    alone(pb)
    s = sentry(pb)
    spot = stand_spot(pb, s["x"] * 8 + 8, s["y"] * 8 + 8, 44)
    ready(pb, spot)
    at_lock = pb.memory[NR12], pb.memory[NR42]
    ok(at_lock == (LOCK_NOTE, CLICK), f"Glarestone clicks on the frame it locks ({at_lock[0]:#x}, {at_lock[1]:#x})")
    log, wave = follow(pb, spot, solo=True)
    ok([clock(log, k) for k in starts(log, LOCK_NOTE)][-1:] == [(LOCK, 4)], "and once more four ticks on")
    fire = next(k for k, r in enumerate(log) if r[0] == FIRE)
    zap = starts(log, ZAP)
    ok(zap and zap[0] == fire and log[fire][4] == CRACK, "its zap starts on the beam's first tick, tone and noise")
    ok(110 < pitch(wave, fire, 2) < 600, f"a low buzz, {pitch(wave, fire, 2):.0f} Hz")
    end = [r for r in log if r[0] == REST][25]
    ok(end[3] == end[5] == 0, "25 ticks after the beam both channels are the music's again")

    # A hero who is not on the line any more: it sounds all the same.
    miss = aside(pb, spot, s)
    zap = [clock(miss, k) for k in starts(miss, ZAP)]
    ok(zap == [(FIRE, t) for t in range(0, 14, 2)], f"a beam that hits nobody sounds too, whole ({len(zap)} bursts)")

    # What must not be cut.
    for name, env, claim in (("the low-health blip", 0x62, 8), ("the hero's hurt", 0xE1, 8),
                             ("a sound that claimed it for longer", 0xB3, 22)):
        ready(pb, spot)

        def busy(pb, _n, env=env, claim=claim):
            pb.memory[NR12], pb.memory[CH1] = env, claim
        log, _ = follow(pb, spot, each=busy)
        ok(not any(r[2] == ZAP for r in log), f"{name} keeps channel 1")
    ready(pb, spot)

    def beat(pb, _n):
        pb.memory[LAYERS] |= 0x80
    log, _ = follow(pb, spot, each=beat)
    ok(not any(r[4] in (CRACK, 0xE1) for r in log if r[0] == FIRE),
       "while the low-health heartbeat plays, the noise channel stays its own")
    ok(any(r[2] == ZAP for r in log), "and the zap's tone still sounds")
    pb.memory[LAYERS] &= 0x7F

    # A cue whose start was not heard (it began off screen) stays silent to its
    # end, also when the statue comes into view halfway.
    import re
    from test_sound_slides import ROM, Cart
    c = Cart.__new__(Cart)
    c.pb, c.m = pb, pb.memory
    c.sym = {k: int(v, 16) for k, v in re.findall(r"DEF (\S+) 0x([0-9A-Fa-f]+)", ROM.with_suffix(".noi").read_text())}
    c.at = c.sym["s__HEAP"] + 48
    pb.memory[COUNT] = 0
    for _ in range(200):
        pb.tick()
    _, mid = c.call("guard_sfx", 1, 0, 4)          # GUARD_LOCK, tick 4, never started
    _, start = c.call("guard_sfx", 1, 0, 0)
    for _ in range(4):
        pb.tick()
    _, again = c.call("guard_sfx", 1, 0, 4)
    ok(not mid and start and again, f"only a cue that was started plays on (claims {mid}, {start}, {again})")
    pb.memory[COUNT] = 1


def aside(pb, spot, s):
    """An attack the hero has left the line of."""
    ready(pb, spot)
    dx, dy = spot[0] - (s["x"] * 8 + 8), spot[1] - (s["y"] * 8 + 8)
    ways = [(spot[0] + k, spot[1]) if abs(dy) > abs(dx) else (spot[0], spot[1] + k) for k in (28, -28, 36, -36)]
    other = next(w for w in ways if all(world_tile(pb, (w[0] + i) >> 3, (w[1] + j) >> 3) in (1, 19, 20)
                                        for i in (-8, 0, 8) for j in (-8, 0, 8)))
    before = pb.memory[PL + 2]
    log, _ = follow(pb, other)
    ok(pb.memory[PL + 2] == before == 24, "CONTROL: the hero stood clear of the beam")
    return log


def lobber(pb, _tiles):
    m = pb.memory
    alone(pb)
    s = sentry(pb)
    spot = stand_spot(pb, s["x"] * 8 + 8, s["y"] * 8 + 8, 44)
    fly = num("LOBBER_FLY_FRAMES")
    ready(pb, spot)
    log, wave = follow(pb, spot, solo=True)
    bells, booms = starts(log, BELL), starts(log, BOOM)
    ok([clock(log, k) for k in bells] == [(FIRE, t) for t in range(0, fly, fly // 4)],
       f"Cragmortar's bell strikes at {[clock(log, k) for k in bells]}")
    land = next(k for k, r in enumerate(log) if r[0] == REST)
    ok(booms == [land] and log[land][4] in (CRACK, RUMBLE), f"the boom is on the tick it lands ({booms}, {land})")
    ok(any(r[4] == RUMBLE for r in log[land:land + 12]), "and rumbles after its crack")
    notes = [pitch(wave, k) for k in bells + booms]
    ok(len(notes) == 5 and all(a > b + 15 for a, b in zip(notes, notes[1:])) and max(notes) < 600,
       f"the bell falls to the landing: {[round(n) for n in notes]} Hz")
    end = [r for r in log if r[0] == REST][30]
    ok(end[3] == end[5] == 0, "30 ticks after the landing both channels are the music's again")

    ready(pb, spot)
    log, _ = follow(pb, (spot[0] + 40 if spot[0] < 100 else spot[0] - 40, spot[1]))
    ok(len(starts(log, BELL)) == 4 and len(starts(log, BOOM)) == 1, "a ball that hits nobody sounds the same")

    # Two at once, the second a few ticks behind: the first is heard whole.
    lock = num("SENTRY_LOCK_FRAMES")

    def second(x, y, mark, timer):
        m[COUNT] = 2
        for k, v in zip(range(0, 14, 2), (x, y, mark[0], LOCK, timer, mark[1], 0)):
            m[S + k + 1] = v

    for late in (1, 5, 12):
        ready(pb, spot)
        second(s["x"], s["y"], spot, 256 - late if late > 1 else 255)
        m[S + 9] = 0
        first = m[S + 8]
        m[S + 8] = first + late
        log, _ = follow(pb, spot)
        n, b = len(starts(log, BELL)), len(starts(log, BOOM))
        ok(n == 4 and b in ((1,) if late < 12 else (1, 2)), f"two lobbers {late} ticks apart: {n} strokes, {b} boom(s)")

    # One off screen, the hero's own statue resting.
    cam = m[addr("_room_camera_x")]
    fx = 28 if cam < 40 else 2
    off = (fx * 8 + 8, s["y"] * 8 + 8)
    ok(not 0 <= off[0] - cam < 168, "CONTROL: the other statue is off screen")

    def resting(pb, _n):
        m[S + 6], m[S + 8] = REST, 20
    for mark, want, name in ((off, 0, "its mark off screen too: silent"), (spot, 4, "its mark beside the hero: heard")):
        ready(pb, spot)
        second(fx, s["y"], mark, lock - 3)
        got = []
        for _ in range(60):
            resting(pb, 0)
            hero(pb, *spot)
            pb.tick()
            quiet(pb)
            got.append((0, 0, m[NR12], m[CH1], 0, 0))
        n = len(starts(got, BELL))
        ok(n == want, f"a lobber off screen, {name} ({n} strokes)")
    m[COUNT] = 1


def main():
    for room, probe in ((LASER, laser), (LOBBER, lobber)):
        generated_room(room[0], seed=room[1], local_room=room[2], probe=probe)
    print(f"[guardian-sounds] {'PASS' if not fails else f'FAIL ({len(fails)})'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
