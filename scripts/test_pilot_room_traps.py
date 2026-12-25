#!/usr/bin/env python3
"""#1495: the pilot sees a fault line and a thorn bloom (no ROM needed).

Stage 5's court start room (92) killed Corvin, Picsean and Vespine on every
seed. The hits were room traps the pilot could not see: a thorn ring borrows
the Riftwild snow id (walkable to the pilot), and a fault line's crack is
BG-only (never in the tile grid). The env now reports both as hazard boxes
read from the trap state, and the pilot's grid makes a dungeon thorn spikes.

Checks, against the cartridge's own hit tests (trap_fault.c fault_hit,
trap_thorn.c's feet-tile test) brute-forced over hero poses:
  1. an erupting fault's box holds every pose the band hits, and no pose
     behind the band;
  2. a crawling fault warns the whole lane with a delay, and a fault that
     has hit (or is idle) reports nothing;
  3. a thorn ring's boxes hold every pose whose feet are on a ring cell, and
     nothing off the ring but its gap;
  4. the next ring is reported with the step's passes left as its delay;
  5. nothing is read in a boss room or the Riftwild (shared scratch);
  6. the grid makes a dungeon thorn HAZARD_FLOOR and leaves Riftwild snow;
  7. a hero standing on a drawn ring, routed along it, steps off it;
  8. mid-lane in an erupting fault, every routed pad leaves by the nearer
     side (no shuttle);
  9. a pendulum's boxes hold every pose its blade hits in the next 24 frames,
     and no pose it misses in all of them; a retired one is silent (#1693);
 10. a shot is dodged by the box the cart tests it with, whatever its size:
     never let through, never more than the slack too early (#1693);
 11. the wheel's balls and their next place, and a sink's core, hold exactly
     the poses the cart hurts; a resting seal is silent (#1693).
"""
import re
from pathlib import Path

import run_pyboy_checkpoints as pilot
from quintra_pyboy_env import ACTION_LEFT, QuintraPyBoyEnv

RQ, BOSS, RS, PEND, SINK = 0xC800, 0xCA32, 0xC000, 0xCA33, 0xCA40
T, TH = RQ + QuintraPyBoyEnv.TRAP_OFS, RQ + QuintraPyBoyEnv.THORN_OFS
WORLD_W = 20

failures = []
checks = []


def check(ok: bool, label: str) -> None:
    checks.append(label)
    print(("PASS " if ok else "FAIL ") + label)
    if not ok:
        failures.append(label)


def env_with(mem: bytearray) -> QuintraPyBoyEnv:
    env = QuintraPyBoyEnv.__new__(QuintraPyBoyEnv)
    env.addrs = {"_reach_queue": RQ, "_procgen_current_room_is_boss": BOSS,
                 "_run_state": RS, "_trap_pend_live": PEND, "_trap_sink": SINK}
    return env


def fault_mem(state: int, row: int, head: int, timer: int) -> bytearray:
    mem = bytearray(0x10000)
    mem[T + 5] = 1
    mem[T + 6], mem[T + 10], mem[T + 14], mem[T + 18] = row, head, state, timer
    mem[T + 22] = WORLD_W
    return mem


def inside(boxes, cx: int, cy: int) -> bool:
    return any(b["x0"] <= cx < b["x1"] and b["y0"] <= cy < b["y1"] for b in boxes)


def cart_fault_hits(px: int, py: int, row: int, band: int, west: bool) -> bool:
    """trap_fault.c fault_hit's box test (the floor test aside)."""
    top = row << 3
    lx = band << 3 if west else (band - 1) << 3
    return not (px + 12 < lx or px + 3 >= lx + 16
                or py + 15 < top or py + 4 >= top + 16)


POSES = [(px, py) for px in range(-8, WORLD_W * 8) for py in range(0, 17 * 8)]

# 1. Erupting, both ways. trap_wall_y is the next head to paint.
ok = True
for west, head in ((False, 9), (True, 9)):
    state = 0x90 | 2 | (0x04 if west else 0)
    boxes = env_with(fault_mem(state, 7, head, 1))._fault_cells(fault_mem(state, 7, head, 1))
    band = head + 1 if west else head - 1
    for px, py in POSES:
        hit = cart_fault_hits(px, py, 7, band, west)
        if hit and not inside(boxes, px + 8, py + 12):
            ok = False
        # The band's trailing edge, exactly: lx + 21 running west (lx = band
        # * 8), lx - 4 running east (lx = (band - 1) * 8).
        behind = (px + 8 >= band * 8 + 21) if west else (px + 8 < (band - 1) * 8 - 4)
        if behind and inside(boxes, px + 8, py + 12):
            ok = False
    if not all(b["delay"] == 0 for b in boxes):
        ok = False
check(ok, "an erupting fault's box holds every band hit and nothing behind it")

# 1b. #1673 review: the head is a u8. Past column 0 running west it wraps to
# 255 (then 254, 253) and the cart's band, (u8)(head + 1), is 0 and then off
# the map: no hit. The lane must not read hot after the band has left.
wrap_ok = True
for head, want_band in ((255, 0), (254, None), (253, None)):
    state = 0x90 | 2 | 0x04
    mem = fault_mem(state, 7, head, 1)
    boxes = env_with(mem)._fault_cells(mem)
    if want_band is None:
        wrap_ok &= boxes == []
    else:
        wrap_ok &= (len(boxes) == 1 and boxes[0]["x1"] == want_band * 8 + 21
                    and all(inside(boxes, px + 8, py + 12) for px, py in POSES
                            if cart_fault_hits(px, py, 7, want_band, True)))
check(wrap_ok, "a westward band past column 0 wraps as the cart's u8 does")

# 2. Crawling: the whole lane, with a delay; hit or idle: nothing.
mem = fault_mem(0x90 | 1, 7, 5, 10)
boxes = env_with(mem)._fault_cells(mem)
# Every pose any band position along the lane would hit is in the box.
crawl_ok = (len(boxes) == 1 and boxes[0]["delay"] == max(64 - 10, (WORLD_W - 5) * 2)
            and all(inside(boxes, px + 8, py + 12) for px, py in POSES
                    if any(cart_fault_hits(px, py, 7, band, False)
                           for band in range(1, WORLD_W))))
mem_hit = fault_mem(0x90 | 2 | 0x08, 7, 9, 1)
mem_idle = fault_mem(0x90, 7, 9, 100)
check(crawl_ok and not env_with(mem_hit)._fault_cells(mem_hit)
      and not env_with(mem_idle)._fault_cells(mem_idle),
      "a crawling fault warns its lane with a delay; a spent or idle one is silent")


# 3-4. A thorn bloom: pod (8, 6), reach 3.
def thorn_mem(step: int, timer: int, radius: int, gap: int = 0) -> bytearray:
    mem = bytearray(0x10000)
    mem[RQ + QuintraPyBoyEnv.MAGMA_COUNT_OFS] = QuintraPyBoyEnv.THORN_MARK
    for k, v in enumerate((8, 6, step, timer, radius, gap, 0, 0, 3)):
        mem[TH + k] = v
    return mem


def ring_cells(px: int, py: int, d: int, gap: int) -> set:
    cells = set()
    for x in range(px - d, px + 2 + d):
        cells |= {(x, py - d), (x, py + 1 + d)}
    for y in range(py - d + 1, py + 1 + d):
        cells |= {(px - d, y), (px + 1 + d, y)}
    gaps = {0: {(px, py - d), (px + 1, py - d)}, 1: {(px + 1 + d, py), (px + 1 + d, py + 1)},
            2: {(px, py + 1 + d), (px + 1, py + 1 + d)}, 3: {(px - d, py), (px - d, py + 1)}}
    return cells - gaps[gap], gaps[gap]


mem = thorn_mem(step=3, timer=12, radius=2)    # radius 2 drawn, 3 is next
cells = env_with(mem)._thorn_cells(mem)
drawn = [b for b in cells if b["delay"] == 0]
coming = [b for b in cells if b["delay"]]
ring, gap = ring_cells(8, 6, 2, 0)
ok = True
for px, py in POSES:
    feet = ((px + 8) >> 3, (py + 12) >> 3)
    if feet in ring and not inside(drawn, px + 8, py + 12):
        ok = False
    if feet not in ring and feet not in gap and inside(drawn, px + 8, py + 12):
        ok = False
check(ok, "a drawn thorn ring's boxes are exactly its cells (and its gap)")
ring3, _ = ring_cells(8, 6, 3, 0)
check(bool(coming) and all(b["delay"] == 12 for b in coming)
      and all(inside(coming, x * 8 + 4, y * 8 + 4) for x, y in ring3),
      "the next ring is reported with the step's passes left as its delay")

# 4b. A repaint job in hand (job 3, want 1): the step has moved on to its
# 20-pass count, but the radius-1 ring is drawn within a few passes (the
# stage 8 entry, seed 1, thorn hit). It is reported now, at delay 1.
mem = thorn_mem(step=2, timer=20, radius=0)
mem[TH + 6], mem[TH + 7] = 3, 1
cells = env_with(mem)._thorn_cells(mem)
ring1, _ = ring_cells(8, 6, 1, 0)
check(all(inside([b for b in cells if b["delay"] == 1], x * 8 + 4, y * 8 + 4)
          for x, y in ring1),
      "a ring a repaint job is drawing is reported at once (delay 1)")

# 5. Boss room, Riftwild.
for label, poke in (("boss room", BOSS), ("Riftwild", RS + 17)):
    m = thorn_mem(3, 12, 2)
    m[T + 5] = 1
    m[T + 14] = 0x90 | 2
    m[poke] = 1
    check(env_with(m)._room_trap_cells(m) == [], f"nothing is read in a {label}")

# 6. The grid.
tiles = [1] * (20 * 17)
tiles[5 * 20 + 5] = pilot.THORN_TILE
grid, _, _ = pilot.observation_grid({"tiles": tiles, "world_mode": False})
wild, _, _ = pilot.observation_grid({"tiles": tiles, "world_mode": True})
check(grid[5 * 20 + 5] in pilot.HAZARD_FLOOR and wild[5 * 20 + 5] == pilot.THORN_TILE,
      "a dungeon thorn is HAZARD_FLOOR to the pilot; Riftwild snow is not")

# 7. On a drawn ring (radius 2, top row y = 4), routed along it: step off.
pilot.reset_pilot()
mem = thorn_mem(step=3, timer=12, radius=2)
tiles = [1] * (20 * 17)
for x, y in ring:
    tiles[y * 20 + x] = pilot.THORN_TILE
hero = {"x": 70, "y": 22, "tiles": tiles, "hostiles": [], "projectiles": [],
        "world_mode": False, "hazards": env_with(mem)._room_trap_cells(mem)}
on = pilot.hazard_score(hero, hero["x"], hero["y"])
out = pilot.evade_filter(hero, ACTION_LEFT)
after = pilot._path(hero, out & 0x0F)[7]
check(on > 0 and pilot.hazard_score(hero, *after) == 0,
      f"a hero on a drawn ring steps off it (on={on}, pad={out:#x}, pose {after})")

# 8. Mid-lane in an erupting fault, whatever the route says (it alternated
# LEFT and DOWN in stage 7 court, seed 3), the hero leaves by the shortest
# side every beat instead of shuttling. Lane rows 9-10: out is 12 px down
# and 16 px up from y 72.
pilot.reset_pilot()
mem = fault_mem(0x90 | 2, 9, 6, 1)    # running east, band at 5: on its way
lane = {"x": 117, "y": 72, "tiles": [1] * (20 * 17), "hostiles": [],
        "projectiles": [], "world_mode": False,
        "hazards": env_with(mem)._room_trap_cells(mem)}
outs = {pad: pilot.evade_filter(lane, pad) & 0x0F
        for pad in (ACTION_LEFT, pilot.ACTION_DOWN, pilot.ACTION_UP, 0)}
check(set(outs.values()) == {pilot.ACTION_DOWN},
      f"mid-lane, every routed pad leaves the fault by its nearer side ({outs})")


# 1c. #1673: a room bloom is "thorn_bloom", apart from Briar Crown's Bramble
# Creep bands ("thorn", #1621): their margin, Briar's thorn-only checks and
# the room-trap tie-break must not mix them up.
mem = thorn_mem(step=3, timer=12, radius=2)
bloom = env_with(mem)._thorn_cells(mem)
check(bool(bloom) and all(b["kind"] == "thorn_bloom" for b in bloom)
      and pilot.thorn_boxes({"hazards": bloom}) == []
      and "thorn" not in pilot.ROOM_TRAP_KINDS and "thorn_bloom" in pilot.ROOM_TRAP_KINDS
      and pilot.HAZARD_MARGIN["thorn"] == 1 and pilot.HAZARD_MARGIN["thorn_bloom"] == 0,
      "a room bloom is thorn_bloom, never Briar's thorn band")

# 9. A pendulum on each axis, at every beat of its swing.
SRC = Path(__file__).resolve().parent.parent / "src/game"
pend_c = (SRC / "trap_pendulum.c").read_text()
sine = [int(v) for v in re.search(r"pend_sine\[PEND_HALF\] = \{([^}]*)\}", pend_c).group(1).replace(",", " ").split()]
check(tuple(sine) == QuintraPyBoyEnv.PEND_SINE and len(sine) == 60, "the pendulum's sine is the cart's")


def pend_hits(px: int, py: int, hx: int, hy: int) -> bool:
    """trap_pendulum.c pend_hit's box test."""
    return not (px + 12 < hx - 6 or px + 3 >= hx + 6
                or py + 15 < hy - 6 or py + 4 >= hy + 6)


NEAR = [(px, py) for px in range(28, 100, 1) for py in range(16, 90, 1)]
held = tight = True
for axis in (0, 4):
    for beat in range(0, 120, 7):
        mem = bytearray(0x10000)
        mem[PEND], mem[T + 5] = 1, 1
        mem[T + 6], mem[T + 10], mem[T + 14], mem[T + 18] = 8, 6, 0x30 | axis, beat
        boxes = env_with(mem)._pendulum_cells(mem)
        heads = [(72 + (o if axis else 0), 56 + (0 if axis else o))
                 for o in (QuintraPyBoyEnv._pendulum_offset(beat + k) for k in range(1, 25))]
        for px, py in NEAR:
            for box, lot in zip(boxes, (heads[:12], heads[12:])):
                hit, said = any(pend_hits(px, py, *h) for h in lot), inside([box], px + 8, py + 12)
                held &= said or not hit
                # The head steps up to 2 px: the box may fill such a step.
                tight &= hit or not said or any(pend_hits(px + d * (axis > 0), py + d * (axis == 0), *h)
                                                for h in lot for d in (-1, 1))
check(held, "a pendulum's boxes hold every pose its blade hits")
check(tight, "and nothing its blade does not sweep")
mem[PEND] = 0
check(env_with(mem)._pendulum_cells(mem) == [], "a retired pendulum is silent")

# 10. entity.c aabb_overlap_player: the hero's 6x6 at (x+5, y+9) against the
# shot's own hitbox byte. A shot standing still: the pilot reports it whenever
# the cart would, and never from further off than its slack.
sure = near = True
for hb in (0x44, 0x55, 0x66, 0x77, 0xE6, 0x6E, 0xEE, 0xAA):
    w, h = hb >> 4, hb & 15
    shot = {"x": 60, "y": 60, "vx": 0, "vy": 0, "w": w, "h": h}
    for px in range(36, 86):
        for py in range(32, 86):
            cart = px + 11 > 60 and 60 + w > px + 5 and py + 15 > 60 and 60 + h > py + 9
            said = pilot._first_hit({"projectiles": [shot]}, [(px, py)]) == 1
            sure &= said or not cart
            near &= not said or (px + 12 > 60 and 61 + w > px + 5 and py + 16 > 60 and 61 + h > py + 9)
check(sure, "no shot box is read smaller than the cart's")
check(near, "nor more than a pixel larger")
env_src = (Path(__file__).resolve().parent / "quintra_pyboy_env.py").read_text()
check('"w": mem[base + 25] >> 4, "h": mem[base + 25] & 15' in env_src
      and '"hitbox": mem[base + 25]' in env_src, "the env reads each shot's own hitbox byte")

# 11. The wheel, the sink. A pose is hurt by the tile under its feet
# centre (x+8, y+12), or by the seal's core.
ALL = [(px, py) for px in range(0, 160) for py in range(0, 130)]


def exact(boxes, hurts) -> bool:
    return all(inside(boxes, px + 8, py + 12) == hurts(px + 8, py + 12) for px, py in ALL)


def floor_mem(count: int, state) -> bytearray:
    mem = bytearray(0x10000)
    mem[RQ + QuintraPyBoyEnv.MAGMA_COUNT_OFS] = count
    for k, v in enumerate(state):
        mem[TH + k] = v
    return mem


# One swell: neither a wheel nor a thorn.
mem = floor_mem(1, (4, 0, 0, 4, 0, 0, 4, 0, 0, 2, 0, 0, 2, 0, 0, 9, 0, 0))
check(env_with(mem)._wheel_cells(mem) == [] and env_with(mem)._thorn_cells(mem) == [],
      "a magma room is not read as a wheel")

wheel_c = (SRC / "trap_wheel.c").read_text()


def c_table(name: str) -> list[list[int]]:
    body = re.search(name + r"\[8\](?:\[3\])? = \{(.*?)\};", wheel_c, re.S).group(1)
    return [int(v) for v in re.findall(r"-?\d+", body)]


lens, adx, ady = c_table("arm_len"), c_table("arm_dx"), c_table("arm_dy")
arms_ok = True
for angle in range(8):
    for arms, turn in ((1, 1), (2, 7)):
        def balls(a):
            return {(9 + adx[q * 3 + k], 8 + ady[q * 3 + k])
                    for q in ((a + 4 * n) & 7 for n in range(arms)) for k in range(lens[q])}
        for timer in (40, 10):
            mem = floor_mem(0x80, (9, 8, angle, timer, turn, arms))
            boxes = env_with(mem)._wheel_cells(mem)
            now, nxt = balls(angle), balls((angle + turn) & 7) if timer <= 24 else set()
            arms_ok &= exact([b for b in boxes if b["delay"] == 0], lambda x, y: (x >> 3, y >> 3) in now)
            arms_ok &= exact([b for b in boxes if b["delay"] == timer], lambda x, y: (x >> 3, y >> 3) in nxt)
check(arms_ok, "the wheel's balls, and its shadow's place with the passes left")

mem = bytearray(0x10000)
sink_ok = True
for phase, timer, delay in ((1, 33, 33), (2, 70, 0)):
    for k, v in enumerate((11, 7, phase, timer)):
        mem[SINK + k] = v
    boxes = env_with(mem)._sink_cells(mem)
    sink_ok &= [b["delay"] for b in boxes] == [delay]
    sink_ok &= exact(boxes, lambda x, y: abs(((11 - 1) << 3) + 8 - x) <= 4 and abs((7 << 3) + 8 - y) <= 4)
mem[SINK + 2] = 0
check(sink_ok and env_with(mem)._sink_cells(mem) == []
      and "#define SINK_CORE_PX        4" in (SRC / "trap_sink.h").read_text(),
      "a sink's core while it pulses and pulls, not at rest")

print(f"[pilot-room-traps] {'FAIL' if failures else 'PASS'} "
      f"{len(checks) - len(failures)}/{len(checks)}")
raise SystemExit(1 if failures else 0)
