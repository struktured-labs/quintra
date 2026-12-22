#!/usr/bin/env python3
"""Wolfkin full-Will MAX split by input (#438).

Spec: docs/superpowers/specs/2026-12-03-wolfkin-max-dive-spin.md

Sword Dive (d-pad + A): flies out ~96-112 px (or to a wall), returns to the
exact origin pixel, full i-frames out and back only, the blade cuts each body
once per leg (away, then home), the lane fan fires once at the cast.

Whirlwind (A alone): sustained while A is held, ends on release or at the
cap, ~75% walking pace, re-hits about once per revolution, no i-frames,
recast lock armed when it ends.
"""
import os
import re
from pathlib import Path

from test_will_max import (
    ENTITIES, ENTITY_SIZE, LEVEL_OFFSET, PLAYER, WILL_OFFSET,
    boot, clear_arena, player_shots, put16,
)

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc"))
NOI = ROM.with_suffix(".noi").read_text()


def addr(name):
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(f"missing symbol {name}")
    return int(match.group(1), 16)


def define(name):
    text = (ROOT / "src/game/wolfkin_max.h").read_text()
    return int(re.search(rf"#define {name}\s+(\d+)", text).group(1))


MODE = addr("_wolfkin_max_mode")
SPIN_TICKS = addr("_wolfkin_max_spin_ticks")
ORIGIN_X = addr("_wolfkin_max_origin_x")
ORIGIN_Y = addr("_wolfkin_max_origin_y")
SLOW = addr("_picsean_vortex_slow_charge")
LIVE = addr("_will_maxfx_live")
STATUS_KIND = addr("_enemy_status_kind")
STATUS_TICKS = addr("_enemy_status_ticks")
TILEMAP = addr("_room_tilemap")
ANIM = addr("_entity_anim_counter")     # one step per logic tick
RNG_STATE = addr("_rng_state")
# The spin's procs (statuses that replace STOP and let the dummy drift out of
# the blade) roll the RNG, so the re-hit count follows the RNG state the
# earlier sections leave: 10-15 hits over four seeds, the same on every build.
# Seeding it makes the count a property of the spin, not of how many loop
# passes boot and the dive took (#1071 shortened a wide paint and moved it).
SPIN_SEED = 0x13371337
SPIN_CAP = define("WOLFKIN_SPIN_MAX_TICKS")
REACH = define("WOLFKIN_DIVE_REACH")
OUT, BACK, SPIN = 1, 2, 3
HP, IFRAMES, COOLDOWN, MOVE_ACC = PLAYER + 2, PLAYER + 15, PLAYER + 22, PLAYER + 23
QSTATUS_STOP = 4
PX, PY = 24, 64
WALL_TILE = 2   # BGT_WALL
PORTAL_TILE = 34  # BGT_PORTAL


def put_fix8(pb, address, pixels):
    raw = (pixels & 0xFFFF) << 8
    for i in range(4):
        pb.memory[address + i] = (raw >> (i * 8)) & 0xFF


def get16(pb, a):
    return pb.memory[a] | (pb.memory[a + 1] << 8)


def settle_x(pb, x):
    # A write between frames can land mid-update; the game then stores its
    # own x over it and the "start" is wherever the hero already was (seen:
    # 66 after writing 24). Re-write until the position survives a frame.
    for _ in range(8):
        put16(pb, PLAYER + 9, x)
        pb.tick()
        if get16(pb, PLAYER + 9) == x:
            return
    raise AssertionError(f"hero x would not settle at {x}")


def pos(pb):
    return get16(pb, PLAYER + 9), get16(pb, PLAYER + 11)


def ent_x(pb, e):
    return get16(pb, e + 3)


def crawler(pb, slot, x, y, hp=200):
    """A poise-0 body frozen by STOP, so only hits move it."""
    e = ENTITIES + slot * ENTITY_SIZE
    for i in range(ENTITY_SIZE):
        pb.memory[e + i] = 0
    pb.memory[e] = 2
    pb.memory[e + 1] = 0x07
    put_fix8(pb, e + 2, x)
    put_fix8(pb, e + 6, y)
    pb.memory[e + 12] = 20
    pb.memory[e + 14] = hp
    pb.memory[e + 16] = 120
    pb.memory[e + 25] = 0x77
    pb.memory[e + 26] = 1
    pb.memory[STATUS_KIND + slot] = QSTATUS_STOP
    pb.memory[STATUS_TICKS + slot] = 250
    return e


def hostile_shot(pb, slot, x, y):
    e = ENTITIES + slot * ENTITY_SIZE
    for i in range(ENTITY_SIZE):
        pb.memory[e + i] = 0
    pb.memory[e] = 1
    pb.memory[e + 1] = 0x03
    put_fix8(pb, e + 2, x)
    put_fix8(pb, e + 6, y)
    pb.memory[e + 12] = 28
    pb.memory[e + 14] = 1
    pb.memory[e + 16] = 90
    pb.memory[e + 25] = 0x77
    pb.memory[e + 26] = 1
    return e


def cast_origin(pb, pressed_at):
    """Where he stood when the dive committed. The press frame may walk one
    step before the weapons pass casts, so allow that much."""
    o = (get16(pb, ORIGIN_X), get16(pb, ORIGIN_Y))
    assert abs(o[0] - pressed_at[0]) <= 2 and o[1] == pressed_at[1], (
        f"dive origin {o} is not where A was pressed {pressed_at}")
    return o


def cross_rend_x(pb):
    """World x of the Cross-Rend X while its closing cel (tile 202) is up."""
    xs = [pb.memory[0xFE00 + k * 4 + 1] for k in range(32, 36)
          if pb.memory[0xFE00 + k * 4 + 2] == 202 and pb.memory[0xFE00 + k * 4]]
    if len(xs) < 2:
        return None
    return (min(xs) + max(xs)) // 2 - 4


def blade(pb):
    return [s for s in player_shots(pb) if pb.memory[s + 23] == 0xF1
            and (pb.memory[s + 24] & 0x60) == 0x20]


def spikes(pb):
    return [s for s in player_shots(pb) if pb.memory[s + 23] == 0xF1
            and pb.memory[s + 24] & 0x40]


def arm(pb, x=PX, y=PY):
    pb.button_release("a")
    for b in ("right", "left", "up", "down"):
        pb.button_release(b)
    pb.tick(4)
    for _ in range(400):            # let any live MAX finish
        if not pb.memory[MODE] and not pb.memory[LIVE]:
            break
        pb.tick()
    clear_arena(pb)
    put16(pb, PLAYER + 9, x)
    put16(pb, PLAYER + 11, y)
    pb.memory[PLAYER + 13] = 1        # facing east
    pb.memory[HP] = pb.memory[PLAYER + 1]
    pb.memory[PLAYER + 8] = 0         # LCK 0: no crits
    pb.memory[PLAYER + WILL_OFFSET] = 90
    pb.memory[PLAYER + LEVEL_OFFSET] = 1
    pb.memory[SLOW] = 0
    pb.memory[COOLDOWN] = 0
    pb.tick(2)
    pb.memory[IFRAMES] = 0


def cast(pb, pad):
    """Hold pad (or nothing) + A until the Will tier is spent."""
    if pad:
        pb.button_press(pad)
    pb.button_press("a")
    for _ in range(40):
        pb.tick()
        if pb.memory[PLAYER + LEVEL_OFFSET] == 0:
            break
    assert pb.memory[PLAYER + LEVEL_OFFSET] == 0, "MAX did not fire"
    if pad:
        pb.button_release(pad)


def check(label, cond, detail=""):
    assert cond, f"{label} FAILED {detail}"
    print(f"  ok  {label}")


def dive_tests(pb):
    # 1) Open court: out ~REACH px, back to the exact pixel, i-frames only
    # while flying, the lane fan fires once.
    arm(pb)
    origin = pos(pb)
    # Beyond the lanes' 54 px range, and short of the L4 shear's 32 px round
    # the turn point (#1682), so only the blade can reach it.
    far = crawler(pb, 10, PX + 78, PY + 8)
    cast(pb, "right")
    pb.button_release("a")
    origin = cast_origin(pb, origin)
    check("dive: starts on d-pad + A", pb.memory[MODE] == OUT,
          f"mode={pb.memory[MODE]}")
    check("dive: parented stab blade", len(blade(pb)) == 4,
          f"pieces={len(blade(pb))}")
    fan = len(spikes(pb))
    check("dive: Moonfang lanes + Will wave fire at the cast", fan >= 6,
          f"spikes={fan}")
    max_dx, frames, spikes_seen, back_seen = 0, 0, fan, False
    turn_x = shear_x = None
    last_far = (ent_x(pb, far), pb.memory[far + 14])
    far_hits = []
    while pb.memory[MODE] and frames < 400:
        pb.tick()
        frames += 1
        x, y = pos(pb)
        max_dx = max(max_dx, x - origin[0])
        check_y = y == origin[1]
        assert check_y, f"dive drifted off its line: y={y}"
        if pb.memory[MODE]:
            assert pb.memory[IFRAMES] > 0, f"i-frames dropped mid-dive at {frames}"
            assert not pb.memory[IFRAMES] & 4, "hurt flicker mid-dive"
        if pb.memory[MODE] == BACK and not back_seen:
            turn_x = x if turn_x is None else turn_x
        shear_x = shear_x if shear_x is not None else cross_rend_x(pb)
        if pb.memory[MODE] == BACK:
            back_seen = True
            n = len(spikes(pb))
            assert n <= spikes_seen, "a second fan fired on the return"
        spikes_seen = len(spikes(pb))
        fx, fhp = ent_x(pb, far), pb.memory[far + 14]
        if fhp < last_far[1]:
            far_hits.append((pb.memory[MODE], fx - last_far[0]))
        last_far = (fx, fhp)
    check("dive: reach", REACH - 8 <= max_dx <= 112, f"max dx={max_dx}")
    check("dive: turned and came home", back_seen and not pb.memory[MODE])
    # Cross-Rend shears where he turned (20 px ahead of his centre, kept
    # 12 px inside the room) instead of 44 px ahead of the cast.
    for _ in range(40):
        if shear_x is not None or not pb.memory[LIVE]:
            break
        pb.tick()
        shear_x = cross_rend_x(pb)
    width = pb.memory[addr("_room_world_width")]
    want = min(turn_x + 8 + 20, width - 12) if turn_x is not None else None
    check("dive: Cross-Rend shears at the turnaround",
          shear_x is not None and abs(shear_x - want) <= 3,
          f"shear x={shear_x} turn x={turn_x} want={want}")
    check("dive: lands on the exact origin pixel", pos(pb) == origin,
          f"{pos(pb)} vs {origin}")
    check("dive: i-frames drop on landing", pb.memory[IFRAMES] == 0,
          f"iframes={pb.memory[IFRAMES]}")
    check("dive: blade gone after landing", not blade(pb))
    check("dive: short recovery", 10 <= pb.memory[COOLDOWN] <= 26,
          f"cooldown={pb.memory[COOLDOWN]}")
    legs = [m for m, _ in far_hits]
    check("dive: blade cuts a body once per leg",
          legs.count(OUT) == 1 and legs.count(BACK) <= 1 and len(far_hits) == 2,
          f"hits={far_hits}")
    out_kb = [dx for m, dx in far_hits if m == OUT]
    back_kb = [dx for m, dx in far_hits if m != OUT]
    check("dive: outbound knocks away, return knocks home",
          out_kb and out_kb[0] > 0 and back_kb and back_kb[0] < 0,
          f"hits={far_hits}")

    # 2) A wall ahead turns the dive at once; it still lands on the origin.
    arm(pb)
    origin = pos(pb)
    for row in range(17):
        pb.memory[TILEMAP + row * 20 + 9] = WALL_TILE   # wall column at x=72
    cast(pb, "right")
    pb.button_release("a")
    origin = cast_origin(pb, origin)
    max_dx, frames = 0, 0
    while pb.memory[MODE] and frames < 200:
        pb.tick()
        frames += 1
        max_dx = max(max_dx, pos(pb)[0] - origin[0])
    check("dive: wall turns it early", 0 < max_dx < 48, f"max dx={max_dx}")
    check("dive: wall return lands on the origin", pos(pb) == origin,
          f"{pos(pb)} vs {origin}")

    # 3) Hostile fire and bodies cannot touch him in flight.
    arm(pb)
    hp = pb.memory[HP]
    cast(pb, "right")
    pb.button_release("a")
    ticks = 0
    while pb.memory[MODE] and ticks < 300:
        x, y = pos(pb)
        hostile_shot(pb, 14, x + 4, y + 8)
        crawler(pb, 13, x + 4, y + 8)
        pb.tick()
        ticks += 1
        # The landing tick drops the i-frames, so a body parked on him may
        # land its hit on that very tick; any earlier hit is a failure.
        assert pb.memory[HP] == hp or not pb.memory[MODE], (
            f"hurt in flight at tick {ticks}")
    check("dive: untouchable for the whole round trip", ticks > 20,
          f"ticks={ticks}")

    # 4) The edge of the room stops it before the door band.
    arm(pb, x=96)
    cast(pb, "right")
    pb.button_release("a")
    width = pb.memory[addr("_room_world_width")]
    worst, frames = 0, 0
    while pb.memory[MODE] and frames < 300:
        frames += 1
        pb.tick()
        worst = max(worst, pos(pb)[0])
    check("dive: stops short of the room edge",
          worst <= width - 17 and not pb.memory[MODE],
          f"x={worst} width={width} mode={pb.memory[MODE]}")

    # 5) A rift well on the line turns the dive (no room swap mid-flight),
    # and a gate that closes on the walked path lands him where it blocks.
    arm(pb)
    for row in range(17):
        pb.memory[TILEMAP + row * 20 + 9] = PORTAL_TILE  # well column x=72
    origin = pos(pb)
    cast(pb, "right")
    pb.button_release("a")
    origin = cast_origin(pb, origin)
    screen0 = pb.memory[addr("_loop_current_screen")]
    max_dx, frames = 0, 0
    while pb.memory[MODE] and frames < 200:
        pb.tick()
        frames += 1
        max_dx = max(max_dx, pos(pb)[0] - origin[0])
    check("dive: a rift well turns it", 0 < max_dx < 52 and pos(pb) == origin,
          f"max dx={max_dx} pos={pos(pb)} origin={origin}")
    check("dive: no room swap through the well",
          pb.memory[addr("_loop_current_screen")] == screen0)

    arm(pb)
    origin = pos(pb)
    cast(pb, "right")
    pb.button_release("a")
    origin = cast_origin(pb, origin)
    frames = 0
    while pb.memory[MODE] == OUT and frames < 200:
        pb.tick()
        frames += 1
    for row in range(17):                      # gate slams behind him
        pb.memory[TILEMAP + row * 20 + 6] = WALL_TILE
    while pb.memory[MODE] and frames < 400:
        pb.tick()
        frames += 1
    x = pos(pb)[0]
    check("dive: a gate on the path lands him at the gate",
          not pb.memory[MODE] and 6 * 8 + 1 <= x + 2 <= 9 * 8 + 4,
          f"x={x} mode={pb.memory[MODE]}")
    check("dive(gate): i-frames dropped", pb.memory[IFRAMES] == 0)
    for row in range(17):
        pb.memory[TILEMAP + row * 20 + 6] = 1


def spin_tests(pb):
    # 5) A alone: the whirlwind runs while A is held, re-hits each body about
    # once per revolution, has no i-frames and arms the lock only at the end.
    arm(pb, x=72)
    x0, y0 = pos(pb)
    body = crawler(pb, 10, x0 + 22, y0 + 4)
    for k in range(4):
        pb.memory[RNG_STATE + k] = (SPIN_SEED >> (8 * k)) & 0xFF
    cast(pb, None)                       # A stays held
    check("spin: starts on A alone", pb.memory[MODE] == SPIN,
          f"mode={pb.memory[MODE]}")
    check("spin: no Moonfang fan or wave", not spikes(pb))
    check("spin: four-piece blade", len(blade(pb)) == 4,
          f"pieces={len(blade(pb))}")
    check("spin: no i-frames", pb.memory[IFRAMES] == 0)
    check("spin: lock waits for the end", pb.memory[SLOW] == 0)
    start = get16(pb, SPIN_TICKS)
    check("spin: cap constant", SPIN_CAP - 4 <= start <= SPIN_CAP, f"{start}")
    hp0 = pb.memory[body + 14]
    drops, last = [], hp0
    for _ in range(240):
        pb.tick()
        hp = pb.memory[body + 14]
        if hp < last:
            drops.append(last - hp)
        last = hp
    # One revolution is 16 video frames on the hardware clock (#544), so
    # 240 frames is about 15 turns while the room loop keeps up (a pass
    # over 3 frames gives some phase back; one dummy body never does).
    revs = 240 / 16
    check("spin: sustained while A is held", pb.memory[MODE] == SPIN,
          f"mode={pb.memory[MODE]}")
    check("spin: re-hits about once per revolution",
          revs - 2 <= len(drops) <= revs + 2 and len(drops) >= 3,
          f"hits={len(drops)} revs={revs:.1f}")
    base = {pb.memory[s + 26] for s in blade(pb)}
    check("spin: blade damage 5-7", len(base) == 1 and 5 <= min(base) <= 7,
          f"blade damage={base}")
    # The dummy is weak to Wolfkin's fire: a cut lands at base or base*1.5.
    d0 = min(base)
    check("spin: one cut per landing (no stacked pieces)",
          all(d in (d0, d0 + (d0 + 1) // 2) for d in drops), f"drops={drops}")
    # A hostile shot on him lands: no i-frames during the whirlwind.
    hp = pb.memory[HP]
    x, y = pos(pb)
    for _ in range(10):
        hostile_shot(pb, 14, x + 4, y + 8)
        pb.tick()
        if pb.memory[HP] < hp:
            break
    check("spin: a hostile shot still hurts", pb.memory[HP] < hp,
          f"hp {hp}->{pb.memory[HP]}")
    # Walking pace ~75% while spinning.
    pb.memory[ENTITIES + 14 * ENTITY_SIZE] = 0
    pb.memory[ENTITIES + 10 * ENTITY_SIZE] = 0
    settle_x(pb, 24)
    t0 = get16(pb, SPIN_TICKS)
    pb.button_press("right")
    pb.tick(60)
    pb.button_release("right")
    spin_dx = pos(pb)[0] - 24
    spin_logic = t0 - get16(pb, SPIN_TICKS)
    # 6) Release A cancels it at once and arms the recast lock.
    pb.button_release("a")
    for _ in range(6):
        pb.tick()
        if not pb.memory[MODE]:
            break
    check("spin: release A cancels", pb.memory[MODE] == 0)
    check("spin: blade gone after release", not blade(pb))
    check("spin: recast lock armed at the end", pb.memory[SLOW] == 1)
    # Plain walk, compared per logic tick: the blade's per-tick cost is the
    # ordinary held spin's (measured ~97 vs ~99 logic ticks per 120 frames),
    # so pace is a per-tick contract.
    arm(pb, x=24)
    pb.memory[PLAYER + LEVEL_OFFSET] = 0
    settle_x(pb, 24)
    pb.button_press("right")
    c0 = pb.memory[ANIM]
    pb.tick(40)
    walk_logic = (pb.memory[ANIM] - c0) & 0xFF
    pb.button_release("right")
    walk_dx = pos(pb)[0] - 24
    ratio = (spin_dx / spin_logic) / (walk_dx / walk_logic)
    check("spin: walks at about three-quarter pace", 0.65 <= ratio <= 0.85,
          f"spin {spin_dx}px/{spin_logic}t vs walk {walk_dx}px/{walk_logic}t"
          f" = {ratio:.2f}")

    # 7) The cap ends it even with A still held.
    arm(pb, x=72)
    cast(pb, None)
    check("spin(cap): running", pb.memory[MODE] == SPIN)
    put16(pb, SPIN_TICKS, 12)
    for _ in range(80):
        pb.tick()
        if not pb.memory[MODE]:
            break
    check("spin: cap ends it with A held", pb.memory[MODE] == 0)
    check("spin(cap): lock armed", pb.memory[SLOW] == 1)
    pb.button_release("a")
    pb.tick(4)


def spell_tag_tests(pb):
    # 8) A whirlwind blade is not a spell. Its ai_data[7] (0x80 spin | 0x20
    # MAX | aim) has the high nibble of MAGIC_SHOT_TAG (0xA0), and
    # magic_hit_status used to read the aim as a spell id: facing north
    # (aim 0) Moonfire burned and hit-stopped 3 frames, south (4) Hex
    # confused, west (6) Blizzard stopped. Cast facing every cardinal.
    spell_kinds = {1: "Burn", 3: "Stop", 6: "Confusion"}
    hitstop = addr("_g_hitstop")
    for facing, name in ((2, "north"), (1, "east"), (0, "south"), (3, "west")):
        arm(pb, x=72)
        pb.memory[PLAYER + 13] = facing
        pb.tick(2)
        x0, y0 = pos(pb)
        ox = {1: 22, 3: -22}.get(facing, 0)
        oy = {0: 22, 2: -22}.get(facing, 0)
        body = crawler(pb, 10, x0 + 4 + ox, y0 + 4 + oy)
        pb.memory[STATUS_KIND + 10] = 0          # no STOP: any status shows
        bx, by = ent_x(pb, body), get16(pb, body + 7)
        cast(pb, None)
        hp0, kinds, stops = pb.memory[body + 14], set(), 0
        for _ in range(64):
            put_fix8(pb, body + 2, bx)
            put_fix8(pb, body + 6, by)
            pb.tick()
            kinds.add(pb.memory[STATUS_KIND + 10])
            stops = max(stops, pb.memory[hitstop])
        cut = hp0 - pb.memory[body + 14]
        pb.button_release("a")
        pb.tick(6)
        bad = sorted(spell_kinds[k] for k in kinds if k in spell_kinds)
        check(f"spin({name}): blade cuts, no spell rider, no 3-frame stop",
              cut > 0 and not bad and stops < 3,
              f"cut={cut} statuses={sorted(kinds)} {bad} hitstop={stops}")


def main():
    pb = boot(0)
    try:
        dive_tests(pb)
        spin_tests(pb)
        spell_tag_tests(pb)
    finally:
        pb.stop(save=False)
    print("[wolfkin-max-dive-spin] PASS dive out/home with i-frames, two-leg "
          "cuts, wall/edge turn; whirlwind hold/release/cap, rehits, pace")


if __name__ == "__main__":
    main()
