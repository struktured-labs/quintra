#!/usr/bin/env python3
"""Stage 4's Sentry hurts, and says when (#1923).

The turret with the turning cross blinked for 8 ticks before a volley, and not
at all before its first. Its hits were one half-heart. Live ROM, a Frost Vault
room, the turret spawned by the cart's own enemy_spawn:

  * every volley, the first one too, comes at least TELL ticks after its blink
    starts, and the turret blinks through them;
  * each volley is four shots, an eighth of a turn on from the last;
  * a shot costs SENTRY_COST on Normal whatever the hero's DEF, one half-heart
    on Easy; so does its touch once it has blinked.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy --with pillow python scripts/test_sentry_turret.py
"""
import re
import sys
from pathlib import Path

from test_stage_archetypes import generated_room
from test_stage_events import EN, PL, addr, put16
from test_trap_guardians import DEF, FULL, HP, IFRAMES, num
from test_trap_sentry import hero

ROOT = Path(__file__).resolve().parent.parent
TELL = int(re.search(r"#define TURRET_TELL (\d+)", (ROOT / "src/game/enemy_ai.c").read_text())[1])
ENEMY_SENTRY = 10
ROOM = (3, 0xCAFE1234, 5)
fails, report = [], []


def ok(cond, what):
    if not cond:
        fails.append(what)


def turret(pb, tx, ty):
    """One Sentry alone in the room, as enemy_spawn leaves it (cooldown 0)."""
    m = pb.memory
    donor = next((EN + i * 28 for i in range(32) if m[EN + i * 28] == 2 and m[EN + i * 28 + 1] & 1), None)
    assert donor is not None, "no enemy in the room to turn into a Sentry"
    for i in range(32):
        e = EN + i * 28
        if e != donor:
            for k in range(28):
                m[e + k] = 0
    put16(pb, donor + 3, tx)
    put16(pb, donor + 7, ty)
    m[donor + 1] &= ~0x08     # not EF_ROOM_BODY: its volley brings no company (#1766)
    m[donor + 14] = 200                              # health
    m[donor + 17] = ENEMY_SENTRY
    for k in range(18, 25):
        m[donor + k] = 0
    return donor


def shots(pb, x=None, y=None):
    """Enemy shots; with a place, only those that just left the turret there."""
    m = pb.memory
    return [e for e in (EN + i * 28 for i in range(32))
            if m[e] == 1 and m[e + 1] & 1 and not m[e + 1] & 0x10
            and (x is None or abs(m[e + 3] - x - 4) <= 4 and abs(m[e + 7] - y - 4) <= 4)]


def probe_kind(easy):
    def probe(pb, _tiles):
        m = pb.memory
        cam = m[addr("_room_camera_x")], m[addr("_room_camera_y")]
        tx, ty = cam[0] + 76, cam[1] + 60
        e = turret(pb, tx, ty)
        blink = 0
        told, dirs = [], []
        for _ in range(900):
            hero(pb, tx + 60, ty + 50)               # off every line for now
            m[IFRAMES] = 60
            for s in shots(pb):
                m[s + 1] = 0
            pb.tick()
            if blink or m[e + 24]:                   # ticks since its blink began
                blink += 1
            new = shots(pb, tx, ty)
            if new:
                told.append(blink)
                dirs.append(m[e + 22])
                ok(len(new) == 4, f"a volley of {len(new)}")
                blink = 0
            if len(told) == 4:
                break
        ok(len(told) == 4, f"only {len(told)} volleys in 900 frames")
        ok(all(t >= TELL - 2 for t in told), f"blinked {told} frames before its volleys, want {TELL}")
        ok(all((b - a) & 7 == 1 for a, b in zip(dirs, dirs[1:])), f"its cross does not turn: {dirs}")
        want = 1 if easy else num("SENTRY_COST")
        for armour in (0, 2, 6):
            for touch in (False, True):
                for s in shots(pb):
                    m[s + 1] = 0
                m[DEF] = armour                      # priced as its blink begins
                while m[e + 21]:
                    hero(pb, tx + 60, ty + 50)
                    m[IFRAMES] = 60
                    pb.tick()
                for s in shots(pb):
                    m[s + 1] = 0
                m[HP], m[IFRAMES] = FULL, 0
                eighth = 0
                for n in range(400):
                    if touch and m[e + 21]:          # ai_data[4]: it has blinked
                        hero_at = (tx + 4, ty + 4)
                    elif touch:
                        hero_at = (tx + 60, ty + 50)
                    else:
                        if m[e + 21]:                # its next line; it turns as it fires
                            eighth = m[e + 22] & 1
                        hero_at = (tx + 38, ty + 8 + (30 if eighth else 0))
                    hp = m[HP]
                    put16(pb, PL + 9, hero_at[0] - 8)
                    put16(pb, PL + 11, hero_at[1] - 12)
                    pb.tick()
                    if m[HP] < hp:
                        break
                ok(FULL - m[HP] == want, f"{'Easy' if easy else 'Normal'}, DEF {armour}: "
                   f"{'its touch' if touch else 'a shot'} cost {FULL - m[HP]}, want {want}")
        report.append(f"{'Easy' if easy else 'Normal'}: blinks {told} frames, a hit costs {want}")
    return probe


def main():
    for easy in (False, True):
        generated_room(ROOM[0], seed=ROOM[1], local_room=ROOM[2], probe=probe_kind(easy),
                       difficulty="easy" if easy else "normal")
    for line in report:
        print(" ", line)
    for f in fails:
        print("  FAIL", f)
    print(f"[sentry-turret] {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
