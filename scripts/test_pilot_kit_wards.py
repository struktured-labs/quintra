#!/usr/bin/env python3
"""The pilot raises every kit's hold-B ward (#1619). No ROM.

magic.c casts the hold spell when B is released after MAGIC_HOLD_FRAMES (24)
room passes held, and A during the hold is the A+B chord, which cancels it.
The pilot used to press B only while a shot was inbound, for Sauran and
Picsean alone, so it mostly released early and cast the tap spell instead.

Checks, on ward_overlay with a synthetic observation:
  * a planned hold keeps B down with A up for at least 24 room passes
    (counted by loop_counter, which can advance 1-3 a video frame), then
    releases B with A still up for two passes; the pad bits are the pilot's
    own throughout;
  * each kit's trigger: Flame Ward, Stoneskin and Thorn Mirror on a shot on
    course within 60 frames; Shadow Veil only when the shot is 26-48 frames
    out (its i-frames are short); Cure at half HP or below, once;
  * no hold with a ward up, on its cooldown, short of the kit's MP, or with
    a secondary weapon on B.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import run_pyboy_checkpoints as rp  # noqa: E402

A, B, LEFT = rp.ACTION_A, rp.ACTION_B, rp.ACTION_LEFT
failures: list[str] = []


def check(ok: bool, label: str) -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {label}")
    if not ok:
        failures.append(label)


def obs(cls, shot_dx=None, **kw):
    """Hero at (100, 60); a shot level with the hurtbox, shot_dx px to the
    right, flying left at 1 px a frame (so it arrives in about shot_dx
    frames)."""
    o = {"class_id": cls, "x": 100, "y": 60, "hp": 12, "hp_max": 12, "mp": 6,
         "hostiles": [{"x": 160, "y": 60, "kind": 1}], "projectiles": [],
         "ward_ticks": 0, "ward_cd": 0, "cure_used": 0, "active_item": 0,
         "loop_counter": 1000}
    if shot_dx is not None:
        o["projectiles"] = [{"x": 100 + 5 + shot_dx, "y": 60 + 10, "vx": -1, "vy": 0}]
    o.update(kw)
    return o


def drive(o, frames, passes_per_frame=1, pilot=A | LEFT):
    rp.reset_pilot()
    out = []
    for f in range(frames):
        o = {**o, "loop_counter": (o["loop_counter"] + passes_per_frame) & 0xFFFF}
        out.append((o["loop_counter"], rp.ward_overlay(o, pilot)))
    return out


def hold_shape(trace):
    """The first hold: (room passes from its first B frame to the frame
    that lets B go, passes from there with neither A nor B). The synthetic
    room never shows the ward up, so a second hold may follow the release."""
    i = next((k for k, (_, a) in enumerate(trace) if a & B), None)
    if i is None:
        return 0, 0
    j = i
    while j < len(trace) and trace[j][1] & B:
        assert not trace[j][1] & A, "A during the hold"
        j += 1
    if j == len(trace):
        return trace[-1][0] - trace[i][0], 0
    k = j
    while k < len(trace) and not trace[k][1] & (A | B):
        k += 1
    end = trace[k][0] if k < len(trace) else trace[-1][0]
    return trace[j][0] - trace[i][0], end - trace[j][0]


def main() -> int:
    for ppf in (1, 2, 3):
        trace = drive(obs(1, shot_dx=40), 60, ppf)
        held, rel = hold_shape(trace)
        check(held >= rp.MAGIC_HOLD_FRAMES,
              f"Stoneskin hold lasts {held} room passes at {ppf} a frame (>= 24)")
        check(rel >= 2, f"then B and A stay up for {rel} passes (>= 2)")
        check(all(a & 0x0F == LEFT for _, a in trace), "the pad bits are the pilot's own")
    for cls, name in ((0, "Flame Ward"), (1, "Stoneskin"), (4, "Thorn Mirror")):
        rp.reset_pilot()
        check(rp.ward_wanted(obs(cls, shot_dx=50)), f"{name}: a shot 50 frames out starts it")
        check(not rp.ward_wanted(obs(cls)), f"{name}: no shot, no ward")
        check(not rp.ward_wanted(obs(cls, shot_dx=90)), f"{name}: a shot 90 frames out waits")
    check(not rp.ward_wanted(obs(2, shot_dx=12)), "Shadow Veil: a shot 12 frames out is too late")
    check(rp.ward_wanted(obs(2, shot_dx=35)), "Shadow Veil: a shot 35 frames out starts it")
    check(not rp.ward_wanted(obs(2, shot_dx=58)), "Shadow Veil: a shot 58 frames out waits")
    check(not rp.ward_wanted(obs(3, hp=8)), "Cure: not above half HP")
    check(rp.ward_wanted(obs(3, hp=6)), "Cure: at half HP in a fight")
    check(not rp.ward_wanted(obs(3, hp=6, cure_used=1)), "Cure: once a room")
    check(not rp.ward_wanted(obs(3, hp=6, mp=4)), "Cure: 5 MP")
    check(not rp.ward_wanted(obs(3, hp=6, hostiles=[])), "Cure: only in a fight")
    for kw, why in ((dict(ward_ticks=40), "a ward is up"), (dict(ward_cd=30), "on cooldown"),
                    (dict(mp=1), "short of MP"), (dict(active_item=46), "a Hookshot on B")):
        check(not rp.ward_wanted(obs(1, shot_dx=40, **kw)), f"no hold while {why}")
    ok = not failures
    print(f"[pilot-kit-wards] {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
