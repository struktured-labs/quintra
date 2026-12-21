#!/usr/bin/env python3
"""Max-Will levels, Phase 1: Picsean's Tide Vortex grows with mastery XP.

Spec: docs/superpowers/specs/2026-11-21-max-will-levels.md (§3.3-§3.8, §4).

Checks on the live ROM:
- a new run starts at L1 with 0 XP;
- an L1 vortex is the small art: at most 48 px, 24 ticks, at most 4 cels,
  no shot wash, a far body untouched, and a 180-frame recast lock;
- L1 damage is about 30% of L4's on the same body;
- a cap-level cast pays +2 XP and a kill +1, and 80 XP crosses to L2 with
  the leftover kept;
- at L4 XP stays 0;
- Picsean's first Will pip charges faster at L1 (spend 16 vs 40), while
  another hero keeps the full-art clock at any level;
- Continue keeps the level and XP, an older 49-byte player save resumes
  at L1 / 0, and an out-of-range level is clamped to L4.
"""
import io

from pyboy import PyBoy

from quintra_vignettes import reach_title
from test_will_max import (
    MAXWILL_OFFSET, MAXWILL_XP_OFFSET, ROM, SCREEN, press, put16,
)
from test_picsean_tide_vortex import (
    COUNT, PLAYER, RADIUS, TICKS, WILL_OFFSET, LEVEL_OFFSET, addr, arm,
    OAM, boot, check, fire_max, make_crawler, make_shot,
)

LEVEL = PLAYER + MAXWILL_OFFSET
XP = PLAYER + MAXWILL_XP_OFFSET
FRAME = addr("_loop_frame_counter")
READY_AT = addr("_picsean_vortex_ready_at")
FRACTION = addr("_will_charge_fraction")
SUSPEND_BANK = 0
HDR_SIZE = 5
SRAM_BANKS = 4


def get16(pb, address):
    return pb.memory[address] | (pb.memory[address + 1] << 8)


def set_level(pb, level, xp=0):
    pb.memory[LEVEL] = level
    put16(pb, XP, xp)


def arm_cels(pb):
    """Arm cels drawn in the vortex OAM window (tiles 200-202). The eye
    tile (203) also marks hit impacts, so it is not an arm cel."""
    return [k for k in range(24, 36)
            if pb.memory[OAM + k * 4] and 200 <= pb.memory[OAM + k * 4 + 2] <= 202]


def run_vortex(pb):
    """Tick until the vortex ends; return (max radius, max cels, ticks)."""
    max_r, max_cels, ticks = 0, 0, 0
    for _ in range(200):
        if not pb.memory[TICKS]:
            break
        max_r = max(max_r, pb.memory[RADIUS])
        max_cels = max(max_cels, len(arm_cels(pb)))
        pb.tick()
        ticks += 1
    return max_r, max_cels, ticks


def near_damage(level):
    """HP a near body loses to one vortex at the given level."""
    pb = boot(3, maxwill=level)
    try:
        arm(pb)
        body = make_crawler(pb, 10, 76, 44)
        pb.memory[COUNT] = 1
        hp0 = pb.memory[body + 14]
        fire_max(pb)
        run_vortex(pb)
        return hp0 - pb.memory[body + 14]
    finally:
        pb.stop(save=False)


def new_run():
    pb = boot(3, maxwill=None)
    try:
        check("new run starts at L1 with 0 XP",
              pb.memory[LEVEL] == 1 and get16(pb, XP) == 0,
              f"level={pb.memory[LEVEL]} xp={get16(pb, XP)}")
    finally:
        pb.stop(save=False)


def l1_vortex():
    pb = boot(3, maxwill=1)
    try:
        arm(pb)
        set_level(pb, 1, 77)
        near = make_crawler(pb, 10, 76, 44)
        far = make_crawler(pb, 11, 140, 116)
        weak = make_crawler(pb, 12, 60, 64, hp=1)
        # fire_max aims east. Only the normal shot can reach this target
        # beyond the L1 radius. Keep vortex-only targets out of its lane.
        lane = make_crawler(pb, 13, 144, 64)
        lane_hp = pb.memory[lane + 14]
        shot = make_shot(pb, 22, 100, 70)
        pb.memory[COUNT] = 4
        far_hp, near_hp = pb.memory[far + 14], pb.memory[near + 14]
        fire_max(pb)
        lock = (get16(pb, READY_AT) - get16(pb, FRAME)) & 0xFFFF
        start_ticks = pb.memory[TICKS]
        max_r, max_cels, _ = run_vortex(pb)
        check("L1 lives 24 ticks", 20 <= start_ticks <= 24,
              f"ticks={start_ticks}")
        check("L1 reach is capped at 48 px", 0 < max_r <= 48, f"r={max_r}")
        check("L1 draws at most 4 cels", 0 < max_cels <= 4,
              f"cels={max_cels}")
        check("L1 recast lock is ~180 frames", 160 <= lock <= 180,
              f"lock={lock}")
        check("L1 hits a near body", pb.memory[near + 14] < near_hp)
        check("L1 leaves a far corner body alone",
              pb.memory[far + 14] == far_hp)
        check("L1 does not wash hostile shots",
              pb.memory[shot] == 1 and pb.memory[shot + 1] & 0x01)
        pb.tick(20)
        check("L1 aimed shot reaches beyond the vortex",
              pb.memory[lane + 14] < lane_hp and pb.memory[far + 14] == far_hp)
        # 77 + 2 (cap-level cast) + 1 (the weak body's kill) = 80 -> L2.
        check("cast +2 and kill +1 cross 80 XP to L2 with 0 left",
              not pb.memory[weak + 1] & 0x02
              and pb.memory[LEVEL] == 2 and get16(pb, XP) == 0,
              f"level={pb.memory[LEVEL]} xp={get16(pb, XP)}")
    finally:
        pb.stop(save=False)


def damage_ratio():
    l1, l4 = near_damage(1), near_damage(4)
    check("L1 damage is about 30% of L4",
          l4 > 0 and 0.18 <= l1 / l4 <= 0.45, f"l1={l1} l4={l4}")


def l4_caps_xp():
    pb = boot(3, maxwill=4)
    try:
        arm(pb)
        make_crawler(pb, 10, 96, 64, hp=1)
        pb.memory[COUNT] = 1
        fire_max(pb)
        run_vortex(pb)
        check("L4 earns no further XP",
              pb.memory[LEVEL] == 4 and get16(pb, XP) == 0,
              f"level={pb.memory[LEVEL]} xp={get16(pb, XP)}")
    finally:
        pb.stop(save=False)


def charge_gain(class_id, level, frames=40):
    pb = boot(class_id, maxwill=level)
    try:
        arm(pb)
        pb.memory[COUNT] = 0
        pb.memory[PLAYER + WILL_OFFSET] = 0
        pb.memory[PLAYER + LEVEL_OFFSET] = 0
        pb.memory[FRACTION] = 0
        # The pokes above can race a write the frame still owes (PyBoy stops
        # mid-frame): on one build the first frame after them banked 16 extra
        # charge at L1 (64 vs 48-49 from any later start). Measure the gain
        # from a fresh read one frame on instead of from the poked zero.
        pb.tick(1)
        start = pb.memory[PLAYER + WILL_OFFSET]
        pb.tick(frames)
        return pb.memory[PLAYER + WILL_OFFSET] - start
    finally:
        pb.stop(save=False)


def charge_clock():
    l1, l4 = charge_gain(3, 1), charge_gain(3, 4)
    check("Picsean L1 charges ~2.5x faster than L4",
          l4 > 0 and 2.0 <= l1 / l4 <= 3.0, f"l1={l1} l4={l4}")
    w1, w4 = charge_gain(0, 1), charge_gain(0, 4)
    check("Wolfkin keeps the full-art clock at L1", w1 == w4,
          f"l1={w1} l4={w4}")


def dump_sram(pb):
    return b"".join(bytes(pb.memory[bank, 0xA000 + i] for i in range(0x2000))
                    for bank in range(SRAM_BANKS))


def forge(sram, level, xp, pl_size=None):
    """Rewrite the suspend in bank 0: set the cap fields, optionally cut
    the player record to an older pl_size, and refresh the checksum."""
    s = bytearray(sram)
    rs, pl = s[3], s[4]
    payload = bytearray(s[HDR_SIZE:HDR_SIZE + rs + pl])
    payload[rs + MAXWILL_OFFSET] = level
    payload[rs + MAXWILL_XP_OFFSET] = xp & 0xFF
    payload[rs + MAXWILL_XP_OFFSET + 1] = xp >> 8
    if pl_size is not None:
        payload = payload[:rs + pl_size]
        s[4] = pl_size
    s[HDR_SIZE:HDR_SIZE + len(payload)] = payload
    s[HDR_SIZE + len(payload)] = sum(payload) & 0xFF
    return bytes(s)


def continue_run(sram):
    pb = PyBoy(str(ROM), window="null", cgb=True, ram_file=io.BytesIO(sram))
    reach_title(pb, ROM)
    press(pb, "a")
    for _ in range(600):
        if pb.memory[SCREEN] == 5:
            break
        pb.tick()
    assert pb.memory[SCREEN] == 5, "CONTINUE did not resume the run"
    level, xp = pb.memory[LEVEL], get16(pb, XP)
    pb.stop(save=False)
    return level, xp


def continue_compat():
    pb = boot(3, maxwill=None)
    try:
        pb.tick(30)
        sram = dump_sram(pb)
    finally:
        pb.stop(save=False)
    assert sram[:2] == b"QS", "no suspend save after the first room"
    assert sram[4] == 53, f"player record is {sram[4]} bytes, expected 53"
    got = continue_run(forge(sram, 3, 100))
    check("Continue keeps L3 / 100 XP", got == (3, 100), f"got={got}")
    got = continue_run(forge(sram, 3, 100, pl_size=49))
    check("a 49-byte (pre-max-Will) save resumes at L1 / 0", got == (1, 0),
          f"got={got}")
    got = continue_run(forge(sram, 9, 50))
    check("an out-of-range level is clamped to L4 with 0 XP", got == (4, 0),
          f"got={got}")


def main():
    new_run()
    l1_vortex()
    damage_ratio()
    l4_caps_xp()
    charge_clock()
    continue_compat()
    print("[will-max-levels] PASS Picsean L1-L4 mastery: XP, vortex scale, "
          "charge clock and Continue")


if __name__ == "__main__":
    main()
