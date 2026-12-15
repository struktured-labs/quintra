#!/usr/bin/env python3
"""Live-ROM contract for the per-hero status immunities (#1294).

Each hero is immune to exactly one status (status_class_immune_kind in
status_resist.c): Wolfkin Blind, Sauran Burn, Corvin Confusion, Picsean
Slow, Vespine Poison. For every hero and every status the test asks the
game itself, through status_apply_req -> status_player_apply, up to TRIES
times:

  * the hero's own immunity never lands, and each try calls hud_show_immune
    (the HUD word IMMUNE) and leaves a resist puff (an FX on the hero);
  * every other status lands within TRIES tries (an identity resist shrugs
    half its tries, so 12 tries miss with odds 1 in 4096) and never says
    IMMUNE.

With --shots DIR it also saves the IMMUNE notice and the select-screen line.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_fold_star_depth as D  # noqa: E402
from test_boss_identity import EN, PL, addr  # noqa: E402

APPLY_REQ = addr("_status_apply_req")
KIND = addr("_player_status_kind")
TICKS = addr("_player_status_ticks")
CONF_IMMUNE = addr("_confusion_immune")
DISARM_IMMUNE = addr("_disarm_immune")
SHOW_IMMUNE = addr("_hud_show_immune")
NAMES = ["NONE", "POISON", "BURN", "SLOW", "STOP", "BLIND", "CONFUSION",
         "MUTE", "BRITTLE", "BLEED", "CURSE", "REGEN", "HASTE", "INVERSION",
         "DISARM", "SEAL"]
HEROES = ["Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine"]
IMMUNE = {0: 5, 1: 2, 2: 6, 3: 3, 4: 1}
TRIES = 12
ENT_FX, SPR_FX_IMPACT, ENTITY_SIZE = 4, 33, 28

fails = 0


def check(ok, msg):
    global fails
    print(("PASS " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        fails += 1


def puffs(pb):
    hx, hy = D.hero_xy(pb)
    n = 0
    for s in range(32):
        a = EN + s * ENTITY_SIZE
        if (pb.memory[a] == ENT_FX and pb.memory[a + 1] & 1
                and pb.memory[a + 12] == SPR_FX_IMPACT):
            x = pb.memory[a + 3] | (pb.memory[a + 4] << 8)
            y = pb.memory[a + 7] | (pb.memory[a + 8] << 8)
            n += abs(x - hx) <= 16 and abs(y - hy) <= 16  # over the head
    return n


def reset(pb):
    pb.memory[KIND] = 0
    pb.memory[TICKS] = 0
    pb.memory[CONF_IMMUNE] = pb.memory[CONF_IMMUNE + 1] = 0
    pb.memory[DISARM_IMMUNE] = pb.memory[DISARM_IMMUNE + 1] = 0
    pb.memory[PL + 2] = pb.memory[PL + 1]
    # Drop any puff left by an earlier try, so each try must make its own.
    for slot in range(32):
        a = EN + slot * ENTITY_SIZE
        if pb.memory[a] == ENT_FX:
            for k in range(ENTITY_SIZE):
                pb.memory[a + k] = 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots")
    args = ap.parse_args()
    pb = D.start_run()
    calls = []
    pb.hook_register(SHOW_IMMUNE >> 16, SHOW_IMMUNE & 0xFFFF,
                     lambda _c: calls.append(1), None)
    D.clear_entities(pb)
    D.tick(pb, 10)
    for hero, name in enumerate(HEROES):
        pb.memory[PL] = hero
        for kind in range(1, len(NAMES)):
            landed = said = puffed = 0
            tries = 0
            for tries in range(1, TRIES + 1):
                reset(pb)
                calls.clear()
                pb.memory[APPLY_REQ] = kind
                D.tick(pb, 2)
                said += bool(calls)
                puffed += puffs(pb) > 0
                if pb.memory[KIND] == kind:
                    landed = 1
                    break
            if kind == IMMUNE[hero]:
                check(not landed and said == TRIES and puffed == TRIES,
                      f"{name} is immune to {NAMES[kind]}: landed {landed}, "
                      f"IMMUNE {said}/{TRIES}, puff {puffed}/{TRIES}")
            else:
                check(landed and not said,
                      f"{name} takes {NAMES[kind]} (try {tries}, IMMUNE {said})")
        reset(pb)
        D.tick(pb, 30)
    if args.shots:
        # Wolfkin, an idle notice lane (the matrix queued many words), Blind.
        out = Path(args.shots)
        out.mkdir(parents=True, exist_ok=True)
        pb.memory[PL] = 0
        reset(pb)
        D.tick(pb, 600)
        pb.memory[APPLY_REQ] = IMMUNE[0]
        D.tick(pb, 3)
        pb.screen.image.save(out / "immune_puff.png")
        D.tick(pb, 20)
        pb.screen.image.save(out / "immune_notice.png")
    pb.stop(save=False)
    if args.shots:
        shot_select(Path(args.shots))
    if fails:
        print(f"FAIL: {fails} check(s)")
        return 1
    print("PASS: each hero is immune to its own status only")
    return 0


def shot_select(out):
    pb = D.PyBoy(str(D.ROM), window="null", cgb=True, sound_emulated=False)
    assert D.until(pb, lambda: pb.memory[D.SCREEN] == D.TITLE, 3000)
    D.tick(pb, 30)
    D.tap(pb, "start")
    assert D.until(pb, lambda: pb.memory[D.SCREEN] == D.CLASS_SELECT, 300)
    for hero in range(5):
        D.tick(pb, 40)
        pb.screen.image.save(out / f"select_{HEROES[hero].lower()}.png")
        D.tap(pb, "down")
    pb.stop(save=False)


if __name__ == "__main__":
    sys.exit(main())
