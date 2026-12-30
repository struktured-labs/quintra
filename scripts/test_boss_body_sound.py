#!/usr/bin/env python3
"""A boss's body hitting the hero has its own heavy sound (#1998).

Carmelo: "a good sound effect for when you get hit by a boss's body ... something
that exaggerates the severity of it". On the live cart:

  1. Walked into the Briar Crown's body (combat.c's contact walk): the HP drops
     and the body sound follows at once: the 15-bit burst and the falling D5 on
     the hit's frame, the 7-bit grit two frames later. The shake is the harder one.
  2. Through boss_touch_hurt (the bodies with their own contact test): the same.
  3. An ordinary hit (fight_hurt_feedback alone, as a shot's) keeps the
     ordinary hurt sound, no body sound.
  4. It gives way: the low-health blip, a Will figure and a fanfare keep channel
     1; a heartbeat beat that is sounding keeps channel 4, and while the
     heartbeat plays the body sound claims no channel 4, so no beat waits.
  5. No tone above 600 Hz, and the slide falls (test_sound_slides.py reads it).

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy --with pillow python scripts/test_boss_body_sound.py
"""
import re
import sys

from test_boss_contact import isolate_boss_body
from test_boss_identity import EN, PL, addr, enter_boss
from test_sound_slides import ROM, Cart

NR12, NR42, NR43 = 0xFF12, 0xFF21, 0xFF22
BURST, GRIT, STING, HURT_ENV = 0x55, 0x4D, 0xF3, 0xE1
BODY_NOISE = ((BURST, 0xF2), (GRIT, 0xE3))   # body_sfx.c: (poly, envelope)
CH1, WILL, LAYERS, HOLD = addr("_sfx_ch1_busy"), addr("_sfx_will_active"), addr("_music_layers"), addr("_music_drum_hold")
SHAKE = addr("_shake_mag")
HP = PL + 2
fails = []


def ok(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        fails.append(what)


def cart(pb):
    c = Cart.__new__(Cart)
    c.pb, c.m = pb, pb.memory
    c.sym = {k: int(v, 16) for k, v in re.findall(r"DEF (\S+) 0x([0-9A-Fa-f]+)", ROM.with_suffix(".noi").read_text())}
    c.at = c.sym["s__HEAP"] + 48
    return c


def regs(pb):
    m = pb.memory
    return m[NR12], m[NR43], m[NR42], m[SHAKE]


def walk_in(pb, boss):
    """Into the body until the HP drops: the registers from that frame on."""
    hp = pb.memory[HP]
    for _ in range(600):
        px = pb.memory[PL + 9] | pb.memory[PL + 10] << 8
        py = pb.memory[PL + 11] | pb.memory[PL + 12] << 8
        bx = pb.memory[boss + 3] | pb.memory[boss + 4] << 8
        by = pb.memory[boss + 7] | pb.memory[boss + 8] << 8
        dx, dy = bx - px, by - py
        key = ("down" if dy > 0 else "up") if abs(dy) >= abs(dx) else ("right" if dx > 0 else "left")
        pb.button_press(key)
        for _ in range(3):
            isolate_boss_body(pb)
            pb.tick()
            if pb.memory[HP] < hp:
                pb.button_release(key)
                seen = [regs(pb)]
                for _ in range(5):
                    pb.tick()
                    seen.append(regs(pb))
                return seen
        pb.button_release(key)
    return []


def body_heard(seen, what):
    ok(bool(seen), f"{what}: the body hit the hero")
    if not seen:
        return
    ok(seen[0][0] == STING and seen[0][1] == BURST, f"{what}: the sting and the burst on the hit's frame "
       f"(NR12 {seen[0][0]:#x}, NR43 {seen[0][1]:#x})")
    ok(any(s[1] == GRIT for s in seen[1:4]), f"{what}: the grit follows ({[hex(s[1]) for s in seen]})")
    ok(max(s[3] for s in seen) >= 2, f"{what}: the harder shake")


def main():
    pb, serpent = enter_boss(1, keep_open=True)          # the Briar Crown
    body_heard(walk_in(pb, serpent), "walked into the Briar Crown (combat.c)")

    c = cart(pb)
    m = pb.memory

    def fresh():
        for _ in range(200):
            m[PL + 15] = 200
            pb.tick()
        m[PL + 15] = 0
        m[HP] = m[PL + 1]

    fresh()
    c.call("boss_touch_hurt", 1)
    seen = [regs(pb)]
    for _ in range(4):
        pb.tick()
        seen.append(regs(pb))
    body_heard(seen, "boss_touch_hurt")

    # An ordinary hit (a shot, a hazard) goes through fight_hurt_feedback alone:
    # the hurt sound, no body sound. Only the two body paths add it.
    fresh()
    c.call("fight_hurt_feedback", 2, 7)          # SFX_HURT
    got = [regs(pb)]
    for _ in range(4):
        pb.tick()
        got.append(regs(pb))
    # The body's noise by its whole voice: its polynomial and envelope. The
    # music's drums use 0x55 too (envelope 0xC1): a beat in these frames is
    # not the body sound, and once failed #2040's suite.
    ok(got[0][0] == HURT_ENV
       and not any(g[0] == STING or (g[1], g[2]) in BODY_NOISE for g in got),
       f"an ordinary hit keeps the ordinary hurt sound ({[hex(g[0]) for g in got]})")

    # Giving way, called directly. The helper zeroes the channel-1 claim to
    # measure it: point that at a spare byte, so a claim set up here stays.
    c.sym["_sfx_ch1_busy"] = c.at + 90
    def body_with(setup):
        fresh()
        setup()
        before = regs(pb)
        _, claim = c.call("sfx_boss_body")
        after = [regs(pb)]
        for _ in range(4):
            pb.tick()
            after.append(regs(pb))
        return before, after, claim

    def blip():
        m[NR12], m[CH1] = 0x62, 8
    _, after, _ = body_with(blip)
    ok(after[0][0] == 0x62, "the low-health blip keeps channel 1")

    def will():
        m[WILL] = 1
    _, after, _ = body_with(will)
    ok(after[0][0] != STING and after[0][1] == BURST, "a Will figure keeps channel 1; the burst still sounds")

    def heart_beat():
        m[LAYERS] |= 0x80
        m[HOLD], m[NR42] = 2, 0x52
    _, after, _ = body_with(heart_beat)
    ok(after[0][1] != BURST, "a sounding heartbeat beat keeps channel 4")

    def heart_quiet():
        m[LAYERS] |= 0x80
        m[HOLD] = 0
    _, after, _ = body_with(heart_quiet)
    ch4 = m[addr("_ch4_busy_frames")] if "_ch4_busy_frames" in c.sym else 0
    ok(after[0][1] == BURST and ch4 == 0, f"between beats it sounds, claiming nothing (claim {ch4})")
    m[LAYERS] &= 0x7F
    pb.stop(save=False)
    print(f"[boss-body-sound] {'PASS' if not fails else f'FAIL ({len(fails)})'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
