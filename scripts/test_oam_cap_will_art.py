#!/usr/bin/env python3
"""#1181: the OAM cap keeps working while a non-Picsean Will MAX art is live.

The other heroes' Will MAX arts (Sauran, Vespine, Corvin, Wolfkin) ride the
Tide Vortex's dispatch, so picsean_vortex_ticks is set for the whole art.
oam_cap_apply used to clamp its hideable cells below the vortex arms' OAM 24,
though those arts' cels own only WILL_MAXFX_OAM_LO..+3 (32..35). Beside a
4x4 body (never hidden) that left nothing to hide, and a crowded line kept
dropping the same OBJs for the whole art: lane3's stage 5-9 QA sweep saw 15
OBJs on a line, the cap having hidden none.

qa_sweep's pilot replays the stage-9 sanctuary with Sauran, whose art goes
up beside a 4x4 body. At every finished build (oam_guard_end) while such an
art is live, a line over 10 may only hold OBJs the cap must keep: the hero
(0..3), art drawn before the generic cells, the body, and the cells from
WILL_MAXFX_OAM_LO up. A shown generic cell below that on an over line means
the cap left something it could have hidden.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow --with numpy python scripts/test_oam_cap_will_art.py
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
STATE = ROOT / "tmp/stage-states/quintra-stage-09-sanctuary-sauran.pyboy"
FRAMES = 2400
WILL_MAXFX_OAM_LO = 32     # will_maxfx.h


def sym(name: str) -> int:
    found = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not found:
        raise SystemExit(f"missing symbol {name}")
    return int(found.group(1), 16)


def addr(name: str) -> int:
    return sym(name) & 0xFFFF


SHADOW, GEN_LO = addr("_shadow_OAM"), addr("_oam_cap_gen_lo")
BOSS_LO, BOSS_HI = addr("_oam_cap_boss_lo"), addr("_oam_cap_boss_hi")
WILL_LIVE, VORTEX = addr("_will_maxfx_live"), addr("_picsean_vortex_ticks")
GUARD_END = sym("_oam_guard_end")


def over_lines(mem) -> list[list[int]]:
    """The OAM indices on each line holding more than 10 (8x8 OBJs)."""
    rows: list[list[int]] = [[] for _ in range(144)]
    for i in range(40):
        y = mem[SHADOW + i * 4]
        if y == 0 or y >= 160:
            continue
        for ly in range(max(0, y - 16), min(144, y - 8)):
            rows[ly].append(i)
    return [r for r in rows if len(r) > 10]


def run() -> dict:
    import pyboy
    res = {"art_builds": 0, "tail_overlap": 0, "over_builds": 0, "left": 0, "worst": 0, "example": None}
    real = pyboy.PyBoy

    class Hooked(real):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self.hook_register(GUARD_END >> 16, GUARD_END & 0xFFFF, self._built, None)

        def _built(self, _ctx):
            mem = self.memory
            if not (mem[WILL_LIVE] and mem[VORTEX]) or mem[0xFF40] & 0x04:
                return
            res["art_builds"] += 1
            lines = over_lines(mem)
            if not lines:
                return
            body = range(mem[BOSS_LO], mem[BOSS_HI]) if mem[BOSS_HI] else range(0)
            if body and body.stop > WILL_MAXFX_OAM_LO:
                # The art's cels overwrite the body's tail cells, so the cap's
                # row-by-row body charge counts cells that moved: a separate,
                # older collision (noted on #1181), not this clamp.
                res["tail_overlap"] += 1
                return
            res["over_builds"] += 1
            lo = max(4, mem[GEN_LO])
            for line in lines:
                res["worst"] = max(res["worst"], len(line))
                free = [i for i in line if lo <= i < WILL_MAXFX_OAM_LO and i not in body]
                if free:
                    res["left"] += 1
                    if res["example"] is None:
                        res["example"] = (len(line), free)
                    break

    pyboy.PyBoy = Hooked
    try:
        qa_sweep.run_task(dict(
            rom=str(ROM), state=str(STATE), kind="sanctuary",
            name="oam-cap-will-art", run_seed=None, frames=FRAMES,
            shot_every=100000, out=str(tmp_path("oam-cap-will-art"))))
    finally:
        pyboy.PyBoy = real
    return res


def main() -> int:
    if not STATE.exists():
        print(f"[oam-cap-will-art] FAIL missing {STATE.relative_to(ROOT)}: run make all")
        return 1
    r = run()
    print(f"  {r['art_builds']} builds with a non-Picsean art live ({r['tail_overlap']} "
          f"skipped: a body under the art's cels), {r['over_builds']} with a line over "
          f"10 (worst {r['worst']}); {r['left']} left a hideable generic cell shown "
          f"on it {r['example'] or ''}")
    fails = []
    if r["art_builds"] - r["tail_overlap"] < 50:
        fails.append("fewer than 50 builds ran with Sauran's art live: the replay no "
                     "longer casts it beside a crowd")
    if r["left"]:
        fails.append(f"{r['left']} builds kept a hideable generic cell on a line over 10 "
                     "while the art was live")
    for f in fails:
        print(f"  FAIL {f}")
    print(f"[oam-cap-will-art] {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
