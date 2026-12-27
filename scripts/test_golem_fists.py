#!/usr/bin/env python3
"""The Sun Golem's fist ramp and its fused giant fist (#1742).

Spec: docs/superpowers/specs/2026-12-24-sun-golem-fists.md
  - Act I fights with 2 fists, Act II 3, Acts III and IV 4; a new fist comes
    out of the torso harmless and takes its own rest mark;
  - never more than SG_FIST_ATTACKERS fists attack at once, every fist gets
    its turn, and no line of the screen holds more than 10 OBJ (40 in all);
  - the Solar Judgment raises them all over its two shadows and is broken by
    2 + 2 + 1 (+ 1) hits; one hit short, it still strikes;
  - Act IV fuses them: the giant forms on the hero's far side, on screen all
    through its tell, follows the hero's row, holds still SG_FUSE_LOCK ticks, and charges; a hero who
    leaves the row is untouched; one who stays is carried into the wall for
    a strike's cost (boss_touch.c); a ward breaks on it; stuck, it and the heart take double;
    then four fists go home. The volley and new grids wait all the while;
  - Easy's hit is 1; a Pack in the aim keeps the giant's art; the kill in a
    charge leaves the temple quiet.
"""
import re

from test_boss_identity import EN, PL, addr, enter_boss, put16
from test_huge_golem import oam_line_max
from test_sun_golem import (DOOM, ENT_PROJECTILE, FAR, IFRAMES, LAY_X, PLAYER_HP, ROOT, SG, SOAK_CARRY, SUN, calm, const,
                            hit_core, hold, place_feet, PIL_X, PIL_Y, plant, run, s, shot, to_act, until, force_judgment)
from boss_touch_table import touch_cost
from quintra_vram import vram

H = (ROOT / "src/game/golem_fuse.h").read_text()
SS = {m.group(1): int(m.group(2)) for m in re.finditer(r"#define SS_(\w+) +(\d+)", H)}
K = {m.group(1): int(m.group(2)) for m in re.finditer(r"#define (\w+) +(\d+)", H)}
ART = [int(v, 16) for v in re.findall(
    r"0x([0-9A-F]{2})", (ROOT / "src/render/golem_giant_gen.c").read_text().split("{", 1)[1])]
FUSE = addr("_sg_fuse")
CAMERA = addr("_room_camera_x")
SCRATCH = addr("_reach_queue") + 646
SHIELD, DASH = PL + 20, addr("_room_dash_timer")
REST, TRACK, DROP, LANDED, RETURN, SWEEP = range(6)
HP = 14
SLAM = touch_cost(6, strike=True)


def count(pb):
    return pb.memory[SUN + SS["FISTS"]]


def fist(pb, k):
    base = SCRATCH + k * 5 if k < 2 else SUN + SS["FIST2"] + (k - 2) * 5
    return [pb.memory[base + i] for i in range(5)]       # x, y, h, state, timer


def states(pb):
    return [fist(pb, k)[3] & 0x7F for k in range(count(pb))]


def fuse(pb, name):
    return pb.memory[SUN + SS["FUSE_" + name]]


def hero(pb):
    m = pb.memory
    return m[PL + 9] | m[PL + 10] << 8, m[PL + 11] | m[PL + 12] << 8


def no_fuse(pb):
    calm(pb)
    put16(pb, SUN + SS["FUSE_CD"], 600)


def objs(pb):
    return sum(0 < pb.memory[0xFE00 + i * 4] < 160 and 0 < pb.memory[0xFE01 + i * 4] < 168
               for i in range(40))


def test_ramp(report):
    pb, boss = enter_boss(6, keep_open=True)
    run(pb, 20, calm)
    assert count(pb) == 2, f"Act I has {count(pb)} fists"
    worst = []
    for act, want in ((1, 3), (2, 4), (3, 4)):
        before = count(pb)
        to_act(pb, boss, act)
        assert count(pb) == want, f"act {act + 1}: {count(pb)} fists, want {want}"
        if want > before:
            assert states(pb)[want - 1] == RETURN, f"the new fist is not harmless: {states(pb)}"
        turns, line, total = set(), 0, 0
        for t in range(2200):
            no_fuse(pb)                       # the idols, meteors and volley stay on
            if t > 200:
                pb.memory[SUN + SS_SUN["GRID_CD"]] = 200
            # The hero walks the room: fists meet it on every row.
            place_feet(pb, 24 + (t // 3) % 170, 84 + (t // 11) % 40)
            pb.tick()
            st = states(pb)
            busy = [k for k, v in enumerate(st) if v not in (REST, RETURN)]
            assert len(busy) <= K["SG_FIST_ATTACKERS"], f"act {act + 1}: fists {busy} at once ({st})"
            turns |= set(busy)
            line, total = max(line, oam_line_max(pb)), max(total, objs(pb))
            if act == 2 and t == 260:
                shot(pb, "four_fists")
        assert turns == set(range(want)), f"act {act + 1}: only fists {turns} attacked"
        assert line <= 10 and total <= 40, f"act {act + 1}: {line} OBJ on a line, {total} in all"
        worst.append((act + 1, line, total))
    pb.stop(save=False)
    report.append("2 / 3 / 4 / 4 fists, two at a time, all in turn; worst line and total by act "
                  + ", ".join(f"{a}: {l}/{t}" for a, l, t in worst))


def test_judgment(report):
    for act, fists, hits in ((1, 3, 5), (2, 4, 6)):
        pb, boss = enter_boss(6, keep_open=True)
        m = pb.memory
        run(pb, 20, calm)
        to_act(pb, boss, act)
        assert force_judgment(pb), f"act {act + 1}: no Judgment with {fists} fists"
        run(pb, 10, hold)
        lay = LAY_X[m[SG["layout"]]]
        for k in range(fists):
            x, _y, h, st, _t = fist(pb, k)
            assert x == lay[k & 1] * 8 + 8 and st & 0x7F == REST, f"fist {k} not over a shadow"
            assert h == (const("SG_FIST_RISE") if k < 2 else K["SG_FIST_RISE_2"]), f"fist {k} at {h}"
        assert oam_line_max(pb) <= 10
        shot(pb, f"judgment_{fists}")
        n = 0

        def exposed(pb):
            m[IFRAMES], m[SOAK_CARRY] = 0, 0xFF       # the authored cost, no hero's share
            place_feet(pb, *FAR)
        m[PLAYER_HP] = 8
        # Every shot at the lower fists' pose first, then the upper ones'.
        for k in range(fists):
            for _ in range(const("SG_FIST_HITS") if k < 2 else 1):
                assert not s(pb, "HALF"), f"broken after {n} hits, want {hits}"
                x, y, h, _, _ = fist(pb, k)
                e = plant(pb, x + 4, y - h + 4, 1)
                until(pb, lambda: not m[e + 1] & 1, 6, exposed)
                n += 1
        run(pb, 3, exposed)
        assert n == hits and s(pb, "HALF") == 1 and m[DOOM] != 1, (
            f"{n} hits on {fists} fists: half {s(pb, 'HALF')}, doom {m[DOOM]}")
        assert m[PLAYER_HP] == 6, f"the half strike left {m[PLAYER_HP]}, want 6"
        assert until(pb, lambda: states(pb)[0] == DROP, 60, hold), "the slam never came"
        assert states(pb) == [DROP] * 2 + [RETURN] * (fists - 2), states(pb)
        assert until(pb, lambda: m[SG["mode"]] == 0 and set(states(pb)) == {REST}, 500, no_fuse), (
            f"the fists never settled after the Judgment: {states(pb)}")
        pb.stop(save=False)
    report.append("the Judgment lifts 3 and 4 fists and takes 5 and 6 hits")


def fused(pb, boss, x, y, easy=False):
    """Act IV with the giant formed, the hero's feet held at (x, y)."""
    to_act(pb, boss, 3)
    until(pb, lambda: not s(pb, "CRACK_T") and not pb.memory[boss + 5], 200, no_fuse)

    def stand(pb):
        calm(pb)
        place_feet(pb, x, y)
        if not pb.memory[FUSE]:
            put16(pb, SUN + SS["FUSE_CD"], 0)
    assert until(pb, lambda: pb.memory[FUSE] == K["FU_GATHER"], 700, stand), (
        f"no fusion: fists {states(pb)}, grid {s(pb, 'GRID')}")
    shots = [0]

    def gathering(pb):
        stand(pb)
        shots[0] += 1
    run(pb, 24, gathering)
    shot(pb, "gather")
    assert until(pb, lambda: pb.memory[FUSE] == K["FU_AIM"], 80, gathering), "never fused"
    run(pb, 4, stand)
    return stand


def giant_art(pb):
    return list(vram(pb, 0, 0x8000 + 40 * 16, 0x8000 + 56 * 16)) == ART


def test_fusion(report):
    # 1. The hero stays: carried into the wall, both sides.
    for x, side, end in ((60, 1, 8), (100, 1, 8), (130, 0, 184), (170, 0, 184)):
        pb, boss = enter_boss(6, keep_open=True)
        m = pb.memory
        run(pb, 20, calm)
        stand = fused(pb, boss, x, 100)
        assert fuse(pb, "DIR") == side, f"hero at {x}: the giant formed beside them"
        assert giant_art(pb), "the giant's tiles are not up"
        lock = K["SG_FUSE_LOCK"]
        assert until(pb, lambda: fuse(pb, "T") <= lock, 80, stand), "the aim never locked"
        assert oam_line_max(pb) <= 10
        shot(pb, "aim")
        held, y0 = 0, fuse(pb, "Y")
        while m[FUSE] == K["FU_AIM"]:
            # All of the tell is on screen (the arena is wider than the view).
            sx = fuse(pb, "X") - m[CAMERA]
            assert 0 <= sx <= 128, f"hero at {x}: the tell is off screen (x {sx})"
            assert fuse(pb, "Y") == y0, "the giant moved in its tell"
            stand(pb)
            pb.tick()
            held += 1
        assert held >= lock - 2, f"the tell held {held} frames, want {lock}"
        m[PLAYER_HP], hits, ticks = 10, [], 0
        while m[FUSE] == K["FU_CHARGE"]:
            m[IFRAMES] = 0 if not fuse(pb, "HELD") else m[IFRAMES]
            pb.tick()
            ticks += 1
            if fuse(pb, "HELD"):
                hits.append(hero(pb)[0])
                if x == 60:
                    m[SHIELD] = 60           # raised once caught: too late (#1857)
            assert ticks < 90, "the charge never ended"
        assert hits, "the giant missed a hero who stood in its row"
        assert m[FUSE] == K["FU_STUCK"] and fuse(pb, "X") == end, "not stuck in the far wall"
        lost = 10 - m[PLAYER_HP]
        assert lost == SLAM, f"the slam took {lost}, want {SLAM}"
        assert abs(hits[-1] - hits[0]) >= 4, f"the hero was not carried: {hits}"
        assert 8 <= hero(pb)[0] <= 200, f"the hero is in the wall: {hero(pb)}"
        shot(pb, "stuck")
        assert ticks <= 60, f"the charge took {ticks} frames: not fast"

        # 2. The punish window: the giant itself takes the heart's hits, double.
        assert m[SG["open"]], "the heart is shut while the giant is stuck"
        m[boss + 24] = 0
        hp, live = m[boss + HP], m[SG["open"]]
        e = plant(pb, fuse(pb, "X") + 14, fuse(pb, "Y") + 14, 6)
        until(pb, lambda: not m[e + 1] & 1, 20, calm)
        on_fist = hp - m[boss + HP]
        on_heart = hit_core(pb, boss, 6)
        assert m[SG["open"]] and on_fist == on_heart >= 6, (
            f"a 6 took {on_fist} on the stuck giant, {on_heart} on the open heart")
        assert live >= K["SG_FUSE_STUCK"] - 10

        # 3. They part, and it is the old fight again.
        assert until(pb, lambda: m[FUSE] == 0, 160, calm), "the giant never came apart"
        assert until(pb, lambda: set(states(pb)) == {REST}, 400, no_fuse), states(pb)
        assert count(pb) == 4 and not m[SG["open"]] and not m[SG["hold"]]
        run(pb, 4, no_fuse)
        assert not giant_art(pb), "the fists still wear the giant's tiles"
        assert (m[SUN + SS["FUSE_CD"]] | m[SUN + SS["FUSE_CD"] + 1] << 8) > 400
        pb.stop(save=False)
    report.append(f"the giant holds its tell {held} frames, crosses in {ticks}, carries a hero "
                  f"into either wall (-{SLAM}), takes double while stuck, parts into four")


def charge(pb, each):
    n = 0
    while pb.memory[FUSE] in (K["FU_AIM"], K["FU_CHARGE"]):
        each(pb)
        pb.tick()
        n += 1
        assert n < 300
    return pb.memory[PLAYER_HP]


def test_answers(report):
    # Off the row in the tell, walking at the slowest hero's pace.
    pb, boss = enter_boss(6, keep_open=True)
    m = pb.memory
    run(pb, 20, calm)
    for start, goal in ((100, 74), (84, 118), (120, 92)):
        stand = fused(pb, boss, 60, start)
        until(pb, lambda: fuse(pb, "T") <= K["SG_FUSE_LOCK"], 80, stand)
        m[PLAYER_HP], y, wait = 10, float(start), [18]     # a slow reaction

        def walk_off(pb):
            nonlocal y
            m[IFRAMES] = 0
            if wait[0]:
                wait[0] -= 1
            elif abs(goal - y) > 0.8:
                y += 0.8 if goal > y else -0.8
            place_feet(pb, 60, int(y))
        assert charge(pb, walk_off) == 10, f"feet {start} -> {goal}: hit off its row"
        until(pb, lambda: m[FUSE] == 0 and set(states(pb)) == {REST}, 600, calm)
    # A ward breaks and spares.
    stand = fused(pb, boss, 60, 100)

    broke = [False]

    def warded(pb):
        m[PLAYER_HP] = 10
        near = m[FUSE] == K["FU_CHARGE"] and fuse(pb, "X") < 110
        broke[0] |= near and not m[SHIELD]
        if not broke[0]:                 # the ward's own i-frames are kept
            m[IFRAMES] = 0
            place_feet(pb, 60, 100)
            if not near:
                m[SHIELD] = 60
    hp = charge(pb, warded)
    assert broke[0], "the ward outlived the charge"
    assert hp == 10 and not fuse(pb, "HELD"), f"a warded hero was carried: {hp}"
    pb.stop(save=False)

    # Easy: one half-heart, a longer tell.
    pb, boss = enter_boss(6, keep_open=True, easy=True)
    m = pb.memory
    run(pb, 20, calm)
    m[boss + HP] = max(1, m[boss + 23] // 4 - 1)
    run(pb, 6, calm)
    until(pb, lambda: not s(pb, "CRACK_T") and not m[boss + 5], 200, no_fuse)

    def ready(pb):
        calm(pb)
        place_feet(pb, 60, 100)
        if not m[FUSE]:
            put16(pb, SUN + SS["FUSE_CD"], 0)
    assert count(pb) == 4, f"Easy's Act IV has {count(pb)} fists"
    assert until(pb, lambda: m[FUSE] == K["FU_AIM"], 800, ready), "no fusion on Easy"
    m[PLAYER_HP] = 10

    def still(pb):
        m[IFRAMES] = 0 if not fuse(pb, "HELD") else m[IFRAMES]
        if not fuse(pb, "HELD"):
            place_feet(pb, 60, 100)
    assert charge(pb, still) == 10 - touch_cost(6, easy=True), f"Easy's slam left {m[PLAYER_HP]} of 10"
    pb.stop(save=False)
    report.append("off the row in the tell it misses, at the slowest walk; a ward breaks on it; Easy -1")


def test_pillars(report):
    """#1741's solid pillars stand in Act IV, across nearly every row the
    giant takes: it sweeps over them, and a hero it carries is never left in
    one."""
    clear = 0
    for x, end in ((100, 8), (124, 184), (90, 8), (136, 184)):
        pb, boss = enter_boss(6, keep_open=True)
        m = pb.memory
        run(pb, 20, calm)
        to_act(pb, boss, 2)
        assert until(pb, lambda: s(pb, "PILLAR") == 2, 200, no_fuse), "no pillars"
        run(pb, 60, no_fuse)
        stand = fused(pb, boss, x, 104)
        assert s(pb, "PILLAR") == 2, "the pillars fell in Act IV"
        until(pb, lambda: m[FUSE] == K["FU_CHARGE"], 160, stand)
        m[PLAYER_HP], n = 10, 0
        while m[FUSE] == K["FU_CHARGE"]:
            m[IFRAMES] = 0 if not fuse(pb, "HELD") else m[IFRAMES]
            pb.tick()
            n += 1
            assert n < 90, f"hero at {x}: a pillar held the charge"
        assert fuse(pb, "X") == end and m[PLAYER_HP] < 10, f"hero at {x}: missed"
        hx, hy = hero(pb)
        for px in PIL_X:
            assert not (hx + 13 >= px * 8 and hx + 2 < px * 8 + 16
                        and hy + 15 >= PIL_Y * 8 and hy + 8 < PIL_Y * 8 + 16), f"in a pillar: {hx, hy}"
        # Free to walk off, up the wall and back.
        for key, axis, sign in (("up", 1, -1), ("down", 1, 1)):
            before = hero(pb)[axis]
            pb.button_press(key)
            run(pb, 24, hold)
            pb.button_release(key)
            assert (hero(pb)[axis] - before) * sign >= 8, f"the hero is stuck at {hero(pb)}"
        clear += 1
        pb.stop(save=False)
    report.append(f"over the standing pillars, {clear} rows out of {clear}, the hero free after")


def test_pack_kill(report):
    pb, boss = enter_boss(6, keep_open=True)
    m = pb.memory
    run(pb, 20, calm)
    stand = fused(pb, boss, 60, 100)
    screen, veil = addr("_loop_current_screen"), addr("_palette_veil")
    pb.button("start")
    assert until(pb, lambda: m[screen] != 5, 90, stand), "the Pack never opened"
    run(pb, 40)
    pb.button("start")
    assert until(pb, lambda: m[screen] == 5 and not m[veil], 200), "the Pack never closed"
    run(pb, 6, stand)
    assert m[FUSE] == K["FU_AIM"] and giant_art(pb), "the Pack lost the giant's art"
    # The kill, mid-charge.
    until(pb, lambda: m[FUSE] == K["FU_CHARGE"], 120, stand)
    m[boss + HP] = 1
    for _ in range(12):
        if not m[boss + 1] & 1:
            break
        m[boss + 24] = 0
        plant(pb, (m[boss + 3] | m[boss + 4] << 8) + 14, m[boss + 7] + 14, 9)
        run(pb, 3, calm)
    assert not m[boss + 1] & 1, "the core outlived the shots"
    run(pb, 60, hold)
    assert not m[FUSE] and not m[SG["live"]], "the giant outlived the Golem"
    pb.stop(save=False)
    report.append("Pack in the aim, kill in the charge")


SS_SUN = {m.group(1): int(m.group(2)) for m in re.finditer(
    r"#define SS_(\w+) +(\d+)", (ROOT / "src/game/sun_golem.c").read_text())}


def test_pilot_view(report):
    """The pilot's numbers are the header's, and it sees every fist's blow."""
    from quintra_pyboy_env import QuintraPyBoyEnv as Env
    assert (Env.SUN_FIST2, Env.SUN_FISTS, Env.SUN_FUSE_T, Env.SUN_FUSE_X, Env.SUN_FUSE_Y,
            Env.SUN_FUSE_DIR) == tuple(SS[n] for n in (
                "FIST2", "FISTS", "FUSE_T", "FUSE_X", "FUSE_Y", "FUSE_DIR"))
    assert (Env.FU_AIM, Env.FU_CHARGE) == (K["FU_AIM"], K["FU_CHARGE"])
    env = Env.__new__(Env)
    env.addrs = {"_reach_queue": 0, "_sun_state": 1000, "_sg_fuse": 2000, "_room_world_width": 2001}
    env._hydra_heads_at = lambda: 646
    env._last_hostiles = [{"giant": True, "pattern": Env.GOLEM_SKIN}]
    mem = [0] * 2100
    mem[2001], mem[1000 + SS["FISTS"]] = 224, 4
    for k in range(4):
        base = 646 + k * 5 if k < 2 else 1000 + SS["FIST2"] + (k - 2) * 5
        mem[base:base + 5] = [40 * k + 20, 90, 0, SWEEP if k == 3 else DROP, 0]
    seen = env._golem_fists(mem)
    assert [h["x0"] for h in seen] == [18, 58, 98, 6] and len(seen) == 4, seen
    mem[2000], mem[1000 + SS["FUSE_T"]] = K["FU_AIM"], 30
    mem[1000 + SS["FUSE_X"]], mem[1000 + SS["FUSE_Y"]], mem[1000 + SS["FUSE_DIR"]] = 184, 95, 1
    lane, = env._golem_fists(mem)
    assert (lane["x0"], lane["x1"], lane["y0"], lane["y1"], lane["delay"]) == (5, 219, 97, 128, 30), lane
    # The cart's own box (golem_charge.c), hero by hero row.
    for py in range(60, 130):
        hits = py + 15 > 95 + 4 and py + 9 < 95 + 30
        assert hits == (lane["y0"] <= py + 12 < lane["y1"]), f"lane row {py}"
    mem[2000] = K["FU_STUCK"]
    assert env._golem_fists(mem) == [], "the pilot flees a stuck fist"
    report.append("the pilot reads all four and the giant's lane")


def test_slam_area(report):
    """The danger box the pilot is told, against the cart's own slam. A fist
    that hurts from 12 px up hits a hero who stands above its landing box:
    67 of 91 slam hits in the #1823 fights, none of them in the pilot's box."""
    from quintra_pyboy_env import QuintraPyBoyEnv as Env
    pb, _boss = enter_boss(6, keep_open=True)
    run(pb, 20, calm)
    m = pb.memory
    env = Env.__new__(Env)
    env.addrs = {n: addr(n) for n in ("_reach_queue", "_sun_state", "_sg_fuse", "_room_world_width")}
    env._hydra_heads_at = lambda: SCRATCH
    env._last_hostiles = [{"giant": True, "pattern": Env.GOLEM_SKIN}]
    fx, fy = 24, 84
    wrong, above, tried = [], 0, 0
    poses = [(fx, fy + dy) for dy in range(-26, 14)] + [(fx + dx, fy - 8) for dx in range(-14, 15)]
    for px, py in poses:
        # One fist over its mark, two ticks from the drop; the rest wait.
        for k in range(count(pb)):
            base = SCRATCH + k * 5 if k < 2 else SUN + SS["FIST2"] + (k - 2) * 5
            m[base + 3], m[base + 4] = REST, 200
        for i, v in enumerate((fx, fy, 24, TRACK, 2)):
            m[SCRATCH + i] = v
        told, = env._golem_fists(m)
        lost = False
        for _ in range(16):
            calm(pb)
            for i in range(32):             # no bullet may take the blame
                e = EN + i * 28
                if m[e] == ENT_PROJECTILE:
                    m[e + 1] = 0
            put16(pb, PL + 9, px)
            put16(pb, PL + 11, py)
            m[IFRAMES], m[PLAYER_HP] = 0, HP
            pb.tick()
            lost |= m[PLAYER_HP] < HP
        inside = (told["x0"] <= px + 8 < told["x1"] and told["y0"] <= py + 12 < told["y1"])
        tried += 1
        above += lost and py + 12 < fy + 2
        if lost != inside:
            wrong.append((px - fx, py - fy, lost))
    pb.stop(save=False)
    reach = env._fist_drop_reach()
    assert above == reach, f"the slam hit {above} poses above its landing box, the C rule says {reach}"
    assert not wrong, f"pilot and cart differ on {len(wrong)} of {tried} poses (dx, dy, hurt): {wrong[:8]}"
    report.append(f"the slam's danger box matches the cart on {tried} poses, {above} above the landing box")


def main():
    report = []
    test_pilot_view(report)
    test_slam_area(report)
    test_ramp(report)
    test_judgment(report)
    test_fusion(report)
    test_answers(report)
    test_pillars(report)
    test_pack_kill(report)
    print("[golem-fists] PASS " + "; ".join(report))


if __name__ == "__main__":
    main()
