#!/usr/bin/env python3
"""ROM contract (#661, #202 / #786, #943, #951): Normal's Colossus relief, stages 1-9.

Two nine-slot tables trim the Normal Colossus fights:
  * normal_colossus_hp_pct (procgen.c) keeps a share of the authored HP;
  * colossus_hit_pct (fight_relief.c) keeps a share of every raw hit, with
    the remainder carried in colossus_soak_carry.

test_boss_identity.py pins the HP of stages 1-3 and Frost (stage 4). This
pins Bogheart (stage 5, #1575: its authored 255, as the Mire Heart's 114
cut went with it) and Duskharrow (stage 6, 255; #1582),
and the hit share of stages 1-6: 19 (#1657 Harkstone; #1445 17, was 50), 27 (#951; was 50),
50 (#1480, the Kiln King; was 25 for Cinder Rex, #661) and 32 (the Frost
Wyrm; #1505 had 15, before it opened after every bite), 40
(#1575 Bogheart, as the Mire Heart's #1354), 42 (#786; stage 6 was 50 until #1079),
the Sun Golem's 68 (stage 7, #943 took it to 80, #1080 to 68), and stage 8's
100 with its own rows on Normal (#1823).

On stage 3 (#1480) Sauran takes 150% of the share (75), Corvin his usual
3/4 (37) and Vespine 75% of hers (27). Per hero on stage 2 (player.class_id poked before the
shots): Corvin and
Vespine keep 3/4 of the share (#815, #936), and on stage 2 only Corvin keeps
67% and Picsean 60% of that (#957): 27, 27, 13, 16, 20. On stage 4 Picsean
keeps 85% of the share (#1030; #1505 had 60). On stage 5
(#1575) Bogheart: Sauran pays 140% of the share, Corvin 115% of his, and
Wolfkin and Vespine keep 60%; Picsean takes it plain (the Mire Heart's
Picsean cut, #1049, went with it): 24, 56, 34, 40, 18, on Easy and in Boss
Rush; Normal's Bogheart has its own rows (#1823): 22, 43, 34, 60, 15. On stage 6 Vespine keeps 80%
of her 3/4 share (#1079): 42, 42, 31, 42, 24. On stage 7 Corvin keeps 85% of
his 3/4 share and Picsean 70% (#1080): 68, 68, 43, 47, 51, on Easy and in Boss
Rush; Normal has 120 (#1369) and its own rows (#1823): 72, 180, 76, 120, 90. #1095: Corvin
keeps 80% of his stage-1 3/4 share and #1445 Sauran pays 130% of the
stage-1 share, Wolfkin 70% (13, 24, 11, 19, 14); on stage 4 Corvin
keeps 45% (#1904; 62 before, 70 in #1505), Vespine 60% (#1823) and Wolfkin 80% (#1904): (25, 32, 10, 27, 14). #1260: at the Void Lord (stage 9) Sauran
joins Corvin and Vespine in the 3/4 share (100, 75, 75, 100, 75; #1253 left
it the stage-9 outlier, 3 of 8 Normal deaths). Easy takes those same
per-hero shares of its half-heart.

Easy (#1038): run_state.difficulty poked to Easy, the same shot is capped
at one half-heart and then takes the same share, so an Easy hit never costs
more than the Normal one. It used to skip the share (100%), which made
Easy's Verdant Colossus deadlier than Normal's for Corvin and Picsean.

The hit share is measured, not read: one hostile shot lands with the cut
off (FIGHT_SOAK_OFF) for the raw loss T, then the same shot with an empty
carry. The cut keeps floor(T * pct / 100) and carries the rest, so
pct = (100 * loss + carry) / T exactly.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_boss_identity import EN, PL, addr, enter_boss  # noqa: E402

CARRY = addr("_colossus_soak_carry")
SOAK_OFF = 0xFF
SHOT_DAMAGE = 8
# #1369: at 120% an 8-damage shot (7 raw) costs an 8-HP hero all of it,
# and the measurement dies on GAMEOVER. A smaller shot still reads the
# share exactly through the carry.
STAGE_SHOT_DAMAGE = {6: 4, 7: 4}     # 7: at Wolfkin's 115% the usual shot kills
# #1582: Duskharrow (stage 6) is 255 on Normal (DK_HP, duskharrow.h), the
# u8 cap, with 80 phase HP an act on top; it was 102. #1575: Bogheart
# (stage 5) keeps its authored 255, and the Mire Heart's Normal Picsean cut
# (MIRE_PCT, #1049) went with it.
HP_PCT = {4: 255, 5: 255, 6: 230, 8: 200}      # stage index -> Normal HP (#1369: 7; #1575: 5; #1872: 9)
CLASS_PCT = {0: (13, 24, 11, 19, 14),            # Wolfkin 70%; #1657: 19 (was 17); #1095: Corvin 80% of 14; #1445 Sauran 130%
             1: (27, 27, 13, 16, 20),            # stage index -> per class_id
             2: (50, 75, 37, 50, 27),            # #1480: the Kiln King 50; Sauran 150%, Vespine 75% of 37
             3: (25, 32, 10, 27, 14),            # Wyrm 32 (#1505: 15); #1904: Wolfkin 80%, Corvin 45%; Picsean 85%; #1823: Vespine 60% of 24
             4: (26, 52, 26, 52, 18),            # Bogheart 40; #1905: Normal's own rows
             5: (42, 42, 31, 42, 24),             # #1079: Vespine 80% of 31
             6: (72, 180, 76, 120, 90),           # #1369: 120; #1823: Wolfkin 60%, Sauran 150%, Corvin 85% of 3/4
             7: (40, 50, 24, 34, 26),             # #1909: Normal's own; Corvin and Vespine of their 3/4
             8: (53, 62, 39, 53, 33)}             # #1872: 53; Sauran 160% (#1910) and Vespine 85% of their 3/4
EASY_CLASS_PCT = {0: {0: 13, 1: 24, 2: 11},             # #1095/#1445/#1657: Easy takes the same share
                  2: {1: 75, 4: 27},              # #1480
                  3: {0: 25, 2: 10, 3: 27, 4: 14},
                  4: {0: 24, 1: 56, 2: 34, 3: 40, 4: 18},  # #1575
                  5: {4: 24},                     # #1079/#1080: Easy takes the same share
                  6: {2: 43, 3: 47},
                  7: {2: 75, 3: 100, 4: 75},      # #1823: the Normal rows stay on Normal
                  8: {1: 75}}                     # #1260
# #1369: Easy (and Boss Rush) keep the stage-7 Sun Golem's old 68 family;
# #1823: Bogheart's old shares and the plain share at the Blood Hydra; #1872:
# and The Unnamer's whole hit, with #1260's 3/4 for Sauran.
OLD_CLASS_PCT = {4: (24, 56, 34, 40, 18), 6: (68, 68, 43, 47, 51), 7: (100, 100, 75, 100, 75),
                 8: (100, 75, 75, 100, 75)}
RUSH_CLASS_PCT = {8: (70, 52, 52, 70, 52)}       # #1910: The Unnamer's own in the rush
EASY_HP = {5: 142, 6: 133, 8: 99}               # Easy campaign: 102, 92 and 66 x 1.4, 1.45, 1.5 (colossus_spawn_hp)
RUSH_STATE, RUSH_LIVE = addr("_rush_state"), 1
RUN_STATE = addr("_run_state")
RS_BOSSES, RS_DIFFICULTY, EASY = 11, 26, 1         # run_state_t offsets
# Measured with the entering hero (Wolfkin); on stage 5 (#1575) Wolfkin
# keeps 60% of Bogheart's 40, and on stage 1 70% of Harkstone's 19.
HIT_PCT = {0: 13, 1: 27, 2: 50, 3: 25, 4: 26, 5: 42, 6: 72, 7: 40, 8: 53}
# #1997/#2011: on Normal, BOSS_SHOT_HURT (boss_pace.h, in quarters) scales each
# fight's share after the heroes' own cuts, as fight_relief.c does
# (v * hurt >> 2). The pins above are the shares at 4; Easy is never scaled.
SHOT_HURT = [int(v) for v in re.search(
    r"#define BOSS_SHOT_HURT \{([^}]*)\}",
    (Path(__file__).resolve().parent.parent / "src/game/boss_pace.h")
    .read_text()).group(1).split(",")]


def normal(stage, pct):
    return (pct * SHOT_HURT[stage]) >> 2


def put_fix8(pb, address, pixels):
    raw = pixels << 8
    for i in range(4):
        pb.memory[address + i] = (raw >> (i * 8)) & 0xFF


def clear_other_shots(mem, keep):
    """Remove every hostile projectile but ours, so only our shot can land.
    Briar Crown's snakelets (#1726, sprite 79) go too: they never stop coming."""
    for i in range(32):
        e = EN + i * 28
        if e != keep and mem[e] == 1 and mem[e + 1] & 1 and not mem[e + 1] & 0x10:
            mem[e + 1] = 0
        if mem[e] == 2 and mem[e + 1] & 1 and mem[e + 12] == 79 and mem[e + 17] == 9:
            mem[e] = mem[e + 1] = 0


def hit_once(pb, carry):
    """Land one hostile shot on the hero; return (hp lost, carry after), or
    None when something else hit first (our shot still flying).

    The Colossus keeps fighting meanwhile, and one of its own shots could
    land first (#1055: a 2-damage boss shot read as Picsean's stage-2
    share), so other hostile shots are cleared while ours flies."""
    mem = pb.memory
    hp = mem[PL + 1]
    mem[PL + 2] = hp
    mem[PL + 15] = 0
    mem[CARRY] = carry
    px = mem[PL + 9] | (mem[PL + 10] << 8)
    py = mem[PL + 11] | (mem[PL + 12] << 8)
    # From the last slot down: the boss fills the first free ones, and a shot
    # of its own could take ours over on the same frame.
    shot = next(EN + i * 28 for i in range(31, -1, -1) if not (mem[EN + i * 28 + 1] & 1))
    for i in range(28):
        mem[shot + i] = 0
    mem[shot] = 1                  # ENT_PROJECTILE, hostile (no 0x10 flag)
    mem[shot + 1] = 3
    put_fix8(pb, shot + 2, px + 5)
    put_fix8(pb, shot + 6, py + 9)
    mem[shot + 14] = 1
    mem[shot + 16] = 20
    mem[shot + 25] = 0x77
    mem[shot + 26] = STAGE_SHOT_DAMAGE.get(mem[RUN_STATE + RS_BOSSES], SHOT_DAMAGE)
    for _ in range(30):
        clear_other_shots(mem, shot)
        pb.tick()
        if mem[PL + 15]:
            break
    assert mem[PL + 15], "the hostile shot never reached the hero"
    # #1588: the Colossus's body can touch the hero in the same frame. On the
    # descent's Sun Golem it hit Sauran for a halved 3, which read as a 7.7%
    # share. If our shot is still live, the hit was not ours.
    ours = not (mem[shot] == 1 and mem[shot + 1] & 1 and mem[shot + 25] == 0x77)
    lost, after = hp - mem[PL + 2], mem[CARRY]
    # Let the i-frames run out before the next shot.
    for _ in range(90):
        mem[PL + 2] = hp
        if not mem[PL + 15]:
            break
        pb.tick()
    if not ours:
        mem[shot + 1] = 0          # retire the stray before the retry
        return None
    return lost, after


def measure(pb):
    """(raw, lost, carry) for one soaked hit, bracketed by raw controls.

    The hero's raw loss can change mid-fight (on the stage-7 Sun Golem a
    shot cost 7 and then 3 from Sauran's check on), and a share read
    against the wrong raw is garbage: retry until both controls agree."""
    for _ in range(6):
        hits = [hit_once(pb, SOAK_OFF), hit_once(pb, 0), hit_once(pb, SOAK_OFF)]
        if None in hits:
            continue               # another body hit first: measure again
        (raw, _), (lost, carry), (again, _) = hits
        if raw == again:
            return raw, lost, carry
    raise AssertionError("no clean bracketed hit in 6 tries (raw kept changing "
                         "or another body kept hitting first)")


def main():
    bad = []
    for stage in sorted(HIT_PCT):
        pb, boss = enter_boss(stage, keep_open=True)
        try:
            if stage in HP_PCT:
                hp = pb.memory[boss + 14]
                ok = hp == HP_PCT[stage]
                print(f"[colossus-relief] stage {stage + 1} Normal HP {hp} "
                      f"(want {HP_PCT[stage]}) {'ok' if ok else 'FAIL'}")
                if not ok:
                    bad.append(f"stage {stage + 1} HP {hp} != {HP_PCT[stage]}")
            raw, lost, carry = measure(pb)
            assert raw > 0, f"stage {stage + 1}: the control shot did no damage"
            pct = (100 * lost + carry) / raw
            want = normal(stage, HIT_PCT[stage])
            ok = pct == want
            print(f"[colossus-relief] stage {stage + 1} raw {raw} -> lost {lost} "
                  f"carry {carry}: {pct:g}% (want {want}%) "
                  f"{'ok' if ok else 'FAIL'}")
            if not ok:
                bad.append(f"stage {stage + 1} hit share {pct:g}% != {want}%")
            for cls, want in enumerate(CLASS_PCT.get(stage, ())):
                want = normal(stage, want)
                home = pb.memory[PL]
                pb.memory[PL] = cls
                raw, lost, carry = measure(pb)
                pb.memory[PL] = home
                pct = (100 * lost + carry) / raw
                ok = pct == want
                print(f"[colossus-relief] stage {stage + 1} class {cls} raw {raw} -> "
                      f"lost {lost} carry {carry}: {pct:g}% (want {want}%) "
                      f"{'ok' if ok else 'FAIL'}")
                if not ok:
                    bad.append(f"stage {stage + 1} class {cls} share {pct:g}% != {want}%")
            # Easy: one half-heart, then the hero's own share of it.
            assert pb.memory[RUN_STATE + RS_BOSSES] == stage, "run_state layout moved"
            family = OLD_CLASS_PCT.get(stage, CLASS_PCT.get(stage))
            want = family[pb.memory[PL]] if family else HIT_PCT[stage]
            home = pb.memory[RUN_STATE + RS_DIFFICULTY]
            pb.memory[RUN_STATE + RS_DIFFICULTY] = EASY
            raw, lost, carry = measure(pb)
            pb.memory[RUN_STATE + RS_DIFFICULTY] = home
            pct = (100 * lost + carry) / raw
            ok = raw == 1 and pct == want
            print(f"[colossus-relief] stage {stage + 1} Easy raw {raw} -> lost {lost} "
                  f"carry {carry}: {pct:g}% (want 1 half-heart at {want}%) "
                  f"{'ok' if ok else 'FAIL'}")
            if not ok:
                bad.append(f"stage {stage + 1} Easy raw {raw} share {pct:g}% != {want}%")
            # Boss Rush on Normal keeps the old share too (#1369): its own
            # HP shares were tuned on the old fight.
            if stage in OLD_CLASS_PCT:
                want = RUSH_CLASS_PCT.get(stage, OLD_CLASS_PCT[stage])[pb.memory[PL]]
                pb.memory[RUSH_STATE] = RUSH_LIVE
                raw, lost, carry = measure(pb)
                pb.memory[RUSH_STATE] = 0
                pct = (100 * lost + carry) / raw
                ok = pct == want
                print(f"[colossus-relief] stage {stage + 1} Rush raw {raw} -> lost {lost} "
                      f"carry {carry}: {pct:g}% (want {want}%) {'ok' if ok else 'FAIL'}")
                if not ok:
                    bad.append(f"stage {stage + 1} Rush share {pct:g}% != {want}%")
            # Per-hero Easy shares, where a Normal-only entry must not reach.
            for cls, want in EASY_CLASS_PCT.get(stage, {}).items():
                home_cls = pb.memory[PL]
                pb.memory[PL] = cls
                pb.memory[RUN_STATE + RS_DIFFICULTY] = EASY
                raw, lost, carry = measure(pb)
                pb.memory[RUN_STATE + RS_DIFFICULTY] = home
                pb.memory[PL] = home_cls
                pct = (100 * lost + carry) / raw
                ok = raw == 1 and pct == want
                print(f"[colossus-relief] stage {stage + 1} Easy class {cls} raw {raw} -> "
                      f"lost {lost} carry {carry}: {pct:g}% (want {want}%) "
                      f"{'ok' if ok else 'FAIL'}")
                if not ok:
                    bad.append(f"stage {stage + 1} Easy class {cls} share {pct:g}% != {want}%")
        finally:
            pb.stop(save=False)
    for stage, want in EASY_HP.items():
        pb, boss = enter_boss(stage, keep_open=True, easy=True)
        try:
            hp = pb.memory[boss + 14]
        finally:
            pb.stop(save=False)
        ok = hp == want
        print(f"[colossus-relief] stage {stage + 1} Easy HP {hp} (want {want}) "
              f"{'ok' if ok else 'FAIL'}")
        if not ok:
            bad.append(f"stage {stage + 1} Easy HP {hp} != {want}")
    if bad:
        print(f"[colossus-relief] FAIL {bad}")
        return 1
    print("[colossus-relief] PASS Normal relief: stage 5/6/7/9 HP and stage 1-9 hit shares,"
          " stage-1/2/4/5/6/7/9 per hero, Easy takes the same share of its half-heart")
    return 0


if __name__ == "__main__":
    sys.exit(main())
