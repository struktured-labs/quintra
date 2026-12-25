#!/usr/bin/env python3
"""The bullet kit in the ordinary rooms of stages 1 to 9 (#1766, bullet_stage.c).

- Each stage's table row, on the cart: a shot from one of the room's own
  monsters brings that stage's bullets, on that stage's beat. Stage 1 adds one
  slow gem every third shot; the count climbs to stage 9.
- Nothing on Easy, in a puzzle room, a mini-boss's room or a boss's, from a
  summoned body, or after stage 9.
- Always a way through: neighbours in a curtain fly at least 20 degrees apart,
  so at 64 px, the hero 6 px wide where it counts, every lane is 22 px. A lone
  aimed bullet flies only when the monster's own shot was aimed too, so never
  down a ring's gap.
- A bullet deals what the monster's shot deals, no more.
- The room volley (bullet_volley.c), in each stage's own first court: a monster
  sparks, and a quarter second or more later throws its stage's pattern, with a
  lane on the hero or right beside them, not a hole they can stand in. None in
  the first two seconds, from a body within 40 px, or on Easy.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with pyboy python scripts/test_bullet_rooms.py
"""
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_boss_identity import EN, PL, addr  # noqa: E402
from test_bullet_kit import (ENT, FAILS, ROOM_BODY, STYLES, Caller, arena, check, hold,  # noqa: E402
                             kit, put, quiet, wipe)

ROOT = Path(__file__).resolve().parent.parent
BEATEN, EASY = addr("_run_state") + 11, addr("_run_state") + 26
PUZZLE, BEAT, IS_BOSS = addr("_room_puzzle_kind"), addr("_kit_beat"), addr("_procgen_current_room_is_boss")
SRC = (ROOT / "src/game/bullet_stage.c").read_text()
ROWS = re.findall(r"(\d+), (\d+), (\d+), (0|KIT_\w+)( \| KIT_PETAL)?,?", SRC.split("rules[72] = {")[1].split("};")[0])
RULES = [[(int(e), int(s), int(n), STYLES.index(k[4:].lower()) if k != "0" else None)
          for e, s, n, k, _ in ROWS[i:i + 2]] for i in range(0, 18, 2)]
AT = (100, 70)


def shoot(pb, core, call, v=(0, 2), damage=1, boss=0):
    """The core's body, as an ordinary monster, fires slot 20 with velocity v."""
    m = pb.memory
    wipe(m)                          # nothing of the arena's own boss
    m[IS_BOSS] = boss
    b = EN + 20 * ENT
    for k, x in {0: 1, 1: 3, 3: AT[0], 7: AT[1], 10: v[0] & 255, 11: v[1] & 255, 12: 208,
                 13: 3, 14: 1, 16: 110, 25: 0x66, 26: damage}.items():
        m[b + k] = x
    m[addr("_kit_caster")], m[addr("_kit_wait")] = 0, 99      # the volley is tested on its own
    call.call(addr("_kit_echo"), (20, 1), ((core - EN) // ENT, 1))
    got = kit(m)
    m[IS_BOSS] = 1
    return got


def heading(m, slot):
    """Degrees clockwise from north of a kit bullet's 8.8 velocity."""
    b = EN + slot * ENT
    sx = lambda a: m[a] - 256 if m[a] > 127 else m[a]  # noqa: E731
    return math.degrees(math.atan2(sx(b + 10) + m[b + 5] / 256, -(sx(b + 11) + m[b + 9] / 256)))


def spacing(angles):
    """The narrowest lane between neighbours, in degrees."""
    a = sorted(x % 360 for x in angles)
    return min([(b - c) % 360 for b, c in zip(a[1:] + a[:1], a)] if len(a) > 1 else [360.0])


def place(m, angle, far=44):
    a = math.radians(angle)
    put(m, PL + 9, int(AT[0] + 3 + far * math.sin(a)) - 8)
    put(m, PL + 11, int(AT[1] + 3 - far * math.cos(a)) - 12)


def reset(m):
    wipe(m)
    m[BEAT] = m[BEAT + 1] = 0


def stage_rows(pb, core, call):
    m = pb.memory
    load = []
    for st, rules in enumerate(RULES):
        m[BEATEN] = st
        reset(m)
        place(m, 180)
        total, wrong, hurts = 0, [], set()
        beat = max(r[0] for r in rules) * 4
        for shot in range(1, beat + 1):
            wipe(m)
            got = shoot(pb, core, call, damage=2)
            want = {}
            for every, step, n, style in rules:
                if every and shot % every == 0:
                    live = n if step * n < 32 else n - 3        # a ring's gap
                    want[style] = want.get(style, 0) + live
            have = {}
            for s, v in got.items():
                have[v[2]] = have.get(v[2], 0) + 1
                hurts.add(m[EN + s * ENT + 26])
            total += len(got)
            if have != want:
                wrong.append((shot, have, want))
            quiet(pb, core)                             # the next pass
        load.append(total / beat)
        check(not wrong and hurts == {2},
              f"stage {st + 1}: {total / beat:.1f} more bullets a shot, as its rows say, at the "
              f"shot's own damage {hurts} {wrong[:2] or ''}")
    check(load[0] <= 0.4 and all(b >= a - 0.7 for a, b in zip(load, load[1:]))
          and load[8] >= 3, f"it climbs from stage 1 to 9: {[round(x, 1) for x in load]}")


def nothing(pb, core, call):
    m = pb.memory
    m[BEATEN] = 8
    place(m, 180)

    def fires(boss=0):
        reset(m)
        n = 0
        for _ in range(6):
            n += len(shoot(pb, core, call, boss=boss))
            wipe(m)
            quiet(pb, core)
        return n
    check(fires() > 0, "control: stage 9 fires")
    for what, a, v in (("on Easy", EASY, 1), ("in a puzzle room", PUZZLE, 1)):
        old = m[a]
        m[a] = v
        n = fires()
        m[a] = old
        check(n == 0, f"nothing more {what} ({n})")
    n = fires(boss=1)
    check(n == 0, f"nothing more in a Colossus's room ({n})")
    m[core + 1] &= 0xFF ^ ROOM_BODY
    n = fires()
    m[core + 1] |= ROOM_BODY
    check(n == 0, f"nothing more from a summoned body ({n})")
    call_src = [l for l in (ROOT / "src/game/projectile_enemy.c").read_text().splitlines()
                if "kit_echo(" in l]
    check(len(call_src) == 1 and "bosses_beaten < 9" in call_src[0],
          "one caller, and it stops after stage 9 (the table's end)")


def lanes(pb, core, call):
    m = pb.memory
    for st, rules in enumerate(RULES):
        m[BEATEN] = st
        near, gap, stray = 180.0, 360.0, 0
        alone = [r[3] for r in rules if r[2] == 1]
        for side in range(16):
            place(m, side * 22.5)
            line = math.degrees(math.atan2(m[PL + 9] + 8 - AT[0] - 3, -(m[PL + 11] + 12 - AT[1] - 3)))
            reset(m)
            for _ in range(max(r[0] for r in rules)):
                wipe(m)
                # a shot straight away from the hero: a ring's, not an aimed one
                a = math.radians(line + 180)
                came = []
                for s in shoot(pb, core, call, (round(2 * math.sin(a)), round(-2 * math.cos(a)))):
                    near = min(near, abs((heading(m, s) - line + 180) % 360 - 180))
                    came.append((kit(m)[s][2], heading(m, s)))
                    stray += came[-1][0] in alone
                gap = min([gap] + [spacing([h for k, h in came if k == style])
                                   for style in {k for k, _ in came}])
                quiet(pb, core)
        lone = any(r[2] == 1 for r in rules)
        many = any(r[2] > 1 for r in rules)
        if many:
            check(gap >= 20 and near <= 46, f"stage {st + 1}: lanes of {gap:.0f} degrees or more in "
                  f"each curtain, from every side (nearest bullet {near:.0f} off the hero's line)")
        if lone:
            check(stray == 0, f"stage {st + 1}: behind a shot flying away, no lone "
                  f"{STYLES[alone[0]]} ({stray})")
            # aimed: it comes, down the line
            place(m, 180)
            row = next(r for r in rules if r[2] == 1)
            reset(m)
            got = {}
            for _ in range(row[0]):
                wipe(m)
                got = {s: v for s, v in shoot(pb, core, call, (0, 2)).items() if v[2] == row[3]
                       and abs(abs(heading(m, s)) - 180) < 12}
                quiet(pb, core)
            check(len(got) == 1, f"stage {st + 1}: behind an aimed shot flies one "
                  f"{STYLES[row[3]]} down the line")


def wraps(pb, core, call):
    """A fast shot flying away, off the room's west edge: 8-bit arithmetic must
    not bring it in from the east, onto a hero 120 px that way."""
    m = pb.memory
    m[BEATEN] = 0                    # the gem behind every third aimed shot
    put(m, PL + 9, AT[0] + 3 + 107 - 8)
    put(m, PL + 11, AT[1] + 3 - 12)
    for vx, want in ((-3, 0), (3, 1)):
        reset(m)
        n = 0
        for _ in range(3):
            n += len(shoot(pb, core, call, (vx, 0)))
            quiet(pb, core)
        check(n == want, f"a shot flying {'at' if want else 'away from'} a hero 107 px east "
              f"brings {want} gem ({n})")


SILENT = ("easy", "a body 20 px away", "a puzzle room", "a summoned body", "after stage 9",
          "stopped at the spark", "muted at the spark", "dead at the spark", "a new room at the spark")


def volley(st, case=None):
    """Stage st's court, the hero standing still: every kit bullet that no
    monster's shot brought. case: one of SILENT, or "hit-stop"."""
    easy, near_by, puzzle = (case == c for c in SILENT[:3])
    from quintra_pyboy_env import QuintraPyBoyEnv
    f = ROOT / f"tmp/stage-states/quintra-stage-{st:02d}-court-corvin{'-easy' if easy else ''}.pyboy"
    env = QuintraPyBoyEnv(ROOT / "rom/working/quintra.gbc")
    env.load_state(str(f))
    m = env.pb.memory
    caster, waits = addr("_kit_caster"), addr("_kit_wait")
    status, sparks, sizes = addr("_enemy_status_kind"), 0, set()
    kinds = re.search(r"QSTATUS_NONE.*?}", (ROOT / "src/game/status.h").read_text(), re.S)[0]
    kinds = re.findall(r"QSTATUS_\w+", re.sub(r"//.*|/\*.*?\*/", "", kinds))
    stop, mute = kinds.index("QSTATUS_STOP"), kinds.index("QSTATUS_MUTE")
    src = (ROOT / "src/game/bullet_volley.c").read_text()
    row = re.findall(r"^ +(\d+), (\d+), (\d+), KIT_(\w+)( \| KIT_PETAL)?,? ", src, re.M)[st - 1]
    step, n, style = int(row[1]), int(row[2]), STYLES.index(row[3].lower())
    # As if the hero had just come in: a new room, and no wait left over.
    m[addr("_magic_room_serial")] = (m[addr("_magic_room_serial")] + 1) & 255
    m[waits] = 0
    old, volleys, warned, lit = set(kit(m)), 0, [], 0
    near, close, first, hurts, lane = 180.0, 999, None, set(), 360.0
    # Some first courts hold no suitable body on screen: stand a plain crawler
    # there as one of the room's own, and nothing else.
    for i in range(32):
        if m[EN + i * ENT] == 2:
            m[EN + i * ENT] = m[EN + i * ENT + 1] = 0
    b1 = EN + 9 * ENT
    room = (m[PL + 9] + (-64 if m[PL + 9] > 100 else 64), m[PL + 11] + (-24 if m[PL + 11] > 60 else 24))
    if near_by:
        room = (m[PL + 9] + 12, m[PL + 11] + 8)
    for k in range(ENT):
        m[b1 + k] = 0
    m[b1 + 12], m[b1 + 17], m[b1 + 25], m[b1 + 26] = 64, 3, 0x77, 3
    m[b1] = 2
    for frame in range(1500):
        hold(m)
        m[b1 + 3], m[b1 + 7], m[b1 + 14] = *room, 40
        m[b1 + 1] = m[b1 + 1] & (0xFF ^ ROOM_BODY) | 0x07 | (0 if case == SILENT[3] else ROOM_BODY)
        if case == SILENT[4]:
            m[BEATEN] = 9
        m[status + 9] = 0
        if m[caster] and case in SILENT[5:7]:
            m[status + 9], m[status + 32 + 9] = (stop if case == SILENT[5] else mute), 200
        m[b1] = 0 if m[caster] and case == SILENT[7] else 2
        if m[caster] and lit == 3 and case == SILENT[8]:
            m[addr("_magic_room_serial")] = (m[addr("_magic_room_serial")] + 1) & 255
        sparks += bool(m[caster]) and not lit
        if case == "hit-stop" and 1 <= lit <= 40:
            m[addr("_g_hitstop")] = 4
        m[PUZZLE] = int(puzzle)
        # Its own rule only: the monsters' shots bring nothing here.
        m[BEAT] = m[BEAT + 1] = 0
        if m[caster]:
            who = m[caster] - 1
        was, px, py = m[caster], m[PL + 9] + 8, m[PL + 11] + 12
        env.pb.tick()
        lit = lit + 1 if was else 0
        now = kit(m)
        if was and not m[caster] and any(i not in old for i in now):
            env.pb.tick(3)                       # fourteen bullets take over a frame
            now = kit(m)
        new = [i for i in now if i not in old and now[i][2] == style]
        if was and len(new) >= 2:
            volleys += 1
            sizes.add(len(new))
            warned.append(lit)
            first = frame if first is None else first
            b = EN + who * ENT
            line = math.degrees(math.atan2(px - m[b + 3] - (m[b + 25] >> 5),
                                           -(py - m[b + 7] - (m[b + 25] & 15) / 2)))
            close = min(close, abs(px - m[b + 3]) + abs(py - m[b + 7]))
            hurts |= {m[EN + i * ENT + 26] for i in new}
            lane = min(lane, spacing([heading(m, i) for i in new]))
            for i in new:
                near = min(near, abs((heading(m, i) - line + 180) % 360 - 180))
        old = set(now)
    env.close()
    if case in SILENT:
        late = case in SILENT[5:]                # these spark, and must not throw
        check(volleys == 0 and (sparks > 0) == late,
              f"stage {st}, {case}: no volley ({volleys}; {sparks} sparks)")
        return
    check(volleys >= 2 and min(warned) >= 15 and first >= 120 and near <= 34 and lane >= 20
          and close >= 40 and hurts == {2} and sizes == {n} and max(warned) <= 40,
          f"stage {st}{', ' + case if case else ''}: {volleys} volleys of {n} {STYLES[style]}s in 25 s, the first after "
          f"{(first or 0) / 60:.1f} s, warned {min(warned or [0])}-{max(warned or [0])} frames ahead, "
          f"lanes of {lane:.0f} degrees, the nearest bullet {near:.0f} off the hero's line, "
          f"never from under {close} px, each at half the body's damage {hurts}")


def main():
    check(len(ROWS) == 18, f"nine stages of two rows ({len(ROWS)})")
    pb, core = arena()
    quiet(pb, core, 30)
    pb.memory[core + 1] |= ROOM_BODY
    call = Caller(pb)
    stage_rows(pb, core, call)
    nothing(pb, core, call)
    lanes(pb, core, call)
    wraps(pb, core, call)
    pb.stop(save=False)
    for st in range(1, 10):
        volley(st)
    volley(6, "hit-stop")
    for case in SILENT:
        volley(9, case)
    print(f"\nbullet rooms: {'all checks passed' if not FAILS else f'{len(FAILS)} FAILED'}")
    sys.exit(bool(FAILS))


if __name__ == "__main__":
    main()
