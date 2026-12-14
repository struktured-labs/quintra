#!/usr/bin/env python3
"""The PyBoy pilot is not held by stale Fold Star cells (#1228, #1234).

Vespine from the Riftwild-after-stage-2 state, run seed 0x9E3779B9 (qa_sweep
task normal-vespine-s2-riftwild-seed9e3779b9), enters room 55 at ~f580. A
Fold Star at tile (21,7) starts a laser tell at ~f905, the hero's hit knocks
it to (21,6), and it dies at ~f917. The cart used to clear the lanes from its
new core only, so the row-7 lane stayed painted over the floor (ghost tile
55, tx 22-29) for the rest of the room (#1234, now fixed in fold_laser.c).
The observation counted those cells as a pending hazard while another star
bloomed, and the pilot stood in the "warning" at (187,56) for 5,000+ frames.
The observation now counts a cell only where a live star could have painted
it (#1228).

Two arms, so each fix is held without leaning on the other's bug:

  1. Filter (#1228), synthetic: a planted N=3 star blooms in the opening
     room; ghost tiles painted on three floor cells no star can own (beyond
     its bloom reach and off its lanes) are seen by the raw VRAM read and
     never reach obs["hazards"]. CONTROL: the star's own bloom cells do.
  2. Room 55 (#1234 and #1228), live: once the star that was knocked
     mid-laser is dead, no fold cell that no live star owns stays painted
     for STALE_RUN frames or more (the laser redraws from a knocked core on
     its next tick, a few frames); the pilot never stalls there and leaves.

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
import test_fold_star_depth as D  # noqa: E402
from loop_sync import LoopSync  # noqa: E402
from quintra_pyboy_env import DEFAULT_ROM, QuintraPyBoyEnv  # noqa: E402

STATE = ROOT / "tmp/stage-states/quintra-riftwild-after-stage-02-vespine.pyboy"
SEED = 0x9E3779B9
ROOM = 55
FRAMES = 4800        # the fixed pilot leaves at ~3,200; the old one never did
AFTER = 1000         # the star knocked mid-laser is dead by ~f917
STALE_RUN = 30       # frames an unowned cell may stay (a redraw takes 3-4)
FAILS: list[str] = []


def check(ok: bool, msg: str) -> None:
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAILS.append(msg)


def cells(env: QuintraPyBoyEnv, owned: bool) -> set[tuple[int, int]]:
    prev = env.fold_cells_owned
    env.fold_cells_owned = owned
    try:
        return {(c["x0"] >> 3, c["y0"] >> 3) for c in env._fold_cells(env.pb.memory)}
    finally:
        env.fold_cells_owned = prev


def filter_arm() -> None:
    print("[filter] cells no live star can own never reach obs['hazards']")
    env = QuintraPyBoyEnv(DEFAULT_ROM)
    env.report_fold_cells = True
    try:
        obs = env.reset(0)
        pb, a = env.pb, env.addrs
        en, rs = a["_entities"], a["_run_state"]
        hx, hy = obs["x"], obs["y"]
        sync = LoopSync(pb, DEFAULT_ROM.with_suffix(".noi").read_text())

        def plant(p):
            for i in range(32 * 28):
                p.memory[en + i] = 0
            p.memory[rs + D.RS_BOSSES] = 5          # stage 6: N = 3
            p.memory[rs + D.RS_DIFFICULTY] = 0
            D.plant_star(p, 0, hx + 40, hy, clock=1, state=0)
            p.memory[en + 14] = 255

        sync.read(plant)
        for _ in range(900):
            env.step(0, 1)
            if pb.memory[en + 22] & env.FOLD_BLOOMING and cells(env, True):
                break
        check(bool(pb.memory[en + 22] & env.FOLD_BLOOMING),
              "fixture: the planted star is blooming")
        sx = (pb.memory[en + 3] | pb.memory[en + 4] << 8) >> 3
        sy = (pb.memory[en + 7] | pb.memory[en + 8] << 8) >> 3
        ox, oy = pb.memory[a["_room_bg_origin_x"]], pb.memory[a["_room_bg_origin_y"]]
        cam_x, cam_y = pb.memory[a["_room_camera_x"]] >> 3, pb.memory[a["_room_camera_y"]] >> 3
        art = cells(env, False)

        def vram(tx, ty):
            return 0x9800 + ((oy + ty) & 31) * 32 + ((ox + tx) & 31)

        fake = []
        for ty in range(cam_y + 1, cam_y + 17):
            for tx in range(cam_x + 1, cam_x + 20):
                dx, dy = abs(tx - sx), abs(ty - sy)
                if (max(dx, dy) > env.FOLD_BLOOM_REACH and dx and dy and dx != dy
                        and (tx, ty) not in art and len(fake) < 3):
                    fake.append((tx, ty))
        check(len(fake) == 3, f"fixture: three floor cells no star can own ({fake})")
        saved = [(c, pb.memory[0, vram(*c)]) for c in fake]
        try:
            for c in fake:
                pb.memory[0, vram(*c)] = env.FOLD_GHOST
            obs = env.observe()
            hazards = {(h["x0"] >> 3, h["y0"] >> 3) for h in obs["hazards"]
                       if h["kind"] == "fold"}
            check(set(fake) <= cells(env, False),
                  "the raw VRAM read sees the painted cells")
            check(not set(fake) & hazards,
                  f"none of them reaches obs['hazards'] ({sorted(set(fake) & hazards)})")
            check(bool(hazards & art),
                  f"CONTROL: the star's own bloom cells do ({len(hazards & art)})")
        finally:
            for c, tile in saved:
                pb.memory[0, vram(*c)] = tile
    finally:
        env.close()


def room55_arm() -> None:
    print(f"[room {ROOM}] Vespine, 0x{SEED:08X}: no stale fold cell, no stall")
    seen = {"elapsed": 0, "run": 0, "longest": 0, "frames": 0}
    observe, control = QuintraPyBoyEnv.observe, pilot.controller_action

    def watch_observe(self, *a, **k):
        obs = observe(self, *a, **k)
        if obs.get("room") == ROOM and seen["elapsed"] >= AFTER:
            seen["frames"] += 1
            stale = cells(self, False) - cells(self, True)
            seen["run"] = seen["run"] + 1 if stale else 0
            seen["longest"] = max(seen["longest"], seen["run"])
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
    check(error is None, f"no task error ({error})")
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
    print(f"  room {ROOM} entered {entered}, left {left}, deaths {deaths}, "
          f"stalls {len(stalls)}; judged {seen['frames']} frames, longest "
          f"unowned-cell run {seen['longest']}")
    check(entered is not None and entered < AFTER and seen["frames"] > 100,
          f"fixture: the route is in room {ROOM} past f{AFTER}")
    check(seen["longest"] < STALE_RUN,
          f"no fold cell outlives every star that could own it "
          f"({seen['longest']} frames; #1234)")
    check(not stalls, f"no stall in room {ROOM} ({stalls[:1]})")
    check(left is not None or bool(deaths),
          f"the pilot leaves room {ROOM} by frame {FRAMES}")


def main() -> int:
    filter_arm()
    room55_arm()
    print("[pilot-stale-fold-band] " + (f"FAIL {len(FAILS)}" if FAILS else "PASS"))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
