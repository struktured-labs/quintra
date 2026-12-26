#!/usr/bin/env python3
"""The studio splash's bass drop (#1762, src/audio/splash_sting.c).

At register level, on the cart:
- the drop lands on splash frame 16, the frame the logo reaches full
  brightness, after a gap; the sting has ended by frame 90 of 120;
- it uses all four channels, and CH3 is triggered once, from rest: wave RAM
  is written only with NR30 off;
- it never writes NR50..NR52;
- every way out (A, B and START at the riser, the drop and the tail, and the
  natural end) silences it at once: envelopes 0 with the DACs on, no sweep, no
  CH4 length, CH3 muted. For the next 150 frames the sound registers of CH2,
  CH3 and CH4, the sweep, the mixer and wave RAM then read as after a silent
  splash, and so does the loudness of every frame. (Samples cannot match: a
  pulse keeps its phase through a trigger);
- the tail and the late exits hold at eight start phases, 0 to 7 frames late;
- a muted boot never calls it.

    uv run --with "pyboy==2.7.0" --with numpy python scripts/test_splash_sting.py
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

os.environ["QUINTRA_KEEP_INTRO"] = "1"
import numpy as np  # noqa: E402
from pyboy import PyBoy  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()
SRC = (ROOT / "src/audio/splash_sting.c").read_text()
DROP, STING_END, FRAMES, DONE = 16, 90, 120, 0xFF
SILENT = 0x08
FAILS = []


def sym(name):
    m = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    assert m, f"missing symbol {name}"
    return int(m.group(1), 16)


T, SCREEN, MUTE = sym("_reach_queue") + 265, sym("_loop_current_screen"), sym("_attract_mute")
STING = sym("_splash_sting")
WAVE = bytes(int(v, 16) for v in re.findall(
    r"0x([0-9A-F]{2})", re.search(r"growl\[16\] = \{(.*?)\};", SRC, re.S).group(1)))


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        FAILS.append(what)


def loudness(pb):
    """The last frame's loudness. PyBoy's buffer has room for one sample more
    than most frames fill: past raw_buffer_head it still holds an older
    frame's, and one loud leftover there read as a steady 1.06."""
    a = np.array(pb.sound.ndarray[:pb.sound.raw_buffer_head // 2], dtype=float)
    return float(a.std(axis=0).max())


def boot(control=False, log=None, shift=0):
    """At splash frame 1, held back `shift` frames so the splash meets the
    sound unit's envelope clock at another phase. control: the sting is told frame 255 and does
    nothing, which is the silent splash. log: every sound register store the
    sting makes, as (splash frame, register, value)."""
    pb = PyBoy(str(ROM), window="null", cgb=True, sound_emulated=True)
    m = pb.memory
    bank, at = STING >> 16, STING & 0xFFFF
    if control:
        # A banked call's u8 argument sits above the trampoline's frame.
        def mute(_c):
            m[pb.register_file.SP + 6] = 0xFF
        pb.hook_register(bank, at, mute, None)
    if log is not None:
        # ldh (n), a from the file's statics (just before) to its end.
        code = [m[bank, a] for a in range(at - 0xD0, at + 0x220)]
        for i in range(len(code) - 1):
            if code[i] == 0xE0 and 0x10 <= code[i + 1] <= 0x26:
                pb.hook_register(bank, at - 0xD0 + i, lambda r: log.append(
                    (m[T], r, pb.register_file.A)), code[i + 1])
    for _ in range(900):
        pb.tick()
        if m[T] == 1:
            for _ in range(shift):
                m[T] = 0
                pb.tick()
            return pb
    raise AssertionError("the splash never started")


def to_frame(pb, t):
    for _ in range(300):
        if pb.memory[T] >= t:
            return
        pb.tick()
    raise AssertionError(f"splash frame {t} never came")


def tails():
    """Nothing sounds after the tail, whatever the phase."""
    for shift in range(8):
        pb = boot(shift=shift)
        loud = 0.0
        while pb.memory[T] != DONE:
            pb.tick(1, True, True)
            if STING_END + 3 <= pb.memory[T] < FRAMES:
                loud = max(loud, loudness(pb))
        pb.stop(save=False)
        check(loud == 0, f"{shift} frames later: silence after the tail ({loud:.2f})")


def whole():
    """The sting from riser to tail, by its register stores."""
    log = []
    pb = boot(log=log)
    m = pb.memory
    wave, loud = None, {}
    while m[T] != DONE:
        pb.tick(1, True, True)
        loud[m[T]] = loudness(pb)
        if m[T] == DROP + 1:
            pal = m[0xFF68]
            m[0xFF68] = 6
            lo = m[0xFF69]
            m[0xFF68] = 7
            white = lo | m[0xFF69] << 8
            m[0xFF68] = pal
        if m[T] == 5:             # before CH3 plays: reads work then
            wave = bytes(m[0xFF30 + i] for i in range(16))
    pb.stop(save=False)
    at = lambda reg: [(t, v) for t, r, v in log if r == reg]
    check({0x14, 0x19, 0x1E, 0x23} <= {r for _, r, v in log if v & 0x80},
          "all four channels are triggered")
    check([t for t, v in at(0x1E) if v & 0x80] == [DROP],
          f"CH3 is triggered once, at the drop ({[t for t, v in at(0x1E) if v & 0x80]})")
    check([v for _, v in at(0x1A)] == [0x00, 0x80], f"NR30 goes off, then on, once ({at(0x1A)})")
    check(wave == WAVE, "wave RAM holds the growl")
    check((DROP, 0xF3) in at(0x21), "the CH4 impact lands on frame 16")
    check(white == (29 | 30 << 5 | 31 << 10), f"the logo is at full brightness there ({white:#06x})")
    check((DROP - 1, SILENT) in at(0x12) and (DROP - 1, SILENT) in at(0x21), "a gap before the drop")
    check(max(t for t, _, _ in log if t != DONE) == STING_END, "the last frame it writes is 90")
    check(not [r for _, r, _ in log if r >= 0x24], "NR50..NR52 are left alone")
    peak = lambda a, b: max(v for t, v in loud.items() if a <= t < b)
    riser, drop = peak(3, 8), peak(17, 26)
    check(drop > 2.0 * riser, f"the drop is louder than the riser's start ({riser:.1f} -> {drop:.1f})")
    check(peak(STING_END + 3, FRAMES) < 0.5, "silence after the tail")


def after_exit(t, button, control, shift=0):
    """Leave at frame t (0: stay to the end). Returns the loudness and
    registers of the 150 frames that follow, and what the exit wrote."""
    log = []
    pb = boot(control=control, log=None if control else log, shift=shift)
    m = pb.memory
    if button:
        to_frame(pb, t)
        pb.button_press(button)
    quiet = None
    for _ in range(200):
        pb.tick()
        if m[T] == DONE or m[SCREEN] != 4:
            break
    if button:
        pb.button_release(button)
    if not control:
        last = {r: v for _, r, v in log[-14:]}
        quiet = (last.get(0x10), last.get(0x12), last.get(0x17), last.get(0x1C),
                 last.get(0x20), last.get(0x21), last.get(0x23))
    loud, regs = [], []
    for f in range(150):
        pb.tick(1, True, True)
        loud.append(loudness(pb))
        # CH1 idles here; its duty and envelope are the sting's last, silent.
        # NR52's CH1 bit likewise.
        regs.append([m[0xFF10]] + [m[0xFF16 + i] for i in range(0x10)] + [m[0xFF26] & 0xFE])
    m[0xFF1A] = 0            # wave RAM reads right only with CH3 off
    screen, wave = m[SCREEN], bytes(m[0xFF30 + i] for i in range(16))
    pb.stop(save=False)
    return loud, quiet, regs, screen, wave


def exits():
    cases = [(8, "a", 0), (8, "start", 0), (18, "b", 0), (18, "start", 0)]
    cases += [(t, button, shift) for shift in range(8)
              for t, button in ((70, "a"), (70, "b"), (70, "start"), (0, None))]
    for t, button, shift in cases:
        tag = (f"{button or 'the end'}" + (f" at frame {t}" if button else "")
               + (f", {shift} frames later" if shift else ""))
        loud, quiet, regs, screen, wave = after_exit(t, button, False, shift)
        want, _, base, bscreen, bwave = after_exit(t, button, True, shift)
        check(quiet == (0, SILENT, SILENT, 0, 0, SILENT, 0x80),
              f"{tag}: sweep, envelopes, wave level and CH4 length are silent {quiet}")
        # Over three frames: a note that starts just before a frame's edge on
        # one side and just after it on the other is no difference to hear, and
        # single frames read 0.36 to 0.71 by the build. What rings on, lasts.
        three = lambda v: [sum(v[i:i + 3]) / 3 for i in range(1, len(v) - 2)]
        off = max(abs(x - y) for x, y in zip(three(loud), three(want)))
        check(screen == bscreen and max(want) > 1 and off < 0.6,
              f"{tag}: every frame that follows is as loud as after a silent splash "
              f"(screen {screen}, off by {off:.2f} of {max(want):.1f} at most)")
        # Idle CH2 and CH4 registers differ until the music's first notes.
        diff = [(f, [hex(0x10 if i == 0 else 0x15 + i) for i in range(18) if a[i] != b[i]])
                for f, (a, b) in enumerate(zip(regs, base)) if a != b]
        check(not [d for d in diff if d[0] > 12] and wave == bwave,
              f"{tag}: the music's registers and wave RAM match from its first note ({diff[-1:]})")


def muted():
    pb = PyBoy(str(ROM), window="null", cgb=True, sound_emulated=False)
    calls = []
    try:
        pb.hook_deregister(0, sym("_main"))   # the shim's own main() hook
    except ValueError:
        pass
    pb.hook_register(0, sym("_main"), lambda _c: pb.memory.__setitem__(MUTE, 1), None)
    pb.hook_register(STING >> 16, STING & 0xFFFF, lambda _c: calls.append(1), None)
    for _ in range(900):
        pb.tick()
        if pb.memory[SCREEN] == 1:
            break
    check(pb.memory[SCREEN] == 1 and not calls, f"a muted boot never plays it ({len(calls)} calls)")
    pb.stop(save=False)


def main():
    whole()
    tails()
    exits()
    muted()
    if FAILS:
        print(f"[splash-sting] FAIL {len(FAILS)}")
        return 1
    print("[splash-sting] PASS riser, drop on frame 16, clean exits, music as before")
    return 0


if __name__ == "__main__":
    sys.exit(main())
