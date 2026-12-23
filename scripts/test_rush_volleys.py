"""Observe live Harkstone volleys with no player fire or forced AI timers."""
from test_boss_rush import (Emu, start_rush, sym, ENT, ENT_SIZE, N_ENT, PL,
                            ROOM, IS_BOSS)


def test_fans():
    e = Emu()
    m = e.m
    slots = range(ENT, ENT + ENT_SIZE * N_ENT, ENT_SIZE)
    window = sym("_hk_window")
    try:
        assert start_rush(e) is not False
        assert e.until(lambda: e.scr() == ROOM and m[IS_BOSS], 900) >= 0
        e.tick(35)
        boss = next(b for b in slots if m[b] and m[b+20] & 1 and m[b+14])
        well, serial = m[boss+15], m[boss+22]
        land = None
        patterns, delays = set(), set()
        for frame in range(1250):
            m[PL+15] = 120  # invulnerability so every kit survives the sample
            e.tick()
            if m[boss+15] != well:
                well, land = m[boss+15], frame
            if m[boss+22] == serial:
                continue
            serial = m[boss+22]
            assert not m[window], "guard volley inside punish window"
            shots = [b for b in slots if m[b] and m[b+23] == 0xD0 and m[b+20] < 5]
            assert len(shots) == 5
            assert all(m[b+18] == 6 and m[b+25] == 0x77 for b in shots)
            assert sorted(m[b+15] for b in shots) == [2, 2, 3, 3, 3]
            patterns.add(tuple((m[b+17] - m[shots[0]+17]) % 32 for b in shots))
            if land is not None:
                delays.add(frame - land)
        assert len(patterns) >= 2 and len(delays) >= 2, (patterns, delays)
        print("observed", len(patterns), "fan patterns and guard delays", sorted(delays))
    finally:
        e.pb.stop(save=False)


if __name__ == "__main__":
    test_fans()
