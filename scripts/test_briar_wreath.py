#!/usr/bin/env python3
"""The Thorn Wreath (#1968, briar_wreath.c): Briar Crown's open mouth is wild.

On the cart, in every act, on Normal and Easy:
- thorns stand and fly only while her mouth is open, and all of it is gone the
  tick after she shuts, however she opened (forced openings, then a fight left
  to itself);
- every bullet stood in its place first, WR_STAND ticks, harmless;
- from any place round her a hero is clear of every thorn's lane within a step;
- the pocket is empty, and never in a wall, her live hedge or the bramble;
- ten sprites a line, the bullet cap, and no slower than her volleys;
- Easy: five thorns, no petals, blades from Act III only.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with pyboy python scripts/test_briar_wreath.py
"""
import collections
import math
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from test_boss_identity import EN, PL, addr, enter_boss  # noqa: E402
from test_bullet_kit import hold, put  # noqa: E402

BLOOM, ACT, FORCE = addr("_br_bloom"), addr("_boss_act"), addr("_bb_force")
PHASE, CLOCK, GAP = addr("_wr_phase"), addr("_wr_t"), addr("_wr_gap")
COUNT = addr("_wr_count")
LIVE, PASSES = addr("_serpent_body_live"), addr("_loop_frame_counter")
REST, THORNS, BLADES, PETALS = 1, 2, 3, 4
STATE = 15
HEAD = (ROOT / "src/game/briar_wreath.h").read_text()
STAND = int(re.search(r"#define WR_STAND\s+(\d+)", HEAD)[1])
TAG, KIT = 0xB2, 0xD1
SEEN, STEP = 21, 9                      # ticks an average player needs, and has
FAILS = []
# Frames a pass her volleys may cost, by act (test_briar_volley.py's pace).
PACE = (1.20, 1.27, 1.37, 1.44)


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        FAILS.append(what)


def hers(m, core):
    """Slot -> (type, x, y, style, vx, vy) of all she has up; type 4 stands."""
    out, e = {}, m[EN:EN + 32 * 28]
    if not m[BLOOM]:
        return {i: (e[i * 28], 0, 0, e[i * 28 + 15], 0, 0) for i in range(32) if e[i * 28] in (1, 4) and e[i * 28 + 1] & 1 and e[i * 28 + 22] == TAG}
    for i in range(32):
        r = e[i * 28:i * 28 + 28]
        # A frame can end between a shot of hers and its mark: such a bullet
        # is hers from the next frame, when it carries the mark.
        if r[0] in (1, 4) and r[1] & 1 and r[22] == TAG:
            sx = [v - 256 if v > 127 else v for v in (r[10], r[11])]
            t = (r[0], r[3] + 4, r[7] + 4, r[15], sx[0] + r[5] / 256, sx[1] + r[9] / 256)
            if r[0] == 4 or t[4] or t[5]:          # half made: the next frame has it
                out[i] = t
    return out


def lane_step(points, centre):
    """The longest walk, in px, out of every thorn's lane, from any place a
    hero can hit her from (28 to 40 px, all round)."""
    lanes = [(x, y, *(c / math.hypot(vx, vy) for c in (vx, vy))) for x, y, vx, vy in points]

    def hit(x, y):
        for lx, ly, ux, uy in lanes:
            along = (x - lx) * ux + (y - ly) * uy
            if along > -5 and abs((x - lx) * uy - (y - ly) * ux) < 6:
                return True
        return False
    worst = 0
    for a in range(0, 360, 5):
        for r in (28, 34, 40):
            x, y = centre[0] + r * math.sin(math.radians(a)), centre[1] - r * math.cos(math.radians(a))
            for step in range(0, 20):
                if any(not hit(x + step * dx, y + step * dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                    break
            worst = max(worst, step)
    return worst


def fight(easy, act):
    pb, core = enter_boss(1, keep_open=True, clock=777, easy=easy)[:2]
    m, name = pb.memory, f"{'Easy' if easy else 'Normal'} act {act + 1}"
    share = (100, 70, 45, 20)[act]
    for _ in range(330):
        hold(m)
        m[core + 14] = max(1, m[core + 23] * share // 100)
        pb.tick()
    m[FORCE] = 0xFF
    late, standing, short, count, styles = 0, {}, [], collections.Counter(), collections.Counter()
    steps, bad, inside, lines, cap = [], [], 0, 0, 0
    passes = {True: [0, 0], False: [0, 0]}
    shut_for, prev, kind, stood_gap = 0, {}, REST, 0
    for frame in range(4200):
        cycle = frame % 300
        if cycle == 0:
            m[BLOOM] = 190
        if cycle > 200:
            m[BLOOM] = 0
        hold(m)
        m[core + 14] = max(1, m[core + 23] * share // 100)
        spot = ((40, 40), (150, 40), (150, 90), (40, 90))[frame // 500 & 3]
        put(m, PL + 9, spot[0])
        put(m, PL + 11, spot[1])
        was = m[PASSES]
        pb.tick()
        ticks = (m[PASSES] - was) & 255
        opened = bool(m[BLOOM])
        passes[opened][0] += 1
        passes[opened][1] += ticks
        up = hers(m, core)
        shut_for = 0 if opened else shut_for + ticks
        if shut_for > 1:
            late += len(up)
        if m[ACT] != act:
            continue
        cap = max(cap, sum(m[EN + i * 28] == 1 and m[EN + i * 28 + 23] == KIT for i in range(32)))
        # Lines, off the OAM the screen shows.
        rows = collections.Counter()
        oam = m[0xFE00:0xFEA0]
        for i in range(0, 160, 4):
            if 0 < oam[i + 1] < 168:
                rows.update(range(max(oam[i], 16), min(oam[i] + 8, 160)))
        if opened:
            lines = max(lines, max(rows.values(), default=0))
        phase = m[PHASE]
        if phase == THORNS and any(t[0] == 4 for t in up.values()):
            stood_gap = m[GAP]
        if phase in (THORNS, BLADES) and m[CLOCK] > STAND - 3 and kind != phase:
            n = sum(t[0] == 4 for t in up.values())
            count[(phase, n)] += 1
            if phase == THORNS:
                # The pocket, as a hero's feet box at arm's length.
                a = math.radians(m[GAP] * 45 + 22.5)
                cx, cy = m[core + 3] + 16, m[core + 7] + 13
                x, y = cx + 32 * math.sin(a), cy - 31 * math.cos(a)
                if not (14 <= x <= 210 and 15 <= y <= 126):
                    bad.append((frame, "wall", round(x), round(y)))
                for tx in (int(x - 4) >> 3, int(x + 4) >> 3):
                    for ty in (int(y - 4) >> 3, int(y + 4) >> 3):
                        if m[LIVE + ty * 4 + (tx >> 3)] >> (tx & 7) & 1:
                            bad.append((frame, "hedge", tx, ty, round(x), round(y), m[CLOCK], m[core + STATE]))
                        at = 0x9800 + (ty & 31) * 32 + (tx & 31)
                        if act == 3 and 9 <= m[0, at] <= 11 and m[1, at] & 15 == 14:
                            bad.append((frame, "bramble", tx, ty))
        kind = phase
        for i, t in up.items():
            if t[0] == 4:
                standing[i] = standing.get(i, 0) + ticks if prev.get(i, (0,))[0] == 4 else ticks
        new = [t for i, t in up.items() if t[0] == 1 and prev.get(i, (0,))[0] != 1]
        if new:
            styles.update(t[3] for t in new)
            stood = [standing.get(i, 0) for i, t in prev.items() if t[0] == 4]
            short += [s for s in stood if s < STAND - 1]
            if not stood:
                short.append(0)
            thorns = [(t[1], t[2], t[4], t[5]) for t in new if t[3] == 0 and (t[4] or t[5])]
            if thorns:
                centre = (m[core + 3] + 16, m[core + 7] + 13)
                steps.append(lane_step(thorns, centre))
                g = stood_gap * 45 + 22.5        # the pocket as it stood
                inside += sum(abs((math.degrees(math.atan2(vx, -vy)) - g + 180) % 360 - 180) < 40
                              for _, _, vx, vy in thorns)
        prev = up
    pb.stop(save=False)
    rounds = sum(v for (p, _), v in count.items() if p == THORNS)
    blades = [n for p, n in count if p == BLADES]
    check(rounds >= 12 and late == 0, f"{name}: {rounds} wreaths, {late} of her sprites up after she shut")
    check(not short, f"{name}: every bullet stood {STAND} ticks first ({short[:5]})")
    check(steps and max(steps) <= STEP and STAND >= SEEN + max(steps),
          f"{name}: out of any lane in {max(steps, default=99)} px")
    check(not bad and not inside, f"{name}: the pocket is empty and a hero can stand in it ({bad[:3]}, {inside} thorns)")
    check(lines <= 10 and cap <= (12 if easy else 18), f"{name}: {lines} sprites on a line, {cap} bullets")
    most = max((n for p, n in count if p == THORNS), default=0)
    want = {0} | ({3} if act >= (2 if easy else 1) else set()) | ({5} if act == 2 and not easy else set())
    check(most == (5 if easy else 6) and set(styles) == want and max(blades, default=0) ==
          (0 if 3 not in want else 3 if act == 3 else 2), f"{name}: {most} thorns, blades {sorted(blades)}, styles {dict(styles)}")
    pace = [passes[o][0] / max(1, passes[o][1]) for o in (True, False)]
    check(pace[0] <= max(pace[1] * 1.05, PACE[act]), f"{name}: {pace[0]:.2f} frames a pass open, {pace[1]:.2f} shut "
          f"(her volleys' budget {PACE[act]})")


def harmless():
    """A hero standing where the thorns stand, on all eight sides, is not hurt
    until they fly."""
    pb, core = enter_boss(1, keep_open=True, clock=777)[:2]
    m, early, hits, stay, near = pb.memory, 0, 0, 0, 0
    m[FORCE] = 0xFF
    for frame in range(5400):
        m[core + 14] = m[core + 23]
        if frame % 200 == 0:
            m[BLOOM] = 190
        for i in range(32):                        # nothing else may hurt
            e = EN + i * 28
            if e != core and (m[e] == 2 or m[e] == 1 and m[e + 22] != TAG):
                m[e] = m[e + 1] = 0
        up = [t for t in hers(m, core).values() if t[0] == 4]
        if up and m[PHASE] == THORNS:
            t = up[frame // 200 % len(up)]
            put(m, PL + 9, t[1] - 8)
            put(m, PL + 11, t[2] - 12)
            stay = 12
        elif stay:
            stay -= 1
        else:
            put(m, PL + 9, 200)
            put(m, PL + 11, 100)
        # Flown clear of her, a thorn hurts: stand in its way.
        away = [t for t in hers(m, core).values() if t[0] == 1
                and abs(t[1] - m[core + 3] - 16) + abs(t[2] - m[core + 7] - 13) > 36 and 24 < t[1] < 200 and 24 < t[2] < 116]
        if away and not stay:
            put(m, PL + 9, int(away[0][1] + away[0][4] * 4) - 8)
            put(m, PL + 11, int(away[0][2] + away[0][5] * 4) - 12)
        m[PL + 15], m[PL + 2] = 0, m[PL + 1]
        flying = any(t[0] == 1 for t in hers(m, core).values())
        if abs(m[PL + 9] + 8 - m[core + 3] - 16) < 18 and abs(m[PL + 11] + 12 - m[core + 7] - 13) < 18:
            near = 4                               # her own body: it hurts, and throws
        lx, ly = (m[PL + 9] + 8) >> 3, (m[PL + 11] + 12) >> 3
        if m[LIVE + ly * 4 + (lx >> 3)] >> (lx & 7) & 1:
            near = 4                               # so does her live hedge
        near -= near > 0
        pb.tick()
        lx, ly = (m[PL + 9] + 8) >> 3, (m[PL + 11] + 12) >> 3
        if m[LIVE + ly * 4 + (lx >> 3)] >> (lx & 7) & 1:
            near = max(near, 1)                    # it grew under the hero this tick
        if m[PL + 2] < m[PL + 1] and not near:
            if flying or any(t[0] == 1 for t in hers(m, core).values()):
                hits += 1
            elif up:
                early += 1
    pb.stop(save=False)
    check(early == 0 and hits >= 2, f"standing thorns: {early} hits, flying ones {hits}")


def natural():
    """A fight left to itself: wreaths, and none while she is shut."""
    pb, core = enter_boss(1, keep_open=True, clock=777)[:2]
    m, wreaths, late, was, shut_for, clock = pb.memory, collections.Counter(), 0, REST, 0, 0
    for frame in range(9000):
        hold(m)
        m[core + 14] = max(1, m[core + 23] * (100, 70, 45, 20)[frame // 2250] // 100)
        spot = ((40, 40), (150, 40), (150, 90), (40, 90))[frame // 300 & 3]
        put(m, PL + 9, spot[0])
        put(m, PL + 11, spot[1])
        clock = m[PASSES]
        pb.tick()
        shut_for = 0 if m[BLOOM] else shut_for + ((m[PASSES] - clock) & 255)
        late += len(hers(m, core)) if shut_for > 1 else 0
        wreaths[m[core + STATE]] += m[PHASE] == THORNS and was != THORNS
        was = m[PHASE]
    pb.stop(save=False)
    check(sum(wreaths.values()) >= 4 and late == 0, f"left to herself: wreaths by state {dict(+wreaths)}, {late} while shut")


def main():
    art = subprocess.run([sys.executable, str(ROOT / "scripts/gen_briar_wreath.py"), "--check"]).returncode
    check(art == 0, "her tiles are the generator's")
    for easy in (False, True):
        for act in range(4):
            fight(easy, act)
    harmless()
    natural()
    print(f"[briar-wreath] FAIL {len(FAILS)}" if FAILS else
          "[briar-wreath] PASS wild while her mouth is open, readable, and gone as she shuts")
    return bool(FAILS)


if __name__ == "__main__":
    sys.exit(main())
