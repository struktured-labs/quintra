#!/usr/bin/env python3
"""#1117: the PyBoy shim writes no WRAM before main().

crt0 spends ~68 frames clearing and copying WRAM before main(). The shim
(scripts/quintra_sitecustomize) used to write attract_mute and the
run_state "seen" bytes between every frame from power-on, so whether a
write landed on a byte crt0 had already cleared depended on the WRAM
layout. When max-Will grew _DATA by 11 bytes it did: _attract_demo came out
3 and every boot-scripted run got a different seed.

This needs no second build to cover every layout. A reference boot runs as
the suite does. A hostile boot then points the shim's targets, on each
frame before main(), at the byte crt0 cleared last (HL - 1). That is the
worst place any layout could put them, since crt0 never clears it again.
After 300 frames both boots must agree on all of WRAM, which includes
_attract_demo and _loop_frame_counter (the run seed).

A boot that takes a few frames more or less must deal the same seed too: the
shim holds loop_frame_counter to one timeline (TITLE_CLOCK). Here the counter
is moved behind its back early on the title, as a longer crt0 clear would.

And the title must come on the same frame, with the same game behind it
(TITLE_UP, TITLE_RUNS). A boot that is 7 frames slower is one whose frames the
shim has counted 7 ahead of the game: after 300 frames all of WRAM must read as
after the reference boot, however late, and must not without the shim's wait.

Run: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy python scripts/test_shim_waits_for_main.py
"""
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get("QUINTRA_ROM", ROOT / "rom" / "working" / "quintra.gbc"))
FRAMES = 300

from pyboy import PyBoy  # noqa: E402


def symbols():
    text = ROM.with_suffix(".noi").read_text()
    out = {}
    for name in ("_attract_demo", "_attract_mute", "_loop_frame_counter", "_main"):
        m = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", text)
        out[name] = int(m.group(1), 16) if m else None
    return out


def wram(pb):
    bank0 = [pb.memory[a] for a in range(0xC000, 0xD000)]
    bank1 = [pb.memory[1, a] for a in range(0xD000, 0xE000)]
    return bank0 + bank1


def boot(hostile, demo=None):
    """Boot FRAMES frames. Returns (WRAM, main frame, early shim writes).

    Writes made while a frame runs come from the main() hook; writes made
    between frames before that hook has written are the bug. A hostile
    boot sends each early write to HL - 1, the byte crt0 cleared last. With
    demo set it sends it to _attract_demo once the clear has passed it: the
    layout #1117 hit, where the write left _attract_demo = 3.
    """
    pb = PyBoy(str(ROM), window="null", sound_emulated=False)
    if not hasattr(pb, "_quintra_load_syms"):
        sys.exit("[shim-main] FAIL the quintra sitecustomize shim is not loaded "
                 "(set PYTHONPATH=scripts/quintra_sitecustomize)")
    st = {"in_frame": False, "main": False, "early": [], "frame": 0}
    view_cls = type(pb.memory)

    class Recorder(view_cls):
        __slots__ = ()

        def __setitem__(self, key, value):
            if isinstance(key, int) and 0xC000 <= key < 0xE000:
                if st["in_frame"]:
                    st["main"] = True
                elif not st["main"]:
                    st["early"].append((st["frame"], key))
                    hl = pb.register_file.HL
                    if demo is not None and hl > demo and hl < 0xE000:
                        key = demo
                    elif hostile and 0xC001 <= hl < 0xE000:
                        key = hl - 1
            view_cls.__setitem__(self, key, value)

    raw = pb.memory._m
    pb.__dict__["_quintra_mem"] = Recorder(raw)
    tick1 = pb._quintra_tick1

    def framed(*a, **k):
        st["in_frame"] = True
        try:
            return tick1(*a, **k)
        finally:
            st["in_frame"] = False

    pb._quintra_tick1 = framed
    main_frame = None
    for frame in range(FRAMES):
        st["frame"] = frame
        pb.tick(1, False)
        if st["main"] and main_frame is None:
            main_frame = frame
    state = wram(pb)
    pb.stop()
    return state, main_frame, st["early"]


def title_clock(late, raw=False):
    """loop_frame_counter 240 frames after power-on, on a boot whose title
    came up `late` frames later."""
    os.environ["QUINTRA_RAW_CLOCK"] = "1" if raw else "0"
    try:
        pb = PyBoy(str(ROM), window="null", sound_emulated=False)
        at = symbols()["_loop_frame_counter"]
        pb.tick(150, False)
        pb.memory[at] = pb.memory[at] - late
        pb.tick(90, False)
        got = pb.memory[at] | pb.memory[at + 1] << 8
        pb.stop()
        return got
    finally:
        del os.environ["QUINTRA_RAW_CLOCK"]


def late_boot(late, raw=False):
    """WRAM after FRAMES frames of a boot that is `late` frames slower."""
    os.environ["QUINTRA_RAW_CLOCK"] = "1" if raw else "0"
    try:
        pb = PyBoy(str(ROM), window="null", sound_emulated=False)
        pb.tick(10, False)
        pb._quintra_frames += late
        pb.tick(FRAMES - 10 - late, False)
        state = wram(pb)
        pb.stop()
        return state
    finally:
        del os.environ["QUINTRA_RAW_CLOCK"]


def main() -> int:
    s = symbols()
    if None in s.values():
        print(f"[shim-main] FAIL missing symbols {s}")
        return 1
    ref, main_frame, early = boot(False)
    hostile, _, _ = boot(True)
    replay, _, _ = boot(False, demo=s["_attract_demo"])
    bad = []
    if main_frame is None or main_frame < 30:
        bad.append(f"the main() hook wrote at frame {main_frame}; crt0 should take ~68")
    if early:
        bad.append(f"{len(early)} shim writes before main(), frames "
                   f"{early[0][0]}..{early[-1][0]} (first at {early[0][1]:04X})")
    diff = [i for i, (a, b) in enumerate(zip(ref, hostile)) if a != b]
    if diff:
        first = ", ".join(f"{0xC000 + i:04X}:{ref[i]:02X}->{hostile[i]:02X}" for i in diff[:6])
        bad.append(f"{len(diff)} WRAM bytes differ after a hostile layout ({first})")
    for name in ("_attract_demo", "_loop_frame_counter"):
        a = s[name] - 0xC000
        if ref[a] != hostile[a]:
            bad.append(f"{name} {ref[a]} -> {hostile[a]}")
        if ref[a] != replay[a]:
            bad.append(f"#1117 layout: {name} {ref[a]} -> {replay[a]}")
    if ref[s["_attract_demo"] - 0xC000] != 0:
        bad.append(f"reference _attract_demo is {ref[s['_attract_demo'] - 0xC000]}, want 0")
    clocks = [title_clock(late) for late in (0, 1, 3, 7)]
    if len(set(clocks)) != 1:
        bad.append(f"boots 0, 1, 3 and 7 frames late read clocks {clocks}")
    raw = [title_clock(late, raw=True) for late in (0, 7)]
    if raw[0] - raw[1] != 7:
        bad.append(f"control: without the shim 7 late frames should show ({raw})")
    for late in (0, 1, 2, 3, 7, 20):
        n = sum(a != b for a, b in zip(ref, late_boot(late)))
        if n:
            bad.append(f"a boot {late} frames slower leaves {n} WRAM bytes different")
    if not any(a != b for a, b in zip(ref, late_boot(7, raw=True))):
        bad.append("control: without the shim a slower boot should show")
    print(f"[shim-main] main() hook wrote at frame {main_frame}; {len(early)} writes before it")
    if bad:
        print(f"[shim-main] FAIL {bad}")
        return 1
    print("[shim-main] PASS no shim write before main(); WRAM and the seed match any layout")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
