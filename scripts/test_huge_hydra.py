#!/usr/bin/env python3
"""Live-ROM contract for the huge Hydra (#1306 part B): a BG coil with
three sprite heads on sprite necks.

Spec: docs/superpowers/specs/2026-12-15-huge-hydra.md
  - the coil is drawn from bank-1 BG tiles where the spec puts it;
  - the core (HP owner) never moves;
  - the hero cannot walk into the coil;
  - heads strike one at a time; a striking head hurts on touch and an
    idle head does not;
  - a shot at a living head hurts the core; one at the bare coil does not;
  - acts II and III wither the left and right heads; the middle one lives;
  - never more than 10 sprites on a line through the fight.
"""
import re
from pathlib import Path

from test_boss_identity import PL, addr, enter_boss, put16
from test_huge_golem import bg, clear_hostile_shots, ent16, hold_safe, oam_line_max

ROOT = Path(__file__).resolve().parent.parent
GEN = (ROOT / "src/render/hydra_huge_gen.c").read_text()
GEN_H = (ROOT / "src/render/hydra_huge_gen.h").read_text()
HH_W = int(re.search(r"#define HH_W (\d+)", GEN_H).group(1))
HH_H = int(re.search(r"#define HH_H (\d+)", GEN_H).group(1))
HH_X0, HH_Y0 = (28 - HH_W) // 2, 1
COIL = (HH_X0 * 8, HH_Y0 * 8, HH_W * 8, HH_H * 8)
SCRATCH = addr("_reach_queue") + int(re.search(
    r"SCRATCH_GOLEM\s+\(\(u8 \*\)reach_queue \+ (\d+)\)",
    (ROOT / "src/game/spawn_reach.h").read_text()).group(1))
IDLE, AIM, LUNGE, BITE, BACK, DEAD = range(6)
PLAYER_HP = PL + 2
SHOTS = ROOT / "tmp"


def array(name):
    body = re.search(rf"{name}\[\d+\] = \{{(.*?)\}};", GEN, re.S).group(1)
    return [int(v, 16) for v in re.findall(r"0x([0-9A-F]{2})", body)]


BMAP, BATTR = array("hh_body_map"), array("hh_body_attr")


def head(pb, i):
    b = SCRATCH + i * 4
    return [pb.memory[b + k] for k in range(4)]


def states(pb):
    return [head(pb, i)[2] for i in range(3)]


def hold_heads(pb):
    # Keep idle heads idle (a head that aims comes over the hero, and a
    # shot at it is a fair hit).
    for i in range(3):
        if head(pb, i)[2] == IDLE:
            pb.memory[SCRATCH + i * 4 + 3] = 200


def main():
    pb, boss = enter_boss(7, keep_open=True)
    SHOTS.mkdir(exist_ok=True)

    # 1. The coil as authored.
    for ty in range(HH_H):
        for tx in range(HH_W):
            i = ty * HH_W + tx
            if not BMAP[i]:
                continue
            at = (HH_X0 + tx, HH_Y0 + ty)
            assert bg(pb, 0, *at) == BMAP[i], f"coil tile at {at}"
            assert bg(pb, 1, *at) == BATTR[i], f"coil attr at {at}"

    # 2. Core fixed; heads strike one at a time; line cap.
    home = (ent16(pb, boss, 3), ent16(pb, boss, 7))
    seen, line_max, tells, prev_tell = set(), 0, 0, 0
    prev_x, jump = [head(pb, i)[0] for i in range(3)], (0, 0, 0)
    # Sample the heads at each hydra_huge_tick entry, one logic tick apart.
    # Read between PyBoy frames, a tick that overran the frame (a lag frame)
    # shows two ticks of motion at once (#1584: the slower volleys moved
    # that phase into this window; main lags more, 176 vs 110 frames in
    # 1500, and passed only on the phase).
    tick_at = addr("_hydra_huge_tick")
    samples = []
    pb.hook_register(tick_at >> 16, tick_at & 0xFFFF,
                     lambda log: log.append([head(pb, i)[:3] for i in range(3)]),
                     samples)
    for f in range(500):
        hold_safe(pb)
        pb.tick()
        tell = pb.memory[boss + 24]           # ai_data[7]: flash / volley tell
        tells += tell > prev_tell            # a fresh arming
        prev_tell = tell
        assert (ent16(pb, boss, 3), ent16(pb, boss, 7)) == home, f"core moved at {f}"
        st = states(pb)
        seen |= set(st)
        # A head glides home: no frame moves it more than 4 px across
        # (#1330: idle used to snap a head still out to the side; 4 is the
        # idle sway picking up its phase, root-7..root from rest root-4).
        for heads_now in samples:
            for i in range(3):
                x = heads_now[i][0]
                if heads_now[i][2] != DEAD and abs(x - prev_x[i]) > jump[0]:
                    jump = (abs(x - prev_x[i]), i, f)
                prev_x[i] = x
        samples.clear()
        active = [s for s in st if s not in (IDLE, DEAD)]
        assert len(active) <= 1, f"two heads striking at once: {st}"
        line_max = max(line_max, oam_line_max(pb))
        if f == 250:
            pb.screen.image.save(SHOTS / "huge-hydra-fight.png")
    pb.hook_deregister(tick_at >> 16, tick_at & 0xFFFF)
    assert {AIM, LUNGE, BITE, BACK}.issubset(seen), seen
    # The volley tell re-arms only once the draw has counted the last down.
    assert tells >= 2, f"the volley tell armed {tells} time(s) in 500 frames"
    assert line_max <= 10, f"{line_max} sprites on one line"
    assert jump[0] <= 4, f"head {jump[1]} jumped {jump[0]} px at frame {jump[2]}"

    # 3. The coil is a wall.
    put16(pb, PL + 9, COIL[0] + 24)
    put16(pb, PL + 11, COIL[1] + COIL[3] + 16)
    pb.button_press("up")
    for _ in range(60):
        hold_safe(pb)
        clear_hostile_shots(pb)
        pb.tick()
    pb.button_release("up")
    y = ent16(pb, PL, 11)
    assert COIL[1] + COIL[3] <= y + 8 <= COIL[1] + COIL[3] + 2, (
        f"hero not stopped at the coil's foot (y={y})")

    # 4. A striking head hurts; it lands where the hero stands.
    for _ in range(600):
        hold_safe(pb)
        pb.tick()
        if all(s in (IDLE, DEAD) for s in states(pb)):
            break
    put16(pb, PL + 9, 100)
    put16(pb, PL + 11, 96)
    for _ in range(600):
        hold_safe(pb)
        clear_hostile_shots(pb)
        pb.tick()
        if AIM in states(pb):
            break
    striker = states(pb).index(AIM)
    hp0, hit, bit_at = pb.memory[PLAYER_HP], False, None
    for _ in range(150):
        pb.memory[PL + 15] = 0
        clear_hostile_shots(pb)
        pb.tick()
        h = head(pb, striker)
        if h[2] in (IDLE, AIM):
            assert pb.memory[PLAYER_HP] == hp0, f"head did damage in state {h[2]}"
        if h[2] == BITE and bit_at is None:
            bit_at = (h[0], h[1])
            pb.screen.image.save(SHOTS / "huge-hydra-bite.png")
        hit |= pb.memory[PLAYER_HP] < hp0
        if bit_at and h[2] == BACK:
            break
    assert bit_at, "the head never bit"
    assert hit, f"a bite at {bit_at} on the hero at (100, 96) did no damage"

    # 5. Shots: at a living head they hurt; at the bare coil they do not.
    hold_safe(pb)
    for _ in range(600):
        hold_safe(pb)
        pb.tick()
        if all(s in (IDLE, DEAD) for s in states(pb)):
            break
    # Live player shots are moved onto points of the bare coil, the hidden
    # core's centre among them: none may hurt (only heads are targets).
    spots = [(COIL[0] + 4, COIL[1] + 8), (home[0] + 12, home[1] + 12),
             (COIL[0] + COIL[2] - 12, COIL[1] + 16), (COIL[0] + COIL[2] // 2, COIL[1] + 4)]
    put16(pb, PL + 9, 24)
    put16(pb, PL + 11, 120)
    hp_b, planted, en = pb.memory[boss + 14], 0, addr("_entities")
    for t in range(80):
        hold_safe(pb)
        clear_hostile_shots(pb)
        hold_heads(pb)
        if t % 2 == 0:
            pb.button_press("a")
        else:
            pb.button_release("a")
        for k in range(32):
            e = en + k * 28
            if pb.memory[e] == 1 and pb.memory[e + 1] & 0x10:
                sx, sy = spots[(t + k) % len(spots)]
                put16(pb, e + 3, sx)
                put16(pb, e + 7, sy)
                planted += 1
        pb.tick()
    pb.button_release("a")
    assert planted > 20, f"only {planted} shots planted on the coil"
    assert pb.memory[boss + 14] == hp_b, "a shot at the bare coil hurt the Hydra"
    mid = head(pb, 1)
    put16(pb, PL + 9, mid[0])
    put16(pb, PL + 11, mid[1] + 40)
    for _ in range(60):
        hold_safe(pb)
        clear_hostile_shots(pb)
        put16(pb, PL + 9, head(pb, 1)[0])
        # An idle head's scales are shut (#1584): send it at the hero.
        if head(pb, 1)[2] == IDLE and head(pb, 1)[3] > 1:
            pb.memory[SCRATCH + 4 + 3] = 1
        pb.button_press("a")
        pb.tick()
        pb.button_release("a")
        pb.tick()
    assert pb.memory[boss + 14] < hp_b, "shots at the middle head never hurt"

    # 6. Acts: drop HP into each act and watch the heads wither.
    mx = pb.memory[boss + 23]
    put16(pb, PL + 9, 24)
    put16(pb, PL + 11, 120)
    act_heads = []
    for frac in (0.70, 0.45, 0.20):
        pb.memory[boss + 14] = max(1, int(mx * frac))
        for _ in range(80):
            hold_safe(pb)
            clear_hostile_shots(pb)
            pb.tick()
        act_heads.append([s == DEAD for s in states(pb)])
        assert (ent16(pb, boss, 3), ent16(pb, boss, 7)) == home, "core moved"
    pb.screen.image.save(SHOTS / "huge-hydra-last-head.png")
    assert act_heads[-1] == [True, False, True], f"heads after the acts: {act_heads}"
    assert act_heads[0] != [False, False, False], f"act II took no head: {act_heads}"
    pb.stop(save=False)
    print(f"[huge-hydra] PASS coil {HH_W}x{HH_H} on screen, core fixed at {home}, "
          f"one strike at a time, coil blocks, bite at {bit_at} hurts, "
          f"head shots hurt and coil shots do not, heads wither by act "
          f"{act_heads}, {tells} volley tells, max {line_max} OBJ/line")


if __name__ == "__main__":
    main()
