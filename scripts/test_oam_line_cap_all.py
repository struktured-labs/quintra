#!/usr/bin/env python3
"""#1145: at most 10 OBJs on every line in every room, flickering in tiers.

lane1's beta109 QA sweep (v0.20.37-beta109, f8cabed1;
~/projects/quintra-artifacts/lane1/qa-beta109/out-*/summary.csv) found more
than 10 OBJs on one scanline in 119 of its 120 stage 4-7 tasks, peaking at
19. Its worst task was normal-corvin-s6-boss-seed13371337: oam_max 18, over
10 on 360 of 2161 frames, the hero dead at f2161. The hardware draws the
first 10 OBJs on a line and drops the rest, the same high slots every frame.
#1038's line pass could have hidden FX and pickups only, and only on a build
that still fit in a frame; in this fight half the loop passes overrun one,
so it ran on almost none of the crowded frames.

oam_cap.c now runs the line pass on every build and hides, round robin,
the FX and pickups first, then the enemies, shots and bolts the generic
entity pass drew. The hero (OAM 0..3), a Colossus body, everything drawn
before the generic cells (boss bar, large boss) and the fixed overlay
cells are never hidden.

That task is replayed twice with qa_sweep's pilot, reading hardware OAM
(0xFE00) every frame and the finished shadow OAM at every oam_guard_end:

  control   _oam_cap_lines_off = 1. Must put more than 10 OBJs on a line,
            or the fight no longer crowds and the rest proves nothing.
  capped    the ROM as built:
              * no frame shows more than 10 OBJs on a line, and no finished
                build holds more;
              * the cap hid something (it engaged);
              * the hero's OAM 0..3 and the Colossus body are never hidden;
              * tiers: on a build, no untagged OBJ stays hidden that would fit
                if the FX and pickups were not there (#1883: on the real lines;
                it used to be a shared 8-line band, which refused an FX beside
                a hidden shot even where they share no full line). A build
                about to miss VBlank keeps to the bands (oam_cap_late);
              * rotation: no enemy, shot or bolt is hidden on more than
                MAX_RUN builds in a row. FX and pickups go first by design, so
                theirs is only reported (they stay off while enemies fill
                their lines).

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" --with pillow --with numpy python scripts/test_oam_line_cap_all.py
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
STATE = ROOT / "tmp/stage-states/quintra-stage-06-boss-corvin.pyboy"
SEED = 0x13371337
FRAMES = 2160              # lane1's task ran 2161 (the hero fell at f2161)
MAX_RUN = 30               # builds an enemy or shot may stay hidden in a row (half a
                           # second; one the hardware always drops stays off for good)
MAX_TIER = 12              # builds: a Will MAX art's cel the walk kept can hold the
                           # place an enemy would fit in (6 measured, #1883)
TAG = 0x10                 # OAM_CAP_LOW


def sym(name: str) -> int:
    found = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not found:
        raise SystemExit(f"missing symbol {name}")
    return int(found.group(1), 16)


def addr(name: str) -> int:
    return sym(name) & 0xFFFF


SHADOW, HID_Y, OFF = addr("_shadow_OAM"), addr("_oam_cap_hid_y"), addr("_oam_cap_lines_off")
HIDDEN, GEN_LO = addr("_oam_cap_hidden"), addr("_oam_cap_gen_lo")
LATE = addr("_oam_cap_late")
BOSS_LO, BOSS_HI = addr("_oam_cap_boss_lo"), addr("_oam_cap_boss_hi")
# A live Will MAX art's cels (WILL_MAXFX_OAM_LO..+3) are cosmetic: oam_cap's
# hole_take puts them in the low tier with the FX (#1175), untagged.
VORTEX, MAXFX_LIVE, MAXFX_LO = addr("_picsean_vortex_ticks"), addr("_will_maxfx_live"), 32
MAXFX_OAM = addr("_will_maxfx_oam")    # the art's own copy of its 4 cels
GUARD_END = sym("_oam_guard_end")


def line_max(mem, base: int) -> int:
    tall = 16 if mem[0xFF40] & 0x04 else 8
    rows = [0] * 144
    for i in range(40):
        y, x = mem[base + i * 4], mem[base + i * 4 + 1]
        if y == 0 or y >= 160 or x == 0 or x >= 168:
            continue
        for ly in range(max(0, y - 16), min(144, y - 16 + tall)):
            rows[ly] += 1
    return max(rows)


def run(capped: bool) -> dict:
    import pyboy
    res = {"frames": 0, "shown_max": 0, "shown_over": 0, "build_max": 0, "builds": 0,
           "engaged": 0, "hero_hidden": 0, "boss_hidden": 0, "pre_hidden": 0,
           "tier": 0, "late": 0, "max_run": 0, "max_run_tag": 0}
    run_len = [0] * 40
    real = pyboy.PyBoy

    class Hooked(real):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self.hook_register(GUARD_END >> 16, GUARD_END & 0xFFFF, self._built, None)

        def _built(self, _ctx):
            mem = self.memory
            if not capped:
                return
            res["builds"] += 1
            res["build_max"] = max(res["build_max"], line_max(mem, SHADOW))
            if mem[HIDDEN]:
                res["engaged"] += 1
            boss = range(mem[BOSS_LO], mem[BOSS_HI])
            art = (range(MAXFX_LO, MAXFX_LO + 4)
                   if mem[VORTEX] and mem[MAXFX_LIVE] else range(0))
            # A Will MAX art drawn after the body owns its cels even inside
            # [boss_lo, boss_hi): oam_cap's maxfx_on_top ends the body below
            # them (#1357), so hiding one is not hiding the body. Same test
            # as the cart: the shadow cels (y as drawn, before the cap hid
            # them) equal the art's copy byte for byte (#1655: Corvin's
            # ward filled the Will meter in the stage-6 Colossus fight).
            art_owned = range(0)
            # An unlit cel leaves its cell to the body (#1736), so only the lit
            # ones count, and only they are the art's.
            lit = [c for c in range(4) if mem[MAXFX_OAM + c * 4]]
            if mem[MAXFX_LIVE] and lit and all(
                    (mem[HID_Y + MAXFX_LO + c] or mem[SHADOW + (MAXFX_LO + c) * 4]
                     if k == 0 else mem[SHADOW + (MAXFX_LO + c) * 4 + k])
                    == mem[MAXFX_OAM + c * 4 + k] for c in lit for k in range(4)):
                art_owned = [MAXFX_LO + c for c in lit]
            kept = [0] * 176                # shown OBJs on each line, less the FX
            hid_ys = []
            for i in range(40):
                hy = mem[HID_Y + i]
                y = mem[SHADOW + i * 4]
                tagged = (mem[SHADOW + i * 4 + 3] & TAG) or i in art
                if hy:
                    run_len[i] += 1
                    k = "max_run_tag" if tagged else "max_run"
                    res[k] = max(res[k], run_len[i])
                    res["hero_hidden"] += i < 4
                    res["boss_hidden"] += i in boss and i not in art_owned
                    res["pre_hidden"] += 4 <= i < mem[GEN_LO]
                    if not tagged:
                        hid_ys.append(hy)
                else:
                    run_len[i] = 0
                    if 0 < y < 160 and not (tagged and mem[GEN_LO] <= i):
                        for ly in range(y, y + 8):
                            kept[ly] += 1
            res["late"] += mem[LATE]
            res["tier"] += not mem[LATE] and any(max(kept[hy:hy + 8]) < 10 for hy in hid_ys)

    orig_scan = qa_sweep.scanline_max

    def watch(mem):
        mem[OFF] = 0 if capped else 1
        m = line_max(mem, 0xFE00)
        res["frames"] += 1
        res["shown_max"] = max(res["shown_max"], m)
        res["shown_over"] += m > 10
        return orig_scan(mem)

    pyboy.PyBoy = Hooked
    qa_sweep.scanline_max = watch
    try:
        qa_sweep.run_task(dict(
            rom=str(ROM), state=str(STATE), kind="boss",
            name="oam-cap-all-on" if capped else "oam-cap-all-off",
            run_seed=SEED, frames=FRAMES, shot_every=100000,
            out=str(tmp_path("oam-line-cap-all"))))
    finally:
        pyboy.PyBoy = real
        qa_sweep.scanline_max = orig_scan
    return res


def main() -> int:
    if not STATE.exists():
        print(f"[oam-line-cap-all] FAIL missing {STATE.relative_to(ROOT)}: run make all")
        return 1
    off, on = run(False), run(True)
    print(f"  control: worst line {off['shown_max']}, over 10 on {off['shown_over']}/"
          f"{off['frames']} frames (lane1 on beta109: 18, 360/2161)")
    print(f"  capped:  worst line {on['shown_max']}, over 10 on {on['shown_over']}/"
          f"{on['frames']} frames; worst build {on['build_max']} of {on['builds']}; "
          f"engaged {on['engaged']}, no time {on['late']}; longest hide {on['max_run']} builds "
          f"(FX and pickups {on['max_run_tag']}); tier {on['tier']}")
    fails = []
    if off["shown_over"] == 0:
        fails.append("control: no line went over 10 with the pass off; the fight "
                     "no longer crowds")
    if on["shown_over"]:
        fails.append(f"{on['shown_over']} frames showed more than 10 on a line "
                     f"(worst {on['shown_max']})")
    if on["build_max"] > 10:
        fails.append(f"a finished build held {on['build_max']} on a line")
    if not on["engaged"]:
        fails.append("the cap never hid an OBJ")
    for key, what in (("hero_hidden", "the hero's OAM 0..3"),
                      ("boss_hidden", "the Colossus body"),
                      ("pre_hidden", "art drawn before the generic cells")):
        if on[key]:
            fails.append(f"{what} hidden {on[key]} times")
    if on["tier"] > MAX_TIER:
        fails.append(f"{on['tier']} builds hid an enemy or shot that fits "
                     f"without the FX and pickups")
    if on["max_run"] > MAX_RUN:
        fails.append(f"a slot stayed hidden {on['max_run']} builds in a row "
                     f"(limit {MAX_RUN}): the rotation is not sharing")
    for f in fails:
        print(f"  FAIL {f}")
    print(f"[oam-line-cap-all] {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
