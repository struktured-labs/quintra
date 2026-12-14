#!/usr/bin/env python3
"""The PyBoy pilot is not held by a Fold Star's stale laser lanes (#1228).

Vespine from the Riftwild-after-stage-2 state, run seed 0x9E3779B9 (qa_sweep
task normal-vespine-s2-riftwild-seed9e3779b9), enters room 55 at ~f580. A
Fold Star at tile (21,7) starts a laser tell at ~f905, the hero's hit knocks
it to (21,6), and it dies at ~f917. The cart then clears the lanes from its
new core only, so the row-7 lane stays painted over the floor (ghost tile 55,
tx 22-29) for the rest of the room: #1234, the game side. The observation
counted those cells as a pending hazard while another star bloomed, and the
pilot stood in the "warning" at (187,56) for 5,000+ frames (pos_stall every
600). The observation now counts a cell only where a live star could have
painted it.

This plays the task and requires:
  * fixture: the stale band really is in VRAM after the star died (read with
    the ownership filter off); otherwise the route moved and the test says so;
  * none of those band cells reach obs["hazards"];
  * no pos_stall/no_progress in room 55, and the hero out of it by FRAMES.

  uv run --with "pyboy==2.7.0" --with pillow --with numpy \\
      python scripts/test_pilot_stale_fold_band.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import qa_sweep  # noqa: E402
import run_pyboy_checkpoints as pilot  # noqa: E402
from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402

STATE = ROOT / "tmp/stage-states/quintra-riftwild-after-stage-02-vespine.pyboy"
SEED = 0x9E3779B9
ROOM = 55
FRAMES = 4800        # the fixed pilot leaves at ~3,200; the old one never did
AFTER = 1000         # the star that painted the band is dead by ~f917
BAND_ROW, BAND_X = 7, range(22, 30)


def in_band(cell: dict) -> bool:
    return cell["y0"] // 8 == BAND_ROW and cell["x0"] // 8 in BAND_X


def main() -> int:
    seen = {"elapsed": 0, "raw": 0, "kept": 0}
    observe, control = QuintraPyBoyEnv.observe, pilot.controller_action

    def watch_observe(self, *a, **k):
        obs = observe(self, *a, **k)
        if obs.get("room") == ROOM and seen["elapsed"] >= AFTER:
            self.fold_cells_owned = False
            try:
                raw = [c for c in self._fold_cells(self.pb.memory) if in_band(c)]
            finally:
                self.fold_cells_owned = True
            if raw:
                seen["raw"] = max(seen["raw"], len(raw))
                kept = [h for h in obs.get("hazards", [])
                        if h["kind"] == "fold" and in_band(h)]
                seen["kept"] = max(seen["kept"], len(kept))
        return obs

    def watch_control(obs, elapsed):
        seen["elapsed"] = elapsed
        return control(obs, elapsed)

    QuintraPyBoyEnv.observe = watch_observe
    pilot.controller_action = watch_control
    try:
        task = dict(rom=str(ROOT / "rom/working/quintra.gbc"), state=str(STATE),
                    kind="riftwild", name="vespine-s2r-9e3779b9", run_seed=SEED,
                    frames=FRAMES, shot_every=FRAMES,
                    out=str(ROOT / "tmp/pilot-stale-fold-band"))
        events = qa_sweep.run_task(task).get("events", [])
    finally:
        QuintraPyBoyEnv.observe, pilot.controller_action = observe, control

    error = next((e["detail"] for e in events if e["kind"] == "task_error"), None)
    if error:
        print(f"FAIL task error: {error}")
        return 1
    entered = left = None
    for e in events:
        if e["kind"] != "room":
            continue
        new = e["detail"].split("->")[1]
        if new.startswith(f"({ROOM},") and entered is None:
            entered = e["frame"]
        elif entered is not None and left is None and not new.startswith(f"({ROOM},"):
            left = e["frame"]
    stalls = [e for e in events if e["kind"] in ("pos_stall", "no_progress")
              and f"({ROOM}," in e["detail"]]
    deaths = [e["frame"] for e in events if e["kind"] == "death"]
    print(f"room {ROOM} entered {entered}, left {left}, deaths {deaths}, "
          f"stalls {len(stalls)}; stale band cells in VRAM {seen['raw']}, "
          f"in obs hazards {seen['kept']}")
    if entered is None or seen["raw"] < 6:
        print("FAIL fixture moved: the route no longer leaves the stale band in "
              f"room {ROOM} (see #1234)")
        return 1
    ok = True
    if seen["kept"]:
        print(f"FAIL {seen['kept']} stale band cells reached obs['hazards']")
        ok = False
    if stalls:
        print(f"FAIL stall in room {ROOM}: {stalls[0]}")
        ok = False
    if left is None and not deaths:
        print(f"FAIL the pilot was still in room {ROOM}, alive, at frame {FRAMES}")
        ok = False
    print("[pilot-stale-fold-band] " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
