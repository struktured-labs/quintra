#!/usr/bin/env python3
"""The song steps back under the warnings a small speaker loses.

The floor attacks' wind-up and big strike and the low-health blip play over the
boss songs at half volume (music_duck_for, music_fx.c). On the live cart, in
Rimeweaver's arena, with the song's own notes read from the sound registers:

  1. While the duck runs, the lead, the drums and the bass start at half of what
     the song asks for; before and after it, at all of it.
  2. The lead note already sounding is turned down at once, and never up.
  3. The song keeps its place: the same row after a duck as without one.
  4. Each cue asks for its own length; the tick and small strike ask for none.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with pyboy python scripts/test_music_duck.py
"""
import sys

from test_boss_identity import PL, addr, enter_boss
from test_sound_slides import Cart

DUCK, ROW, GAIN = addr("_music_duck"), addr("_music_song_row"), addr("_music_song_gain")
NR22, NR32, NR42 = 0xFF17, 0xFF1C, 0xFF21
fails = 0


def check(ok, what):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    fails += not ok


class Song:
    """The boss song in a fresh arena, notes read a frame at a time."""

    def __init__(self):
        self.pb, _ = enter_boss(3, keep_open=True)
        self.m = self.pb.memory
        self.cart = Cart.__new__(Cart)
        self.cart.pb, self.cart.m, self.cart.sym = self.pb, self.m, SYM
        self.cart.at = SYM["s__HEAP"] + 48

    def tick(self, hp=None):
        self.m[PL + 2], self.m[PL + 15] = hp or self.m[PL + 1], 60
        self.pb.tick()

    def run(self, frames, call=None):
        """[(row, duck, gain, NR22, NR32, NR42)] a frame."""
        out = []
        for f in range(frames):
            if call and f == 0:
                self.m[PL + 15] = 60
                self.cart.call(*call)
            else:
                self.tick()
            m = self.m
            out.append((m[ROW] | m[ROW + 1] << 8, m[DUCK], m[GAIN], m[NR22], m[NR32], m[NR42]))
        return out


SYM = None


def main():
    global SYM
    from test_boss_identity import NOI
    import re
    SYM = {k: int(v, 16) for k, v in re.findall(r"DEF (\S+) 0x([0-9A-Fa-f]+)", NOI)}
    print("  (the ear judges the sound; this holds the mechanism)")

    # The same stretch of song twice, plain and ducked. The boss fights on and
    # ducks the song itself, so take a stretch it leaves alone: the fight runs
    # the same way each time.
    ASK, SPAN = 45, 125
    s = Song()
    seen = s.run(3000)
    s.pb.stop(save=False)
    quiet = [f for f in range(60, 3000 - SPAN) if not any(r[1] for r in seen[f - 5:f + SPAN])
             and sum(r[3] >> 4 > 3 for r in seen[f:f + ASK]) > 30]
    check(bool(quiet), f"a stretch of {SPAN} frames without a warning (at frame {quiet[0] if quiet else None})")
    if not quiet:
        return 1
    plain = seen[quiet[0]:quiet[0] + SPAN]
    s = Song()
    s.run(quiet[0])
    ducked = s.run(SPAN, ("music_duck_for", ASK))
    s.pb.stop(save=False)
    lag = sum(a[0] != b[0] for a, b in zip(plain, ducked))
    check(lag <= 2 and plain[-1][0] == ducked[-1][0], f"the song keeps its place ({lag} of {SPAN} frames a row apart)")
    live = [f for f, r in enumerate(ducked) if r[1]]
    check(len(live) in (ASK - 1, ASK) and live[-1] <= ASK, f"asked for {ASK} frames, it runs {len(live)}")
    low = softer = same = 0
    for f, (a, b) in enumerate(zip(plain, ducked)):
        if a[0] != b[0]:
            continue
        va, vb = a[3] >> 4, b[3] >> 4
        if b[1] and va:
            low += 1
            softer += vb < va and vb >= va // 2 - 2
            if vb > va:
                check(False, f"frame {f}: the lead got louder, {va} -> {vb}")
        elif f > live[-1] + 40:
            same += va == vb
    check(low > 25 and softer >= low * .9, f"the lead sounds at about half in {softer} of {low} frames under the duck")
    after = sum(1 for f, (a, b) in enumerate(zip(plain, ducked)) if f > live[-1] + 40 and a[0] == b[0])
    check(after > 30 and same >= after * .95, f"and as before afterwards ({same} of {after} frames)")
    check(plain[0][3] >> 4 >= ducked[0][3] >> 4, "a note already sounding is turned down at once")
    bass = [(a[4] & 0x60, b[4] & 0x60) for a, b in zip(plain, ducked) if b[1] and a[4] & 0x60 and a[0] == b[0]]
    check(bass and sum(y > x for x, y in bass) >= len(bass) * .8, f"the bass drops a step in {sum(y > x for x, y in bass)} of {len(bass)} frames")

    # What each cue asks for.
    s = Song()
    asks = {}
    blip = was = 0
    for _ in range(110):                    # every 96 frames at one heart or less
        s.tick(hp=1)
        now = s.m[DUCK]
        if was == 0 and now in (11, 12):
            blip = now
        was = now
    check(blip, f"the low-health blip: {blip} frames")
    for name, call, wait in (("tick", ("sfx_play", 10), 0),
                             ("big strike", ("sfx_floor_strike_big",), 0), ("small strike", ("sfx_floor_strike",), 0),
                             ("small wind-up", ("sfx_floor_wind",), 20), ("big wind-up", ("sfx_floor_wind_big", 132), 140)):
        for _ in range(90):
            s.tick()
        r = s.run(1 + wait, call)
        ducks = [x[1] for x in r]
        asks[name] = max(ducks), sum(1 for d in ducks if d)
    loud = s.m[SYM["_sfx_tick_env"]]
    s.cart.call("music_play_stage")
    after = s.m[SYM["_sfx_tick_env"]]
    s.pb.stop(save=False)
    check((loud, after) == (0xA1, 0x51), f"the tick is louder only over a boss's song ({loud:#x}, then {after:#x})")
    check(asks["big strike"][0] in range(45, 49), f"the big strike: {asks['big strike'][0]} frames")
    check(asks["tick"][0] == asks["small strike"][0] == 0, "the tick and the small strike leave the song alone")
    check(asks["small wind-up"][1] >= 15, f"the small wind-up holds it down for {asks['small wind-up'][1]} of 21 frames")
    check(asks["big wind-up"][1] >= 100, f"the big wind-up holds it down for {asks['big wind-up'][1]} of 141 frames")
    print(f"[music-duck] {'PASS' if not fails else f'FAIL ({fails})'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
