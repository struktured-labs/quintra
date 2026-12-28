#!/usr/bin/env python3
"""Live-ROM contract for Swallow, Bogheart's Doom Strike (#1639, bar v2).

Spec: docs/superpowers/specs/2026-12-19-boss-bar-v2.md (Bogheart) and
#1639:
  - Swallow starts on its own in Act II, at the act's BOG_DOOM_BEAT-th beat,
    and its omen lasts at least DOOM_OMEN_TICKS;
  - through the omen every other attack stops: no spore bombs, no flood
    pools (Act III), no hostile shots, and the beat holds;
  - the three root islands keep the calm (crystal) palette, and every floor
    cell outside the heart reaches one within 3/4 of the omen at the
    slowest walk;
  - the strike: a hero off the islands above one heart drops to one heart
    (hp 2); a hero on an island is spared; Easy never kills;
  - the vein answer: the omen ripens the west and east bladders, and two
    bursts in the omen cancel it (no strike) and the heart gasps;
  - after either end the act's bladders are back on the floor, and the act
    has no second Swallow;
  - bog water (boss_floor BF_WATER): in Act I a vein's run floods on the
    beat, warned first; standing in it slows the hero and stings; when it
    drains the vein and the floor round it are drawn exactly as before;
  - leeches: in Acts II-III a drained bladder raises a GloomLeech (its OBJ
    tile intact), two at most; the omen clears them and raises none; Act
    IV starts with none.
"""
from pathlib import Path

from test_boss_identity import EN, PL, addr, enter_boss, put16
from test_bogheart import (BOG, BM, BL_RIPE, TX, TY, W, H, bg, clear_hostile_shots,
                           const, fire, under_bladder)

ROOT = Path(__file__).resolve().parent.parent
DOOM_H = (ROOT / "src/game/boss_doom.h").read_text()
OMEN = const("DOOM_OMEN_TICKS", DOOM_H)
DOOM = addr("_reach_queue") + 614
HP, IFRAMES = PL + 2, PL + 15
BOSS_ACT = addr("_boss_act")
BOG_DOOM = addr("_bog_doom")
SRC = (ROOT / "src/game/bogheart.c").read_text()


def isle_array(name):
    import re
    body = re.search(rf"{name}\[BOG_ISLES\] = \{{(.*?)\}};", SRC, re.S).group(1)
    return [int(v) for v in re.findall(r"\d+", body)]


ISLES = list(zip(isle_array("bog_isle_x"), isle_array("bog_isle_y")))   # const: ROM bank
IW, IH = const("BOG_ISLE_W"), const("BOG_ISLE_H")
SPORE_T = addr("_bog_sp_t")
FIRE_TTL = addr("_cinder_fire_ttl")
CRYSTAL_PAL = 2
SLOWEST_PX_PER_FRAME = 0.8
BF_KIND, BF_PAINTED = addr("_bf_kind"), addr("_bf_painted")
BF_TX, BF_TY, BF_W, BF_H = (addr(f"_bf_{k}") for k in ("tx", "ty", "w", "h"))
BF_WATER, BF_LIVE = 2, 2
WATER_T = addr("_bog_water_t")
ROOTS, ROOTS_DUE = addr("_br_stage"), addr("_bog_roots_due")
STATUS_KIND = addr("_player_status_kind")
        # SPD 4: 4 of 5 sub-steps (test_boss_doom.py)
SHOTS = ROOT / "tmp"


def isles(pb):
    return ISLES


def hero_at_tile(pb, tx, ty):
    """Feet (x + 8, y + 12) on tile (tx, ty)."""
    put16(pb, PL + 9, tx * 8 - 8 + 4)
    put16(pb, PL + 11, ty * 8 - 12 + 4)


def safe_hold(pb):
    pb.memory[IFRAMES] = 255
    pb.memory[HP] = max(pb.memory[HP], 8)
    clear_hostile_shots(pb)


def to_act(pb, boss, act):
    """Cross into `act` and settle there; the doom has not started yet."""
    top = pb.memory[boss + 23]
    pb.memory[boss + 14] = top * (4 - act) // 4 - 1
    for _ in range(60):
        safe_hold(pb)
        pb.tick()
    assert pb.memory[BOSS_ACT] == act, f"no act {act}: {pb.memory[BOSS_ACT]}"
    assert pb.memory[DOOM] != 1, "Swallow began with the act"


def wait_omen(pb, setup=safe_hold, limit=1200):
    for f in range(limit):
        setup(pb)
        pb.tick()
        if pb.memory[DOOM] == 1:
            return f
    raise AssertionError(f"no Swallow within {limit} frames "
                         f"(act {pb.memory[BOSS_ACT]}, mode {pb.memory[BOG['mode']]})")


def run_omen(pb, setup, limit=OMEN + 120):
    """Tick through the omen; returns (omen frames, hp after the strike)."""
    for f in range(1, limit):
        setup(pb)
        pb.tick()
        if pb.memory[DOOM] != 1:
            return f, pb.memory[HP]
    raise AssertionError("the omen never ended")


def reachability(isle):
    cells = [(x + c, y + r) for (x, y) in isle for r in range(IH) for c in range(IW)]
    worst = 0
    # Feet rows 2..15: row 0 is wall and the feet sit 12 px under y, so no
    # hero stands on row 1 (the cells above the heart are its body). With
    # the body against the north wall, every straight line to an island is
    # also a walk.
    for ty in range(2, 16):
        for tx in range(1, 27):
            if TX <= tx < TX + W and TY <= ty < TY + H:
                continue
            worst = max(worst, min(abs(tx - sx) + abs(ty - sy) for sx, sy in cells) * 8)
    budget = OMEN * SLOWEST_PX_PER_FRAME
    assert worst <= budget * 0.75, f"an island is {worst} px away (omen {budget:.0f} px)"
    return worst


def omen_quiet(pb):
    bad = []
    if any(pb.memory[SPORE_T + k] for k in range(3)):
        bad.append("spore bomb")
    if any(pb.memory[FIRE_TTL + k] for k in range(8)):
        bad.append("flood pool")
    if any(pb.memory[EN + i * 28] == 1 and pb.memory[EN + i * 28 + 1] & 1
           and not pb.memory[EN + i * 28 + 1] & 0x10 for i in range(32)):
        bad.append("hostile shot")
    return bad


def scenario_strike(easy=False):
    pb, boss = enter_boss(4, keep_open=True, easy=easy)
    try:
        to_act(pb, boss, 1)
        wait_omen(pb)
        isle = isles(pb)
        assert pb.memory[BOG["bl"]] == BL_RIPE and pb.memory[BOG["bl"] + 1] == BL_RIPE, (
            "the omen ripened no west/east bladders")
        for _ in range(8):                     # the paint lands a dozen cells a tick
            safe_hold(pb)
            pb.tick()
        calm = [bg(pb, 1, x + c, y + r) & 7 for (x, y) in isle for r in range(IH) for c in range(IW)]
        assert all(a == CRYSTAL_PAL for a in calm), f"islands not calm: {calm}"
        quiet = []
        mode0 = pb.memory[BOG["mode"]]

        def danger(pb):
            hero_at_tile(pb, 8, 14)            # open floor, south-west of the heart
            pb.memory[IFRAMES] = 0
            pb.memory[HP] = 2 if easy else 10
            quiet.extend(omen_quiet(pb))
            assert pb.memory[BOG["mode"]] == mode0, "the beat moved in the omen"
        frames, hp = run_omen(pb, danger)
        frames += 8                            # the paint wait above
        if not easy:
            pb.screen.image.save(SHOTS / "bog-swallow-strike.png")
        assert frames + 1 >= OMEN, f"omen only {frames} frames"
        assert not quiet, f"attacks in the omen: {sorted(set(quiet))}"
        assert hp == 2, f"{'Easy' if easy else 'Normal'} strike left hp {hp}, want 2"
        # The recover: the heart lies open, then the act's bladders regrow.
        assert pb.memory[BOG["open"]], "the heart is shut after the strike"
        for _ in range(90):
            safe_hold(pb)
            pb.tick()
        assert pb.memory[BOG_DOOM] == 0 and pb.memory[DOOM] == 0
        stages = [pb.memory[BOG["bl"] + b] for b in range(3)]
        assert all(stages), f"Act II's bladders did not come back: {stages}"
        for b in range(3):
            x, y = pb.memory[BOG["bl_x"] + b], pb.memory[BOG["bl_y"] + b]
            assert bg(pb, 1, x, y) & 0x08, f"bladder {b} not drawn after the doom"
        # No second Swallow this act.
        for _ in range(900):
            safe_hold(pb)
            pb.tick()
            assert pb.memory[DOOM] != 1, "a second Swallow in Act II"
        return frames, isle
    finally:
        pb.stop(save=False)


def scenario_spared():
    pb, boss = enter_boss(4, keep_open=True)
    try:
        to_act(pb, boss, 1)
        wait_omen(pb)
        x, y = isles(pb)[2]

        def sheltered(pb):
            hero_at_tile(pb, x + 1, y + 2)
            pb.memory[IFRAMES] = 0
            pb.memory[HP] = 10
        _, hp = run_omen(pb, sheltered)
        assert hp == 10, f"a hero on the south island lost {10 - hp}"
    finally:
        pb.stop(save=False)


def scenario_veins():
    pb, boss = enter_boss(4, keep_open=True)
    try:
        to_act(pb, boss, 1)
        wait_omen(pb)
        hp0 = 10
        for b in (0, 1):
            def keep(pb, b=b):
                pb.memory[HP] = hp0
            fire(pb, 20, under_bladder(pb, b), keep)
            if pb.memory[DOOM] != 1:
                break
        assert pb.memory[DOOM] != 1, (
            f"two bursts did not cancel the omen (bursts {pb.memory[addr('_bog_doom_burst')]})")
        assert pb.memory[BOG["mode"]] == BM["BM_GASP"], "no gasp after the cancel"
        for _ in range(30):
            pb.memory[IFRAMES] = 0
            pb.memory[HP] = hp0
            put16(pb, PL + 9, 40)
            put16(pb, PL + 11, 120)
            pb.tick()
            assert pb.memory[HP] == hp0, "the cancelled Swallow still struck"
    finally:
        pb.stop(save=False)


def water_rects():
    import re
    out = []
    for n in ("water_x", "water_y", "water_w", "water_h"):
        body = re.search(rf"{n}\[BOG_BLADDERS\] = \{{(.*?)\}};", SRC, re.S).group(1)
        out.append([int(v) for v in re.findall(r"\d+", body)])
    return list(zip(*out))


def rect_cells(pb, rect):
    x, y, w, h = rect
    return [(bg(pb, 0, x + c, y + r), bg(pb, 1, x + c, y + r)) for r in range(h) for c in range(w)]


def scenario_water():
    pb, boss = enter_boss(4, keep_open=True)
    try:
        for _ in range(20):
            safe_hold(pb)
            pb.tick()
        rects = water_rects()
        before = [rect_cells(pb, r) for r in rects]
        slot = None
        for f in range(1500):
            safe_hold(pb)
            pb.tick()
            live = [i for i in range(4) if pb.memory[BF_KIND + i] == BF_WATER]
            if live:
                slot = live[0]
                break
        assert slot is not None, "no bog water in Act I"
        rect = (pb.memory[BF_TX + slot], pb.memory[BF_TY + slot],
                pb.memory[BF_W + slot], pb.memory[BF_H + slot])
        assert rect in rects, f"the water is not a vein's run: {rect}"
        assert pb.memory[BF_PAINTED + slot] != BF_LIVE, "the water came with no warning"
        for _ in range(120):
            safe_hold(pb)
            pb.tick()
            if pb.memory[BF_PAINTED + slot] == BF_LIVE:
                break
        assert pb.memory[BF_PAINTED + slot] == BF_LIVE, "the water never went live"
        x, y, w, h = rect
        hp0, slowed = 10, False
        pb.memory[HP] = hp0
        pb.memory[IFRAMES] = 0
        # The water's own cadence, unforced, over its whole live time. A
        # sting is a hurt(1, 30): its i-frames show it even when the stage's
        # hit share carries the point to a later hit.
        stung = False
        while pb.memory[BF_KIND + slot] == BF_WATER:
            hero_at_tile(pb, x + w // 2, y + h // 2)
            pb.tick()
            slowed |= pb.memory[STATUS_KIND] != 0
            stung |= pb.memory[IFRAMES] > 0 or pb.memory[HP] < hp0
        assert slowed, "the bog water did not slow the hero"
        assert stung, "the bog water never stung"
        put16(pb, PL + 9, 40)
        put16(pb, PL + 11, 120)
        for _ in range(400):
            safe_hold(pb)
            pb.tick()
            if not pb.memory[WATER_T] and not any(pb.memory[BF_KIND + i] for i in range(4)):
                break
        # The root web (#1905) waited for the water: let it come and go.
        for _ in range(700):
            safe_hold(pb)
            pb.tick()
            if not pb.memory[ROOTS] and not pb.memory[ROOTS_DUE]:
                break
        for _ in range(4):
            safe_hold(pb)
            pb.tick()
        k = rects.index(rect)
        after = rect_cells(pb, rect)
        diff = [i for i, (a, b) in enumerate(zip(before[k], after)) if a != b]
        assert not diff, f"the drained vein {k} is not as before: cells {diff[:6]}"
        return k
    finally:
        pb.stop(save=False)


LEECH = 13                       # ENEMY_GLOAM_LEECH
SPR_LEECH = 74


def leeches(pb):
    return sum(1 for i in range(32) if pb.memory[EN + i * 28] == 2
               and pb.memory[EN + i * 28 + 1] & 1 and pb.memory[EN + i * 28 + 17] == LEECH)


def drain(pb, b):
    """Ripen bladder b with its glow about to run out (the hero far off)."""
    pb.memory[BOG["bl"] + b] = BL_RIPE
    pb.memory[BOG["bl_t"] + b] = 2


def scenario_leeches():
    import re
    from quintra_vram import vram
    gen = (ROOT / "src/render/sprites_gen.c").read_text()
    art = bytes(int(v, 16) for v in re.findall(
        r"0x([0-9A-F]{2})", re.search(r"sprite_enemy_gloam_leech\[16\] = \{(.*?)\}", gen).group(1)))
    # A live leech animates in its slot: its frames are enemy_anim_atlas's,
    # the first of them the base sprite.
    atlas = bytes(int(v, 16) for v in re.findall(
        r"0x([0-9A-F]{2})", (ROOT / "src/render/enemy_anim_gen.c").read_text()))
    at = atlas.find(art)
    frames = {art, atlas[at + 16:at + 32]} if at >= 0 else {art}
    pb, boss = enter_boss(4, keep_open=True)
    try:
        to_act(pb, boss, 1)
        hero_at_tile(pb, 22, 14)
        counts = []
        for b in (0, 2, 0):
            drain(pb, b)
            for _ in range(6):
                safe_hold(pb)
                hero_at_tile(pb, 22, 14)
                pb.tick()
            counts.append(leeches(pb))
        assert counts[0] == 1, f"a drained bladder raised {counts[0]} leeches"
        assert max(counts) == 2, f"leeches past the cap: {counts}"
        # Two an act, not two alive: with both gone a drain raises none (a
        # leech per drain fed on-kill heals and Will XP).
        for i in range(32):
            e = EN + i * 28
            if pb.memory[e] == 2 and pb.memory[e + 1] & 1 and pb.memory[e + 17] == LEECH:
                pb.memory[e + 1] = 0
        drain(pb, 0)
        for _ in range(6):
            safe_hold(pb)
            hero_at_tile(pb, 22, 14)
            pb.tick()
        assert leeches(pb) == 0, f"a third leech rose in one act ({leeches(pb)} live)"
        counts.append(0)
        tile = bytes(vram(pb, 0, 0x8000 + SPR_LEECH * 16, 0x8000 + (SPR_LEECH + 1) * 16))
        assert tile in frames, f"the leech's OBJ slot holds another tile: {tile.hex()}"
        wait_omen(pb, lambda pb: (safe_hold(pb), hero_at_tile(pb, 22, 14)))
        for _ in range(3):
            safe_hold(pb)
            pb.tick()
        assert leeches(pb) == 0, f"{leeches(pb)} leeches live in the omen"
        drain(pb, 2)
        for _ in range(20):
            safe_hold(pb)
            pb.tick()
            assert leeches(pb) == 0, "a leech rose in the omen"
        return counts
    finally:
        pb.stop(save=False)


def main():
    SHOTS.mkdir(exist_ok=True)
    lc = scenario_leeches()
    vein = scenario_water()
    frames, isle = scenario_strike()
    worst = reachability(isle)
    scenario_strike(easy=True)
    scenario_spared()
    scenario_veins()
    print(f"[bog-swallow] PASS omen {frames + 1} frames, quiet; islands {isle} calm, "
          f"worst walk {worst} px; strike to one heart, island spared, Easy keeps a heart; "
          f"two veins cancel it into a gasp; the bladders come back, one Swallow an act; "
          f"bog water warned on vein {vein}, slows and stings, drains back exactly; "
          f"leeches {lc} (two an act), none in the omen")


if __name__ == "__main__":
    main()
