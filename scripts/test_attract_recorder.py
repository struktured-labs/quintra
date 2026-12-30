#!/usr/bin/env python3
"""A fresh attract recording plays back exactly as it was recorded (#2044).

record_attract_demo.py used to start its run through class select with
attract_demo clear, so the demo run it recorded differed from the one the
cart plays (index gear, rifts, attract_mute, the vignette bytes, the slot
before it), and its trace drifted from playback (Picsean, seed 1912, at poll
226 on main in December 2026). It now starts the run through attract itself.

This records slot 1 (it plays after slot 0 and an intro replay) with the
shipped slot 1 header, writes the new pairs into a scratch copy of the cart
in place of the shipped ones, lets that cart's title idle into slot 1, and
compares the hero position at every input_poll with the recorder's trace.
The slot's array has a fixed size: a recording with more pairs is cut to
fit, and only the polls its kept pairs cover are compared (at least 600).

  python3 scripts/test_attract_recorder.py            # record, then play back
  python3 scripts/test_attract_recorder.py --json F   # play back a recording F
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

os.environ["QUINTRA_KEEP_INTRO"] = "1"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from quintra_tmp import tmp_path  # noqa: E402
import record_attract_demo as rec  # noqa: E402
from pyboy import PyBoy  # noqa: E402

ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc"))
NOI = ROM.with_suffix(".noi").read_text()
SLOT = 1
MIN_COVERED = 600


def sym(name):
    return int(re.search(rf"DEF {name} 0x([0-9A-F]+)", NOI).group(1), 16)


SCR, CNT, DEMO, PL = (sym("_loop_current_screen"), sym("_loop_frame_counter"),
                      sym("_attract_demo"), sym("_player"))
TITLE, INTRO, ROOM, DIALOG = 1, 4, 5, 10


def record(out):
    shipped = json.loads((ROOT / rec.DEMOS[SLOT]).read_text())
    cmd = [sys.executable, str(ROOT / "scripts/record_attract_demo.py"), str(ROM),
           str(shipped["class"]), str(shipped["seed"]), str(out), "900",
           str(shipped["warp"]), "--slot", str(SLOT)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    print(r.stdout[-400:], r.stderr[-800:], sep="")
    if r.returncode:
        sys.exit(f"FAIL the recorder exited {r.returncode}")
    return json.loads(Path(out).read_text())


def playback_rom(d):
    """The cart with slot SLOT's pairs replaced by d's, cut to fit."""
    cart = bytearray(ROM.read_bytes())
    at, size = rec.slot_offset(cart, SLOT)
    pairs = list(d["pairs"])
    while len(rec.demo_bytes(dict(d, pairs=pairs))) > size:
        pairs.pop()
    data = rec.demo_bytes(dict(d, pairs=pairs))
    cart[at:at + len(data)] = data
    out = tmp_path(f"attract_recorder_{os.getpid()}.gbc")
    out.write_bytes(cart)
    return out, sum(n for _, n in pairs), len(pairs)


def play(cart):
    pb = PyBoy(str(cart), window="null", sound_emulated=False, cgb=True)
    m = pb.memory

    def until(pred, limit):
        for _ in range(limit):
            if pred():
                return True
            pb.tick()
        return pred()

    def tap(b):
        pb.button_press(b); pb.tick(3); pb.button_release(b); pb.tick(2)

    until(lambda: m[SCR] == INTRO and (m[CNT] | m[CNT + 1] << 8) > 4, 400)
    tap("start")
    assert until(lambda: m[SCR] == TITLE, 30)
    for _ in range(SLOT):
        assert until(lambda: m[DEMO] == 1, 840) and until(lambda: m[DEMO] == 0, 3000)
        assert until(lambda: m[SCR] == INTRO, 840) and until(lambda: m[SCR] == TITLE, 1700)
    assert until(lambda: m[DEMO] == 1, 840), "attract never started the slot"
    got, state = [], {"on": False}

    def s16(a):
        v = m[a] | (m[a + 1] << 8)
        return v - 65536 if v & 0x8000 else v

    def on_poll(_ctx):
        if m[DEMO] and m[SCR] in (ROOM, DIALOG):
            state["on"] = True
        if state["on"] and m[DEMO]:
            got.append((s16(PL + 9), s16(PL + 11)))

    pb.hook_register(0, sym("_input_poll"), on_poll, None)
    until(lambda: m[DEMO] == 0, 3000)
    pb.stop(save=False)
    return got


def main():
    if sys.argv[1:2] == ["--json"]:
        d = json.loads(Path(sys.argv[2]).read_text())
    else:
        out = tmp_path(f"attract_recorder_{os.getpid()}.json")
        d = record(out)
        out.unlink()
        out.with_suffix(".gif").unlink()
    cart, covered, kept = playback_rom(d)
    want = [tuple(p[:2]) for p in d["trace"]][:covered]
    got = play(cart)[:covered]
    cart.unlink()
    n = min(len(got), len(want))
    drift = next((i for i in range(n) if got[i] != want[i]), None)
    print(f"{kept} of {len(d['pairs'])} pairs fit the slot, covering {covered} polls; "
          f"compared {n}, first drift {drift}")
    if drift is not None:
        print(f"FAIL poll {drift}: recorder {want[drift]}, playback {got[drift]}")
        sys.exit(1)
    if n < MIN_COVERED or len(got) < covered:
        print(f"FAIL only {n} polls compared (need {MIN_COVERED}, covered {covered})")
        sys.exit(1)
    print("ok   a fresh recording plays back at every poll")


if __name__ == "__main__":
    main()
