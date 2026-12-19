#!/usr/bin/env python3
"""Bigger Ember boss: 16x16 Kilnbacks, then the BG-tile Kiln King (#1480),
and background fire pools whose drawn square is the hazard.

Covers the pack's body hitboxes and Kiln Press spacing, the hand-back of
the pack's OAM window when it fuses, and the 24x24 pools (warning ring,
lit flame, damage only inside the square, floor restored afterwards).
The kiln itself is test_kiln_king.py.
"""
from loop_sync import LoopSync
from quintra_vram import vram
from test_boss_identity import EN, NOI, PL, addr, enter_boss, put16

WARN_P1, WARN_P2, FLASH = 24, 28, 6   # cinder_big.h pool fairness floors
from test_colossal_cinder import (CINDER_PHASE, CINDER_PATTERN, CINDER_TIMER,
                                  CINDER_X, CINDER_Y, CINDER_ALIVE,
                                  clear_hostiles, keep_alive, place_player_shot)

OAM = 0xFE00
HP, IFRAMES = 2, 15
F_TX, F_TY, F_SZ = addr("_cinder_fire_tx"), addr("_cinder_fire_ty"), addr("_cinder_fire_size")
F_DL, F_TTL = addr("_cinder_fire_delay"), addr("_cinder_fire_ttl")
OAM_END, OAM_LIMIT = addr("_cinder_oam_end"), addr("_cinder_oam_limit")
ORIGIN_X, ORIGIN_Y = addr("_room_bg_origin_x"), addr("_room_bg_origin_y")


def sprite(pb, i):
    return [pb.memory[OAM + i * 4 + k] for k in range(4)]


def bg(pb, bank, x, y):
    return vram(pb, bank, 0x9800 + ((pb.memory[ORIGIN_Y] + y) & 31) * 32
                + ((pb.memory[ORIGIN_X] + x) & 31))


SYNC = None   # LoopSync for the fight: pokes and reads at a fixed loop point


def freeze(pb, boss, pattern, timer, hp=110, clear=True):
    pb.memory[CINDER_PATTERN] = pattern
    pb.memory[CINDER_TIMER] = timer
    pb.memory[boss + 14] = hp
    if clear:
        clear_hostiles(pb)
    pb.memory[PL + 15] = 255


def hold(pb, boss, frames, pattern, timer, hp=110, clear=True):
    """Advance gameplay with the boss frozen on one beat of one attack.

    The beat is re-poked at the end of every game frame (#464), so a slow
    frame cannot let one update run past it."""
    freeze(pb, boss, pattern, timer, hp, clear)
    SYNC.run(frames, lambda pb: freeze(pb, boss, pattern, timer, hp, clear))


def place_player(pb, cx, cy):
    """Put the champion's contact point (x+8, y+12) at a world pixel."""
    put16(pb, PL + 9, cx - 8)
    put16(pb, PL + 11, cy - 12)


def clear_pickups(pb):
    """Remove drops (hearts) from earlier kills. One that drifts under a probe
    heals the 1 HP burn before the end-of-frame judge sees it, and where the
    drops land depends on how many loops the tick-driven setup ran (#926)."""
    for i in range(32):
        e = EN + i * 28
        if pb.memory[e] == 3 and pb.memory[e + 1] & 1:
            pb.memory[e + 1] = 0
            pb.memory[e] = 0


def take_hit(pb, boss, cx, cy, pattern=None, timer=None, frames=4):
    """Stand at (cx, cy) for `frames` whole game frames; True if any hurt.

    Judged at the end of each game frame (#464): the frame's contact check
    has run and the next one has not."""
    before = pb.memory[PL + HP]
    state = {"hit": False}

    def stand(pb):
        if state["hit"]:
            pb.memory[PL + HP] = before
            pb.memory[PL + IFRAMES] = 255
            return
        if pb.memory[PL + HP] < before:
            state["hit"] = True
            pb.memory[PL + HP] = before
            pb.memory[PL + IFRAMES] = 255
            return
        place_player(pb, cx, cy)
        if pattern is None:
            kiln_freeze(pb, boss)
        else:
            freeze(pb, boss, pattern, timer)
        clear_pickups(pb)
        pb.memory[PL + IFRAMES] = 0

    def setup(pb):
        # Poke at the loop point, never between ticks: a tick can end
        # inside cinder_fire_tick after it latched the previous probe's
        # position, so clearing iframes there let that stale spot burn.
        # A hit judged at the old spot this frame is undone here.
        pb.memory[PL + HP] = before
        place_player(pb, cx, cy)
        if pattern is None:
            kiln_freeze(pb, boss)
        else:
            freeze(pb, boss, pattern, timer)
        clear_pickups(pb)
        pb.memory[PL + IFRAMES] = 0

    SYNC.run(1, setup)
    SYNC.run(frames, stand)
    if not state["hit"]:
        # The last poked frame's contact is judged one loop point later.
        SYNC.run(1, lambda pb: state.update(hit=pb.memory[PL + HP] < before))
    pb.memory[PL + HP] = before
    pb.memory[PL + IFRAMES] = 255
    return state["hit"]


KILN_ON, KILN_MODE, KILN_T = addr("_kiln_on"), addr("_kiln_mode"), addr("_kiln_t")
KILN_TX, KILN_TY = addr("_kiln_tx"), addr("_kiln_ty")
KM_IDLE, KM_CRACKED = 0, 5


def kiln_hold(pb, boss, mode, t):
    pb.memory[KILN_MODE] = mode
    pb.memory[KILN_T] = t


def kiln_freeze(pb, boss):
    """Hold the kiln still (a long CRACKED beat: no Stoke, lurch or pools)."""
    kiln_hold(pb, boss, KM_CRACKED, 0)
    pb.memory[boss + 14] = pb.memory[boss + 23] >> 1
    clear_hostiles(pb)
    pb.memory[PL + 15] = 255


def run_past(pb, boss, timer, hp=110):
    """Advance until the boss timer has run beat `timer` (pools appear)."""
    for _ in range(12):
        if pb.memory[CINDER_TIMER] > timer:
            return
        pb.memory[boss + 14] = hp
        keep_alive(pb, 1)
    raise AssertionError(f"boss timer stuck before {timer}")


def main():
    global SYNC
    pb, boss = enter_boss(2, keep_open=True, authored_hp=240)
    # The Kiln King's boss bar v2 moves (#1580: eruption, Brick Fall,
    # Cinderlings that relight pools) have their own test; hold them off here.
    pb.memory[addr("_kb_force")] = 0xFF
    SYNC = LoopSync(pb, NOI)

    # ---- Act 1: five 16x16 Kilnbacks, four sprites each, OAM 4..23.
    keep_alive(pb, 4)
    assert pb.memory[CINDER_ALIVE] == 5
    assert pb.memory[OAM_END] == 24 and pb.memory[OAM_LIMIT] == 40
    quads = [sprite(pb, 4 + k) for k in range(4)]
    tiles = sorted(s[2] for s in quads)
    assert tiles in ([40, 41, 44, 45], [42, 43, 46, 47]), f"Kilnback quad: {tiles}"
    ys = sorted({s[0] for s in quads})
    assert len(ys) == 2 and ys[1] - ys[0] == 8, f"Kilnback is not 16px tall: {ys}"
    # The lower half is body armor too, not air under a 16x8 sliver.
    shot = place_player_shot(pb, pb.memory[CINDER_X] + 5, pb.memory[CINDER_Y] + 10)
    keep_alive(pb, 2)
    assert not (pb.memory[shot + 1] & 1), "shot passed the lower half of a Kilnback"
    # Kiln Press staggers the odd crucibles one body height behind the line.
    # While regrouping at most four bodies share a scanline, so the pack
    # plus the champion (2) still fits the GBC's ten (the old 16x8 phalanx
    # put all five, ten sprites, on one line).
    worst = 0
    for f in range(110):
        pb.memory[CINDER_PATTERN] = 1
        if f == 0:
            pb.memory[CINDER_TIMER] = 0
        pb.memory[boss + 14] = 200
        clear_hostiles(pb)
        keep_alive(pb, 1)
        rows = [0] * 160
        for i in range(4, 24):
            y = pb.memory[OAM + i * 4]
            if y and y < 160:
                for line in range(max(0, y - 16), y - 8):
                    rows[line] += 1
        worst = max(worst, max(rows))
    assert worst <= 8, f"Kiln Press stacked {worst} pack sprites on one line"
    # Kiln Press weave: on every row, two neighbouring crucibles (other than
    # the one vaulting across the lane) leave either no gap or a gap the
    # champion's contact point clears with room to spare (>= 12px).
    pinch = 99
    for f in range(110):
        pb.memory[CINDER_PATTERN] = 1
        if f == 0:
            pb.memory[CINDER_TIMER] = 0
        t = pb.memory[CINDER_TIMER]
        pb.memory[boss + 14] = 200
        clear_hostiles(pb)
        keep_alive(pb, 1)
        alive = pb.memory[CINDER_ALIVE]
        vault = alive >> 1 if 52 <= t < 92 else 99
        bodies = [(pb.memory[CINDER_X + i], pb.memory[CINDER_Y + i])
                  for i in range(alive) if i != vault]
        for row in range(8, 128):
            spans = sorted((x + 1, x + 15) for x, y in bodies if y + 4 <= row < y + 18)
            for (a0, a1), (b0, b1) in zip(spans, spans[1:]):
                if b0 > a1:
                    pinch = min(pinch, b0 - a1)
    assert pinch >= 12, f"Kiln Press left a {pinch}px pinch between crucibles"
    # Every pack brand warns for at least WARN_P1 frames.
    seen = set()
    for f in range(200):
        pb.memory[CINDER_PATTERN] = 2
        if f == 0:
            pb.memory[CINDER_TIMER] = 0
            for k in range(8):
                pb.memory[F_TTL + k] = 0
        pb.memory[boss + 14] = 200
        clear_hostiles(pb)
        keep_alive(pb, 1)
        for k in range(8):
            key = (k, pb.memory[F_TX + k], pb.memory[F_TY + k])
            if pb.memory[F_TTL + k] and key not in seen:
                seen.add(key)
                assert pb.memory[F_DL + k] >= WARN_P1 - 2, (
                    f"pack brand warned only {pb.memory[F_DL + k]} frames")
    assert seen, "Brand pattern marked no pools"

    # ---- Act 2: the pack fuses into the Kiln King (#1480), a BG-tile
    # body, so the whole pack window is handed back: OAM 4..39 are parked
    # and generic entities own [4, 40).
    pb.memory[boss + 14] = pb.memory[boss + 23] - (pb.memory[boss + 23] >> 2)
    for _ in range(600):
        keep_alive(pb, 1)
        if pb.memory[KILN_ON]:
            break
    assert pb.memory[CINDER_PHASE] == 2 and pb.memory[KILN_ON], "the pack never fused"
    keep_alive(pb, 2)
    assert pb.memory[OAM_END] == 4 and pb.memory[OAM_LIMIT] == 40, (
        pb.memory[OAM_END], pb.memory[OAM_LIMIT])
    clear_hostiles(pb)
    keep_alive(pb, 1)
    left = [i for i in range(4, 40) if sprite(pb, i)[0] and 40 <= sprite(pb, i)[2] <= 47]
    assert not left, f"Kilnback sprites left on screen after the fuse: {left}"

    # ---- Lava channels (Act III): 24x24 pools, painted in BG.
    def floor(pb):
        return {(x, y): (bg(pb, 0, x, y), bg(pb, 1, x, y))
                for y in range(1, 16) for x in range(1, 28)}

    snapshot = SYNC.read(floor)
    pb.memory[boss + 14] = pb.memory[boss + 23] >> 1
    kiln_hold(pb, boss, KM_IDLE, 0)
    live = []
    for _ in range(80):
        SYNC.run(1, lambda pb: pb.memory.__setitem__(PL + 15, 255))
        if pb.memory[KILN_MODE] != KM_IDLE:
            kiln_hold(pb, boss, KM_IDLE, pb.memory[KILN_T])
        live = [i for i in range(8) if pb.memory[F_TTL + i] and pb.memory[F_SZ + i] == 3]
        if len(live) >= 3:
            break
    assert len(live) >= 3, f"the lava channels marked {len(live)} 24x24 pools"
    assert all(pb.memory[F_DL + i] >= WARN_P2 - 2 for i in live), (
        f"channel pools warn < {WARN_P2}: {[pb.memory[F_DL + i] for i in live]}")
    # Test the pool farthest from the kiln, out of reach of its contact box.
    kx, ky = pb.memory[KILN_TX] * 8, pb.memory[KILN_TY] * 8
    i = max(live, key=lambda k: abs(pb.memory[F_TX + k] * 8 + 12 - (kx + 32))
            + abs(pb.memory[F_TY + k] * 8 + 12 - (ky + 24)))
    tx, ty = pb.memory[F_TX + i], pb.memory[F_TY + i]
    cells = [(tx + cx_, ty + cy_) for cy_ in range(3) for cx_ in range(3)]
    for x, y in cells:
        assert bg(pb, 1, x, y) & 0x08 and 64 <= bg(pb, 0, x, y) <= 67, (
            f"warning ring not painted at {(x, y)}")
    # Keep only one pool. Its ring flashes over the last FLASH frames
    # (flame, ring, flame) and then it burns.
    for j in live:
        if j != i:
            pb.memory[F_TTL + j] = 1
    pb.memory[F_DL + i] = FLASH + 2
    pb.memory[F_TTL + i] = 200
    states = []

    # One sample per game frame at the loop point (#464), until it ignites.
    def watch(pb):
        if states and states[-1][0] == 0:
            return
        t0 = bg(pb, 0, tx + 1, ty + 1)
        states.append((pb.memory[F_DL + i], "lit" if t0 >= 68 else "ring"))
        kiln_freeze(pb, boss)

    kiln_freeze(pb, boss)
    SYNC.run(FLASH + 6, watch)
    runs = [st for k, (_, st) in enumerate(states) if k == 0 or st != states[k - 1][1]]
    assert runs == ["ring", "lit", "ring", "lit"], (
        f"warning ring did not flash (flame, ring) before ignition: {states}")
    assert states[-1] == (0, "lit"), states
    assert all(d <= FLASH for d, st in states if st == "lit"), states
    pb.memory[F_TTL + i] = 200
    for x, y in cells:
        assert 68 <= bg(pb, 0, x, y) <= 71, f"lit flame not painted at {(x, y)}"
    left, top = tx * 8, ty * 8
    assert take_hit(pb, boss, left + 12, top + 12), "lit pool centre did not burn"
    assert take_hit(pb, boss, left + 3, top + 21), "lit pool corner did not burn"
    out = [(left - 1, top + 12), (left + 25, top + 12), (left + 12, top - 1), (left + 12, top + 25)]
    for cx, cy in out:
        if kx - 4 <= cx < kx + 68 and ky + 8 <= cy < ky + 50:
            continue                    # inside the kiln's own contact box
        assert not take_hit(pb, boss, cx, cy), f"fire outside the square burned at {(cx, cy)}"

    # Expiry restores the exact floor (tile and attribute) under every pool.
    pb.memory[F_TTL + i] = 2
    SYNC.run(4, lambda pb: kiln_freeze(pb, boss))
    assert not any(pb.memory[F_TTL + k] for k in range(8))
    after = SYNC.read(floor)
    body = {(pb.memory[KILN_TX] + c, pb.memory[KILN_TY] + r) for c in range(8) for r in range(6)}
    changed = [c for c, v in snapshot.items() if after[c] != v and c not in body]
    assert not changed, f"floor not restored under pools: {changed[:6]}"
    pb.stop(save=False)
    print("[cinder-big] PASS 16x16 Kilnbacks (<=8 pack sprites per line), the pack "
          "window parked for the BG kiln, 24x24 BG channel pools (ring, flame, "
          "square-only burn, floor restored), 24/28f warnings with a 6f flash, "
          "no Kiln Press pinch")


if __name__ == "__main__":
    main()
