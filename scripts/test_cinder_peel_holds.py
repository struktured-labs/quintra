#!/usr/bin/env python3
"""The Cinder pack's peeled vent holds the spot it chose (#1094).

From timer 120 of each pack formation the last Kilnback peels to a spot
48 px beside (or 40 px above/below) the champion and opens its vent for 44
frames. That spot used to be recomputed every frame from the champion's
position, and the vent moves 4 px/f, so it kept its 40-48 px gap from anyone
walking in: Wolfkin and Vespine timed out 91 of 96 average-tier Normal
fights, reaching the vent only when a wall pinned it.

From the stage-3 Colossus checkpoint (Wolfkin, Normal), with the hero kept
alive and still, this waits for a pack peel to start, saves the emulator,
then plays the rest of the peel twice: once standing still (control) and
once with the hero moved 32 px. The vent must end on the same spot both
times, inside the arena clamp, and must have travelled (the peel happened).

Honours QUINTRA_TEST_ROM and QUINTRA_STATE_DIR.
"""
from __future__ import annotations

import io
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc")).resolve()
STATES = Path(os.environ.get("QUINTRA_STATE_DIR", ROOT / "tmp/stage-states"))

from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402

PEEL, PERIOD = 120, 184


def sym(rom: Path) -> dict[str, int]:
    out = {}
    for line in rom.with_suffix(".noi").read_text().splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[0] == "DEF":
            out[parts[1]] = int(parts[2], 16) & 0xFFFF
    return out


def main() -> int:
    s = sym(ROM)
    env = QuintraPyBoyEnv(ROM)
    env.load_state(STATES / "quintra-stage-03-boss-wolfkin.pyboy")
    pb, m = env.pb, env.pb.memory
    pl = s["_player"]

    def keep_alive():
        m[pl + 2] = m[pl + 1]

    # Wait (hero still) for a pack peel that starts with 2+ Kilnbacks left.
    for _ in range(4000):
        keep_alive()
        pb.tick()
        if (m[s["_cinder_phase"]] == 0 and m[s["_cinder_timer"]] == PEEL - 1
                and m[s["_cinder_pack_alive"]] >= 2):
            break
    else:
        print("[cinder-peel] FAIL no pack peel within 4000 frames")
        return 1
    alive = m[s["_cinder_pack_alive"]]
    vent = alive - 1
    start = (m[s["_cinder_pack_x"] + vent], m[s["_cinder_pack_y"] + vent])
    snap = io.BytesIO()
    pb.save_state(snap)

    def play(shift: int) -> tuple[int, int]:
        snap.seek(0)
        pb.load_state(snap)
        # The tick that runs with timer 120 chooses the spot; the timer then
        # reads 121.
        while m[s["_cinder_timer"]] != PEEL + 1:
            keep_alive()
            pb.tick()
        if shift:
            x = m[pl + 9] | (m[pl + 10] << 8)
            x = x + shift if x < 112 else x - shift
            m[pl + 9], m[pl + 10] = x & 0xFF, (x >> 8) & 0xFF
        for _ in range(PERIOD - PEEL - 4):
            keep_alive()
            pb.tick()
        return m[s["_cinder_pack_x"] + vent], m[s["_cinder_pack_y"] + vent]

    still = play(0)
    moved = play(32)
    env.close()
    print(f"[cinder-peel] pack {alive}, vent {vent} from {start}: hero still -> {still}, "
          f"hero moved 32 px -> {moved}")
    bad = []
    if still != moved:
        bad.append(f"the vent followed the hero: {still} vs {moved}")
    if still == start:
        bad.append("the vent never moved: no peel happened")
    if not (8 <= still[0] <= 200 and 16 <= still[1] <= 108):
        bad.append(f"spot {still} outside the arena clamp")
    if bad:
        print(f"[cinder-peel] FAIL {bad}")
        return 1
    print("[cinder-peel] PASS the peeled vent holds the spot chosen at timer 120")
    return 0


if __name__ == "__main__":
    sys.exit(main())
