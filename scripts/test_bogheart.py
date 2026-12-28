#!/usr/bin/env python3
"""Live-ROM contract for Bogheart, the stage-5 BG-tile Colossus (#1575).

Spec: docs/superpowers/specs/2026-12-18-bogheart-overhaul.md
  - the heart is drawn from bank-1 BG tiles at (BOG_TX, BOG_TY), its valve on
    palette 6, its bark on palette 5, and it is a wall to the hero;
  - shots on the shut heart do nothing; damage lands while the valve is open;
  - the slack opens the valve (its cells change);
  - a ripe sap bladder left alone drains and heals the heart; a shot bursts
    it; with every bladder of the act burst the heart gasps: the split set,
    the core wide open;
  - the acts change at 75 / 50 / 25%: phase HP at each, Act II grows a third
    bladder, Act III floods the bog (the pools wear the bog's green), Act IV
    tears the roots out (no bladders) and shows the raw set;
  - the kill leaves the dried husk (its own tiles, not the floor), which
    survives a redraw and lets the hero through;
  - Easy keeps BOG_EASY_HP_PCT of the HP.
"""
import re
from pathlib import Path

from test_boss_identity import EN, PL, addr, enter_boss, put16
from quintra_vram import vram

ROOT = Path(__file__).resolve().parent.parent
GEN = (ROOT / "src/game/bogheart_tiles_gen.h").read_text()
HDR = (ROOT / "src/game/bogheart.h").read_text()
SHOTS = ROOT / "tmp"
PLAYER_HP = PL + 2


def array(name):
    body = re.search(rf"{name}\[\d*\] = \{{(.*?)\}};", GEN, re.S).group(1)
    return [int(v, 0) for v in re.findall(r"0x[0-9A-F]{2}|\d+", body)]


def const(name, src=HDR):
    return int(re.search(rf"#define {name} +\(?(\d+)", src).group(1))


W, H, TX, TY = (const(k) for k in ("BOG_W", "BOG_H", "BOG_TX", "BOG_TY"))
MAPS = [array(f"bog_map_{k}") for k in range(4)]
CORE = set(array("bog_core_cells"))
VALVE_CELLS, VALVE_OPEN = array("bog_valve_cells"), array("bog_valve_open")
WRECK_TILES = bytes(array("bog_tiles_3"))
WRECK_RUNS = array("bog_runs_3")
HUD_B = (126, 127)               # tiles.h HUD_B_LETTER / HUD_B_ICON (bank 1)
BM = {k: const(k) for k in ("BM_REST", "BM_SWELL", "BM_SLACK", "BM_GASP", "BM_TEAR")}
BL_RIPE = const("BL_RIPE")
BOG = {n: addr(f"_bog_{n}") for n in ("mode", "t", "open", "dead", "set", "bl", "bl_t",
                                      "bl_x", "bl_y")}
BOSS_ACT = addr("_boss_act")
SPORE = {n: addr(f"_bog_sp_{n}") for n in ("x", "y", "t")}
FIRE_TTL, FIRE_DELAY = addr("_cinder_fire_ttl"), addr("_cinder_fire_delay")


def ent16(pb, e, off):
    v = pb.memory[e + off] | pb.memory[e + off + 1] << 8
    return v - 0x10000 if v & 0x8000 else v


def bg(pb, bank, x, y):
    return vram(pb, bank, 0x9800 + y * 32 + x)


def settle_notice(pb):
    """A notice inks its glyphs into the B box's tiles (hud_lent.c). After the
    kill four come in a row, a frame apart: wait for the end of the last."""
    quiet = 0
    for _ in range(1500):
        quiet = 0 if pb.memory[addr("_hud_notice_ticks")] else quiet + 1
        if quiet == 12:
            return
        pb.memory[addr("_player") + 2] = pb.memory[addr("_player") + 1]
        pb.tick()
    raise AssertionError("the notices never ended")


def hud_tiles(pb):
    lcdc = pb.memory[0xFF40]
    pb.memory[0xFF40] = lcdc & 0x7F
    base = 0x8000 if lcdc & 0x10 else 0x9000
    data = bytes(vram(pb, 1, base + HUD_B[0] * 16, base + (HUD_B[1] + 1) * 16))
    pb.memory[0xFF40] = lcdc
    return data


def hold_safe(pb):
    pb.memory[PL + 15] = 255                 # i-frames: the probe must not die
    pb.memory[PLAYER_HP] = max(pb.memory[PLAYER_HP], 8)


def clear_hostile_shots(pb):
    for i in range(32):
        e = EN + i * 28
        if pb.memory[e] == 1 and not pb.memory[e + 1] & 0x10:
            pb.memory[e] = pb.memory[e + 1] = 0


def body_at(pb, cmap, wreck=False, opened=False):
    """Mismatched cells between the BG map at the heart and the set's map."""
    bad = []
    want = list(cmap)
    if opened:
        for c, t in zip(VALVE_CELLS, VALVE_OPEN):
            want[c] = t
    for r in range(H):
        for c in range(W):
            i = r * W + c
            if want[i] == 0xFF:
                continue
            gasp = cmap is MAPS[1]
            want_attr = 0x08 if wreck else (0x0E if gasp or i in CORE else 0x0D)
            if bg(pb, 0, TX + c, TY + r) != want[i] or bg(pb, 1, TX + c, TY + r) != want_attr:
                bad.append((TX + c, TY + r, bg(pb, 0, TX + c, TY + r), want[i]))
    return bad


def freeze(pb, mode, t=1, opened=0):
    """Hold the heart in `mode` this frame, its tick count pinned."""
    pb.memory[BOG["mode"]] = mode
    pb.memory[BOG["t"]] = t
    pb.memory[BOG["open"]] = opened


def fire(pb, frames, aim, each=None):
    """Fire north for `frames` frame pairs from `aim`; `each` runs every tick."""
    for _ in range(frames):
        for press in (True, False):
            hold_safe(pb)
            clear_hostile_shots(pb)
            put16(pb, PL + 9, aim[0])
            put16(pb, PL + 11, aim[1])
            if each:
                each(pb)
            if press:
                pb.button_press("up")
                pb.button_press("a")
            else:
                pb.button_release("a")
                pb.button_release("up")
            pb.tick()


def settle(pb, n, each=None):
    for _ in range(n):
        hold_safe(pb)
        clear_hostile_shots(pb)
        if each:
            each(pb)
        pb.tick()


def palette_word(pb, slot, colour):
    a = addr("_palette_bg_shadow") + (slot * 4 + colour) * 2
    return pb.memory[a] | pb.memory[a + 1] << 8


UNDER_VALVE = (TX * 8 + const("BOG_VALVE_PX", GEN) + 4 - 8, (TY + H) * 8 + 1)


def under_bladder(pb, b):
    return (pb.memory[BOG["bl_x"] + b] * 8, (pb.memory[BOG["bl_y"] + b] + 2) * 8 + 1)


PHASE_HP = 90            # #1823: 120 let a quarter of the skilled wins pass 8 minutes


def phase_hp(pb, boss, line, act):
    """The act's refill, in full. Act II's is clamped at 255 whatever it is, so
    only Acts III and IV show the amount. A drain may add its few HP."""
    hp, want = pb.memory[boss + 14], line + PHASE_HP
    assert want - 6 <= hp <= want + 12, (
        f"Act {act} refilled the heart to {hp}, want about {want}")


def main():
    SHOTS.mkdir(exist_ok=True)
    pb, boss = enter_boss(4, keep_open=True)
    settle(pb, 10, lambda pb: freeze(pb, BM["BM_REST"]))
    assert pb.memory[boss + 19] == 4, "not the stage-5 Colossus"
    max_hp = pb.memory[boss + 23]
    assert max_hp == const("BOG_HP"), f"Normal HP drifted: {max_hp}"

    # 1. The heart stands at (BOG_TX, BOG_TY), tile for tile.
    assert not body_at(pb, MAPS[0]), f"body cells wrong: {body_at(pb, MAPS[0])[:4]}"
    pb.screen.image.save(SHOTS / "bogheart-body.png")

    # 2. The heart is a wall: walking north from under the valve stops at it.
    put16(pb, PL + 9, UNDER_VALVE[0])
    put16(pb, PL + 11, (TY + H) * 8 + 12)
    pb.button_press("up")
    settle(pb, 40, lambda pb: freeze(pb, BM["BM_REST"]))
    pb.button_release("up")
    y = ent16(pb, PL, 11)
    assert y + 8 >= (TY + H) * 8, f"hero walked into the heart (y={y})"

    # 3. Armour: the shut heart takes nothing.
    hp0 = pb.memory[boss + 14]
    fire(pb, 60, UNDER_VALVE, lambda pb: freeze(pb, BM["BM_REST"]))
    assert pb.memory[boss + 14] == hp0, f"the shut heart lost HP: {hp0} -> {pb.memory[boss + 14]}"

    # 4. The slack opens the valve (its cells change) and it takes hits:
    # end a swell, so the thump hands over to the slack for real.
    put16(pb, PL + 9, UNDER_VALVE[0])
    put16(pb, PL + 11, (TY + H) * 8 + 40)          # clear of the thump
    freeze(pb, BM["BM_SWELL"], 200)
    for _ in range(30):
        hold_safe(pb)
        pb.tick()
        if pb.memory[BOG["mode"]] == BM["BM_SLACK"]:
            break
    assert pb.memory[BOG["mode"]] == BM["BM_SLACK"], f"no slack after the swell (mode {pb.memory[BOG['mode']]})"
    settle(pb, 2, lambda pb: pb.memory.__setitem__(BOG["open"], 60))
    pb.screen.image.save(SHOTS / "bogheart-open.png")
    assert not body_at(pb, MAPS[0], opened=True), (
        f"the valve did not open: {body_at(pb, MAPS[0], opened=True)[:4]}")
    fire(pb, 30, UNDER_VALVE, lambda pb: pb.memory.__setitem__(BOG["open"], 60))
    hp1 = pb.memory[boss + 14]
    assert hp1 < hp0, "no shot hurt the open valve"

    # 5. A ripe bladder left alone drains: the heart heals.
    pb.memory[boss + 14] = hp_drain = 230      # above the 75% act line
    pb.memory[BOG["bl"]] = BL_RIPE
    pb.memory[BOG["bl_t"]] = 2
    settle(pb, 4, lambda pb: freeze(pb, BM["BM_REST"]))
    assert pb.memory[BOG["bl"]] != BL_RIPE, "the ripe bladder never drained"
    healed = pb.memory[boss + 14] - hp_drain
    assert healed == const("BOG_HEAL"), f"the drain healed {healed}"
    # ... and the act's drains give back at most BOG_ACT_HEAL in all.
    total = healed
    for _ in range(const("BOG_ACT_HEAL") // const("BOG_HEAL") + 3):
        pb.memory[boss + 14] = hp_drain
        pb.memory[BOG["bl"]] = BL_RIPE
        pb.memory[BOG["bl_t"]] = 2
        settle(pb, 4, lambda pb: freeze(pb, BM["BM_REST"]))
        total += pb.memory[boss + 14] - hp_drain
    assert total == const("BOG_ACT_HEAL"), f"an act's drains healed {total}"
    pb.memory[boss + 14] = hp_drain

    # 6. Shots burst the act's two bladders; the heart gasps, wide open.
    def ripe(b):
        def f(pb):
            if pb.memory[BOG["mode"]] != BM["BM_GASP"]:
                freeze(pb, BM["BM_REST"])
                if pb.memory[BOG["bl"] + b]:
                    pb.memory[BOG["bl"] + b] = BL_RIPE
                    pb.memory[BOG["bl_t"] + b] = 200
        return f
    for b in (0, 1):
        settle(pb, 2, ripe(b))
        fire(pb, 20, under_bladder(pb, b), ripe(b))
        assert pb.memory[BOG["bl"] + b] == 0 or pb.memory[BOG["mode"]] == BM["BM_GASP"], (
            f"bladder {b} did not burst (stage {pb.memory[BOG['bl'] + b]})")
    assert pb.memory[BOG["mode"]] == BM["BM_GASP"] and pb.memory[BOG["open"]], (
        f"no gasp: mode {pb.memory[BOG['mode']]} open {pb.memory[BOG['open']]}")
    assert pb.memory[BOG["set"]] == 1
    settle(pb, 2)
    assert not body_at(pb, MAPS[1]), f"gasp cells wrong: {body_at(pb, MAPS[1])[:4]}"
    pb.screen.image.save(SHOTS / "bogheart-gasp.png")
    hp2 = pb.memory[boss + 14]
    fire(pb, 20, UNDER_VALVE)
    assert pb.memory[boss + 14] < hp2, "the gasping heart took no damage"
    pb.memory[BOG["open"]] = 1                # the gasp ends: the bladders regrow
    # Three to five frames, by where the pass falls: wait for it, 12 at most.
    for _ in range(12):
        settle(pb, 1)
        if pb.memory[BOG["bl"]] == 1 and pb.memory[BOG["bl"] + 1] == 1:
            break
    assert pb.memory[BOG["mode"]] != BM["BM_GASP"] and pb.memory[BOG["set"]] == 0
    assert pb.memory[BOG["bl"]] == 1 and pb.memory[BOG["bl"] + 1] == 1, "the bladders did not regrow"

    # 7. The acts: 75% -> II (three bladders), 50% -> III (the flood),
    # 25% -> IV (the roots torn out, the raw set).
    crack_before = palette_word(pb, 4, 1)
    pb.memory[boss + 14] = max_hp * 3 // 4 - 1
    settle(pb, 60)
    assert pb.memory[BOSS_ACT] == 1, f"no Act II at 75% (act {pb.memory[BOSS_ACT]})"
    want = min(255, max_hp * 3 // 4 - 1 + const("BOG_PHASE_HP"))   # a u8: clamped
    assert pb.memory[boss + 14] >= want - 6, (
        f"no phase HP at Act II: HP {pb.memory[boss + 14]}, want {want}")
    assert pb.memory[BOG["bl"] + 2], "Act II grew no third bladder"
    # Act II's single beat bomb lands on the hero's tile (#1575 review: it
    # used to fall 20px aside, so a hero standing still was never hit).
    put16(pb, PL + 9, 40)
    put16(pb, PL + 11, (TY + H) * 8 + 40)
    for b in range(4):
        pb.memory[BOG["bl"] + b] = 0          # no drain bombs in the read
    for k in range(3):
        pb.memory[SPORE["t"] + k] = 0
    marked = None
    for _ in range(400):
        hold_safe(pb)
        pb.memory[boss + 14] = max(pb.memory[boss + 14], max_hp * 3 // 4 - 20)
        pb.tick()
        live = [k for k in range(3) if pb.memory[SPORE["t"] + k]]
        if live:
            k = live[0]
            marked = (pb.memory[SPORE["x"] + k], pb.memory[SPORE["y"] + k])
            break
    assert marked, "Act II dropped no spore in 400 frames"
    hx, hy = ent16(pb, PL, 9) + 8, ent16(pb, PL, 11) + 12
    assert abs(marked[0] - hx) < 10 and abs(marked[1] - hy) < 10, (
        f"the Act II bomb missed the hero: {marked} vs {(hx, hy)}")
    for k in range(3):
        pb.memory[SPORE["t"] + k] = 0
    pb.memory[boss + 14] = max_hp // 2 - 1
    settle(pb, 60)
    assert pb.memory[BOSS_ACT] == 2, f"no Act III at 50% (act {pb.memory[BOSS_ACT]})"
    phase_hp(pb, boss, max_hp // 2 - 1, "III")
    assert palette_word(pb, 4, 1) != crack_before, "the mire did not rise (no bog palette)"
    pb.screen.image.save(SHOTS / "bogheart-flood.png")
    pb.memory[boss + 14] = max_hp // 4 - 1
    settle(pb, 160)
    assert pb.memory[BOSS_ACT] == 3, f"no Act IV at 25% (act {pb.memory[BOSS_ACT]})"
    phase_hp(pb, boss, max_hp // 4 - 1, "IV")
    assert palette_word(pb, 4, 1) == crack_before, "the flood did not recede"
    assert pb.memory[BOG["set"]] == 2, f"Act IV is not raw (set {pb.memory[BOG['set']]})"
    assert not any(pb.memory[BOG["bl"] + b] for b in range(4)), "Act IV kept bladders"
    settle(pb, 2, lambda pb: freeze(pb, BM["BM_REST"]))
    assert not body_at(pb, MAPS[2]), f"raw cells wrong: {body_at(pb, MAPS[2])[:4]}"
    pb.screen.image.save(SHOTS / "bogheart-raw.png")

    # 8. The kill: the husk stands where the heart was, from its own tiles.
    settle_notice(pb)
    hud_b = hud_tiles(pb)
    pb.memory[boss + 14] = 1
    for _ in range(60):
        fire(pb, 1, UNDER_VALVE, lambda pb: pb.memory[BOG["dead"]] or freeze(pb, BM["BM_SLACK"], 2, 60))
        if pb.memory[BOG["dead"]]:
            break
    assert pb.memory[BOG["dead"]], "the heart never fell"
    settle(pb, 30)
    assert not body_at(pb, MAPS[3], wreck=True), f"husk cells wrong: {body_at(pb, MAPS[3], True)[:4]}"
    settle_notice(pb)
    lcdc = pb.memory[0xFF40]
    pb.memory[0xFF40] = lcdc & 0x7F
    base = 0x8000 if lcdc & 0x10 else 0x9000
    loaded = b""
    for first, count in zip(WRECK_RUNS[::2], WRECK_RUNS[1::2]):
        loaded += bytes(vram(pb, 1, base + first * 16, base + (first + count) * 16))
    pb.memory[0xFF40] = lcdc
    assert loaded == WRECK_TILES, f"husk tiles not loaded at runs {WRECK_RUNS}"
    assert hud_tiles(pb) == hud_b, "the husk overwrote the HUD's B box tiles (126/127)"
    pb.screen.image.save(SHOTS / "bogheart-wreck.png")
    put16(pb, PL + 9, UNDER_VALVE[0])
    put16(pb, PL + 11, (TY + H) * 8 + 4)
    pb.button_press("up")
    for _ in range(160):
        hold_safe(pb)
        pb.tick()
        if ent16(pb, PL, 11) + 8 < (TY + H) * 8:
            break
    pb.button_release("up")
    y = ent16(pb, PL, 11)
    assert y + 8 < (TY + H) * 8, f"the husk still blocks the hero (y={y})"
    screen = addr("_loop_current_screen")
    for key, want in (("start", 9), ("b", 5)):
        pb.button_press(key)
        for _ in range(120):
            pb.tick()
            if pb.memory[screen] == want:
                break
        pb.button_release(key)
        assert pb.memory[screen] == want, (key, pb.memory[screen])
        pb.tick(30)
    assert not body_at(pb, MAPS[3], wreck=True), "the husk did not survive the redraw"
    pb.stop(save=False)

    # 9. Easy keeps BOG_EASY_HP_PCT of the HP.
    pb, boss = enter_boss(4, keep_open=True, easy=True)
    for _ in range(4):
        pb.tick()
    easy = pb.memory[boss + 14]
    share = int(re.search(r"#define BOG_EASY_HP_PCT +(\d+)u",
                          (ROOT / "src/game/bogheart.h").read_text()).group(1))
    assert easy == max_hp * share // 100, f"Easy HP {easy}, want {max_hp * share // 100}"
    assert pb.memory[boss + 23] == easy, "Easy max HP latch drifted"
    # Easy stretches the timers by half, clamped: a ripe glow, the gasp and
    # the flood must not wrap a u8 (180 -> 14, 240 -> 104, 260 -> 4).
    pb.memory[BOG["bl"]] = BL_RIPE - 1
    pb.memory[BOG["bl"] + 1] = BL_RIPE - 1
    for _ in range(400):
        hold_safe(pb)
        pb.tick()
        if pb.memory[BOG["bl"]] == BL_RIPE or pb.memory[BOG["bl"] + 1] == BL_RIPE:
            break
    b = 0 if pb.memory[BOG["bl"]] == BL_RIPE else 1
    assert pb.memory[BOG["bl"] + b] == BL_RIPE, "no bladder ripened on Easy"
    assert pb.memory[BOG["bl_t"] + b] >= 170, (
        f"Easy ripe glow wrapped: {pb.memory[BOG['bl_t'] + b]} ticks")
    def ripe(b):
        def f(pb):
            if pb.memory[BOG["mode"]] != BM["BM_GASP"]:
                freeze(pb, BM["BM_REST"])
                if pb.memory[BOG["bl"] + b]:
                    pb.memory[BOG["bl"] + b] = BL_RIPE
                    pb.memory[BOG["bl_t"] + b] = 200
        return f
    for b in (0, 1):
        settle(pb, 2, ripe(b))
        fire(pb, 20, under_bladder(pb, b), ripe(b))
    assert pb.memory[BOG["mode"]] == BM["BM_GASP"], "no Easy gasp"
    # 255 less the frames since the burst; a wrapped gasp would read <= 104.
    assert pb.memory[BOG["open"]] >= 180, f"Easy gasp wrapped: {pb.memory[BOG['open']]}"
    pb.memory[BOG["open"]] = 1
    settle(pb, 4)
    pb.memory[boss + 14] = easy // 2 - 1
    settle(pb, 60)
    assert pb.memory[BOSS_ACT] == 2, f"no Easy Act III (act {pb.memory[BOSS_ACT]})"
    pools = [(pb.memory[FIRE_DELAY + i], pb.memory[FIRE_TTL + i]) for i in range(8)]
    assert all(t > d for d, t in pools if t), f"an Easy pool dies before it ignites: {pools}"
    assert sum(1 for _, t in pools if t) >= 6, f"Easy flood laid no pools: {pools}"
    pb.stop(save=False)
    print(f"[bogheart] PASS body, wall, armour, valve ({hp0 - hp1} damage), drain heal (capped), "
          f"bladder bursts + gasp, Act II bomb on the hero, acts II-IV (phase HP, flood, raw), "
          f"husk (HUD B box kept), Easy {easy} HP + unwrapped timers")


if __name__ == "__main__":
    main()
