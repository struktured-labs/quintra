#!/usr/bin/env python3
"""No buzzing miniboss tap in the Riftwild field song (#2084).

Carmelo heard a sustained "buzzing bee" in the Riftwild theme. His first live
save (riftwild-beeping-2218) has a Riftwild Warden, a Stone Sentinel, on
screen. That switches the sequencer to MUSIC_CONTEXT_MINIBOSS, and since
#1501 the miniboss mix sets FX_TAP: CH1 re-strikes a chord tone every third
frame (20 Hz, env 0xB1, a 75% pulse). The trace ran it unbroken for 21.5 s,
and it was the roughest voice in either save. Out in the field a Warden or
an elite can stay on screen for minutes. The fix keeps the miniboss mix's
dense drums there but drops the tap, so CH1 plays the mix's harmony instead.
Dungeon minibosses keep the tap.

Live ROM. Boot into the Riftwild field and hold one synthetic enemy next to
the hero, flagged elite (what the director counts as a miniboss). Play form steps 2-11,
which have a bass root, so the tap would sound there. Every section must be in
the miniboss context with FX_DENSE set and FX_TAP clear, and CH1 must never
carry the tap's 0xB1 envelope.

CONTROL: give the same live mix a dungeon track id (stage 0). The next
section must set FX_TAP again, which proves the probe can see the tap.

usage: uv run --with pyboy python scripts/test_riftwild_warden_tap.py
"""
from __future__ import annotations

import sys

from test_overworld import EN, PL, addr
from test_riftwild_landmarks import boot_world

MUSIC_RIFTWILD = 22
CONTEXT_MINIBOSS = 3
FX_DENSE, FX_TAP = 0x08, 0x20
EF_ELITE = 0x20
TAP_ENV = 0xB1
NR12 = 0xFF12
TRACK = addr("_music_track_id")
CONTEXT = addr("_music_context")
SECTION_FX = addr("_music_section_fx")
FORM_STEP = addr("_music_form_step")
PATTERN_ROW = addr("_music_pattern_row")
FRAME_DIV = addr("_music_frame_div")
FAILS: list[str] = []


def check(ok: bool, msg: str) -> None:
    print(("PASS " if ok else "FAIL ") + msg)
    if not ok:
        FAILS.append(msg)


def u16(pb, a: int) -> int:
    return pb.memory[a] | (pb.memory[a + 1] << 8)


def put16(pb, a: int, v: int) -> None:
    pb.memory[a] = v & 0xFF
    pb.memory[a + 1] = (v >> 8) & 0xFF


def plant_elite(pb) -> int:
    """A synthetic elite Crawler in slot 31, as test_adaptive_music plants its
    bodies: the director reads only the type, flags, position and enemy id."""
    slot = 31
    ep = EN + slot * 28
    for offset in range(28):
        pb.memory[ep + offset] = 0
    pb.memory[ep] = 2                              # ENT_ENEMY
    pb.memory[ep + 1] = 0x07 | EF_ELITE            # active, alive, on screen
    pb.memory[ep + 14] = 200
    pb.memory[ep + 25] = 0x88                      # hitbox
    return slot


def hold_elite(pb, slot: int) -> None:
    """Keep one elite enemy beside the hero and every other enemy gone; the
    hero stays full and out of danger, so no hurt sound or death interferes."""
    for i in range(32):
        ep = EN + i * 28
        if i != slot and pb.memory[ep] == 2:
            pb.memory[ep] = pb.memory[ep + 1] = 0
    ep = EN + slot * 28
    pb.memory[ep] = 2
    pb.memory[ep + 1] |= 0x07 | EF_ELITE
    put16(pb, ep + 3, u16(pb, PL + 9) + 24)
    put16(pb, ep + 7, u16(pb, PL + 11))
    pb.memory[ep + 10] = pb.memory[ep + 11] = 0     # vx, vy
    pb.memory[ep + 14] = 200                        # hp
    pb.memory[PL + 2] = pb.memory[PL + 1]
    pb.memory[PL + 15] = 255


def seek(pb, step: int) -> None:
    """Start form step `step` at its first row on the next music tick."""
    pb.memory[FORM_STEP] = step
    pb.memory[PATTERN_ROW] = 0
    pb.memory[FRAME_DIV] = 0xF0      # past any row length: the next tick plays row 0


def play(pb, slot: int, first: int, last: int, track: int):
    """Per form step: (contexts, fx bytes, CH1 envelopes) seen after each frame."""
    seek(pb, first)
    seen: dict[int, tuple[set[int], set[int], set[int]]] = {}
    for _ in range((last - first + 2) * 200):
        hold_elite(pb, slot)
        pb.tick()
        if pb.memory[TRACK] != track:
            raise RuntimeError(f"track changed to {pb.memory[TRACK]}")
        step = pb.memory[FORM_STEP]
        if not first <= step <= last:
            break
        ctx, fx, env = seen.setdefault(step, (set(), set(), set()))
        ctx.add(pb.memory[CONTEXT])
        fx.add(pb.memory[SECTION_FX])
        env.add(pb.memory[NR12])
    return seen


def main() -> int:
    pb = boot_world()
    check(pb.memory[TRACK] == MUSIC_RIFTWILD, "the field plays the Riftwild theme")
    slot = plant_elite(pb)

    # The first section only latches the context; steps 3-11 are fully in it.
    seen = play(pb, slot, 2, 11, MUSIC_RIFTWILD)
    for step in range(3, 12):
        ctx, fx, env = seen.get(step, (set(), set(), set()))
        check(ctx == {CONTEXT_MINIBOSS},
              f"form step {step:2d}: an elite on screen is the miniboss mix {sorted(ctx)}")
        check(bool(fx) and all(f & FX_DENSE for f in fx),
              f"form step {step:2d}: the miniboss mix keeps its dense drums "
              f"{[hex(f) for f in sorted(fx)]}")
        check(not any(f & FX_TAP for f in fx) and TAP_ENV not in env,
              f"form step {step:2d}: no CH1 tap in the Riftwild field "
              f"(fx {[hex(f) for f in sorted(fx)]}, CH1 envs {[hex(e) for e in sorted(env)]})")

    # CONTROL: the same live mix under a dungeon track id taps again.
    pb.memory[TRACK] = 0
    control = play(pb, slot, 4, 5, 0)
    tapped = any(f & FX_TAP for s in (4, 5) for f in control.get(s, (set(), set(), set()))[1])
    check(tapped, "CONTROL: under a dungeon track id the miniboss mix sets FX_TAP")
    pb.stop(save=False)

    print(f"\n{len(FAILS)} failure(s)")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
