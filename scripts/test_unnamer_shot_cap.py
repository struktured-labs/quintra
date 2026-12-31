#!/usr/bin/env python3
"""Live-ROM contract (#1910): every shot The Unnamer fires gets a sprite.

Of the hardware's 40 OBJ the hero takes 4, the boss bar 4 and his 4x4 body 16,
none of its cells blank. That leaves 16 for his shots, sparks and Void Halos.
Under the usual cap of 18 live hostile shots, after the Refusal's ring broke
in Act III, 6.3% of his shot-frames had no OBJ at all: bullets a hero could
be hit by and never see. In his fight the kit stops at KIT_CAP_UNNAMER (14).

Asked here, Normal, Act III, from the moment the ring breaks, 700 frames:
  * the cap is his (kit_cap_room 14) and no more than 14 hostile shots fly;
  * under 3% of his shot-frames are undrawn (test_boss_shot_visibility's
    LIMIT, which now counts these frames for every act);
and in another boss's room the cap is the usual one (kit_cap_room 0).
"""
import collections

from test_boss_identity import PL, addr, enter_boss
from test_boss_shot_visibility import EN, LIMIT, RF_DONE, RF_STATE, SETTLE, count

CAP_ROOM = addr("_kit_cap_room")
CAP = 14
FRAMES = 700


def main():
    fails = []
    pb, core = enter_boss(8, keep_open=True, clock=181)
    m = pb.memory

    def tick(hp=0):
        m[PL + 15] = 255
        m[PL + 2] = m[PL + 1]
        if hp:
            m[core + 14] = hp
        pb.tick()

    for _ in range(60):
        tick()
    full = m[core + 23] or m[core + 14]
    hp = max(1, full // 2 - 2)                     # Act III
    for _ in range(SETTLE):
        tick(hp)
    m[RF_STATE] = RF_DONE
    tally, most, cap = collections.Counter(), 0, m[CAP_ROOM]
    for _ in range(FRAMES):
        tick(hp)
        count(pb, tally)
        live = sum(1 for i in range(32) if m[EN + i * 28] == 1
                   and m[EN + i * 28 + 1] & 1 and not m[EN + i * 28 + 1] & 0x10)
        most = max(most, live)
    pb.stop(save=False)
    share = 100 * tally["undrawn"] / max(1, tally["shots"])
    print(f"  The Unnamer, Act III after the ring: cap {cap},"
          f" most live hostile shots {most}, undrawn {share:.1f}% of {tally['shots']}")
    if cap != CAP:
        fails.append(f"kit_cap_room {cap} in his fight (want {CAP})")
    if most > CAP:
        fails.append(f"{most} hostile shots at once (cap {CAP})")
    if tally["shots"] < 300:
        fails.append(f"only {tally['shots']} shot-frames")
    if share > LIMIT:
        fails.append(f"{share:.1f}% of his shot-frames undrawn (max {LIMIT})")

    pb, core = enter_boss(1, keep_open=True)
    for _ in range(240):
        pb.memory[PL + 15] = 255
        pb.tick()
    other = pb.memory[CAP_ROOM]
    pb.stop(save=False)
    if other:
        fails.append(f"the Briar Crown's room kept kit_cap_room {other}")
    for f in fails:
        print("  FAIL", f)
    print(f"[unnamer-shot-cap] {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
