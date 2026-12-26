#!/usr/bin/env python3
"""The pilot raises every kit's hold-B ward (#1619). No ROM.

magic.c casts the hold spell when B is released after MAGIC_HOLD_FRAMES (24)
room passes held, and A during the hold is the A+B chord, which cancels it.
The pilot used to press B only while a shot was inbound, for Sauran and
Picsean alone, so it mostly released early and cast the tap spell instead.

Checks, on ward_overlay against a model of magic_input's charge:
  * a ward casts when the pilot runs a pass a frame, or one every 2 or 3
    frames, and through hitstop passes (which stop magic_hold but not
    loop_counter); A stays up from the first B through the release, and
    the pad bits are the pilot's own throughout;
  * with no _magic_hold symbol, a fixed hold is still long enough;
  * a cast that leaves no ward up is not retried for WARD_RETRY passes;
  * each kit's trigger: Flame Ward, Stoneskin and Thorn Mirror on a shot on
    course within 60 passes; Shadow Veil only on a shot 32-48 passes out
    (its cast lands 25-29 passes into the hold); Cure at half HP or below,
    once, in a fight;
  * a bullet-kit curtain (#1766) raises no ward in a boss fight above a third of HP;
  * no hold with a ward up, on its cooldown, short of the kit's MP, with a
    secondary weapon on B, or while Muted or Sealed.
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
    """Hero at (100, 60); a shot level with the hurtbox (x+5..x+10), flying
    left at 1 px a pass, placed so it meets it in exactly shot_dx passes."""
    o = {"class_id": cls, "x": 100, "y": 60, "hp": 12, "hp_max": 12, "mp": 6,
         "hostiles": [{"x": 160, "y": 60, "kind": 1}], "projectiles": [],
         "ward_ticks": 0, "ward_cd": 0, "cure_used": 0, "active_item": 0,
         "loop_counter": 1000}
    if shot_dx is not None:
        o["projectiles"] = [{"x": 100 + 11 + shot_dx, "y": 60 + 10, "vx": -1, "vy": 0}]
    o.update(kw)
    return o


class Cart:
    """magic_input's charge, one room pass at a time: B held (A up) counts
    magic_hold up unless the pass is a hitstop pass (room.c returns before
    magic_input); B let go casts the ward at magic_hold >= 24, else the
    tap spell. A during the hold cancels it."""

    def __init__(self):
        self.hold = 0
        self.prev_b = False
        self.casts: list[str] = []

    def apply(self, keys: int, hitstop: bool) -> None:
        if hitstop:
            return
        b = bool(keys & B)
        if b and keys & A:
            self.hold = 0
        elif b:
            self.hold = min(250, self.hold + 1) if (self.prev_b or self.hold) else 1
        elif self.prev_b and self.hold:
            self.casts.append("ward" if self.hold >= rp.MAGIC_HOLD_FRAMES else "tap")
            self.hold = 0
        self.prev_b = b


def drive(o, calls, step, hitstop=lambda n: False, symbol=True, pilot=A | LEFT):
    """One pilot call per video frame; step(i) passes run before call i
    (0 or 1: a dense room takes 1-3 frames a pass). Returns the cart and
    the pilot's keys per call."""
    rp.reset_pilot()
    cart, out, n, keys = Cart(), [], 0, 0
    for i in range(calls):
        for _ in range(step(i)):
            cart.apply(keys, hitstop(n))
            n += 1
        o = {**o, "loop_counter": (1000 + n) & 0xFFFF,
             "magic_hold": cart.hold if symbol else None}
        keys = rp.ward_overlay(o, pilot)
        out.append(keys)
    return cart, out


def main() -> int:
    paces = {"a pass a frame": lambda i: 1,
             "a pass every 2 frames": lambda i: i % 2,
             "a pass every 3 frames": lambda i: int(i % 3 == 0)}
    for label, step in paces.items():
        cart, out = drive(obs(1, shot_dx=40), 120, step)
        check(cart.casts[:1] == ["ward"], f"Stoneskin casts, {label} ({cart.casts})")
        first = next(i for i, k in enumerate(out) if k & B)
        last = max(i for i, k in enumerate(out[:first + 90]) if k & B)
        check(all(not k & A for k in out[first:last + 3]),
              f"A stays up from the first B through the release, {label}")
        check(all(k & 0x0F == LEFT for k in out), f"the pad bits are the pilot's own, {label}")
    # Hits and kills stop magic_hold for 2-3 passes (#1619 review): the
    # release must wait for the cart's own count, not loop_counter.
    cart, _ = drive(obs(1, shot_dx=40), 120, lambda i: 1, hitstop=lambda n: 3 <= n % 9 < 6)
    check(cart.casts[:1] == ["ward"], f"Stoneskin casts through hitstop passes ({cart.casts})")
    cart, _ = drive(obs(1, shot_dx=40), 120, lambda i: 1, symbol=False)
    check(cart.casts[:1] == ["ward"], f"with no _magic_hold symbol it holds long enough ({cart.casts})")
    cart, out = drive(obs(1, shot_dx=40), 140, lambda i: 1)
    check(len(cart.casts) == 1,
          f"a cast that leaves no ward up is not retried within {rp.WARD_RETRY} passes "
          f"({len(cart.casts)} casts in 140)")
    # #1766: a kit bullet belongs to a curtain, which is walked, not warded:
    # a live ward pauses Will (will_support.c).
    for cls, eta in ((0, 40), (1, 40), (2, 40), (4, 40)):
        boss = [{"x": 160, "y": 60, "kind": 1, "giant": True}]
        kit = obs(cls, shot_dx=eta)["projectiles"]
        kit[0]["kit"] = True
        rp.reset_pilot()
        check(not rp.ward_wanted(obs(cls, hostiles=boss, projectiles=kit)), f"class {cls}: no ward for a curtain")
        rp.reset_pilot()
        check(rp.ward_wanted(obs(cls, hostiles=boss, projectiles=kit, hp=4)), f"class {cls}: a ward for one at a third HP")
        plain = obs(cls, shot_dx=eta)["projectiles"]
        rp.reset_pilot()
        check(rp.ward_wanted(obs(cls, hostiles=boss, projectiles=kit + plain)),
              f"class {cls}: a ward for a plain shot among a curtain's")
        rp.reset_pilot()
        check(rp.ward_wanted(obs(cls, projectiles=kit)), f"class {cls}: a ward for one in a plain room")
    for cls, name in ((0, "Flame Ward"), (1, "Stoneskin"), (4, "Thorn Mirror")):
        rp.reset_pilot()
        check(rp.ward_wanted(obs(cls, shot_dx=50)), f"{name}: a shot 50 passes out starts it")
        check(not rp.ward_wanted(obs(cls)), f"{name}: no shot, no ward")
        check(not rp.ward_wanted(obs(cls, shot_dx=90)), f"{name}: a shot 90 passes out waits")
    # The Veil's cast lands 25-29 passes into the hold: a shot 28 passes
    # out arrives first, one 34 out meets the i-frames.
    for dx, want in ((12, False), (28, False), (34, True), (46, True), (58, False)):
        rp.reset_pilot()
        check(rp.ward_wanted(obs(2, shot_dx=dx)) is want,
              f"Shadow Veil: a shot {dx} passes out {'starts it' if want else 'does not'}")
    check(not rp.ward_wanted(obs(3, hp=8)), "Cure: not above half HP")
    check(rp.ward_wanted(obs(3, hp=6)), "Cure: at half HP in a fight")
    check(not rp.ward_wanted(obs(3, hp=6, cure_used=1)), "Cure: once a room")
    check(not rp.ward_wanted(obs(3, hp=6, mp=4)), "Cure: 5 MP")
    check(not rp.ward_wanted(obs(3, hp=6, hostiles=[])), "Cure: only in a fight")
    for kw, why in ((dict(ward_ticks=40), "a ward is up"), (dict(ward_cd=30), "on cooldown"),
                    (dict(mp=1), "short of MP"), (dict(active_item=46), "a Hookshot on B"),
                    (dict(status_kind=7), "Muted"), (dict(status_kind=15), "Sealed")):
        check(not rp.ward_wanted(obs(1, shot_dx=40, **kw)), f"no hold while {why}")
    ok = not failures
    print(f"[pilot-kit-wards] {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
