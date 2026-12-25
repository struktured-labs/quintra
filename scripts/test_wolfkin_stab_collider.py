#!/usr/bin/env python3
"""The long stab as one collider hits exactly as the per-segment stab did
(#1166).

#1166 round 3 made Wolfkin's held-pad stab one collider: one update places
every segment and one combat sweep tests the covering box, offering each
candidate to the live segments in slot order. The segments stay, for
drawing, for parries and for their pierce (hp). The design call on #1166
allowed it only if:

  1. every swing's hit windows and damage match the per-segment stab, at
     every stab phase;
  2. parry pierce is consumed deterministically, never worse for the
     player;
  3. hit FX may move a few px but stay on the blade.

This test plays one stab in each of the 8 directions into a lane of
pinned bodies (on the blade's axis and grazing its edge, near to past the
tip), two hostile shots, and two pots and a crystal on the blade. At
room_tick it drives input per loop pass, and pins the bodies, the hero,
the frame clock and the RNG state (per direction and pass: code that runs
per frame draws RNG, so without the pin a pass's RNG would depend on how
long the earlier passes took). The scene starts on fixed values of the
room's pass clocks (CLOCKS, IFRAMES). Pass by pass it records:

  - each body's HP: the pass a body is hit is the hit window, and the
    drop is the damage;
  - each hostile shot's life and each blade segment's HP: the parries and
    the pierce they consume;
  - a hash of every segment's place, frame, timer and HP;
  - the pot and crystal cells, and every pickup: the tiles the blade
    breaks, in which pass, and what each pot drops (the drops roll the
    pinned RNG, so the order the blade touches tiles in shows);
  - the hit FX, as positions.

GOLDEN holds the same record taken from the per-segment ROM, main
420803a3 (`--record` rewrites it from the ROM under test). Bodies, shots,
pierce, tiles, loot and segment geometry must match it exactly, pass for
pass: the same hit windows and damage, the same pierce spent on the same
parry, the same tiles broken in the same order.
The FX must match in count, each within FX_SLACK px of one of the
per-segment ROM's, whose FX sit on its blade.

  uv run --with "pyboy==2.7.0" --with pillow --with numpy \\
      python scripts/test_wolfkin_stab_collider.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from test_will_max import (
    PLAYER, ENTITIES, ENTITY_SIZE, TILEMAP, boot, clear_arena, put16, addr,
)

ROOT = Path(__file__).resolve().parent.parent
GOLDEN = ROOT / "scripts/wolfkin_stab_golden.json"
PASSES = 44           # the stab's life, the cooldown, and a margin
FIRE_AT = 2           # the pass A goes down
HOLD = 4              # passes A and the pad stay held
FX_SLACK = 4          # px an FX may move and still count as on the blade
AUX_FANG = 0xF1
J_RIGHT, J_LEFT, J_UP, J_DOWN, J_A = 0x01, 0x02, 0x04, 0x08, 0x10
DIR_DX = (0, 1, 1, 1, 0, -1, -1, -1)
DIR_DY = (-1, -1, 0, 1, 1, 1, 0, -1)
REACH = (10, 18, 26, 34, 42, 50)   # body centres from the hero's centre
GRAZE = (0, 5)                     # px off the blade's axis
SHOTS = (14, 30)                   # hostile shots on the axis
BGT_CRYSTAL, BGT_POT = 22, 32
# The room's free-running clocks as the golden record met them: the status
# marks and damage ticks follow the first, the Hornets' volleys the second.
# They count passes since boot, so a build that boots a pass sooner would
# show every one of those a pass off, with the stab itself unchanged.
CLOCKS = (("_status_clock", 27), ("_entity_anim_counter", 28),
          ("_entity_update_pass", 27))
IFRAMES = 33          # left of the hero's entry protection, for the same reason
TILES = ((22, BGT_POT), (30, BGT_CRYSTAL), (38, BGT_POT))   # on the axis
HERO = (80, 72)                    # hero top-left in the flat court


def pad_keys(d):
    k = 0
    if DIR_DX[d] > 0: k |= J_RIGHT
    if DIR_DX[d] < 0: k |= J_LEFT
    if DIR_DY[d] < 0: k |= J_UP
    if DIR_DY[d] > 0: k |= J_DOWN
    return k


def s16(v):
    return v - 0x10000 if v & 0x8000 else v


def get16(m, a):
    return m[a] | (m[a + 1] << 8)


def ent(i):
    return ENTITIES + i * ENTITY_SIZE


def place(pb, kind, x, y, hp, flags, hitbox, timer=0):
    m = pb.memory
    i = next(i for i in range(32) if not m[ent(i) + 1] & 1)
    e = ent(i)
    for k in range(ENTITY_SIZE):
        m[e + k] = 0
    m[e] = kind
    put16(pb, e + 3, x & 0xFFFF)
    put16(pb, e + 7, y & 0xFFFF)
    m[e + 14] = hp
    m[e + 16] = timer
    m[e + 25] = hitbox
    m[e + 26] = 1
    m[e + 1] = flags
    return i


def scene(pb, d):
    """The court, the hero, and this direction's bodies and shots; returns
    (bodies, shots) as slot lists with their pinned positions."""
    clear_arena(pb)
    m = pb.memory
    pl = PLAYER
    m[pl + 2] = max(1, m[pl + 1] - 1)      # below full hearts: no beam
    m[pl + 22] = 0                         # fire cooldown
    for name in ("_room_weapon_surge_ticks", "_room_transform_ticks"):
        m[addr(name)] = 0
    hx, hy = HERO[0] + 8, HERO[1] + 8      # hero centre
    dx, dy = DIR_DX[d], DIR_DY[d]
    px, py = -dy, dx                       # across the blade
    bodies = []
    for r in REACH:
        for g in GRAZE:
            cx, cy = hx + r * dx + g * px, hy + r * dy + g * py
            i = place(pb, 2, cx - 4, cy - 4, 100, 0x07, 0x88)
            m[ent(i) + 17] = 2             # a Hornet: not fire-weak
            bodies.append((i, cx - 4, cy - 4))
    cells = []
    for r, t in TILES:
        cx, cy = hx + r * dx, hy + r * dy
        c = (cy >> 3) * 20 + (cx >> 3)
        m[TILEMAP + c] = t
        cells.append(c)
    shots = []
    for r in SHOTS:
        cx, cy = hx + r * dx, hy + r * dy
        i = place(pb, 1, cx - 3, cy - 3, 1, 0x01, 0x66, timer=110)
        shots.append((i, cx - 3, cy - 3))
    for name in ("_enemy_status_kind", "_enemy_status_ticks",
                 "_enemy_status_aux"):
        for i in range(32):
            m[addr(name) + i] = 0
    m[pl + 15] = IFRAMES
    for name, value in CLOCKS:
        m[addr(name)] = value
    return bodies, shots, cells


def run(pb, d):
    m = pb.memory
    bodies, shots, cells = scene(pb, d)
    rt = addr("_room_tick")
    vbl = addr("_g_vbl_ticks")
    rng = addr("_rng_state")
    keys_at = addr("_input_keys")
    pressed_at = addr("_input_pressed")
    pad = pad_keys(d)
    rec = {"hp": [], "shot": [], "seg": [], "fx": [], "tile": [], "loot": []}
    st = {"n": 0}
    geo = hashlib.sha256()

    def on(_):
        n = st["n"]
        if n >= PASSES:
            return
        # pin the hero, the bodies and the frame clock: the record is per pass
        put16(pb, PLAYER + 9, HERO[0])
        put16(pb, PLAYER + 11, HERO[1])
        m[vbl] = 1
        # Frame-driven code draws RNG too, so the state a pass starts from
        # depends on how many frames the earlier passes took. Pin it.
        seed = (0x9E3779B1 * (d * 64 + n + 1)) & 0xFFFFFFFF or 1
        for k in range(4):
            m[rng + k] = (seed >> (8 * k)) & 0xFF
        for i, x, y in bodies + shots:
            if m[ent(i) + 1] & 1:
                put16(pb, ent(i) + 3, x & 0xFFFF)
                put16(pb, ent(i) + 7, y & 0xFFFF)
        k = pad | J_A if FIRE_AT <= n < FIRE_AT + HOLD else 0
        p = J_A if n == FIRE_AT else 0
        pb.register_file.A = k
        pb.register_file.E = p
        m[keys_at], m[pressed_at] = k, p
        rec["hp"].append([m[ent(i) + 14] if m[ent(i) + 1] & 1 else -1
                          for i, _, _ in bodies])
        rec["shot"].append([m[ent(i) + 14] if (m[ent(i) + 1] & 1
                            and m[ent(i)] == 1) else -1
                            for i, _, _ in shots])
        segs = []
        for i in range(32):
            e = ent(i)
            if (m[e + 1] & 1 and m[e] == 1 and m[e + 23] == AUX_FANG):
                x, y = s16(get16(m, e + 3)), s16(get16(m, e + 7))
                segs.append((i, x, y, m[e + 14], m[e + 16], m[e + 12],
                             m[e + 13], m[e + 25], m[e + 26]))
        geo.update(repr(segs).encode())
        rec["seg"].append([(i, hp) for i, _, _, hp, *_ in segs])
        rec["tile"].append([m[TILEMAP + c] for c in cells])
        rec["loot"].append(sorted(
            (i, s16(get16(m, ent(i) + 3)), s16(get16(m, ent(i) + 7)),
             m[ent(i) + 12], m[ent(i) + 17])
            for i in range(32) if m[ent(i) + 1] & 1 and m[ent(i)] == 3))
        rec["fx"].append(sorted(
            (s16(get16(m, ent(i) + 3)), s16(get16(m, ent(i) + 7)))
            for i in range(32)
            if m[ent(i) + 1] & 1 and m[ent(i)] == 4))
        st["n"] = n + 1

    pb.hook_register(rt >> 16, rt & 0xFFFF, on, None)
    try:
        guard = 0
        while st["n"] < PASSES:
            pb.tick()
            guard += 1
            assert guard < PASSES * 6, f"dir {d}: only {st['n']} passes"
    finally:
        pb.hook_deregister(rt >> 16, rt & 0xFFFF)
    rec["geometry"] = geo.hexdigest()
    return rec


def record_all():
    """One boot per direction: a broken pot, its loot and a rolled status
    would otherwise carry into the next direction's scene."""
    out = {}
    for d in range(8):
        pb = boot(0)
        try:
            pb.memory[addr("_player_penta_aim")] = 0
            out[str(d)] = run(pb, d)
        finally:
            pb.stop(save=False)
    return out


def hits(hp_rows):
    """(pass, body, damage) for every HP drop."""
    out = []
    for n in range(1, len(hp_rows)):
        for b, (a, c) in enumerate(zip(hp_rows[n - 1], hp_rows[n])):
            if a != c:
                out.append((n, b, a - c if c >= 0 else "gone"))
    return out


def fx_match(got, want):
    """Same count, and each FX within FX_SLACK px of a distinct one of the
    per-segment ROM's (whose FX sit on its blade)."""
    if len(got) != len(want):
        return False
    left = [tuple(w) for w in want]
    for g in got:
        hit = next((w for w in left if abs(g[0] - w[0]) <= FX_SLACK
                    and abs(g[1] - w[1]) <= FX_SLACK), None)
        if hit is None:
            return False
        left.remove(hit)
    return True


def tiles_broken(r):
    """(pass, tile) for every tile the blade broke."""
    rows = r["tile"]
    return [(n, k) for n in range(1, len(rows))
            for k, (a, b) in enumerate(zip(rows[n - 1], rows[n])) if a != b]


def check(got, want):
    bad = []
    for d in range(8):
        g, w = got[str(d)], want[str(d)]
        gh, wh = hits(g["hp"]), hits(w["hp"])
        if gh != wh:
            bad.append(f"dir {d}: body hits {gh} != per-segment {wh}")
        if not wh:
            bad.append(f"dir {d}: the per-segment record hits nothing: "
                       "the scene no longer reaches the blade")
        if g["shot"] != w["shot"]:
            bad.append(f"dir {d}: hostile shots {g['shot']} != {w['shot']}")
        if [list(map(list, r)) for r in g["seg"]] != w["seg"]:
            bad.append(f"dir {d}: segment pierce differs")
        if g["tile"] != w["tile"]:
            bad.append(f"dir {d}: tiles broken {tiles_broken(g)} != "
                       f"per-segment {tiles_broken(w)}")
        if g["loot"] != w["loot"]:
            bad.append(f"dir {d}: pot loot differs")
        if not tiles_broken(w):
            bad.append(f"dir {d}: the per-segment record breaks no tile")
        if g["geometry"] != w["geometry"]:
            bad.append(f"dir {d}: segment place/frame/timer differs")
        for n, (gf, wf) in enumerate(zip(g["fx"], w["fx"])):
            if not fx_match(gf, wf):
                bad.append(f"dir {d} pass {n}: FX {gf} vs per-segment {wf}")
                break
    return bad


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--record":
        got = record_all()
        GOLDEN.write_text(json.dumps(got, separators=(",", ":")) + "\n")
        n = sum(len(hits(r["hp"])) for r in got.values())
        print(f"[wolfkin-stab-collider] recorded {n} body hits over 8 "
              f"directions to {GOLDEN.name}")
        return
    want = json.loads(GOLDEN.read_text())
    got = json.loads(json.dumps(record_all()))
    bad = check(got, want)
    for b in bad:
        print("  FAIL", b)
    if bad:
        print("[wolfkin-stab-collider] FAIL")
        sys.exit(1)
    n = sum(len(hits(r["hp"])) for r in got.values())
    p = sum(1 for r in got.values() for a, b in zip(r["shot"], r["shot"][1:])
            for x, y in zip(a, b) if x != y)
    print(f"[wolfkin-stab-collider] PASS 8 directions: {n} body hits, "
          f"{p} parries, pierce, tiles, loot and segment geometry exact; FX on the blade")


if __name__ == "__main__":
    main()
