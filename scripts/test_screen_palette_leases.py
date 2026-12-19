#!/usr/bin/env python3
"""Live-ROM contract for the two screen palette leases (#1499 item 4).

Class select's BG palette cache (bg_pal_cache) is the spawn flood's queue
bytes 0..63, and the intro's palette set (intro_pal) is bytes 64..127
(spawn_reach.h). scripts/check_queue_leases.py rule 10 proves at link time
that only their own screens touch those bytes; this watches them on the cart:

* the lore intro: on its settled frames the BG palette RAM equals queue
  bytes 64..127 (the palette set it composes from), across at least two
  of its scenes' palette sets;
* class select: once its rotating commit has finished, the BG palette RAM
  equals queue bytes 0..63 exactly, for the first champion and again after
  the cursor moves (the cache is refilled and re-committed).

Run: QUINTRA_KEEP_INTRO=1 uv run --with pyboy python scripts/test_screen_palette_leases.py
"""
import os
import re
import sys
from pathlib import Path

os.environ["QUINTRA_KEEP_INTRO"] = "1"     # the intro must play (see sitecustomize)

from pyboy import PyBoy  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom" / "working" / "quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()


def addr(name):
    m = re.search(rf"DEF {re.escape(name)} 0x([0-9A-Fa-f]+)", NOI)
    if not m:
        raise RuntimeError(f"missing symbol {name}")
    return int(m.group(1), 16)


QUEUE = addr("_reach_queue")
CS_STEPS = addr("_class_select_pal_steps")
SCREEN = addr("_loop_current_screen")
CS_BG, INTRO = (QUEUE, 64), (QUEUE + 64, 64)


def bg_ram(pb):
    keep = pb.memory[0xFF68]
    out = []
    for i in range(64):
        pb.memory[0xFF68] = i
        out.append(pb.memory[0xFF69])
    pb.memory[0xFF68] = keep
    return bytes(out)


def queue(pb, span):
    a, n = span
    return bytes(pb.memory[a + i] for i in range(n))


def press(pb, button, hold=6):
    pb.button_press(button)
    for _ in range(hold):
        pb.tick()
    pb.button_release(button)


def settle_class_select(pb, limit=400):
    for _ in range(limit):
        pb.tick()
        if pb.memory[CS_STEPS] == 0:
            for _ in range(4):
                pb.tick()
            return
    raise AssertionError("class select's palette commit never finished")


def main():
    pb = PyBoy(str(ROM), window="null", sound_emulated=False)
    pb.set_emulation_speed(0)
    bad = []
    try:
        # 1. The intro: settled frames show exactly the leased palette set.
        matches, sets = 0, set()
        for f in range(1300):
            pb.tick()
            if f >= 200 and f % 4 == 0:
                q = queue(pb, INTRO)
                if any(q) and bg_ram(pb) == q:
                    matches += 1
                    sets.add(q)
        print(f"[screen-pal-leases] intro: {matches} settled frames show the leased set "
              f"({len(sets)} distinct palette sets)")
        if matches < 20 or len(sets) < 2:
            bad.append(f"intro: only {matches} frames / {len(sets)} sets matched queue 64..127")

        # 2. Class select: the commit lands the leased cache in palette RAM.
        for f in range(4000):
            if f % 120 == 0:
                press(pb, "start")
            pb.tick()
            if pb.memory[CS_STEPS]:
                break
        else:
            raise AssertionError("never reached class select")
        for step in ("first", "down", "down", "up"):
            if step != "first":
                press(pb, step)
            settle_class_select(pb)
            hw, cache = bg_ram(pb), queue(pb, CS_BG)
            ok = hw == cache and any(cache)
            print(f"[screen-pal-leases] class select ({step}): BG palette RAM "
                  f"{'==' if hw == cache else '!='} queue 0..63 {'ok' if ok else 'FAIL'}")
            if not ok:
                bad.append(f"class select {step}: BG RAM {hw.hex()} != cache {cache.hex()}")
    finally:
        pb.stop(save=False)
    if bad:
        print(f"[screen-pal-leases] FAIL {bad}")
        return 1
    print("[screen-pal-leases] PASS the intro shows its leased palette set and class "
          "select commits its leased BG cache")
    return 0


if __name__ == "__main__":
    sys.exit(main())
