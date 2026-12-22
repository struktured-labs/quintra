#!/usr/bin/env python3
"""ROM contract (#1545): the post-win descent's Colossus damage-dealt share.

Silhouettes whose HP ceiling (a u8) fell in about a minute could not last the
descent's 2-5 minute fights on HP alone. A hero hit on a descent Colossus
(bosses_beaten >= 9, not Boss Rush, not Hexa Dragmar) now costs it only
content's descent_dealt_pct of the hit (stage_boss_descent_dealt_pct, per
silhouette = bosses_beaten % 9), with the remainder carried in
descent_dealt_carry (combat_shot_hit.c).

Measured, not read: one hero shot (a Convergence-flagged volley shot, which
the Colossus guard credit never meters) lands on the Colossus with the share
off (FIGHT_SOAK_OFF in descent_dealt_carry) for the raw loss T, then the
same shot with an empty carry: pct = (100 * loss + carry) / T. Both control
shots must agree. The Frost Wyrm (silhouette 3) is held with its head open
and shot there, as test_frost_wyrm.py does. Descent Colossi 4-9 of the first lap are checked, and
lap 2's fourth (beaten 21), and Boss Rush (exempt: 100). Harkstone, Briar
and Cinder Rex (silhouettes 0-2) refuse a planted shot behind their own
armour, acts and head window; their 100 is pinned by content's registry
test. Campaign Colossi never
reach the share: stages 4-8 are checked at 100.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_boss_identity import EN, PL, addr, enter_boss  # noqa: E402
from test_frost_wyrm import WM, WY, freeze  # noqa: E402

DESCENT_STAGE = 9
VOID_LORD_STAGE = 8                    # its arena (room 220) hosts the descent
# content/src/stages.rs descent_dealt_pct, per silhouette (bosses_beaten % 9)
DESCENT_DEALT_PCT = (100, 100, 100, 67, 33, 33, 25, 22, 100)
CARRY = addr("_descent_dealt_carry")
OFF = 0xFF
RUSH_STATE, RUSH_LIVE = addr("_rush_state"), 1
# rush_escalate.h: [0] ward slot, [1] rallies done (both bits).
RUSH_ESC = addr("_rush_esc_state")
CONVERGENCE = 0x01                     # PROJ_FLAG_CONVERGENCE (ai_data[3])
SHOT_DAMAGE = 3                        # under every giant's per-hit cap
WYRM_SKIN = 3                          # frost_wyrm.h: the BG-tile Colossus
BOG_SKIN = 4                           # bogheart.h: the stage-5 heart (#1575)
BOG_MODE, BOG_OPEN, BOG_T = addr("_bog_mode"), addr("_bog_open"), addr("_bog_t")
BM_SLACK = 2                           # bogheart.h: the valve hangs open
from quintra_harkstone import HH_AIM, HH_DEAD, HYDRA_HEADS, HYDRA_TELL  # noqa: E402


def plant_shot(mem, x, y):
    for i in range(31, -1, -1):        # from slot 31 down (#pyboy mid-frame)
        base = EN + i * 28
        if mem[base + 1] & 1:
            continue
        for off in range(28):
            mem[base + off] = 0
        mem[base] = 1                   # ENT_PROJECTILE
        mem[base + 1] = 0x13            # active | on screen | player-owned
        mem[base + 3], mem[base + 4] = x & 0xFF, (x >> 8) & 0xFF
        mem[base + 7], mem[base + 8] = y & 0xFF, (y >> 8) & 0xFF
        mem[base + 14] = 1
        mem[base + 16] = 30
        mem[base + 17 + 3] = CONVERGENCE
        mem[base + 25] = 0xFF
        mem[base + 26] = SHOT_DAMAGE
        return base
    raise AssertionError("no free entity slot for the shot")


# Where to plant the shot, relative to the anchor: inside the large-boss box.
# Some silhouettes stand in the top wall rows, where a shot planted at the
# anchor dies on the wall; the first offset an uncut shot lands from is used.
OFFSETS = ((8, 8), (16, 40), (8, 32), (16, 24))
offset = [OFFSETS[0]]


def hold_wyrm_open(pb, boss):
    """The Frost Wyrm takes hits only on its open head (#1505), and Bogheart
    only on its open valve (#1575): hold them there. In the Rush arm, both
    rallies (#1130) count as done: the probe HP is under the first rally's
    line, and a rally's ward refuses every shot."""
    if pb.memory[RUSH_STATE] == RUSH_LIVE:
        pb.memory[RUSH_ESC], pb.memory[RUSH_ESC + 1] = 0, 3
    if pb.memory[boss + 19] == BOG_SKIN:
        pb.memory[BOG_MODE], pb.memory[BOG_T], pb.memory[BOG_OPEN] = BM_SLACK, 2, 60
        return
    if pb.memory[boss + 19] == 7 and HYDRA_HEADS is not None:
        # #1659: the Hydra's idle heads are shut; hold each living head at
        # its tell's first frame (open, still, never lunging).
        for k in range(3):
            h = HYDRA_HEADS + k * 4
            if pb.memory[h + 2] != HH_DEAD:
                pb.memory[h + 2], pb.memory[h + 3] = HH_AIM, HYDRA_TELL
        return
    if pb.memory[boss + 19] != WYRM_SKIN:
        return
    freeze(pb, WM["WM_STUCK"])
    pb.memory[WY["open"]] = 60


def anchor(mem, boss):
    """Where the shot is planted from: the wyrm's head, else the boss anchor."""
    if mem[boss + 19] == WYRM_SKIN:     # body px 24..56 x 24..48 is the head
        return mem[WY["tx"]] * 8 + 24, mem[WY["ty"]] * 8 + 16
    return (mem[boss + 3] | (mem[boss + 4] << 8),
            mem[boss + 7] | (mem[boss + 8] << 8))


DUSK_SKIN = 5                          # duskharrow.h


def probe_hp(mem, boss):
    """The HP a shot is measured from. Campaign Duskharrow (#1582) is a
    255-HP four-act fight: 150 is its Act II, whose act change adds phase HP
    and whose Soul Link turns hero shots back. Stay in Act I there."""
    if mem[boss + 19] == DUSK_SKIN and mem[boss + 23] == 255:
        return 240
    # The campaign Blood Hydra (#1659) is the same shape: 255 HP, phase HP
    # at each act. Stay in Act I there too.
    if mem[boss + 19] == 7 and mem[boss + 23] == 255:
        return 240
    return 150


def hit_once(pb, boss, carry):
    """Land one hero shot on the Colossus; return (HP lost, carry after)."""
    mem = pb.memory
    hp = probe_hp(mem, boss)
    mem[PL + 2] = mem[PL + 1]           # full HP: no last-stand bonus
    mem[boss + 14] = hp
    mem[CARRY] = carry
    hold_wyrm_open(pb, boss)
    bx, by = anchor(mem, boss)
    shot = plant_shot(mem, bx + offset[0][0], by + offset[0][1])
    for _ in range(4):
        hold_wyrm_open(pb, boss)
        pb.tick()
        if not (mem[shot + 1] & 1) or mem[boss + 14] != hp:
            break
    lost, after = hp - mem[boss + 14], mem[CARRY]
    for _ in range(30):                 # let the flash and any guard settle
        hold_wyrm_open(pb, boss)
        pb.tick()
    mem[boss + 14] = hp
    return lost, after


def find_offset(pb, boss):
    for off in OFFSETS:
        offset[0] = off
        if hit_once(pb, boss, OFF)[0]:
            return
    raise AssertionError("no planted shot landed on the Colossus")


def measure(pb, boss):
    find_offset(pb, boss)
    for _ in range(6):
        raw, _ = hit_once(pb, boss, OFF)
        lost, carry = hit_once(pb, boss, 0)
        again, _ = hit_once(pb, boss, OFF)
        if raw == again and raw > 0:
            return raw, lost, carry
    raise AssertionError(f"raw loss kept changing or was 0 ({raw} then {again})")


def share(pb, boss):
    raw, lost, carry = measure(pb, boss)
    return raw, (100 * lost + carry) / raw


def main():
    bad = []
    cases = [(DESCENT_STAGE + d, DESCENT_DEALT_PCT[(DESCENT_STAGE + d) % 9], f"descent {d}")
             for d in list(range(3, 9)) + [12]]
    cases += [(s, 100, f"campaign stage {s + 1}") for s in (3, 4, 5, 6, 7)]
    for beaten, want, label in cases:
        stage = VOID_LORD_STAGE if beaten >= DESCENT_STAGE else beaten
        pb, boss = enter_boss(stage, keep_open=True,
                              beaten=beaten if beaten >= DESCENT_STAGE else None)
        try:
            raw, pct = share(pb, boss)
            ok = pct == want
            print(f"[descent-dealt] {label} raw {raw}: {pct:g}% (want {want}%) "
                  f"{'ok' if ok else 'FAIL'}")
            if not ok:
                bad.append(f"{label} {pct:g}% != {want}%")
            if beaten in (DESCENT_STAGE + 3, DESCENT_STAGE + 5):
                pb.memory[RUSH_STATE] = RUSH_LIVE
                raw, pct = share(pb, boss)
                pb.memory[RUSH_STATE] = 0
                ok = pct == 100
                print(f"[descent-dealt] {label} Rush raw {raw}: {pct:g}% (want 100%) "
                      f"{'ok' if ok else 'FAIL'}")
                if not ok:
                    bad.append(f"{label} Rush {pct:g}% != 100%")
        finally:
            pb.stop(save=False)
    if bad:
        print(f"[descent-dealt] FAIL {bad}")
        return 1
    print("[descent-dealt] PASS descent damage-dealt share, silhouettes 3-8 and lap 2; "
          "Boss Rush and campaign Colossi untouched")
    return 0


if __name__ == "__main__":
    sys.exit(main())
