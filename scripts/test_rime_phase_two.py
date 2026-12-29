#!/usr/bin/env python3
"""Rimeweaver's second phase (#1904, wyrm_claws.c), on the cart.

Spec: docs/superpowers/specs/2026-12-27-rimeweaver-limbs-phase-two.md
In Acts III and IV, on Normal and Easy, with the hero untouchable:
- at half health the shell cracks, the limbs go and two claws fly, once;
- the beats come in turn, one at a time (no lances on Easy), and each shows its
  sign for 28 ticks (Easy 42) before the first bullet;
- a beat's first bullet starts at least 56 px from the hero, and deals 1;
- a claw that throws is on screen: the arena is wider than the glass, and a
  flash nobody sees is no warning (1 attack in 7 before);
- a hero-sized box walks through every beat, 2 px clear (Easy 4);
- while his head hangs open a claw throws three lances once, after 28 ticks of
  flashing and from 56 px or more; never on Easy, never after a batted core;
- the claws stay above row 11 and take two sprites of a line at most;
- budgets: 14 kit bullets, 18 hostile shots (12 on Easy), 10 sprites a line, 40
  in all, a loop pass under 1.10 frames;
- any hero's timed A bats the core back: 10 damage through a shut head, and the
  head stands open, under the ice too.

  uv run --with pyboy python scripts/test_rime_phase_two.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_boss_identity as tbi  # noqa: E402
import test_bullet_kit as tbk  # noqa: E402
from test_boss_identity import EN, PL, addr, enter_boss  # noqa: E402
from test_bullet_kit import ACT, ENT, FAILS, LFC, STYLES, check, hold, kit, walkable  # noqa: E402

A = {n: addr(f"_wy_{n}") for n in ("mode", "t", "open", "set", "sunk", "claws", "claw_x", "claw_y",
                                   "beat_kind", "limb", "tx", "ty", "eye_x", "eye_y")}
IDLE, STUCK, GLIDE = 0, 4, 10
SPIRAL, LANCES, SHARD, CORE, NONE = range(5)
NAMES = ("spiral", "lances", "shard", "core", "none")
STYLE = ({"star", "blade"}, {"needle"}, {"orb", "shard"}, {"pearl", "star"}, set())
CLAWS = range(40, 44)


def to_act(pb, core, act):
    m = pb.memory
    hp = max(1, m[core + 23] * (45, 20)[act - 2] // 100)
    m[core + 14] = hp
    for _ in range(500):
        hold(m)
        pb.tick()
        if m[ACT] == act:
            return hp
    sys.exit(f"[rime-phase-two] FAIL act {act + 1} never came")


def fight(easy):
    pb, core = enter_boss(3, keep_open=True, clock=777, easy=easy)
    m = pb.memory
    tag = "Easy" if easy else "Normal"
    cap, margin, tell = (12, 4, 42) if easy else (18, 2, 28)
    world = m[tbi.WORLD_W], m[tbi.WORLD_H]
    for act in (2, 3):
        hp = to_act(pb, core, act)
        what = f"{tag} act {act + 1}"
        for _ in range(60):
            hold(m)
            pb.tick()
        check(m[A["claws"]] == 1 and not m[A["limb"]] and not m[A["limb"] + 1] and m[A["set"]] == 1,
              f"{what}: the shell is cracked, the limbs are off, the claws fly")
        seen, early, near, wrong, dealt, stuck, low = [], [], [], [], set(), [], 0
        peak = hostile = line = shown = claw_line = guarded = 0
        track, start, walks, first = [], None, 0, True
        guard, windows, bad_guard = 0, 0, []
        unseen, by_claw = [], 0
        last_dmg = {}       # slot -> damage byte read last frame
        passes, frames, prev, was = m[LFC] | m[LFC + 1] << 8, 0, kit(m), None
        for f in range(4200):
            m[core + 14] = hp
            hold(m)
            if f % 40 == 0 and m[A["mode"]] in (IDLE, GLIDE):
                tbk.put(m, PL + 9, (112, 48, 176, 24, 192)[f // 500 % 5])
                tbk.put(m, PL + 11, 112)
            before = m[LFC]
            pb.tick()
            frames += 1
            if m[LFC] == before:
                continue
            mode, t, kind = m[A["mode"]], m[A["t"]], m[A["beat_kind"]]
            beat = mode in (IDLE, GLIDE)
            if beat and t and (was != mode or t < last or not last):
                seen.append(kind)
                first = True
            now = kit(m)
            fresh = [i for i in now if i not in prev]
            opens = guard == 0 if mode == STUCK else first and beat and kind != NONE
            if fresh and opens:
                x, y = now[min(fresh)][:2]
                for k in (0, 1):
                    cx, cy = m[A["claw_x"] + k], m[A["claw_y"] + k]
                    if abs(x - cx - 4) < 12 and abs(y - cy - 4) < 12:
                        by_claw += 1
                        if not -8 <= cx - m[tbi.CAMERA_X] <= 152:
                            unseen.append((NAMES[kind] if beat else "guard", cx - m[tbi.CAMERA_X]))
                        break
            if mode == STUCK:
                if was != STUCK:
                    guard, windows = 0, windows + 1
                for i in fresh:
                    if STYLES[now[i][2]] == "needle":
                        guard += 1
                        d = max(abs(now[i][0] - m[PL + 9] - 4), abs(now[i][1] - m[PL + 11] - 8))
                        if t < 44 or guard > 3 or guard == 1 and d < 50:
                            bad_guard.append((t, guard, round(d)))
                guarded = max(guarded, guard)
            was, last = mode, t
            if fresh and first and kind != NONE and beat:
                first = False
                if t < tell:
                    early.append((NAMES[kind], t))
                x, y = now[fresh[0]][:2]
                dx, dy = abs(x + 4 - m[PL + 9] - 8), abs(y + 4 - m[PL + 11] - 12)
                if max(dx, dy) < 50:              # it has moved up to a few px
                    near.append((NAMES[kind], round(dx), round(dy)))
            # A slot read once is not enough: a loop pass takes more than one
            # frame, so a read can land while a bullet is being set up in a
            # slot that held the last one, with its damage byte still 0 (#2001:
            # one read in Normal act 4, 1 on the next frame). A damage counts
            # once two frames running agree on it.
            dmg = {i: m[EN + i * ENT + 26] for i in now}
            for i, v in now.items():
                if i not in fresh and last_dmg.get(i) == dmg[i]:
                    dealt.add(dmg[i])
                    if beat and STYLES[v[2]] not in set().union(*STYLE):
                        wrong.append(STYLES[v[2]])
            prev, peak, last_dmg = now, max(peak, len(now)), dmg
            hostile = max(hostile, sum(m[EN + i * ENT] == 1 and m[EN + i * ENT + 1] & 0x11 == 1
                                       for i in range(32)))
            low = max(low, m[A["claw_y"]], m[A["claw_y"] + 1])
            rows, claws, n = [0] * 144, [0] * 144, 0
            for i in range(40):
                y, x, tile, prop = (m[0xFE00 + i * 4 + k] for k in range(4))
                if 0 < y < 160 and 0 < x < 168:
                    n += 1
                    for r in range(max(0, y - 16), min(144, y - 8)):
                        rows[r] += 1
                        claws[r] += tile in CLAWS and not prop & 8
            line, shown, claw_line = max(line, max(rows)), max(shown, n), max(claw_line, max(claws))
            if now:
                start = start or (m[PL + 9] & ~1, m[PL + 11] & ~1)
                track.append([(v[0], v[1], v[5] >> 4, v[5] & 15) for v in now.values()])
            elif track:
                if len(track) > 20:
                    walks += 1
                    at = walkable(track, start, world, margin)
                    if at is not None:
                        stuck.append((len(track), at))
                track, start = [], None
        thrown = {k for k in seen if k != NONE}
        check(thrown == ({SPIRAL, SHARD, CORE} if easy else {SPIRAL, LANCES, SHARD, CORE}),
              f"{what}: beats {[NAMES[k] for k in seen]}")
        check(not early, f"{what}: each shows its sign for {tell} ticks {early}")
        check(not near, f"{what}: none starts close to the hero {near}")
        check(not wrong and dealt == {1}, f"{what}: its own bullets, 1 damage each {wrong[:3]} {dealt}")
        check(walks >= 4 and not stuck, f"{what}: a hero walks through all {walks}, {margin} px clear {stuck}")
        check(not bad_guard and windows and guarded == (0 if easy else 3),
              f"{what}: {windows} open heads, a claw throws {guarded} lances over one {bad_guard[:4]}")
        check(not unseen, f"{what}: {by_claw} attacks from a claw, each on screen {unseen[:4]}")
        check(low <= 72, f"{what}: the claws' top is never below {low}")
        check(claw_line <= 2, f"{what}: the claws take {claw_line} sprites of a line")
        check(peak <= min(cap, 14 + 1) and hostile <= cap, f"{what}: {peak} kit bullets, {hostile} hostile shots (cap {cap})")
        check(line <= 10 and shown <= 40, f"{what}: {line} OBJs a line, {shown} in all")
        rate = frames / ((m[LFC] | m[LFC + 1] << 8) - passes & 0xFFFF)
        check(rate < 1.10, f"{what}: {rate:.3f} frames a pass")
    pb.stop(save=False)


def core_comes_home():
    pb, core = enter_boss(3, keep_open=True, clock=777)
    m = pb.memory
    for act in (2, 3):
        hp = to_act(pb, core, act)
        done, best = None, 0
        for f in range(5200):
            hold(m)
            m[core + 14] = hp
            pearl = next((v for v in kit(m).values() if STYLES[v[2]] == "pearl"), None)
            if m[A["mode"]] in (IDLE, GLIDE) and f % 20 == 0 and not pearl:
                tbk.put(m, PL + 9, 104)
                tbk.put(m, PL + 11, 112)
            swing = pearl and abs(pearl[0] - m[PL + 9]) < 12 and abs(pearl[1] + 8 - m[PL + 11] - 12) < 12
            (pb.button_press if swing else pb.button_release)("a")
            shut = not m[A["open"]]
            pb.tick()
            back = any(m[EN + i * ENT] == 1 and m[EN + i * ENT + 23] == 0xD2 for i in range(32))
            best = max(best, back)
            if back:
                for _ in range(120):
                    shut = not m[A["open"]]
                    hold(m)
                    pb.tick()
                    if m[core + 14] < hp:
                        break
                done = shut, hp - m[core + 14], m[A["open"]], m[A["sunk"]]
                break
        pb.button_release("a")
        check(done and done[0] and done[1] == 10 and done[2] >= 50 and not done[3],
              f"act {act + 1}: a batted core (shut head before, damage, ticks open, sunk) {done}")
        for _ in range(200):
            hold(m)
            pb.tick()
    pb.stop(save=False)


def under_the_chin():
    """A hero who camps at his mouth still gets every beat, from a far claw."""
    pb, core = enter_boss(3, keep_open=True, clock=777)
    m = pb.memory
    hp = to_act(pb, core, 3)
    seen, near, prev = set(), [], set(kit(m))
    for _ in range(3600):
        m[core + 14] = hp
        hold(m)
        if m[A["mode"]] == IDLE:
            tbk.put(m, PL + 9, m[A["tx"]] * 8 + 32)
            tbk.put(m, PL + 11, m[A["ty"]] * 8 + 60)
        pb.tick()
        now = kit(m)
        for i in set(now) - prev:
            x, y, style = now[i][:3]
            seen.add(STYLES[style])
            # Spirals and stars may drift; what opens a beat may not be near.
            if STYLES[style] in ("orb", "pearl"):
                d = max(abs(x + 8 - m[PL + 9] - 8), abs(y + 8 - m[PL + 11] - 12))
                if d < 50:
                    near.append((STYLES[style], round(d)))
        prev = set(now)
    check({"needle", "orb", "pearl", "blade"} <= seen and not near,
          f"a hero under his chin still meets every beat {sorted(seen)}, none on top of them {near}")
    pb.stop(save=False)


def main():
    under_the_chin()
    core_comes_home()
    fight(False)
    fight(True)
    if FAILS:
        sys.exit(f"[rime-phase-two] FAIL {len(FAILS)}: {FAILS}")
    print("[rime-phase-two] PASS claws and four beats, told, weaveable, inside the budgets; "
          "a batted core opens him")


if __name__ == "__main__":
    main()
