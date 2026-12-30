#!/usr/bin/env python3
"""Live-ROM contract for the Sun Golem's overhaul, the stage-7 Colossus (#1583).

Spec: docs/superpowers/specs/2026-12-19-sun-golem-overhaul.md
  - Normal: SG_HP; four acts at 75 / 50 / 25%, SG_PHASE_HP added at each;
  - Sun Idols (Acts II and IV): they push out of their sockets, fire beams,
    break under hero shots and leave a heart;
  - the Solar Judgment: the Doom Strike with the two shadows under the
    raised fists as its safe rectangles; off them the hero is left on one
    heart, in one untouched; the heart then takes hits double; both fists
    struck in the omen turn it into a half strike (2 damage); Easy never
    kills; outside the open window the heart's stone takes a third;
  - Sunfall meteors (Act II) on the hero's trail, never under the feet;
  - the Solar Grid (Act III): only the warned parity burns, never on the
    torso or a pillar; the burn hurts and stumbles the hero out; the floor
    comes back cell for cell;
  - the pillars (Act III) stop a hostile shot and not the hero's; standing,
    they are walls to the hero from every side (#1741), one that lands on the
    hero puts them beside it, no meteor ever paints one over, every floor
    cell still reaches a shadow in time, and the kill leaves nothing solid;
  - Act IV: the torso cracks and walks, the floor back behind it, the core
    with it, a hero in its way pushed out;
  - the kill: no grid, patch or idol left; the wreck where it stopped,
    unchanged through a Pack round trip.
"""
import re
from pathlib import Path

from test_boss_identity import EN, PL, addr, enter_boss, put16
from quintra_tmp import tmp_path
from quintra_vram import vram

ROOT = Path(__file__).resolve().parent.parent
SRC = (ROOT / "src/game/sun_golem.c").read_text()
HDR = (ROOT / "src/game/sun_golem.h").read_text()
GH_HDR = (ROOT / "src/game/golem_huge.h").read_text()
X, Y, HP, MAXHP = 3, 7, 14, 23
PLAYER_HP = PL + 2
IFRAMES = PL + 15
ENT_PROJECTILE, ENT_PICKUP = 1, 3

SOAK_CARRY = addr("_colossus_soak_carry")

def const(name, src=HDR):
    return int(re.search(rf"#define {name} +\(?(\d+)", src).group(1))


SS = {m.group(1): int(m.group(2))
      for m in re.finditer(r"#define SS_(\w+) +(\d+)", SRC)}
PIL_X = [const("SG_PIL_X0"), const("SG_PIL_X1")]
PIL_Y = const("SG_PIL_Y")
IDOL_PX = [int(v) for v in re.search(r"idol_px\[2\] = \{ *(\d+), *(\d+)", SRC).groups()]
IDOL_PY = int(re.search(r"#define IDOL_PY (\d+)", SRC).group(1))
LAY = re.search(r"sg_lay_x\[3\]\[2\] = \{(.*?)\};", SRC, re.S).group(1)
LAY_X = [tuple(int(v) for v in p) for p in re.findall(r"\{ *(\d+), *(\d+) *\}", LAY)]
LAY_Y = int(re.search(r"sg_lay_y = (\d+)", SRC).group(1))
SW, SH = const("SG_SHADOW_W"), const("SG_SHADOW_H")
# golem_huge.h: the 8x8-tile torso centred in the 28-wide arena, row 1.
GH_W = GH_H = 8
GH_X0, GH_Y0 = (28 - GH_W) // 2, const("GH_Y0", GH_HDR)
SUN = addr("_sun_state")
SG = {n: addr(f"_sg_{n}") for n in ("mode", "layout", "open", "hold", "live")}
BOSS_ACT = addr("_boss_act")
DOOM = addr("_reach_queue") + 614
SCRATCH = addr("_reach_queue") + 646      # SCRATCH_GOLEM (spawn_reach.h)
BF_KIND = addr("_bf_kind")
BF = {n: addr(f"_bf_{n}") for n in ("tx", "ty")}
GRID = (1, 2, 26, 13)                      # x0, y0, w, h (sun_golem.c)
CRACK_CELLS = [(2, 2), (5, 2), (3, 3), (4, 4), (2, 5), (5, 6)]


def s(pb, name):
    return pb.memory[SUN + SS[name]]


def s16(pb, name):
    return pb.memory[SUN + SS[name]] | pb.memory[SUN + SS[name] + 1] << 8


def fist(pb, k):
    return [pb.memory[SCRATCH + k * 5 + i] for i in range(5)]   # x, y, h, state, timer


def walk(pb):
    w = pb.memory[SCRATCH + 10]
    return w - 256 if w > 127 else w


def box_x(pb):
    return pb.memory[SCRATCH + 15]            # gh_box_x (golem_huge.h)


def bg(pb, bank, x, y):
    return vram(pb, bank, 0x9800 + y * 32 + x)


def shot(pb, name):
    pb.screen.image.save(tmp_path(f"sun_golem_{name}.png"))


def hold(pb, hp=8):
    pb.memory[IFRAMES] = 255
    pb.memory[PLAYER_HP] = max(pb.memory[PLAYER_HP], hp)


def calm(pb):
    """No Judgment, no grid, no meteor: a probe of something else."""
    hold(pb)
    put16(pb, SUN + SS["SINCE"], 0)
    put16(pb, SUN + SS["MET_CD"], 600)
    if not pb.memory[SUN + SS["GRID"]]:
        put16(pb, SUN + SS["GRID_CD"], 600)


def run(pb, n, each=None):
    for _ in range(n):
        if each:
            each(pb)
        pb.tick()


def until(pb, cond, limit, each=None):
    for _ in range(limit):
        if cond():
            return True
        if each:
            each(pb)
        pb.tick()
    return cond()


def place_feet(pb, fx, fy):
    put16(pb, PL + 9, fx - 8)
    put16(pb, PL + 11, fy - 12)


def plant(pb, x, y, damage=3, hero=True):
    """One stationary shot at (x, y), planted from slot 31 down (PyBoy
    mid-frame writes); returns its entity address."""
    m = pb.memory
    for i in range(31, -1, -1):
        e = EN + i * 28
        if m[e + 1] & 1:
            continue
        for j in range(28):
            m[e + j] = 0
        m[e] = ENT_PROJECTILE
        m[e + 1] = 0x17 if hero else 0x07
        put16(pb, e + 3, x)
        put16(pb, e + 7, y)
        m[e + 14] = 1
        m[e + 16] = 120
        m[e + 25] = 0xEE
        m[e + 26] = damage
        return e
    raise AssertionError("no free slot for a shot")


def core_xy(pb, boss):
    m = pb.memory
    return (m[boss + X] | m[boss + X + 1] << 8), (m[boss + Y] | m[boss + Y + 1] << 8)


def hit_core(pb, boss, damage):
    """The HP one planted hero shot takes off the heart."""
    m = pb.memory
    m[boss + 24] = 0                       # ai_data[7]: the hit flash
    before = m[boss + HP]
    cx, cy = core_xy(pb, boss)
    e = plant(pb, cx + 14, cy + 14, damage)
    until(pb, lambda: not m[e + 1] & 1, 20, calm)
    return before - m[boss + HP]


def to_act(pb, boss, act):
    m = pb.memory
    mx = m[boss + MAXHP]
    m[boss + HP] = mx * (4 - act) // 4 - 2
    run(pb, 4, calm)
    assert m[BOSS_ACT] == act and s(pb, "ACT") == act, (
        f"no act {act}: boss_act {m[BOSS_ACT]}, sun act {s(pb, 'ACT')}")


def force_judgment(pb):
    put16(pb, SUN + SS["SINCE"], 1300)
    return until(pb, lambda: pb.memory[SG["mode"]] == 1, 600,
                 lambda pb: (hold(pb), put16(pb, SUN + SS["MET_CD"], 600)))


FAR = (13 * 8 + 4, 13 * 8 + 4)              # under no shadow, clear of the torso


def off_shadow(pb, hp=8):
    pb.memory[IFRAMES] = 0
    pb.memory[PLAYER_HP] = hp
    place_feet(pb, *FAR)
    put16(pb, SUN + SS["MET_CD"], 600)


def strike(pb, each):
    """Run the omen to its strike (sg_mode 2), each() while it is live."""
    return until(pb, lambda: pb.memory[SG["mode"]] == 2, 400,
                 lambda pb: each(pb) if pb.memory[DOOM + 1] > 2 else None)


def test_acts_idols(report):
    pb, boss = enter_boss(6, keep_open=True)
    m = pb.memory
    run(pb, 20, calm)
    assert m[boss + MAXHP] == const("SG_HP") and m[boss + HP] == const("SG_HP"), (
        f"Normal HP drifted: {m[boss + HP]}/{m[boss + MAXHP]}")
    assert m[SG["live"]] and s(pb, "ACT") == 0, "the temple is not live in Act I"
    assert not s(pb, "IDOL") and not m[SUN + SS["IDOL"] + 1], "idols in Act I"
    mx = m[boss + MAXHP]
    to_act(pb, boss, 1)
    want = min(255, mx * 3 // 4 - 2 + const("SG_PHASE_HP"))
    assert m[boss + HP] >= want - 1, f"no phase HP: {m[boss + HP]} < {want}"
    idols = lambda: [m[SUN + SS["IDOL"] + k] for k in range(2)]
    assert until(pb, lambda: idols() == [2, 2], const("SG_IDOL_WARN") + 10, calm), (
        f"the idols never woke: {idols()}")
    shot(pb, "idols")
    # Beams: hostile shots born at an idol.
    born = set()
    for _ in range(const("SG_IDOL_FIRE") + 20):
        calm(pb)
        pb.tick()
        for i in range(32):
            e = EN + i * 28
            if m[e] == ENT_PROJECTILE and m[e + 1] & 1 and not m[e + 1] & 0x10:
                x = m[e + 3] | m[e + 4] << 8
                for k in range(2):
                    if abs(x - IDOL_PX[k] - 8) < 12:
                        born.add(k)
    assert born == {0, 1}, f"beams from idols {born}"
    # Break idol 0: SG_IDOL_HP of hero shots, then a heart on the floor.
    pickups = lambda: sum(1 for i in range(32) if m[EN + i * 28] == ENT_PICKUP
                          and m[EN + i * 28 + 1] & 1)
    before = pickups()
    for _ in range(4):
        if m[SUN + SS["IDOL"]] == 3:
            break
        e = plant(pb, IDOL_PX[0] + 4, IDOL_PY + 4, 2)
        until(pb, lambda: not m[e + 1] & 1, 6, calm)
    assert m[SUN + SS["IDOL"]] == 3, f"idol 0 never broke: hp {m[SUN + SS['IDOL_HP']]}"
    run(pb, 2, calm)
    assert pickups() > before, "a broken idol left no heart"
    assert m[SUN + SS["IDOL"] + 1] == 2, "breaking idol 0 broke idol 1"
    report.append("acts + phase HP, idols wake, beam, break into a heart")

    # The Judgment: idols away, the shadows, the fists raised over them.
    assert force_judgment(pb), "no Solar Judgment in Act II"
    assert m[DOOM] == 1, "the Judgment's doom is not in its omen"
    lay = m[SG["layout"]]
    got = [tuple(m[DOOM + 4 + i * 4 + k] for k in range(4)) for i in range(m[DOOM + 3])]
    want = [(LAY_X[lay][k], LAY_Y, SW, SH) for k in range(2)]
    assert got == want, f"safe rects {got} != shadows {want}"
    assert m[SUN + SS["IDOL"] + 1] == 0, "a live idol in the omen"
    # The omen and the fists go up in one pass; a frame can end between them.
    until(pb, lambda: all(fist(pb, k)[2] == const("SG_FIST_RISE") for k in range(2)), 3, calm)
    for k in range(2):
        fx, fy, fh, fs, _ = fist(pb, k)
        assert fs & 0x7F == 0 and fh == const("SG_FIST_RISE"), f"fist {k} not raised: {fist(pb, k)}"
        assert fx == LAY_X[lay][k] * 8 + 8, f"fist {k} not over its shadow: {fx}"
    run(pb, 4, hold)
    shot(pb, "omen")
    assert strike(pb, off_shadow), "the Judgment never struck"
    assert m[PLAYER_HP] == 2, f"struck off the shadows, the hero has {m[PLAYER_HP]}"
    assert m[SG["open"]], "the heart did not open after the strike"
    opened = hit_core(pb, boss, 6)
    until(pb, lambda: m[SG["mode"]] == 0, 400, calm)
    assert m[SG["mode"]] == 0 and not m[SG["hold"]], "the recovery never ended"
    for k in range(2):
        assert fist(pb, k)[3] & 0x7F != 0 or fist(pb, k)[2] < 6, f"fist {k} still held"
    run(pb, 30, calm)
    closed = hit_core(pb, boss, 6)
    assert opened >= 3 * max(closed, 1) and opened > 0, (
        f"open heart took {opened}, stone took {closed}: not double vs a third")
    # The shadows' cells are floor again (the doom restores no safe cell, #1589).
    for tx in LAY_X[lay]:
        for x in range(tx, tx + SW):
            for y in range(LAY_Y, LAY_Y + SH):
                assert bg(pb, 1, x, y) & 7 == 0, f"shadow cell {x},{y} left painted"
    report.append(f"Judgment: shadows, fists raised, struck to one heart, heart open "
                  f"({opened} vs stone {closed})")
    pb.stop(save=False)


def test_spared_half_easy(report):
    pb, boss = enter_boss(6, keep_open=True)
    m = pb.memory
    run(pb, 20, calm)
    to_act(pb, boss, 1)
    assert force_judgment(pb), "no Judgment"
    tx = LAY_X[m[SG["layout"]]][1]

    def in_shadow(pb):
        m[IFRAMES] = 0
        m[PLAYER_HP] = 8
        place_feet(pb, tx * 8 + 12, (LAY_Y + 1) * 8 + 4)
    assert strike(pb, in_shadow), "the Judgment never struck"
    assert m[PLAYER_HP] == 8, f"struck in a shadow: {m[PLAYER_HP]}"
    pb.stop(save=False)

    # Every raised fist struck down: a half strike, still an open heart.
    pb, boss = enter_boss(6, keep_open=True)
    m = pb.memory
    run(pb, 20, calm)
    to_act(pb, boss, 1)
    assert force_judgment(pb), "no Judgment"
    run(pb, 10, hold)
    m[PLAYER_HP] = 8

    def exposed(pb):
        # Off the shadows, open to the strike (the omen holds the volley), at
        # its authored cost: no hero's share (test_colossus_relief.py).
        m[IFRAMES], m[SOAK_CARRY] = 0, 0xFF
        place_feet(pb, *FAR)
    # Act II's third fist (#1742) hangs above the first and breaks in one hit.
    third = [m[SUN + 45 + i] for i in range(5)]
    for k in range(3):
        for _ in range(const("SG_FIST_HITS") if k < 2 else 1):
            fx, fy, fh = fist(pb, k)[:3] if k < 2 else third[:3]
            e = plant(pb, fx + 4, fy - fh + 4, 1)
            until(pb, lambda: not m[e + 1] & 1, 6, exposed)
    run(pb, 3, exposed)
    assert m[SUN + SS["HALF"]] == 1 and m[DOOM] != 1, (
        f"no half strike: half {m[SUN + SS['HALF']]}, doom {m[DOOM]}")
    assert m[PLAYER_HP] == 6, f"the half strike left {m[PLAYER_HP]} (want 6)"
    assert m[SG["mode"]] == 2 and m[SG["open"]], "no open heart after the half strike"
    report.append("spared in a shadow; fists struck: half strike (2) + open heart")
    pb.stop(save=False)

    pb, boss = enter_boss(6, keep_open=True, easy=True)
    m = pb.memory
    run(pb, 20, calm)
    m[boss + HP] = m[boss + MAXHP] * 3 // 4 - 1
    run(pb, 4, calm)
    assert force_judgment(pb), "no Easy Judgment"
    assert strike(pb, lambda pb: off_shadow(pb, 2)), "no Easy strike"
    assert m[PLAYER_HP] == 2, f"Easy's Judgment took the last heart: {m[PLAYER_HP]}"
    report.append("Easy never kills")
    pb.stop(save=False)


def test_meteors(report):
    pb, boss = enter_boss(6, keep_open=True)
    m = pb.memory
    run(pb, 20, calm)
    to_act(pb, boss, 1)
    seen, was = [], [False] * 4
    path = [(40 + k * 6, 100) for k in range(28)] + [(208 - k * 6, 112) for k in range(28)]
    for t in range(2400):
        hold(pb)
        put16(pb, SUN + SS["SINCE"], 0)
        m[SUN + SS["IDOL"]] = m[SUN + SS["IDOL"] + 1] = 0
        fx, fy = path[(t // 15) % len(path)]
        place_feet(pb, fx, fy)
        pb.tick()
        for k in range(4):
            on = m[BF_KIND + k] == 4
            if on and not was[k]:
                seen.append(((m[BF["tx"] + k], m[BF["ty"] + k]), (fx >> 3, fy >> 3)))
            was[k] = on
    assert len(seen) >= 4, f"only {len(seen)} meteors fell in 40 s"
    for (px, py), (hx, hy) in seen:
        assert not (px <= hx <= px + 1 and py <= hy <= py + 1), (
            f"a meteor marked under the hero: {px},{py} / {hx},{hy}")
    report.append(f"meteors on the trail ({len(seen)}), never under the feet")
    pb.stop(save=False)


def grid_cells():
    x0, y0, w, h = GRID
    return [(x, y) for y in range(y0, y0 + h) for x in range(x0, x0 + w)]


def test_grid_pillars(report):
    pb, boss = enter_boss(6, keep_open=True)
    m = pb.memory
    run(pb, 20, calm)
    to_act(pb, boss, 2)
    assert until(pb, lambda: s(pb, "PILLAR") == 2 and not any(m[BF_KIND + k] for k in range(4)),
                 200, calm), f"the pillars never stood (state {s(pb, 'PILLAR')})"
    # The state turns first, the tiles follow in the same game pass.
    assert until(pb, lambda: whole(pb), 4, calm), "the pillars' tiles never came"
    for k in range(2):
        for dx in range(2):
            for dy in range(2):
                t = bg(pb, 0, PIL_X[k] + dx, PIL_Y + dy)
                assert const("SG_PILLAR_TILE") <= t < const("SG_PILLAR_TILE") + 4, (
                    f"pillar {k} cell {dx},{dy} is tile {t}")
    # A hostile shot dies on a pillar; a hero shot goes through.
    px, py = PIL_X[0] * 8 + 4, PIL_Y * 8 + 4
    e = plant(pb, px, py, 1, hero=False)
    run(pb, 3, calm)
    assert not m[e + 1] & 1, "a hostile shot passed the pillar"
    e = plant(pb, px, py, 1, hero=True)
    run(pb, 1, calm)
    assert m[e + 1] & 1, "the pillar stopped a hero shot"
    m[e] = m[e + 1] = 0
    shot(pb, "pillars")
    report.append("pillars stand, stop a hostile shot, not the hero's")

    # The grid: a snapshot of the floor, then the warned cast.
    snap = {c: (bg(pb, 0, *c), bg(pb, 1, *c)) for c in grid_cells()}
    put16(pb, SUN + SS["GRID_CD"], 2)
    assert until(pb, lambda: s(pb, "GRID") == 1 and s16(pb, "GRID_CUR") >= 338, 80,
                 lambda pb: (hold(pb), put16(pb, SUN + SS["SINCE"], 0))), "no grid warning"
    par = s(pb, "GRID_PAR")
    burns = lambda x, y: ((x >> 2) + (y >> 2) + par) & 1
    changed = [c for c in grid_cells() if (bg(pb, 0, *c), bg(pb, 1, *c)) != snap[c]]
    assert len(changed) > 100, f"only {len(changed)} cells warned"
    bx = box_x(pb)
    for x, y in changed:
        assert burns(x, y), f"cell {x},{y} warned on the safe parity"
        assert not (bx <= x < bx + GH_W and GH_Y0 <= y < GH_Y0 + GH_H), f"grid on the torso: {x},{y}"
        for k in range(2):
            assert not (PIL_X[k] <= x < PIL_X[k] + 2 and PIL_Y <= y < PIL_Y + 2), (
                f"grid on a pillar: {x},{y}")
        assert bg(pb, 1, x, y) & 7 == 4, f"warned cell {x},{y} not in the crack palette"
    shot(pb, "grid_warn")
    safe = next(c for c in grid_cells() if not burns(*c) and c not in changed
                and snap[c][1] & 7 == 0 and c[1] > 10)
    hot = next(c for c in changed if c[1] > 10)

    def on(c, hp=8):
        def f(pb):
            m[IFRAMES] = 0
            m[PLAYER_HP] = hp
            place_feet(pb, c[0] * 8 + 4, c[1] * 8 + 4)
            put16(pb, SUN + SS["SINCE"], 0)
        return f
    assert until(pb, lambda: s(pb, "GRID") == 2 and s16(pb, "GRID_CUR") >= 338, 120, on(safe)), (
        "the warning never burned")
    assert m[PLAYER_HP] == 8, f"burned on the safe parity: {m[PLAYER_HP]}"
    # Wolfkin takes 60% of this Colossus's 120% (fight_relief.c, #1823), and
    # #1997's five quarters of that (boss_pace.h): a burn of 2 costs 1.8 and
    # carries the rest. Start from none, whatever the fight did before.
    m[SOAK_CARRY] = 0
    m[IFRAMES] = 0
    place_feet(pb, hot[0] * 8 + 4, hot[1] * 8 + 4)
    run(pb, 2, lambda pb: put16(pb, SUN + SS["SINCE"], 0))
    assert m[PLAYER_HP] == 7, f"the burn took {8 - m[PLAYER_HP]} (want 1)"
    hurt = int(re.search(r"#define BOSS_SHOT_HURT \{([^}]*)\}", (ROOT / "src/game/boss_pace.h").read_text())[1].split(",")[6])
    carry = 2 * ((72 * hurt) >> 2) % 100
    assert m[SOAK_CARRY] == carry, f"one burn carries {carry}, not {m[SOAK_CARRY]}: was the hero hit twice?"
    fx, fy = ((m[PL + 9] | m[PL + 10] << 8) + 8) >> 3, ((m[PL + 11] | m[PL + 12] << 8) + 12) >> 3
    assert (fx, fy) == safe, f"the burn did not stumble the hero out: {fx},{fy} (safe {safe})"
    shot(pb, "grid_burn")
    assert until(pb, lambda: s(pb, "GRID") == 0 and s16(pb, "GRID_CUR") >= 338, 200, calm), (
        "the grid never ended")
    left = [c for c in grid_cells() if (bg(pb, 0, *c), bg(pb, 1, *c)) != snap[c]]
    assert not left, f"the grid's end left cells changed: {left[:4]}"
    report.append(f"grid: {len(changed)} warned cells on one parity, burn 2 + stumble, "
                  "floor back cell for cell")
    pb.stop(save=False)


def hero(pb):
    m = pb.memory
    return m[PL + 9] | m[PL + 10] << 8, m[PL + 11] | m[PL + 12] << 8


def put_hero(pb, x, y):
    put16(pb, PL + 9, x)
    put16(pb, PL + 11, y)


def in_pillar(x, y):
    """The hero's feet box (x+2..x+13, y+8..y+15) meets a pillar."""
    return any(x + 13 >= p * 8 and x + 2 < p * 8 + 16
               and y + 15 >= PIL_Y * 8 and y + 8 < PIL_Y * 8 + 16 for p in PIL_X)


def whole(pb):
    t0 = const("SG_PILLAR_TILE")
    return all(t0 + dy * 2 + dx == bg(pb, 0, p + dx, PIL_Y + dy)
               for p in PIL_X for dx in range(2) for dy in range(2))


def quiet(pb):
    """calm(), and the torso, fists' marks and grid out of the way."""
    calm(pb)
    pb.memory[SUN + SS["WALK_T"]] = 100


def standing(act=2):
    pb, boss = enter_boss(6, keep_open=True)
    run(pb, 20, calm)
    to_act(pb, boss, 2)
    assert until(pb, lambda: s(pb, "PILLAR") == 2
                 and not any(pb.memory[BF_KIND + k] for k in range(4)), 200, calm)
    if act == 3:
        to_act(pb, boss, 3)
    return pb, boss


def press_into(pb, start, key, frames=70):
    """Hold `key` from a pose beside a pillar; where the hero ends up. The
    hero must never be inside one on the way."""
    put_hero(pb, *start)
    run(pb, 2, quiet)
    pb.button_press(key)
    for _ in range(frames):
        quiet(pb)
        pb.tick()
        assert not in_pillar(*hero(pb)), f"{key} from {start}: inside a pillar at {hero(pb)}"
    pb.button_release(key)
    run(pb, 4, quiet)
    return hero(pb)


def test_pillars_solid(report):
    # Before they land the hero crosses the spot freely.
    pb, boss = enter_boss(6, keep_open=True)
    run(pb, 20, calm)
    left = PIL_X[0] * 8
    put_hero(pb, left - 30, PIL_Y * 8 - 4)
    pb.button_press("right")
    run(pb, 70, quiet)
    pb.button_release("right")
    assert hero(pb)[0] > left + 16, f"control: the bare floor stopped the hero at {hero(pb)}"
    pb.stop(save=False)

    pb, boss = standing()
    for p in PIL_X:
        x, y = p * 8, PIL_Y * 8
        got = {
            "right": press_into(pb, (x - 34, y - 4), "right")[0],
            "left": press_into(pb, (x + 34, y - 4), "left")[0],
            "down": press_into(pb, (x, y - 34), "down")[1],
            "up": press_into(pb, (x, y + 16), "up")[1],
        }
        want = {"right": x - 14, "left": x + 14, "down": y - 16, "up": y + 8}
        assert got == want, f"pillar at {p}: walked in from {got}, its faces are {want}"
    # A dodge-dash does not go through either.
    x, y = PIL_X[0] * 8, PIL_Y * 8
    put_hero(pb, x - 30, y - 4)
    run(pb, 40, quiet)
    for gap in (3, 40):
        pb.button_press("right")
        for _ in range(gap):
            quiet(pb)
            pb.tick()
            assert not in_pillar(*hero(pb)), f"a dash entered the pillar at {hero(pb)}"
        pb.button_release("right")
        run(pb, 3, quiet)
    assert hero(pb)[0] == x - 14, f"the dash ended at {hero(pb)}"
    # The way round is open: between the pillars, and below them.
    put_hero(pb, x + 20, y + 16)
    pb.button_press("left")
    run(pb, 90, quiet)
    pb.button_release("left")
    assert hero(pb)[0] < x - 14, f"no walkway below the pillar: {hero(pb)}"
    report.append("standing pillars stop the hero on all four sides, and a dash")

    # Every open cell still reaches a shadow of every layout in the omen.
    solid = lambda c, r: in_pillar(c * 8 - 2, r * 8 - 8)
    bx = box_x(pb)
    torso = lambda c, r: bx - 1 < c + 1 and c < bx + GH_W and r < GH_Y0 + GH_H
    # A cell stands for the hero whose feet box covers columns c, c + 1, row r.
    free = {(c, r) for c in range(1, 26) for r in range(3, 15)
            if not solid(c, r) and not torso(c, r)}
    worst = 0
    for lay in LAY_X:
        dist = {(c, r): 0 for tx in lay for c in range(tx, tx + SW - 1)
                for r in range(LAY_Y, LAY_Y + SH) if (c, r) in free}
        queue = list(dist)
        for c, r in queue:
            for n in ((c + 1, r), (c - 1, r), (c, r + 1), (c, r - 1)):
                if n in free and n not in dist:
                    dist[n] = dist[(c, r)] + 8
                    queue.append(n)
        lost = free - set(dist)
        assert not lost, f"layout {lay}: cells cut off from every shadow {sorted(lost)[:4]}"
        worst = max(worst, max(dist.values()))
    assert worst <= 120, f"a shadow is {worst} px away round the pillars (want <= 120)"
    report.append(f"every shadow still within {worst} px")
    pb.stop(save=False)


def test_pilot_sees_pillars(report):
    """The pilot's observation carries the walls the tilemap never shows."""
    import io

    import run_pyboy_checkpoints as pilot
    from quintra_pyboy_env import QuintraPyBoyEnv
    pb, _ = standing()
    buf = io.BytesIO()
    pb.save_state(buf)
    pb.stop(save=False)
    env = QuintraPyBoyEnv(ROOT / "rom/working/quintra.gbc")
    buf.seek(0)
    env.pb.load_state(buf)
    obs = env.observe()
    assert obs["pillar_boxes"] == [(p, PIL_Y, 2, 2) for p in PIL_X], obs["pillar_boxes"]
    x, y = PIL_X[0] * 8, PIL_Y * 8
    for overlays in (True, False):
        assert not pilot.pose_open(obs, x - 1, y - 4, overlays), "the pilot walks into a pillar"
        assert pilot.pose_open(obs, x - 14, y - 4, overlays), "the pilot shuns the cell beside it"
    env.pb.memory[SUN + SS["PILLAR"]] = 0
    assert env.observe()["pillar_boxes"] == [], "a pillar in the observation that is not there"
    env.close()
    report.append("the pilot's grid has them as walls")


def test_pillar_lands_on_hero(report):
    ends = set()
    for dx, dy in ((0, 0), (-8, 0), (8, 0), (0, -9), (0, 7), (4, -4), (-11, 3)):
        for p in PIL_X:
            pb, boss = enter_boss(6, keep_open=True)
            run(pb, 20, calm)
            spot = p * 8 + dx, PIL_Y * 8 - 4 + dy
            to_act(pb, boss, 2)

            def under(pb):
                calm(pb)
                if s(pb, "PILLAR") == 1:
                    put_hero(pb, *spot)
            assert in_pillar(*spot), f"fixture: {spot} is not under the pillar"
            assert until(pb, lambda: s(pb, "PILLAR") == 2, 200, under), "it never landed"
            run(pb, 2, calm)
            x, y = hero(pb)
            assert not in_pillar(x, y), f"a pillar landed on {spot} and holds the hero at {x},{y}"
            assert abs(x - spot[0]) + abs(y - spot[1]) <= 24, f"thrown from {spot} to {x},{y}"
            ends.add((x - p * 8, y - PIL_Y * 8))
            # And they can walk off.
            free = [key for key in ("left", "right", "up", "down")
                    if press_into(pb, (x, y), key, 24) != (x, y)]
            assert len(free) >= 2, f"the hero is stuck at {x},{y}: only {free} move"
            pb.stop(save=False)
    assert len(ends) >= 4, f"always the same way out: {ends}"
    report.append("a pillar landing on the hero puts them beside it")


def test_meteors_spare_pillars(report):
    pb, boss = standing(3)
    m = pb.memory
    was, fell = [False] * 4, []
    ring = [(56, 100), (60, 116), (76, 118), (92, 108), (84, 90), (70, 88), (56, 92)]
    ring += [(x + 80, y) for x, y in ring]
    for t in range(4200):
        hold(pb)
        put16(pb, SUN + SS["SINCE"], 0)
        put16(pb, SUN + SS["GRID_CD"], 600)
        m[SUN + SS["WALK_T"]] = 100
        m[SUN + SS["IDOL"]] = m[SUN + SS["IDOL"] + 1] = 0
        if m[SUN + SS["MET_CD"]] > 60 or m[SUN + SS["MET_CD"] + 1]:
            put16(pb, SUN + SS["MET_CD"], 60)
        fx, fy = ring[(t // 20) % len(ring)]
        place_feet(pb, fx, fy)
        pb.tick()
        for k in range(4):
            on = m[BF_KIND + k] == 4
            if on and not was[k]:
                fell.append((m[BF["tx"] + k], m[BF["ty"] + k]))
            was[k] = on
        assert whole(pb), f"frame {t}: a pillar was painted over (meteors {fell[-3:]})"
    near = [f for f in fell if any(abs(f[0] - p) <= 3 for p in PIL_X) and abs(f[1] - PIL_Y) <= 3]
    assert len(fell) >= 8 and near, f"fixture: {len(fell)} meteors, {len(near)} by a pillar"
    report.append(f"{len(fell)} meteors ({len(near)} beside a pillar) never paint one over")

    # A menu and back: still drawn, still solid.
    screen = addr("_loop_current_screen")
    for key, want in (("start", 9), ("b", 5)):
        pb.button_press(key)
        for _ in range(120):
            pb.tick()
            if m[screen] == want:
                break
        pb.button_release(key)
        pb.tick(30)
    quiet(pb)
    assert m[screen] == 5 and whole(pb), "the Pack round trip lost a pillar"
    x, y = PIL_X[0] * 8, PIL_Y * 8
    assert press_into(pb, (x - 34, y - 4), "right")[0] == x - 14, "no longer solid after the Pack"

    # The kill: rubble, and floor to walk on.
    m[boss + HP] = 1
    for _ in range(40):
        if not m[boss + 1] & 1:
            break
        hit_core(pb, boss, 3)
    run(pb, 240, hold)
    assert not m[SG["live"]], "the temple outlived the Golem"
    assert not any(const("SG_PILLAR_TILE") <= bg(pb, 0, p + dx, PIL_Y + dy) < const("SG_PILLAR_TILE") + 4
                   and bg(pb, 1, p + dx, PIL_Y + dy) & 8
                   for p in PIL_X for dx in range(2) for dy in range(2)), "a pillar outlived the kill"
    put_hero(pb, x - 34, y - 4)
    pb.button_press("right")
    run(pb, 90, hold)
    pb.button_release("right")
    assert hero(pb)[0] > x + 16, f"stale collision after the kill: stopped at {hero(pb)}"
    report.append("solid through a Pack redraw; the kill leaves no stale collision")
    pb.stop(save=False)


def test_walk_kill(report):
    pb, boss = enter_boss(6, keep_open=True)
    m = pb.memory
    run(pb, 20, calm)
    to_act(pb, boss, 3)
    run(pb, 2, calm)
    for cx, cy in CRACK_CELLS:
        t = bg(pb, 0, GH_X0 + cx, GH_Y0 + cy)
        assert const("SG_CRACK_TILE") <= t < const("SG_CRACK_TILE") + const("SG_CRACKS"), (
            f"no crack at {cx},{cy}: tile {t}")
    shot(pb, "cracked")
    core0 = core_xy(pb, boss)[0]

    def left_side(pb):
        calm(pb)
        place_feet(pb, 4 * 8 + 4, 12 * 8 + 4)
    assert until(pb, lambda: walk(pb) == -1, const("SG_CRACK_TICKS") + const("SG_WALK_TICKS") + 20,
                 left_side), f"the Golem never stepped: walk {walk(pb)}"
    run(pb, 2, left_side)
    assert box_x(pb) == GH_X0 - 1, f"the box did not follow: {box_x(pb)}"
    assert core_xy(pb, boss)[0] == core0 - 8, f"the core did not follow: {core_xy(pb, boss)[0]}"
    gone = GH_X0 + GH_W - 1
    for y in range(GH_Y0, GH_Y0 + GH_H):
        # Torso cells are bank-1 tiles (attr bit 3); the floor's are bank 0,
        # whose ids 19-20 are the floor's own marks.
        assert not bg(pb, 1, gone, y) & 0x08, (
            f"the torso left a cell at {gone},{y}: tile {bg(pb, 0, gone, y)}")
    # A hero in its way steps out.
    bl = (box_x(pb) - 1) * 8
    put16(pb, PL + 9, bl - 6)
    put16(pb, PL + 11, 40)
    m[SUN + SS["CRACK_T"]] = 0
    m[SUN + SS["WALK_T"]] = 1
    run(pb, 6, calm)                       # the step's redraw lags a frame or two
    assert walk(pb) == -2, f"no second step: {walk(pb)}"
    px, py = m[PL + 9] | m[PL + 10] << 8, m[PL + 11] | m[PL + 12] << 8
    nbl = box_x(pb) * 8
    assert px + 13 < nbl or py + 8 >= (GH_Y0 + GH_H) * 8, f"the hero is inside the torso: {px},{py}"
    shot(pb, "walk")
    report.append("Act IV cracks; the walk moves box, core and floor, pushes the hero out")

    # The kill: quiet temple, the wreck where it stood, through a redraw.
    m[boss + HP] = 1
    for _ in range(40):
        if not m[boss + 1] & 1:
            break
        hit_core(pb, boss, 3)
    run(pb, 240, hold)
    assert not m[SG["live"]], "the temple outlived the Golem"
    assert not s(pb, "GRID") and not any(m[BF_KIND + k] for k in range(4)), "grid or patch left"
    assert not s(pb, "IDOL") and not m[SUN + SS["IDOL"] + 1], "an idol outlived the kill"
    bx = box_x(pb)
    assert bx == GH_X0 - 2, f"the wreck is not where it stopped: {bx}"
    area = [(x, y) for x in range(GH_X0 - 6, GH_X0 + GH_W + 2) for y in range(GH_Y0, GH_Y0 + GH_H)]
    before = {c: (bg(pb, 0, *c), bg(pb, 1, *c)) for c in area}
    shot(pb, "wreck")
    screen = addr("_loop_current_screen")
    for key, want in (("start", 9), ("b", 5)):
        pb.button_press(key)
        for _ in range(120):
            pb.tick()
            if m[screen] == want:
                break
        pb.button_release(key)
        assert m[screen] == want, (key, m[screen])
        pb.tick(30)
    after = {c: (bg(pb, 0, *c), bg(pb, 1, *c)) for c in area}
    diff = [c for c in area if before[c] != after[c]]
    assert not diff, f"the Pack round trip changed the wreck: {diff[:4]}"
    report.append("kill: temple quiet, wreck at the walked box, survives a Pack redraw")
    pb.stop(save=False)


def main():
    report = []
    test_acts_idols(report)
    test_spared_half_easy(report)
    test_meteors(report)
    test_grid_pillars(report)
    test_pillars_solid(report)
    test_pilot_sees_pillars(report)
    test_pillar_lands_on_hero(report)
    test_meteors_spare_pillars(report)
    test_walk_kill(report)
    print("[sun-golem] PASS " + "; ".join(report))


if __name__ == "__main__":
    main()
