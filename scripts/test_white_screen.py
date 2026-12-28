#!/usr/bin/env python3
"""A boss arena never turns into a white screen (#1902).

A playtest saw Rimeweaver's whole background go white in mid-fight, a few
sprites left. Two things did that:

  1. Act III, by design: the floor was bleached near white for as long as the
     act lasted, with the body under the ice. It is deep-ice blue now, and his
     white bullets stand out on it.
  2. The white flashes were counted in ticks of the boss or of combat. A
     hit-stop, the kill's freeze, the hero's death or a reward's ceremony stops
     those ticks and held the white for as long. They run on frames now:
     the Doom Strike's floor, and the two near-white Will MAX washes. The Sun
     Golem's fall never ended a strike's recovery, so his arena stayed white.

The picture is read as a real CGB draws it (white_watch.py): PyBoy keeps
palette bytes the hardware drops.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy --with numpy --with pillow python scripts/test_white_screen.py
"""
import sys

from test_boss_identity import EN, PL, ROM, addr, enter_boss
from white_watch import WhiteWatch

NOI = ROM.with_suffix(".noi").read_text()
SHADOW, SCREEN, ACT = addr("_palette_bg_shadow"), addr("_loop_current_screen"), addr("_boss_act")
DOOM = addr("_reach_queue") + 614            # state, ticks, length; +17 flash, +18 the floor
HITSTOP, REWARD = addr("_g_hitstop"), addr("_room_major_reward_pending")
LARGE = addr("_large_boss_index")
SUNK, LIVE = addr("_wy_sunk"), addr("_will_maxfx_live")
WHITE, ROOM, UP = 0x7FFF, 5, "up"
NEAR = 180
HELD = 30                                    # frames a flash may last, frozen or not
failures = 0


def check(ok, msg):
    global failures
    print(("PASS " if ok else "FAIL ") + msg, flush=True)
    failures += not ok


def floor(pb):
    return [pb.memory[SHADOW + i * 2] | pb.memory[SHADOW + i * 2 + 1] << 8 for i in range(4)]


def bright(pb):
    """The floor's top colour is near white: a flash or a pale wash."""
    c = floor(pb)[3]
    return min(c & 31, c >> 5 & 31, c >> 10 & 31) >= 28


def safe(pb):
    pb.memory[PL + 2] = pb.memory[PL + 1]
    pb.memory[PL + 15] = 60


def act_three():
    """Rimeweaver under the ice: the picture is not white, and is another room."""
    pb, core = enter_boss(3, keep_open=True)
    m, watch = pb.memory, WhiteWatch(pb, NOI)
    own, peak, seen, under = floor(pb), 0.0, 0, None
    for f in range(1500):
        safe(pb)
        m[core + 14] = m[core + 23] * 45 // 100
        pb.tick()
        watch.frame()
        if m[ACT] == 2 and m[SUNK]:
            seen += 1
            under = floor(pb)
            px = pb.screen.ndarray[:, :, :3]
            peak = max(peak, float((px.min(axis=2) >= NEAR).mean()))
    pb.stop(save=False)
    check(seen > 300 and peak < 0.35, f"Act III: at most {peak:.0%} of the picture near white "
          f"in {seen} frames under the ice")
    lift = [sum((c >> s & 31) for s in (0, 5, 10)) for c in under]
    base = [sum((c >> s & 31) for s in (0, 5, 10)) for c in own]
    blue = all((c >> 10 & 31) > (c & 31) + 6 for c in under)
    check(blue and all(b - a >= 9 for a, b in zip(base, lift)),
          f"Act III: the floor is a lighter blue than the act before ({base} -> {lift})")
    check(not watch.done(), f"Act III: no white screen ({watch.hits})")


def count(pb, hold, frames=140):
    """Frames the floor stays near white in the room while `hold` runs."""
    n = 0
    for _ in range(frames):
        hold()
        pb.tick()
        if pb.memory[SCREEN] != ROOM or not bright(pb):
            break
        n += 1
    return n


def strike_held(stage, name):
    """A strike's flash, the boss frozen from its first frame on."""
    pb, _core = enter_boss(stage, keep_open=True)
    m = pb.memory
    for _ in range(60):
        safe(pb)
        pb.tick()
    own = floor(pb)
    m[DOOM], m[DOOM + 1], m[DOOM + 2] = 2, 60, m[addr("_sys_time")]
    m[DOOM + 17], m[DOOM + 26] = 6, 1 | 3 << 3
    for i, c in enumerate(own):
        m[DOOM + 18 + i * 2], m[DOOM + 19 + i * 2] = c & 0xFF, c >> 8
        m[SHADOW + i * 2], m[SHADOW + i * 2 + 1] = 0xFF, 0x7F
    n = count(pb, lambda: (safe(pb), m.__setitem__(HITSTOP, 3)))
    check(n <= HELD and floor(pb) == own,
          f"{name}: a freeze does not hold the strike's white floor ({n} frames)")
    pb.stop(save=False)


def killed(stage, name):
    """The boss falls under his own strike's flash (the real fight, no poke of
    the flash). The Sun Golem's floor then stayed white for good."""
    pb, core = enter_boss(stage, keep_open=True)
    m = pb.memory
    for _ in range(6000):
        safe(pb)
        m[core + 14] = max(2, m[core + 23] * 70 // 100)
        pb.tick()
        if m[DOOM + 17]:
            break
    assert m[DOOM + 17], f"{name}: no strike"
    white, fell = 0, None
    for f in range(420):
        safe(pb)
        if m[LARGE] < 32 and m[core] == 2:
            m[core + 14] = 1
            for i in range(31, 20, -1):      # a hero's shot on the core
                e = EN + i * 28
                if not m[e + 1] & 1 or m[e] == 1 and m[e + 1] & 0x10:
                    for k in range(28):
                        m[e + k] = 0
                    x = (m[core + 3] | m[core + 4] << 8) + 12
                    y = (m[core + 7] | m[core + 8] << 8) + 16
                    for k, v in {0: 1, 1: 0x17, 3: x & 255, 4: x >> 8, 7: y & 255, 8: y >> 8,
                                 14: 2, 16: 20, 25: 0x88, 26: 40}.items():
                        m[e + k] = v
                    break
        elif fell is None:
            fell = f
        pb.tick()
        white += all(c & WHITE == WHITE for c in floor(pb))
        if fell is not None and f > fell + 200:
            break
    check(fell is not None and white <= HELD and not m[DOOM],
          f"{name} killed under his strike: the floor is white for {white} frames, "
          f"doom state {m[DOOM]} after")
    pb.stop(save=False)


def cast(hero, wanted):
    """A mastered MAX up to the first frame of its near-white wash."""
    pb, _core = enter_boss(2, keep_open=True, hero=hero)
    m = pb.memory
    for _ in range(60):
        safe(pb)
        pb.tick()
    m[PL + 44] |= 7
    m[PL + 48] = m[PL + 49] = 4
    pb.button_press(UP)
    pb.tick()
    pb.button_press("a")
    for f in range(200):
        safe(pb)
        pb.tick()
        if f == 2:
            pb.button_release("a")
            pb.button_release(UP)
        if m[LIVE] == wanted and bright(pb):
            return pb
    raise AssertionError(f"hero {hero}: no near-white wash in a MAX")


def wash_held(hero, name, wanted):
    freezes = {
        "a hit-stop": lambda pb: (lambda: (safe(pb), pb.memory.__setitem__(HITSTOP, 3))),
        "the hero's death": lambda pb: (lambda: pb.memory.__setitem__(PL + 2, 0)),
        "a reward's ceremony": lambda pb: (lambda: (safe(pb), pb.memory.__setitem__(REWARD, 60))),
    }
    for what, make in freezes.items():
        pb = cast(hero, wanted)
        n = count(pb, make(pb))
        check(n <= HELD, f"{name}: {what} does not hold the MAX's pale room ({n} frames)")
        pb.stop(save=False)


def main():
    act_three()
    for stage, name in ((2, "Kiln King"), (3, "Rimeweaver"), (5, "Duskharrow")):
        strike_held(stage, name)
    killed(2, "Kiln King")
    killed(6, "Sun Golem")
    wash_held(0, "Wolfkin", 1)
    wash_held(2, "Corvin", 3)
    print(f"[white-screen] {'FAIL ' + str(failures) if failures else 'PASS'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
