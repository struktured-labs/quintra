#!/usr/bin/env python3
"""Harkstone's shut-stone armour holds against damage that is not a shot
(#1468), on the live ROM.

test_harkstone pins shots, hero spells, the Vortex, Max-Will FX and the
hookshot (they all ask harkstone_shut). These paths hurt an enemy without
going through that collision, and each now asks it too:

  splash    a PROJ_AUX_SPLASH burst (the splash powerup, the heavy
            secondary): combat_scan_one tests its radius against the core's
            anchor, which sits inside the stone.
  miasma    Oath Art 4: every enemy loses hp/8 (at most 6).
  harvest   Oath Art 7: every enemy loses 1.
  confused  a confused hostile shot (status_resolve_confused_projectiles)
            that flies into the core.

Each path is driven twice: into the shut stone, where the core must lose
nothing, then into the open core (the punish window held), where it must
lose HP; the second run proves the first reached the stone at all.

usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
       uv run --with pyboy python scripts/test_harkstone_armour.py
"""
from test_boss_identity import EN, PL, RS, addr, enter_boss, put16
from quintra_harkstone import HK_WINDOW, PUNISH_TICKS

CONFUSED = addr("_status_confused_projectiles")
ENT_PROJECTILE, ENT_ENEMY = 1, 2
EF_ACTIVE, EF_ALIVE, EF_ON_SCREEN, EF_PLAYER_PROJ = 0x01, 0x02, 0x04, 0x10
PROJ_AUX_SPLASH, PROJ_HOSTILE_CONFUSED = 0xF2, 0x80
PL_MP, PL_MP_MAX, PL_IFRAMES, PL_CHARGE, PL_WILL, PL_OATH = 4, 3, 15, 19, 42, 43
OATH_MIASMA, OATH_HARVEST = 4, 7


def ent16(pb, e, off):
    return pb.memory[e + off] | (pb.memory[e + off + 1] << 8)


def free_slot(pb):
    """The highest free slot: a planted entity there is updated after every
    live one, so nothing this frame overwrites it (#1433 mid-frame race)."""
    for i in range(31, -1, -1):
        if not pb.memory[EN + i * 28 + 1] & EF_ACTIVE:
            return EN + i * 28
    raise AssertionError("no free entity slot")


def plant(pb, kind, flags, x, y, hitbox, damage, ai=None, hp=1, timer=0):
    e = free_slot(pb)
    for k in range(28):
        pb.memory[e + k] = 0
    pb.memory[e] = kind
    pb.memory[e + 1] = flags
    put16(pb, e + 3, x)
    put16(pb, e + 7, y)
    pb.memory[e + 14] = hp
    pb.memory[e + 16] = timer
    for k, v in (ai or {}).items():
        pb.memory[e + 17 + k] = v
    pb.memory[e + 25] = hitbox
    pb.memory[e + 26] = damage
    return e


LOST = [0]          # HP the core has lost on held frames


def hold(pb, boss, window):
    """One frame with the core held shut (0) or open (the punish window);
    the hero is safe and the core kept above the first act threshold (no
    act-change stagger opens it).
    The core's HP loss that frame is added to LOST."""
    pb.memory[PL + PL_IFRAMES] = 255
    pb.memory[PL + 2] = max(pb.memory[PL + 2], 8)
    if pb.memory[boss + 14] < 150:
        pb.memory[boss + 14] = 200
    pb.memory[HK_WINDOW] = window
    hp = pb.memory[boss + 14]
    pb.tick()
    LOST[0] += max(0, hp - pb.memory[boss + 14])
    pb.memory[HK_WINDOW] = window


def settle(pb, boss):
    """Wait for a landing, so the core stands still at its well."""
    for _ in range(200):
        hold(pb, boss, 0)
        if pb.memory[boss + 10] > 60:
            break
    for _ in range(12):
        hold(pb, boss, 0)


def lost_to(pb, boss, window, fire, frames):
    """HP the core loses over `frames` held frames after `fire()`. The rest
    first refills the Colossus guard (colossus_guard.c: 42 frames of credit,
    one a frame), so an earlier run's hit cannot refuse this one."""
    for _ in range(50):
        hold(pb, boss, window)
    LOST[0] = 0
    fire()
    for _ in range(frames):
        hold(pb, boss, window)
    return LOST[0]


def splash(pb, boss):
    cx, cy = ent16(pb, boss, 3), ent16(pb, boss, 7)
    # splash_reaches_enemy: the burst's centre (x+7) within 18 px of the
    # core's (x+4); ai[5] 0xFF avoids no slot; ai[7] 1 arms next frame.
    return plant(pb, ENT_PROJECTILE, EF_ACTIVE | EF_ALIVE | EF_PLAYER_PROJ,
                 cx - 3, cy - 3, 0xFF, 8, {5: 0xFF, 6: PROJ_AUX_SPLASH, 7: 1},
                 hp=8, timer=3)


def confused(pb, boss):
    cx, cy = ent16(pb, boss, 3), ent16(pb, boss, 7)
    e = plant(pb, ENT_PROJECTILE, EF_ACTIVE | EF_ALIVE | EF_ON_SCREEN,
              cx + 4, cy + 4, 0x88, 4, {4: PROJ_HOSTILE_CONFUSED}, timer=60)
    pb.memory[CONFUSED] = 1
    return e


def oath(art):
    def cast(pb, boss):
        window = pb.memory[HK_WINDOW]
        # Every Oath Art is unlocked once nine Colossi have fallen. Held only
        # for the cast: bosses_beaten also sets the Colossus hit share.
        beaten = pb.memory[RS + 11]
        pb.memory[RS + 11] = 9
        pb.memory[PL + PL_OATH] = art
        pb.memory[PL + PL_CHARGE] = 0
        pb.memory[PL + PL_WILL] = 0
        # A decoy across the arena: an art that touches no enemy is not cast
        # (and costs nothing), and the shut stone alone must not count.
        plant(pb, ENT_ENEMY, EF_ACTIVE | EF_ALIVE | EF_ON_SCREEN,
              120, 112, 0x88, 1, hp=60)
        # One short of full: a full meter makes A+B Spirit Convergence.
        pb.memory[PL + PL_MP] = max(2, pb.memory[PL + PL_MP_MAX] - 1)
        pb.button_press("a")
        pb.button_press("b")
        for i in range(60):
            if i == 5:
                pb.button_release("a")
                pb.button_release("b")
            hold(pb, boss, window)
            if i >= 5 and pb.memory[PL + PL_CHARGE]:
                break
        pb.button_release("a")
        pb.button_release("b")
        pb.memory[RS + 11] = beaten
        assert pb.memory[PL + PL_CHARGE], f"Oath Art {art} was never cast"
    return cast


PATHS = (("splash", splash, 6), ("confused", confused, 6),
         ("miasma", oath(OATH_MIASMA), 4), ("harvest", oath(OATH_HARVEST), 4))


def main():
    pb, boss = enter_boss(0, keep_open=True, authored_hp=220)
    settle(pb, boss)
    report = []
    for name, fire, frames in PATHS:
        shut = lost_to(pb, boss, 0, lambda: fire(pb, boss), frames)
        opened = lost_to(pb, boss, PUNISH_TICKS, lambda: fire(pb, boss), frames)
        report.append(f"{name} shut {shut} / open {opened}")
        assert opened > 0, (
            f"{name}: the open core lost nothing, so the shut run proves nothing")
        assert shut == 0, f"{name} took {shut} HP off the shut stone"
    pb.stop(save=False)
    print("[harkstone-armour] PASS the shut stone turns every path: "
          + "; ".join(report))


if __name__ == "__main__":
    main()
