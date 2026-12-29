#!/usr/bin/env python3
"""The huge Hydra's coil is a body, not scenery (#1352).

A hero parked against the bottom of the coil (lane6's QA sweep, stage 8
Corvin, about (109, 40)) was out of every head's strike, since heads only
strike down from their rests. Their shots flew up through the coil unseen,
so nobody could hurt anybody. Now:
  - a hero whose sprite overlaps the coil's art takes body contact (half a
    hit, knocked back from the core) — at the coil's foot too, where its
    wall stops the hero;
  - a hero standing clear of the art takes nothing from it;
  - a player shot on a coil cell (no living head under it) is spent there,
    with an impact spark, and does no damage;
  - a shot beside the coil, on the floor, raises no spark;
  - right after the coil volleys a shot on a living head still hurts (coil
    hits spend no guard credit or volley cap);
  - a carrier hit aimed at the hidden core (Sauran's Thunder, through
    magic.c hit_body; Will, Vortex and the hookshot strike share the path)
    still hurts: only a shot the coil itself caught is armour.
The heads' own reach and hit windows are test_huge_hydra.py's.
"""
import os
import re
from pathlib import Path

from test_boss_identity import PL, addr, enter_boss, put16
from test_huge_golem import clear_hostile_shots, ent16
from test_huge_hydra import BMAP, COIL, HH_H, HH_W, HH_X0, HH_Y0, SCRATCH, head, hold_heads, states

ROOT = Path(__file__).resolve().parent.parent
PLAYER_HP = PL + 2
IFRAMES = PL + 15
EN = addr("_entities")
LOB = addr("_miniboss_lob_t")
FX_SPAWN = addr("_fx_spawn")
CASTS, TAP_CD = addr("_magic_casts"), addr("_magic_tap_cd")
STATUS_KIND, STATUS_TICKS = addr("_enemy_status_kind"), addr("_enemy_status_ticks")
FOOT = COIL[1] + COIL[3]          # the coil's bottom edge, px


LOG = []
# A fixed run seed (#572), as test_title_sprite_leak; override to sweep.
CLOCK = int(os.environ.get("QUINTRA_COIL_CLOCK", 181))
BOSS = [None]                     # (slot address, HP to hold) while probing


def quiet(pb):
    clear_hostile_shots(pb)
    hold_heads(pb)
    if BOSS[0]:
        # No act change mid-probe: an act's own attacks hurt anywhere.
        pb.memory[BOSS[0][0] + 14] = BOSS[0][1]
    # A hero parked and firing for the whole probe draws the camp lob (#1996):
    # its ring and ball are sparks too, and nothing this test measures.
    pb.memory[LOB] = 0


def pin(pb, x, y):
    put16(pb, PL + 9, x)
    put16(pb, PL + 11, y)


def player_shots(pb):
    return [k for k in range(32)
            if pb.memory[EN + k * 28] == 1 and pb.memory[EN + k * 28 + 1] & 0x11 == 0x11]


def coil_cells():
    return [(HH_X0 + i % HH_W, HH_Y0 + i // HH_W)
            for i in range(HH_W * HH_H) if BMAP[i]]


def walk_into_foot(pb):
    """Walk up into the coil from below, i-frames off: the coil hurts and
    shoves the hero back down."""
    x = COIL[0] + COIL[2] // 2 - 8
    pin(pb, x, FOOT + 24)
    pb.memory[IFRAMES] = 0
    hp0, hit_y, after = pb.memory[PLAYER_HP], None, 0
    y = ent16(pb, PL, 11)
    pb.button_press("up")
    for f in range(120):
        quiet(pb)
        before = y                     # the hit's frame also shoves
        pb.tick()
        y = ent16(pb, PL, 11)
        if hit_y is None and pb.memory[PLAYER_HP] < hp0:
            hit_y, after = before, y
        elif hit_y is not None:
            after = max(after, y)
    pb.button_release("up")
    assert hit_y is not None, f"walking into the coil's foot did no damage (hero y {y})"
    assert hit_y <= FOOT, f"the hit landed at y={hit_y}, clear of the coil (foot {FOOT})"
    assert after > hit_y, f"no knockback from the coil: y {hit_y} -> at most {after}"
    return hp0 - pb.memory[PLAYER_HP], hit_y, after


def settle(pb):
    """Let a strike in progress finish (i-frames on), then hold every head
    idle: hold_heads only stops an idle head from starting one."""
    for _ in range(600):
        pb.memory[IFRAMES] = 255
        quiet(pb)
        pb.tick()
        if all(s in (0, 5) for s in states(pb)):
            return
    raise AssertionError(f"heads never went idle: {states(pb)}")


def parked(pb, x, y, frames=150, up=True):
    """Body-contact hits pinned at (x, y), firing up, with heads idle and
    hostile shots cleared. A contact hit shoves the hero away from the core
    in the frame it lands; a Colossus signature or area hit (on the boss's
    own clock, anywhere in its reach) does not, so only shoved hits count:
    they are the coil's."""
    pin(pb, x, y)
    settle(pb)
    pb.memory[PLAYER_HP] = pb.memory[PL + 1]          # full: the probe must live
    pb.memory[IFRAMES] = 0
    hits, prev, pending = 0, pb.memory[PLAYER_HP], 0
    for t in range(frames):
        pin(pb, x, y)
        quiet(pb)
        if t % 8 < 4:
            pb.button_press("a")
        else:
            pb.button_release("a")
        if up:
            pb.button_press("up")
        pb.tick()
        h = pb.memory[PLAYER_HP]
        # Shoved down, away from the core above, on the hit's frame or the
        # next: the probe holds Up, so a free hero walks up, and the coil's
        # wall stops it at y 40.
        shoved = ent16(pb, PL, 11) > y
        if h < prev:
            pending = 2
        if pending:
            if shoved:
                hits += 1
                LOG.append((x, y, t, ent16(pb, PL, 9), ent16(pb, PL, 11),
                            pb.memory[IFRAMES], states(pb)))
                pending = 0
            else:
                pending -= 1
        if h < 6:                      # keep the probe alive
            pb.memory[PLAYER_HP] = h = pb.memory[PL + 1]
        prev = h
    pb.button_release("a")
    pb.button_release("up")
    return hits


def sparks_at(pb, x, y, frames=120, follow=None):
    """Fire (tap A) from a safe spot and move every live player shot to
    (x, y) before each frame, as test_huge_hydra plants its shots (Wolfkin's
    blade follows the hero, so it is re-planted every frame). Returns
    (impact sparks spawned, shots planted). `follow` returns (x, y) each
    frame instead, for a moving target."""
    pin(pb, 24, 120)
    sparks, planted = [0], 0
    pb.hook_register(0, FX_SPAWN & 0xFFFF,
                     lambda c: c.__setitem__(0, c[0] + 1), sparks)
    for t in range(frames):
        pb.memory[IFRAMES] = 255
        quiet(pb)
        if t % 2 == 0:
            pb.button_press("a")
        else:
            pb.button_release("a")
        if follow:
            x, y = follow(pb)
        for k in player_shots(pb):
            e = EN + k * 28
            put16(pb, e + 3, x)
            put16(pb, e + 7, y)
            planted += 1
        pb.tick()
    pb.button_release("a")
    pb.hook_deregister(0, FX_SPAWN & 0xFFFF)
    return sparks[0], planted


def main():
    pb, boss = enter_boss(7, keep_open=True, clock=CLOCK)
    assert pb.memory[boss + 19] == 7, "not the Hydra"

    BOSS[0] = (boss, pb.memory[boss + 14])

    # 1. Walking into the coil hurts and shoves.
    lost, hit_y, after = walk_into_foot(pb)

    # 2. lane6's parking spots hurt; standing clear of the art does not.
    x = 109
    hurt = {y: parked(pb, x, y) for y in (40, 46)}
    for y, n in hurt.items():
        assert n > 0, f"parked at ({x},{y}) against the coil: no contact hit in 150 frames"
    # Not holding Up: a pin that loses to the pass lets the hero climb back
    # into the coil, and #1828's 18 px throw then counts as a shove from here.
    clear = parked(pb, x, FOOT + 8, up=False)
    assert clear == 0, f"{LOG[-clear:]} {clear} contact hit(s) at ({x},{FOOT + 8}), clear of the coil's art"

    # 3. Shots on coil cells are spent there with sparks, and the Hydra's
    # HP holds; on the floor beside the coil (left of its widest row) the
    # same shots raise none.
    BOSS[0] = None
    settle(pb)
    hp_b = pb.memory[boss + 14]
    cells = coil_cells()
    picks = [cells[0], cells[len(cells) // 2], cells[-1]]
    coil_sparks = []
    for cx, cy in picks:
        n, planted = sparks_at(pb, cx * 8 + 2, cy * 8 + 2)
        assert planted > 10, f"only {planted} shots planted on ({cx},{cy})"
        assert n >= 2, f"shots on the coil cell ({cx},{cy}): {n} spark(s) in 120 frames"
        coil_sparks.append(n)
    assert pb.memory[boss + 14] == hp_b, (
        f"shots on the coil hurt the Hydra: {hp_b} -> {pb.memory[boss + 14]}")
    floor, planted = sparks_at(pb, COIL[0] + 2, FOOT - 6)
    assert planted > 10, f"only {planted} shots planted on the floor"
    assert floor < min(coil_sparks), (
        f"the floor beside the coil sparked as much ({floor}) as the coil {coil_sparks}")

    # 4. Right after the coil volleys, shots on the middle head still hurt.
    # A head's scales are shut until it aims (#1659), so it is sent into its
    # aim on the frame its tell starts (open; it holds still there).
    settle(pb)
    hp_h = pb.memory[boss + 14]
    tell = int(re.search(r"#define HH_TELL\s+(\d+)",
                         (ROOT / "src/game/hydra_huge.c").read_text()).group(1))
    pb.memory[SCRATCH + 4 + 2] = 1          # HH_AIM
    pb.memory[SCRATCH + 4 + 3] = tell + 1   # the tell's first frame latches its depth
    sparks_at(pb, 0, 0, frames=60,
              follow=lambda pb: (head(pb, 1)[0] + 4, head(pb, 1)[1] + 4))
    assert pb.memory[boss + 14] < hp_h, (
        f"shots on the middle head did no damage after the coil volleys ({hp_h})")

    # 5. A carrier hit at the core (Sauran's Thunder, cast up) has no shot
    # box, so it asks hydra_shut (#1659): every head shut, it takes nothing;
    # a head open (the middle one, held at its tell), it hurts.
    settle(pb)
    # A head shot in step 4 can set the Hydra alight, and a burn got in through
    # an open head ticks on when it shuts: 1 HP every 35 frames, on main too.
    # Only Thunder is on trial here, in both directions.
    j = (boss - EN) // 28
    pb.memory[STATUS_KIND + j] = pb.memory[STATUS_TICKS + j] = 0
    pb.memory[PL] = 1                 # the tap spell follows class_id (magic.c)

    def pose_heads(pb, open_head):
        for k in range(3):
            h = SCRATCH + k * 4
            if pb.memory[h + 2] == 5:            # HH_DEAD
                continue
            if k == open_head:
                pb.memory[h + 2], pb.memory[h + 3] = 1, tell   # HH_AIM, still
            else:
                pb.memory[h + 2], pb.memory[h + 3] = 0, 255    # HH_IDLE

    def thunder(open_head):
        hp0, casts0 = pb.memory[boss + 14], pb.memory[CASTS]
        for _ in range(3):
            pin(pb, 100, 100)
            pb.memory[PL + 4] = 9         # MP
            pb.memory[TAP_CD] = 0
            pb.button_press("up")
            pb.button_press("b")
            for _ in range(4):
                pb.memory[IFRAMES] = 255
                pose_heads(pb, open_head)
                quiet(pb)
                pb.tick()
            pb.button_release("b")
            pb.button_release("up")
            for _ in range(40):
                pin(pb, 100, 100)
                pb.memory[IFRAMES] = 255
                pose_heads(pb, open_head)
                quiet(pb)
                pb.tick()
        return hp0 - pb.memory[boss + 14], (pb.memory[CASTS] - casts0) & 0xFF

    shut_lost, shut_casts = thunder(None)
    assert shut_casts >= 2, f"Thunder cast {shut_casts} time(s) at the shut Hydra"
    assert shut_lost == 0, f"Thunder took {shut_lost} HP with every head shut"
    hp_t = pb.memory[boss + 14]
    lost, casts = thunder(1)
    assert casts >= 2, f"Thunder cast {casts} time(s)"
    assert lost > 0, (
        f"{casts} Thunder casts at the Hydra did no damage ({hp_t})")

    hp_end = pb.memory[boss + 14]
    pb.stop(save=False)
    print(f"[hydra-coil] PASS walking in: hit at y={hit_y} (-{lost} HP), shoved to "
          f"y={after}; parked at y 40/46 took {hurt[40]}/{hurt[46]} contact hits, "
          f"clear at y={FOOT + 8} none; coil cells sparked {coil_sparks} in 120 frames, "
          f"the floor {floor}; Hydra HP held at {hp_b}; head shots then hurt "
          f"({hp_h} -> {hp_t}); {casts} Thunder casts {hp_t} -> {hp_end}")


if __name__ == "__main__":
    main()
