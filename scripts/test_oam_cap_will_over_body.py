#!/usr/bin/env python3
"""#1357: a Will MAX art drawn over a Colossus body's last row is not body.

room_draw_overlays runs after the entity pass, so a hero's Will MAX art
(will_maxfx_draw, OAM 32..35) replaces the last row of a 4x4 Colossus body
drawn at 20..35. oam_cap_apply still kept and grid-charged that body as four
rows, one of them no longer on screen, and lane6's QA sweep caught the stage-9
Void Lord fight (Wolfkin) with 11 OBJs on one line for a frame. The cap now
checks whether the art's cells are the ones in OAM and, if so, ends the body
at the art (as it does beside the Tide Vortex's arms).

qa_sweep's pilot replays normal-wolfkin-s9-boss, which reached that frame at
1,924 on main 420803a31. At every finished build (oam_guard_end), no line may
hold more than 10 OBJs. The run must also see the case: builds with a 4x4
body whose last row holds the art. None means the fixture moved, not a pass.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow --with numpy \\
        python scripts/test_oam_cap_will_over_body.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import qa_sweep  # noqa: E402
from quintra_tmp import tmp_path  # noqa: E402

ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()
# The pilot's route shifts with any timing change: the first hero whose fight
# reaches the case settles it, and no fight on the way may break the cap.
STATES = [ROOT / f"tmp/stage-states/quintra-stage-09-boss-{hero}.pyboy"
          for hero in ("wolfkin", "corvin", "sauran")]
FRAMES = 2400
WILL_MAXFX_OAM_LO = 32     # will_maxfx.h
MIN_CASE_BUILDS = 1


def sym(name: str) -> int:
    found = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not found:
        raise SystemExit(f"missing symbol {name}")
    return int(found.group(1), 16)


def addr(name: str) -> int:
    return sym(name) & 0xFFFF


SHADOW = addr("_shadow_OAM")
BOSS_LO, BOSS_HI = addr("_oam_cap_boss_lo"), addr("_oam_cap_boss_hi")
WILL_LIVE, ART = addr("_will_maxfx_live"), addr("_will_maxfx_oam")
GUARD_END = sym("_oam_guard_end")


def line_max(mem) -> tuple[int, int]:
    """(most OBJs on one line, that line), as the hardware counts 8x8 OBJs."""
    tall = 16 if mem[0xFF40] & 4 else 8
    rows = [0] * 144
    for i in range(40):
        y, x = mem[SHADOW + i * 4], mem[SHADOW + i * 4 + 1]
        if y == 0 or y >= 160 or x == 0 or x >= 168:
            continue
        for ly in range(max(0, y - 16), min(144, y - 16 + tall)):
            rows[ly] += 1
    worst = max(range(144), key=rows.__getitem__)
    return rows[worst], worst


def art_over_body(mem) -> bool:
    """A 4x4 body ends at 36 and its last row holds the Will MAX art. An unlit
    cel leaves its cell to the body (#1736), so only the lit ones count."""
    lo, hi = mem[BOSS_LO], mem[BOSS_HI]
    if not mem[WILL_LIVE] or hi - lo != 16 or not lo < WILL_MAXFX_OAM_LO < hi:
        return False
    cells = SHADOW + WILL_MAXFX_OAM_LO * 4
    lit = [k for k in range(4) if mem[ART + k * 4]]
    return bool(lit) and all(mem[cells + k * 4 + b] == mem[ART + k * 4 + b]
                             for k in lit for b in range(4))


def fight(state) -> tuple[bool, bool]:
    """One bot fight: (the cap held, the case was seen)."""
    from pyboy import PyBoy
    builds: list[tuple[int, int, int, bool]] = []     # (frame, max, line, case)
    frame = [0]
    load, tick = PyBoy.load_state, PyBoy.tick

    def built(pb):
        n, line = line_max(pb.memory)
        builds.append((frame[0], n, line, art_over_body(pb.memory)))

    def hooked_load(pb, f):
        load(pb, f)
        pb.hook_register(GUARD_END >> 16, GUARD_END & 0xFFFF, built, pb)

    def counted_tick(pb, *a, **k):
        frame[0] += 1
        return tick(pb, *a, **k)

    task = dict(rom=str(ROM), state=str(state), kind="boss", name="will-over-body",
                run_seed=None, frames=FRAMES, shot_every=FRAMES,
                out=str(tmp_path("oam-cap-will-over-body")))
    PyBoy.load_state, PyBoy.tick = hooked_load, counted_tick
    try:
        events = qa_sweep.run_task(task).get("events", [])
    finally:
        PyBoy.load_state, PyBoy.tick = load, tick
    err = next((e["detail"] for e in events if e["kind"] == "task_error"), None)
    if err:
        print(f"FAIL task error: {err}")
        return False, False
    case = [b for b in builds if b[3]]
    over = [b for b in builds if b[1] > 10]
    print(f"{state.stem}: {len(builds)} builds, {len(case)} with the art over the body's last row, "
          f"{len(over)} over 10 on a line")
    ok = True
    for f, n, line, c in over[:5]:
        print(f"FAIL frame {f}: {n} OBJs on line {line}"
              f"{' (art over the body)' if c else ''}")
        ok = False
    return ok, len(case) >= MIN_CASE_BUILDS


def main() -> int:
    ok, seen = True, False
    for state in STATES:
        held, seen = fight(state)
        ok = ok and held
        if seen or not ok:
            break
    if ok and not seen:
        print("FAIL no build drew the Will MAX art over a 4x4 body: the fixture moved")
        ok = False
    print("[oam-cap-will-over-body] " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
