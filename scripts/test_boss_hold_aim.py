"""Hold Aim through the release itself in live boss rooms (#2012).

A physical diagonal can leave either contact down for one more input
sample. Fire on that sample as well as after both contacts are up. Leave
the boss and arena intact, restoring the same position for each attempt.
"""
from io import BytesIO

import quintra_rush_page as page
from test_boss_identity import enter_boss
from test_boss_rush import BOSS, IS_BOSS, ROOM, TITLE, Emu
from test_persistent_aim import (
    AIM, DIAGONALS, MODE, PL, addr, attack_heading_matches, hold, release_all,
    shot_velocity,
)


def arena(hero, mode):
    if mode == "campaign":
        pb, _ = enter_boss(3, hero=hero, keep_open=True)  # Rimeweaver
    else:
        e = Emu()
        assert e.until(lambda: e.scr() == TITLE, 3000) >= 0
        e.tick(20)
        e.tap("b")
        assert e.until(lambda: e.scr() == BOSS, 600) >= 0
        e.tick(25)
        page.pick_hero(e.pb, hero)
        if mode == "practice":
            page.to_row(e.pb, page.OPT_BOSS)
            for _ in range(3):
                page.tap(e.pb, "right")  # Rimeweaver
        e.tap("a")
        assert e.until(lambda: e.scr() == ROOM and e.m[IS_BOSS], 1200) >= 0
        pb = e.pb
    pb.tick(65)
    assert pb.memory[PL] == hero and pb.memory[MODE] == 1
    pb.memory[PL + 15] = 180  # keep knockback out of the release
    pb.memory[PL + 42] = pb.memory[PL + 48] = 0  # ordinary A
    return pb


def check_slow(pb, state, mode):
    # Rimeweaver's Thin Ice applies Slow. Vary the release across both
    # halves of its alternating movement filter, including lag frames.
    status = addr("_player_status_kind")
    ticks = addr("_player_status_ticks")
    slow = 3  # QSTATUS_SLOW
    for duration in range(8, 16):
        state.seek(0)
        pb.load_state(state)
        release_all(pb)
        pb.tick(2)
        pb.memory[status] = slow
        pb.memory[ticks] = 28
        hold(pb, ("up", "right"), duration)
        assert pb.memory[AIM] == 1
        pb.button_release("up")
        pb.tick()
        pb.button_release("right")
        pb.tick(20)
        assert pb.memory[status] == slow
        _, vx, vy = shot_velocity(pb)
        assert pb.memory[AIM] == 1 and vx > 0 and vy < 0, (
            mode, "Slow", duration, pb.memory[AIM], vx, vy)


def check(pb, hero, mode):
    state = BytesIO()
    pb.save_state(state)
    if hero == 2 and mode != "rush":
        check_slow(pb, state, mode)
    for keys, direction, sx, sy in DIAGONALS:
        for first in keys:
            for timing in ("during", "after"):
                state.seek(0)
                pb.load_state(state)
                release_all(pb)
                pb.tick(2)
                hold(pb, keys)
                pb.button_release(first)
                if timing == "after":
                    pb.tick()
                    release_all(pb)
                    pb.tick(6)
                _, vx, vy = shot_velocity(pb)
                case = mode, hero, keys, first, timing
                assert pb.memory[AIM] == direction, (case, pb.memory[AIM])
                assert attack_heading_matches(pb, (vx, vy), sx, sy), (case, vx, vy)


if __name__ == "__main__":
    for mode in ("campaign", "practice", "rush"):
        for hero in (2, 0, 1, 3, 4):
            pb = arena(hero, mode)
            try:
                check(pb, hero, mode)
            finally:
                pb.stop(save=False)
        print(f"[boss-hold-aim] {mode} PASS all five heroes, both release orders")
