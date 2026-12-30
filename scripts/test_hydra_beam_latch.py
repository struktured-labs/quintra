#!/usr/bin/env python3
"""A Wolfkin beam the coil catches never locks the next stab out (#2006).

Lane 1 saw the Blood Hydra's heads take longer to kill whenever the camp
ring's marks were drawn (#1996). Only Wolfkin slowed. The cause was the
swing's sword latch, not lag. At full HP every swing also fires a beam that
lives 36 ticks, longer than the 12-22 tick swing cooldown. The coil caught
that beam after the next swing had cleared the latch, and wrote the Hydra
into the new swing's latch. If the beam's slot came before the new stab's,
the stab found the Hydra latched and cut no head for its whole life. The
ring's marks hold the low slots, which put the stab behind the old beam:
6 of 56 swings missed an open head, and the kill took 1970 frames against
1690 without the ring.

The test stands a full-HP Wolfkin under the middle head, holds the boss
still and every head open (scripts/measure_boss_hits.py, keep_open), lets
the ring run, and swings until the Hydra dies. It checks that:
  - every swing cuts the open head;
  - at least one stab spawned in slots after a live beam, so the order
    that caused the miss happened in the run.
"""
import sys

import measure_boss_hits as M
from quintra_harkstone import keep_open
from test_boss_identity import PL, addr, authored_fight, put16

STAGE = M.HYDRA_STAGE
FIRE_COOLDOWN = PL + 22             # player_t.fire_cooldown
AUX = 23                            # entity_t.ai_data[6]
SWORD_BEAM = 0xEE                   # PROJ_AUX_SWORD_BEAM
EN = addr("_entities")
STAB_SLOT, STAB_N = addr("_wolfkin_stab_slot"), addr("_wolfkin_stab_n")
LOB, BAR = addr("_miniboss_lob_t"), addr("_hb_force")
HEAD = addr("_reach_queue") + M.SCRATCH_OFFSET + 4     # middle head: x, y
FRAMES = 4000


def live_beams(m):
    return [s for s in range(32) if m[EN + s * 28] == 1
            and m[EN + s * 28 + 1] & 0x11 == 0x11 and m[EN + s * 28 + AUX] == SWORD_BEAM]


def main():
    pb, boss = M.enter(STAGE, 0)
    keep_open(pb, STAGE)
    for _ in range(300):
        if pb.memory[boss + 23]:
            break
        pb.tick()
    authored_fight(pb, boss, STAGE)
    m = pb.memory
    bx = m[boss + 3] | m[boss + 4] << 8
    by = m[boss + 7] | m[boss + 8] << 8
    pb.button_press('up')
    last_hp, prev_cd = m[boss + 14], m[FIRE_COOLDOWN]
    swings, behind_beam, killed, beams = [], 0, False, []
    for frame in range(FRAMES):
        m[BAR] = 0xFF               # no guard refusal: every cut lands
        m[boss + 5] = 200           # the transition freeze holds it still
        put16(pb, boss + 3, bx)
        put16(pb, boss + 7, by)
        put16(pb, PL + 9, m[HEAD])
        put16(pb, PL + 11, m[HEAD + 1] + 24)
        m[PL + 13] = 2              # facing up
        m[PL + 15] = 200            # i-frames
        m[PL + 2] = m[PL + 1]       # full HP: every swing fires a beam
        if frame % 6 == 0:
            pb.button_press('a')
        elif frame % 6 == 3:
            pb.button_release('a')
        beams = live_beams(m)
        pb.tick()
        cd = m[FIRE_COOLDOWN]
        if cd > prev_cd:
            stab = [m[STAB_SLOT + k] for k in range(m[STAB_N])]
            older = [s for s in beams if stab and s < min(stab)]
            behind_beam += bool(older)
            swings.append(dict(frame=frame, stab=stab, older_beams=older, hits=0))
        prev_cd = cd
        alive = m[boss] == 2 and m[boss + 1] & 1
        hp = m[boss + 14] if alive else 0
        if hp < last_hp and swings:
            swings[-1]["hits"] += 1
        last_hp = hp
        if not alive or hp == 0:
            killed = True
            break
    pb.stop(save=False)
    missed = [s for s in swings if not s["hits"]]
    print(f"[hydra-beam-latch] {len(swings)} swings, {len(missed)} missed, "
          f"{behind_beam} behind a live beam, killed={killed} at frame {frame}", flush=True)
    assert killed, ("the Hydra outlived the window", frame)
    assert behind_beam, "no stab spawned behind a live beam: the case never happened"
    assert not missed, ("swings cut no open head", missed[:4])
    print("[hydra-beam-latch] PASS", flush=True)


if __name__ == "__main__":
    sys.exit(main())
