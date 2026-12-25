#!/usr/bin/env python3
"""Harkstone's volley beat (#1766): warned by the flash (ai_data[7]) before the
curtain, one curtain a volley, the ring and the bolt fan by turns in Act I, on
Normal and on Easy. When it comes and what it looks like in the air is
test_harkstone_curtain's.

  uv run --with pyboy python scripts/test_crystal_rhythm.py
"""
from test_boss_identity import EN, PL, addr, enter_boss
from test_bullet_kit import STYLES, kit

VOLLEY = addr("_harkstone_curtain")


def main():
    for easy in (False, True):
        pb, boss = enter_boss(0, keep_open=True, clock=777, easy=easy)
        m = pb.memory
        fired, warned, flash = [], [], []
        pb.hook_register(VOLLEY >> 16, VOLLEY & 0xFFFF,
                         lambda _c: fired.append(max(flash[-6:], default=0)), None)
        shapes = []
        for _ in range(1500):
            m[PL + 15], m[PL + 2] = 60, m[PL + 1]
            n = len(fired)
            flash.append(m[boss + 24])
            pb.tick()
            if len(fired) > n:
                warned.append(fired[-1] > 0)
                shapes.append(set())
            if shapes:
                shapes[-1] |= {STYLES[v[2]] for v in kit(m).values()}
        name = "Easy" if easy else "Normal"
        assert len(fired) >= 4, f"{name}: only {len(fired)} volleys"
        assert all(warned), f"{name}: unwarned volleys {warned}"
        # A slow shard can outlive its turn; a bolt never does.
        turns = ["bolt" if "bolt" in s else "shard" if s else "?" for s in shapes]
        assert all(a != b for a, b in zip(turns, turns[1:])), f"{name}: no alternation {shapes}"
        print(f"[crystal-rhythm] {name}: {len(fired)} warned curtains, {turns[:4]}")
        pb.stop(save=False)
    print("[crystal-rhythm] PASS")


if __name__ == "__main__":
    main()
