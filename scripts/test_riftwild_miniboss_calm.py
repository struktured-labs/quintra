#!/usr/bin/env python3
"""The Riftwild field's miniboss mix is cool, not frantic (#2085).

Carmelo (beta261): the Riftwild mini-boss song was "a little too crazy", and
specifically the arpeggio: make it "a little bit chiller and kind of cool".
With a Warden or any elite on screen in the field the director switches to
MUSIC_CONTEXT_MINIBOSS. #2084 took the 20 Hz CH1 tap out of that mix there,
which left the miniboss harmony: a new chord tone on six sixteenths of every
eight (mask 0xEE) at envelope 0x72, a running arpeggio under the lead. In
the field it now lays one soft chord tone on each half bar (mask 0x01,
envelope 0x45). The dense CH4 kit and the lead stay as they were.

Live ROM. Boot into the Riftwild field and hold one elite beside the hero
(test_riftwild_warden_tap's fixture). For form steps 3-11 (sections with a
bass root, where the harmony plays):
  * the context is the miniboss mix and FX_DENSE is still set (kit kept);
  * the harmony mask has at most two strikes a bar and its envelope starts
    at volume 4 or less;
  * CH1 never carries the old 0x72 harmony envelope or the 0xB1 tap.
CONTROL: the same live mix under a dungeon track id is the fight mix again
(mask 0xEE, envelope 0x72), so the probe sees the busy arpeggio.

usage: uv run --with pyboy python scripts/test_riftwild_miniboss_calm.py
"""
from __future__ import annotations

import sys

import test_riftwild_warden_tap as W
from test_overworld import addr
from test_riftwild_landmarks import boot_world

MASK = addr("_music_mix_harmony_mask")
ENV = addr("_music_mix_harmony_envelope")
OLD_ENV, TAP_ENV = 0x72, 0xB1
FAILS: list[str] = []


def check(ok: bool, msg: str) -> None:
    print(("PASS " if ok else "FAIL ") + msg)
    if not ok:
        FAILS.append(msg)


def play(pb, slot: int, first: int, last: int, track: int):
    """Per form step: (contexts, fx, masks, envelopes, CH1 NR12) per frame."""
    W.seek(pb, first)
    seen: dict[int, tuple[set, set, set, set, set]] = {}
    for _ in range((last - first + 2) * 200):
        W.hold_elite(pb, slot)
        pb.tick()
        if pb.memory[W.TRACK] != track:
            raise RuntimeError(f"track changed to {pb.memory[W.TRACK]}")
        step = pb.memory[W.FORM_STEP]
        if not first <= step <= last:
            break
        ctx, fx, mask, env, ch1 = seen.setdefault(
            step, (set(), set(), set(), set(), set()))
        ctx.add(pb.memory[W.CONTEXT])
        fx.add(pb.memory[W.SECTION_FX])
        mask.add(pb.memory[MASK])
        env.add(pb.memory[ENV])
        ch1.add(pb.memory[W.NR12])
    return seen


def main() -> int:
    pb = boot_world()
    check(pb.memory[W.TRACK] == W.MUSIC_RIFTWILD,
          "the field plays the Riftwild theme")
    slot = W.plant_elite(pb)
    seen = play(pb, slot, 2, 11, W.MUSIC_RIFTWILD)
    for step in range(3, 12):
        ctx, fx, mask, env, ch1 = seen.get(step, (set(),) * 5)
        hexes = lambda s: [hex(v) for v in sorted(s)]  # noqa: E731
        check(ctx == {W.CONTEXT_MINIBOSS} and bool(fx)
              and all(f & W.FX_DENSE for f in fx),
              f"step {step:2d}: miniboss mix, dense kit kept "
              f"(ctx {sorted(ctx)}, fx {hexes(fx)})")
        check(bool(mask) and all(bin(m).count("1") <= 1 for m in mask)
              and all((e >> 4) <= 4 for e in env),
              f"step {step:2d}: one soft chord tone a half bar "
              f"(mask {hexes(mask)}, envelope {hexes(env)})")
        check(OLD_ENV not in ch1 and TAP_ENV not in ch1,
              f"step {step:2d}: no running arpeggio or tap on CH1 "
              f"(CH1 envelopes {hexes(ch1)})")

    pb.memory[W.TRACK] = 0
    control = play(pb, slot, 4, 5, 0)
    masks = set().union(*(control.get(s, (set(),) * 5)[2] for s in (4, 5)))
    envs = set().union(*(control.get(s, (set(),) * 5)[3] for s in (5,)))
    check(0xEE in masks and OLD_ENV in envs,
          f"CONTROL: a dungeon track id plays the busy fight harmony "
          f"(masks {[hex(m) for m in sorted(masks)]}, "
          f"envelopes {[hex(e) for e in sorted(envs)]})")
    pb.stop(save=False)
    print(f"\n{len(FAILS)} failure(s)")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
