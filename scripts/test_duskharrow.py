#!/usr/bin/env python3
"""Live-ROM contract for Duskharrow's overhaul, the stage-6 Colossus (#1582).

Spec: docs/superpowers/specs/2026-12-19-duskharrow-overhaul.md
  - Normal: 255 HP; four acts at 75 / 50 / 25%, DK_PHASE_HP added at each;
    the Soul Link from Act II;
  - Soul Wisps: two at Acts II and IV, on the tether; each heals the reaper
    1 HP a DK_HEAL_TICKS; a dead wisp heals nothing;
  - the Harvest: the reaper arrives at the north centre; the omen is the
    Doom Strike's (boss_doom.c) with the lantern path's three rectangles,
    the walls darkened and a lantern drawn on each; off the path the hero is
    left on one heart, on it untouched; Easy never kills;
  - the link reversal: two hits taken in the omen cancel it, cost the reaper
    a tenth of its health and open it (dk_open);
  - every floor cell of the arena is within 120 px of the lantern path, in
    each layout, and the path keeps off the reaper's arrival box;
  - shadow pools (BF_VOID) open on the hero's trail from Act III, never
    under the hero's feet;
  - Nightfall: Act IV darkens the walls for good and lights four lanterns;
  - the kill leaves the wreck (its own tile shapes, bank 1) where it fell,
    the room's light back, and the wreck survives a Pack redraw.
"""
import math
import re
from pathlib import Path

from test_boss_identity import EN, PL, addr, enter_boss, put16
from quintra_tmp import tmp_path
from quintra_vram import vram

ROOT = Path(__file__).resolve().parent.parent
SRC = (ROOT / "src/game/duskharrow.c").read_text()
HDR = (ROOT / "src/game/duskharrow.h").read_text()
GEN = (ROOT / "src/game/dusk_tiles_gen.h").read_text()
X, Y, HP, MAXHP = 3, 7, 14, 23
PLAYER_HP = PL + 2
ENEMY_WISP = 5


def const(name, src=HDR):
    return int(re.search(rf"#define {name} +\(?(\d+)", src).group(1))


def table(name):
    body = re.search(rf"{name}(\[\d*\])+ = \{{(.*?)\}};", SRC, re.S).group(2)
    return [int(v) for v in re.findall(r"\d+", body)]


def gen_array(name):
    body = re.search(rf"{name}\[\] = \{{(.*?)\}};", GEN, re.S).group(1)
    return [int(v, 0) for v in re.findall(r"0x[0-9A-F]{2}|\d+", body)]


LAY_X, LAY_Y = table("lay_x"), table("lay_y")
LAY_W, LAY_H = table("lay_w"), table("lay_h")
POST_X, POST_Y = table("post_x"), table("post_y")
DK = {n: addr(f"_dk_{n}") for n in ("mode", "act", "warps", "since", "night", "wisp",
                                     "open", "dead", "layout", "hits", "wreck_tx", "wreck_ty")}
BOSS_ACT, LINK = addr("_boss_act"), addr("_boss_link_active")
DOOM = addr("_reach_queue") + 614
BF = {n: addr(f"_bf_{n}") for n in ("kind", "tx", "ty", "painted")}
PAL = addr("_palette_bg_shadow")
LANTERN, WRECK = const("DK_LANTERN_TILE"), const("DK_WRECK_TILE")
LANTERN_BLANK, WRECK_BLANK = gen_array("dk_lantern_blank"), gen_array("dk_wreck_blank")
WRECK_W, WRECK_H = const("DK_WRECK_W", GEN), const("DK_WRECK_H", GEN)


# Feet at tile (3, 3): off every layout's path and clear of the reaper's
# arrival box (DK_HX, DK_HY), so nothing but the strike can touch the probe.
FAR = (3 * 8 + 4, 3 * 8 + 4)


def rects(layout):
    return [(LAY_X[layout * 3 + k], LAY_Y[layout * 3 + k], LAY_W[layout], LAY_H[layout])
            for k in range(3)]


def shot(pb, name):
    """A screenshot for eyes (tmp/duskharrow_<name>.png); asserts are above."""
    pb.screen.image.save(tmp_path(f"duskharrow_{name}.png"))


def bg(pb, bank, x, y):
    return vram(pb, bank, 0x9800 + y * 32 + x)


def path_left(pb, lay):
    """Cells of layout `lay`'s path still painted (a non-floor palette or a
    lantern tile)."""
    return [(x, y) for tx, ty, w, h in rects(lay) for x in range(tx, tx + w)
            for y in range(ty, ty + h)
            if bg(pb, 1, x, y) & 7 != 0 or bg(pb, 0, x, y) in range(LANTERN, LANTERN + 4)]


def wall_light(pb):
    a = PAL + (1 * 4 + 3) * 2
    c = pb.memory[a] | pb.memory[a + 1] << 8
    return (c & 31) + ((c >> 5) & 31) + ((c >> 10) & 31)


def hold(pb, hp=8):
    pb.memory[PL + 15] = 255
    pb.memory[PLAYER_HP] = max(pb.memory[PLAYER_HP], hp)


def run(pb, n, each=None):
    for _ in range(n):
        if each:
            each(pb)
        pb.tick()


def wisps(pb):
    return [i for i in range(32) if pb.memory[EN + i * 28] == 2
            and pb.memory[EN + i * 28 + 1] & 1 and pb.memory[EN + i * 28 + 17] == ENEMY_WISP]


def no_harvest(pb):
    """Keep the Harvest from falling due (a probe of something else)."""
    hold(pb)
    put16(pb, DK["since"], 0)


def no_strike(pb):
    """Hold the probe safe, motes and all."""
    hold(pb)
    clear_motes(pb)


def force_harvest(pb):
    pb.memory[DK["warps"]] = 3 * (pb.memory[addr("_dk_harvests")] + 1)
    put16(pb, DK["since"], 1300)


def until(pb, cond, limit, each=None):
    for _ in range(limit):
        if cond():
            return True
        if each:
            each(pb)
        pb.tick()
    return cond()


def clear_motes(pb):
    """No mote may reach a probe: two hits in the omen are the link reversal."""
    for i in range(32):
        e = EN + i * 28
        if pb.memory[e] == 1 and not pb.memory[e + 1] & 0x10:
            pb.memory[e] = pb.memory[e + 1] = 0


def hero_shot(pb, boss, damage=3):
    """Plant one hero shot on the reaper (from slot 31 down: PyBoy mid-frame)."""
    m = pb.memory
    for i in range(31, -1, -1):
        e = EN + i * 28
        if m[e + 1] & 1:
            continue
        for j in range(28):
            m[e + j] = 0
        m[e] = 1
        m[e + 1] = 0x17                  # active | on screen | player-owned
        put16(pb, e + 3, (m[boss + X] | m[boss + X + 1] << 8) + 6)
        put16(pb, e + 7, (m[boss + Y] | m[boss + Y + 1] << 8) + 6)
        m[e + 14] = 1
        m[e + 16] = 120
        m[e + 25] = 0xEE
        m[e + 26] = damage
        return e
    raise AssertionError("no free slot for a hero shot")


def place_feet(pb, fx, fy):
    put16(pb, PL + 9, fx - 8)
    put16(pb, PL + 11, fy - 12)


def check_layouts():
    """Every floor cell within 120 px of the path; the path off the arrival box."""
    hx, hy = const("DK_HX"), const("DK_HY")
    for lay in range(3):
        cells = [(x, y) for tx, ty, w, h in rects(lay) for x in range(tx, tx + w)
                 for y in range(ty, ty + h)]
        worst = 0
        for fx in range(1, 27):
            for fy in range(1, 16):
                d = min(math.hypot((fx - x) * 8, (fy - y) * 8) for x, y in cells)
                worst = max(worst, d)
        assert worst <= 120, f"layout {lay}: a floor cell is {worst:.0f} px from the path"
        for x, y in cells:
            assert not (hx - 8 <= x * 8 < hx + 24 and hy <= y * 8 < hy + 24), (
                f"layout {lay}: safe cell {x},{y} under the reaper's arrival")
        assert all(w <= 7 and h <= 7 for _, _, w, h in rects(lay)), "a rect side over 7"
    return worst


def main():
    worst = check_layouts()

    # 1. Normal HP; the acts; phase HP; wisps; the link from Act II.
    pb, boss = enter_boss(5, keep_open=True)
    m = pb.memory
    run(pb, 20, hold)
    assert m[boss + MAXHP] == const("DK_HP") and m[boss + HP] == const("DK_HP"), (
        f"Normal HP drifted: {m[boss + HP]}/{m[boss + MAXHP]}")
    assert m[BOSS_ACT] == 0 and not wisps(pb), "Act I has wisps"
    m[boss + HP] = 190
    run(pb, 4, hold)
    assert m[BOSS_ACT] == 1 and m[DK["act"]] == 1, "no Act II at 75%"
    run(pb, 30, no_harvest)
    shot(pb, "wisps")
    want = min(255, 190 + const("DK_PHASE_HP"))
    assert m[boss + HP] >= want - 1, f"no phase HP: {m[boss + HP]} < {want}"
    assert len(wisps(pb)) == 2, f"Act II brought {len(wisps(pb))} wisps"
    linked = False
    for _ in range(300):
        no_harvest(pb)
        m[boss + HP] = 200
        pb.tick()
        linked = linked or bool(m[LINK])
    assert linked, "no Soul Link in Act II"

    # 2. The wisps heal the reaper; dead wisps do not.
    m[boss + HP] = 200
    run(pb, 2 * const("DK_HEAL_TICKS") + 4, no_harvest)
    healed = m[boss + HP] - 200
    assert healed >= 3, (f"two wisps healed {healed} in two seconds "
                         f"(mode {m[DK['mode']]}, wisps {wisps(pb)})")
    for i in wisps(pb):
        m[EN + i * 28 + HP] = 0
        m[EN + i * 28] = m[EN + i * 28 + 1] = 0
    m[boss + HP] = 200
    run(pb, 2 * const("DK_HEAL_TICKS") + 4, no_harvest)
    assert m[boss + HP] <= 200, f"dead wisps still heal: {m[boss + HP]}"

    # 3. The Harvest: the omen, the dark, the lanterns, struck off the path.
    force_harvest(pb)
    assert until(pb, lambda: m[DK["mode"]] == 2, 120, hold), "no Harvest omen"
    assert m[DOOM] == 1, "the doom is not in its omen"
    lay = m[DK["layout"]]
    got = [tuple(m[DOOM + 4 + i * 4 + k] for k in range(4)) for i in range(m[DOOM + 3])]
    assert got == rects(lay), f"safe rects {got} != layout {lay} {rects(lay)}"
    assert (m[boss + X] | m[boss + X + 1] << 8) == const("DK_HX"), "the reaper did not arrive"
    assert not wisps(pb), "wisps live in the omen"
    run(pb, 4, hold)
    shot(pb, "omen")
    assert wall_light(pb) < 20, f"the walls did not darken: {wall_light(pb)}"
    tx, ty, _, _ = rects(lay)[0]
    for k, blank in enumerate(LANTERN_BLANK):
        if blank:
            continue
        cx, cy = tx + (k & 1), ty + (k >> 1)
        assert bg(pb, 0, cx, cy) == LANTERN + k and bg(pb, 1, cx, cy) & 0x08, (
            f"no lantern at {cx},{cy}: {bg(pb, 0, cx, cy)}")
    far = FAR
    def off_path(pb):
        m[PL + 15] = 0
        m[PLAYER_HP] = 8
        place_feet(pb, *far)
        clear_motes(pb)
    until(pb, lambda: m[DK["mode"]] == 3, 300,
          lambda pb: off_path(pb) if m[DK["mode"]] == 2 and m[DOOM + 1] > 2 else None)
    assert m[PLAYER_HP] == 2, f"the Harvest left the hero on {m[PLAYER_HP]}"
    assert m[DK["open"]] > 0, "the reaper is not open after the strike"
    assert until(pb, lambda: m[DK["mode"]] == 0, 200, hold), "the recovery never ended"
    run(pb, 10, hold)
    assert wall_light(pb) > 20, "the light did not come back"
    left = path_left(pb, lay)
    assert not left, f"the Harvest's end left the path painted: {left[:4]}"
    pb.stop(save=False)

    # 4. Spared on the path; then the link reversal.
    pb, boss = enter_boss(5, keep_open=True)
    m = pb.memory
    run(pb, 20, hold)
    m[boss + HP] = 190
    run(pb, 4, hold)
    force_harvest(pb)
    assert until(pb, lambda: m[DK["mode"]] == 2, 120, hold), "no Harvest omen"
    tx, ty, w, h = rects(m[DK["layout"]])[1]
    def on_path(pb):
        m[PL + 15] = 0
        m[PLAYER_HP] = 8
        place_feet(pb, tx * 8 + 4, (ty + h - 1) * 8 + 4)
        clear_motes(pb)
    until(pb, lambda: m[DK["mode"]] == 3, 300,
          lambda pb: on_path(pb) if m[DK["mode"]] == 2 else None)
    assert m[PLAYER_HP] == 8, f"struck on the lantern path: {m[PLAYER_HP]}"
    until(pb, lambda: m[DK["mode"]] == 0, 200, hold)
    # The reversal: two hits through the link in the omen.
    m[DK["warps"]] = 9
    put16(pb, DK["since"], 1300)
    m[addr("_dk_harvests")] = 0
    assert until(pb, lambda: m[DK["mode"]] == 2, 120, hold), "no second omen"
    run(pb, 2, clear_motes)
    # The omen holds the Soul Link, and shows it: the HUD's link and the
    # reaper's linked palette (boss_phase.c dusk_link_show).
    assert m[LINK] == 1, "the omen did not link"
    assert m[boss + 13] == 3, f"the omen's link has no linked palette ({m[boss + 13]})"
    before = m[boss + HP]
    m[PLAYER_HP] = 8
    # Two hero shots on the linked reaper come back at the hero: the
    # reversal, through the real link (boss_link_reflect), not an HP poke.
    for n in (1, 2):
        m[PL + 15] = 0
        hero_shot(pb, boss)
        until(pb, lambda: m[DK["hits"]] >= n or m[DK["mode"]] != 2, 40, clear_motes)
    assert m[PLAYER_HP] < 8, "the linked reaper did not turn the shots back"
    run(pb, 4, clear_motes)
    assert m[DOOM] != 1, "two link hits did not cancel the omen"
    assert m[DK["mode"]] == 3 and m[DK["open"]] > 0, "no stagger after the reversal"
    cut = before - m[boss + HP]
    assert cut >= m[boss + MAXHP] // 10, f"the reversal cost it {cut}"
    hp_after = m[PLAYER_HP]
    run(pb, 200, lambda pb: (clear_motes(pb), m.__setitem__(PL + 15, 0)))
    assert m[PLAYER_HP] >= hp_after, "struck after the reversal"

    # 4b. An act change mid-omen ends the Harvest with no strike, and the
    # floor goes back at once: no painted cell and no lantern left (review).
    m[DK["warps"]] = 9
    put16(pb, DK["since"], 1300)
    m[addr("_dk_harvests")] = 0
    assert until(pb, lambda: m[DK["mode"]] == 2, 300, no_strike), "no third omen"
    run(pb, 20, no_strike)                 # let the safe cells paint
    lay = m[DK["layout"]]
    m[boss + HP] = m[boss + MAXHP] // 2 - 1  # into Act III
    run(pb, 6, hold)
    assert m[DK["mode"]] == 0 and m[DOOM] == 0, "the act change left the Harvest running"
    left = path_left(pb, lay)
    assert not left, f"the act change left the path painted: {left[:4]}"
    assert wall_light(pb) > 20, "the act change left the room dark"
    pb.stop(save=False)

    # 5. Shadow pools on the trail (Act III), never under the hero's feet. The
    # path stays where a hero can stand: feet column 26 is the last before the
    # wall. From 27 (the old path's far end) a pool did open under them.
    pb, boss = enter_boss(5, keep_open=True)
    m = pb.memory
    run(pb, 20, hold)
    m[boss + HP] = 120
    run(pb, 4, hold)
    assert m[BOSS_ACT] == 2, f"no Act III at 50% ({m[BOSS_ACT]})"
    seen, was = [], [False] * 4
    path = [(40 + k * 6, 100) for k in range(30)] + [(212 - k * 6, 60) for k in range(30)]
    # Every eleventh step they stand for 210 frames, until their oldest
    # footprint is the cell they are on: only the rule keeps the pool away.
    path = [at for k, at in enumerate(path) for _ in range(14 if k % 11 == 10 else 1)]
    for t in range(2700):
        no_harvest(pb)
        m[boss + HP] = 120
        fx, fy = path[(t // 15) % len(path)]
        place_feet(pb, fx, fy)
        pb.tick()
        for s in range(4):
            on = m[BF["kind"] + s] == 3
            if on and not was[s]:          # a pool opened this frame
                seen.append(((m[BF["tx"] + s], m[BF["ty"] + s]), (fx >> 3, fy >> 3)))
            was[s] = on
    assert len(seen) >= 3, f"only {len(seen)} shadow pools opened"
    for (px, py), (hx, hy) in seen:
        assert not (px <= hx <= px + 1 and py <= hy <= py + 1), (
            f"a pool opened under the hero: {px},{py} / {hx},{hy}")
    pb.stop(save=False)

    # 6. Nightfall, then the kill: the wreck, the light back, a redraw.
    pb, boss = enter_boss(5, keep_open=True)
    m = pb.memory
    run(pb, 90, no_harvest)          # past the entry's palette veil
    lit = wall_light(pb)
    assert lit > 40, f"the arena walls are not lit yet: {lit}"
    m[boss + HP] = 60
    assert until(pb, lambda: m[DK["night"]] == 4, 120, hold), "Nightfall never fell"
    run(pb, 4, hold)
    shot(pb, "nightfall")
    assert wall_light(pb) < lit // 2, f"Nightfall left the walls lit: {wall_light(pb)} of {lit}"
    for x, y in zip(POST_X, POST_Y):
        assert bg(pb, 0, x + 1, y + 1) in range(LANTERN, LANTERN + 4), (
            f"no Nightfall lantern at {x},{y}")
    for i in wisps(pb):
        m[EN + i * 28] = m[EN + i * 28 + 1] = 0
    m[boss + HP] = 1
    free = next(i for i in range(32) if not m[EN + i * 28 + 1] & 1)
    for _ in range(60):
        hold(pb)
        if not m[boss + 1] & 1 or m[DK["dead"]]:
            break
        e = EN + free * 28
        for j in range(28):
            m[e + j] = 0
        m[e] = 1
        m[e + 1] = 0x17
        put16(pb, e + 3, (m[boss + X] | m[boss + X + 1] << 8) + 6)
        put16(pb, e + 7, (m[boss + Y] | m[boss + Y + 1] << 8) + 6)
        m[e + 14] = 1
        m[e + 16] = 120
        m[e + 25] = 0xEE
        m[e + 26] = 3
        pb.tick()
    run(pb, 30, hold)
    assert m[DK["dead"]], "the reaper did not fall"
    wx, wy = m[DK["wreck_tx"]], m[DK["wreck_ty"]]

    def wreck_ok():
        bad = []
        for k, blank in enumerate(WRECK_BLANK):
            if blank:
                continue
            cx, cy = wx + k % WRECK_W, wy + k // WRECK_W
            if bg(pb, 0, cx, cy) != WRECK + k or bg(pb, 1, cx, cy) != 0x08:
                bad.append((cx, cy, bg(pb, 0, cx, cy), bg(pb, 1, cx, cy)))
        return bad

    shot(pb, "wreck")
    assert not wreck_ok(), f"wreck cells wrong: {wreck_ok()[:4]}"
    floor = bytes(vram(pb, 0, 0x8010, 0x8020))
    shapes = {bytes(vram(pb, 1, 0x8000 + (WRECK + k) * 16, 0x8000 + (WRECK + k + 1) * 16))
              for k, b in enumerate(WRECK_BLANK) if not b}
    assert floor not in shapes and len(shapes) >= 6, "the wreck tiles are not its own shapes"
    assert wall_light(pb) >= lit - 1, f"the light did not come back: {wall_light(pb)} < {lit}"
    for x, y in zip(POST_X, POST_Y):
        assert bg(pb, 0, x + 1, y + 1) not in range(LANTERN, LANTERN + 4), "a lantern outlived the kill"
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
    assert not wreck_ok(), f"the wreck did not survive the redraw: {wreck_ok()[:4]}"
    pb.stop(save=False)

    # 7. Easy never kills.
    pb, boss = enter_boss(5, keep_open=True, easy=True)
    m = pb.memory
    run(pb, 20, hold)
    m[boss + HP] = (m[boss + MAXHP] * 3) // 4 - 1
    run(pb, 4, hold)
    force_harvest(pb)
    assert until(pb, lambda: m[DK["mode"]] == 2, 120, hold), "no Easy omen"
    lay = m[DK["layout"]]
    far = FAR
    def easy_off(pb):
        m[PL + 15] = 0
        m[PLAYER_HP] = 2
        place_feet(pb, *far)
        clear_motes(pb)
    flashed = []

    def easy_watch(pb):
        if m[DK["mode"]] == 2 and m[DOOM + 1] > 2:
            easy_off(pb)
        flashed.append(m[DOOM + 17])     # D_FLASH: the strike's flash
    until(pb, lambda: m[DK["mode"]] == 3, 400, easy_watch)
    run(pb, 3)
    flashed.append(m[DOOM + 17])
    assert max(flashed) > 0 and m[DK["hits"]] < 2, (
        f"no Easy strike landed (flash {max(flashed)}, hits {m[DK['hits']]})")
    assert m[PLAYER_HP] == 2, f"Easy's Harvest took the last heart: {m[PLAYER_HP]}"
    pb.stop(save=False)

    print(f"[duskharrow] PASS acts + phase HP, link from Act II, wisps heal (+{healed}/2 s) "
          f"and stop, Harvest (dark, lanterns, struck to one heart, spared on the path), "
          f"link reversal, shadow pools ({len(seen)}), Nightfall, wreck + redraw, "
          f"Easy never kills; path within {worst:.0f} px")


if __name__ == "__main__":
    main()
