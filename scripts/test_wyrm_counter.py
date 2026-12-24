#!/usr/bin/env python3
"""Counter a full-depth bite by input alone after the initial positioning.

Every hero starts at the south wall and answers the opening REACT ticks after
it shows, so each window must be long enough for the slowest of them."""
from test_arena_frame_time import enter_as
from test_frost_wyrm import (PL, PLAYER_HP, WM, WY, addr, clear_hostile_shots,
                             const, freeze, hold_safe, palette_word, put16)


REACT = 20


def counter(hero, dodge):
    pb, boss = enter_as(hero)
    try:
        for _ in range(10):
            hold_safe(pb)
            pb.tick()
        assert pb.memory[PL] == hero
        target = pb.memory[WY["tx"]] * 8 + 32
        put16(pb, PL + 9, target + (52 if dodge else 0))
        put16(pb, PL + 11, 112)
        freeze(pb, WM["WM_REAR"], 0)
        pb.memory[WY["open"]] = pb.memory[PL + 15] = 0
        hp = pb.memory[boss + 14]
        start = 0
        colours, glow = set(), (0x069F, 0x37BF)
        # PyBoy can stop between the two bytes of a palette write: a word with
        # one byte of each glow is that, not a colour (#1736).
        torn = {(a & 0xFF00) | (b & 0xFF) for a in glow for b in glow} - set(glow)
        bar = addr("_boss_bar_oam")
        for frame in range(360):
            clear_hostile_shots(pb)
            pb.memory[PLAYER_HP] = max(pb.memory[PLAYER_HP], 8)
            pb.tick()
            left = pb.memory[WY["open"]]
            if not left:
                if start:
                    break
                continue
            if not start:
                start = frame
                duration = const("WY_STUCK_TICKS" if dodge else "WY_BITTEN_TICKS")
                assert duration - 1 <= left <= duration, (hero, dodge, left)
                assert pb.memory[WY["ty"]] <= 6
            if frame - start >= 4 and left > 2:
                base = pb.memory[bar]
                assert base <= 36
                assert all(pb.memory[0xFE03 + 4 * (base + i)] == 0x0D for i in range(4))
                colours |= {palette_word(pb, 6, 1)} - torn
            # Give the player time to see the cue, then move to the jaws.
            if frame - start >= REACT:
                x = pb.memory[PL + 9]
                if abs(x - target) > 3:
                    pb.button_press("left" if x > target else "right")
                else:
                    pb.button_release("left")
                    pb.button_release("right")
                    pb.button_press("up")
                    pb.button_press("a")
        else:
            raise AssertionError(("missing opening or close", hero, dodge))
        assert colours == set(glow), (hero, dodge, colours)
        loss = hp - pb.memory[boss + 14]
        assert loss > 0, ("counter missed", hero, dodge)
        pb.tick(5)
        assert palette_word(pb, 6, 1) not in colours
        assert pb.memory[0xFE03 + 4 * pb.memory[bar]] == 0x0C
        return loss
    finally:
        pb.stop(save=False)


if __name__ == "__main__":
    for hero in range(5):
        print(hero, "bitten", counter(hero, False), "dodged", counter(hero, True))
