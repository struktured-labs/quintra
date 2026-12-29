"""#2012: retained aim with a live boss, including Rimeweaver's Slow."""
from io import BytesIO

import quintra_rush_page as page
from test_boss_identity import enter_boss
from test_boss_rush import BOSS, ROOM, TITLE, IS_BOSS, Emu
from test_persistent_aim import (
    AIM, AUX_FANG, CASES, MODE, PL, addr, hold, matches, player_shots,
    secondaries_after_stagger, shot_velocity, signed, stagger_release,
    will_max_after_stagger,
)

STATUS = addr('_player_status_kind')
TICKS = addr('_player_status_ticks')
SLOW = 3


def rush(hero, stage):
    e = Emu()
    assert e.until(lambda: e.scr() == TITLE, 3000) >= 0
    e.tick(20)
    if hero == page.HERO_SOLMAR:
        e.m[addr('_solmar_session_unlock')] = 1
    e.tap('b')
    assert e.until(lambda: e.scr() == BOSS, 600) >= 0
    e.tick(25)
    page.pick_hero(e.pb, hero)
    page.to_row(e.pb, page.OPT_BOSS)
    for _ in range(stage):
        page.tap(e.pb, 'right')
    e.tap('a')
    assert e.until(lambda: e.scr() == ROOM and e.m[IS_BOSS], 1200) >= 0
    e.tick(60)
    assert e.giant()[0] == stage
    return e.pb


def check_shot(pb, direction, sx, sy, label):
    m = pb.memory
    assert m[AIM] == direction, (label, 'retained', m[AIM])
    shot_velocity(pb)
    shots = player_shots(pb)
    if m[PL] == 0 and m[PL + 21] == 0:
        # Standing A is a spin. Inspect the starting heading, not a moving tip.
        assert any(m[s + 23] == AUX_FANG and m[s + 24] == 0x80 | direction
                   for s in shots), (label, 'spin')
    else:
        lanes = [(signed(m[s + 10]), signed(m[s + 11])) for s in shots]
        assert any(matches(v, sx, sy) for v in lanes), (label, lanes)


def exercise(pb, hero, mode):
    try:
        m = pb.memory
        assert m[MODE] == 1 and m[IS_BOSS]
        if hero == page.HERO_SOLMAR:
            assert m[PL + 52] & 0x80
        else:
            assert m[PL] == hero
        # Rush can deal a replacement weapon. Exercise the starter first.
        m[PL + 21] = m[PL]
        m[PL + 15] = 200  # isolate input from unrelated damage
        m[PL + 42] = m[PL + 48] = 0
        state = BytesIO()
        pb.save_state(state)

        def restore(pb):
            state.seek(0)
            pb.load_state(state)

        for keys, direction, sx, sy in CASES:
            releases = [(None, 0, 0)]
            if len(keys) == 2:
                releases += [(key, gap, kind) for key in keys
                             for gap, kind in ((1, 0), (5, 0), (3, SLOW))]
            for first, gap, kind in releases:
                restore(pb)
                if kind:
                    m[STATUS], m[TICKS] = kind, 28
                hold(pb, keys)
                assert m[AIM] == direction, (mode, hero, keys, 'live', m[AIM])
                if first:
                    pb.button_release(first)
                    pb.tick(gap)
                for key in keys:
                    if key != first:
                        pb.button_release(key)
                pb.tick(8)
                check_shot(pb, direction, sx, sy, (mode, hero, keys, first, gap, kind))
        for weapon in (20, 21, m[PL]):  # Rift Flail, Astral Spear, powered starter
            restore(pb)
            m[PL + 21] = weapon
            if weapon == m[PL]:
                m[addr('_room_transform_ticks')] = 60
                m[addr('_room_weapon_surge_ticks')] = 60
            stagger_release(pb, ('up', 'right'), 'up')
            check_shot(pb, 1, 1, -1, (mode, hero, weapon))
        if hero == 2:
            # A fresh press of the same component after true neutral wins.
            # Stop and hit-stop mask input but cannot rewrite the heading.
            restore(pb)
            stagger_release(pb, ('up', 'right'), 'up')
            hold(pb, ('right',), 3)
            assert m[AIM] == 2, (mode, 'fresh east')
            restore(pb)
            hold(pb, ('up', 'right'))
            m[STATUS], m[TICKS] = 4, 5  # Stop
            m[addr('_g_hitstop')] = 3
            pb.button_release('right')
            pb.tick(4)
            pb.button_release('up')
            pb.tick(60)
            assert not m[STATUS]
            check_shot(pb, 1, 1, -1, (mode, 'thaw'))
            secondaries_after_stagger(pb, [], restore)
            will_max_after_stagger(pb, [], restore)
        print(mode, hero, 'PASS')
    finally:
        pb.stop(save=False)


if __name__ == '__main__':
    for hero in (2, 0, 1, 3, 4, page.HERO_SOLMAR):
        if hero != page.HERO_SOLMAR:
            exercise(enter_boss(3, keep_open=True, hero=hero)[0], hero, 'campaign')
        exercise(rush(hero, 3), hero, 'practice')
        exercise(rush(hero, 0), hero, 'rush')
