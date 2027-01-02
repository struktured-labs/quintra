#!/usr/bin/env python3
"""#1657: Harkstone's weak point can be found and punished, and a hit that
lands never reads like one its armour turned. Live ROM, Normal stage 1.

Carmelo, playtesting beta125: "I can't land a hit on the first colossus
where is this alleged weak point" and "its really hard to tell if the hit
lands we need to make it painfully obvious whether its ineffective or not";
then, as Sauran: walking right up to the stone cost nothing.

  1. Cadence: of six landings in a row, the stone opens on every
     HK_BREATH_EVERY-th (4; was 7, then 3), and a quiet opening landing opens for
     HK_QUIET_TICKS (110; was 50) and holds the stone HK_BREATH_HOLD longer.
  2. The opening is loud: the weak point's ping (sfx_play(SFX_WEAK)) on the
     landing that opens; the glow burns while open and pulses in the
     last HK_CLOSE_WARN ticks.
  3. Armour vs hit, shot for shot at the same spot: on the shut stone a
     shot plays the ricochet (sfx_play_armour), costs no HP, sets no hurt
     flash and leaves the boss bar still; on the open core it plays the
     impact (sfx_play_boss_hit), costs HP, flashes the stone and jolts the
     bar (boss_bar_y).
  4. All four faces of the closed stone cost half a heart on the first
     unguarded touch. Open armour and a two-pixel gap are safe. The narrow
     exit below the last well permits passing sideways.
  5. Pressed to each face with the core open, a Wolfkin stab and a Corvin
     shot fired into the stone both land.

Faces: well 2 sits against the room's right wall, and well 1 near the top
wall. Well 1 gives the left, right and bottom faces, well 0 the top.

enter_boss(keep_open=True) only hands back the live arena; the tests never
use quintra_harkstone.keep_open, which rewrites hk_window every tick.

usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
       uv run --with pyboy python scripts/test_harkstone_feedback.py
"""
import re
from pathlib import Path

from boss_touch_table import touch_cost
from test_boss_identity import EN, PL, addr, enter_boss, put16
from quintra_harkstone import _header_int, breathe_next, guard_next

ROOT = Path(__file__).resolve().parent.parent
BREATH_EVERY = _header_int("HK_BREATH_EVERY")
QUIET = _header_int("HK_QUIET_TICKS")
PUNISH = _header_int("HK_PUNISH_TICKS")
HOLD = _header_int("HK_BREATH_HOLD")
CLOSE_WARN = _header_int("HK_CLOSE_WARN")
HK = int(re.search(r"#define HK_W\s+(\d+)",
                   (ROOT / "src/render/harkstone_gen.h").read_text()).group(1))
SIDE = HK * 8                               # the stone is 6x6 tiles: 48 px
WELL_TX = [int(v) for v in re.search(
    r"#define HK_WELL_TX\s+\{([^}]*)\}",
    (ROOT / "src/game/harkstone.h").read_text()).group(1).split(",")]
WELL_TY = [int(v) for v in re.search(
    r"#define HK_WELL_TY\s+\{([^}]*)\}",
    (ROOT / "src/game/harkstone.h").read_text()).group(1).split(",")]
SFX_WEAK = [m.group(1) for m in re.finditer(
    r"^\s*(SFX_\w+)", (ROOT / "src/audio/sfx.h").read_text(), re.M)].index("SFX_WEAK")
HK_WINDOW, HK_WELL, HK_NOISE = addr("_hk_window"), addr("_hk_well"), addr("_hk_noise")
BAR_OAM = addr("_boss_bar_oam")
BAR_Y = addr("_boss_bar_y")
BAR_Y0 = 18                                 # BOSS_BAR_OAM_Y
GLOW = addr("_palette_bg_shadow") + (6 * 4 + 1) * 2    # BG 6, colour 1
BODY = GLOW - 8                             # BG 5, colour 1
LIT = 0x17DF                                # harkstone.c: the open visor
HP, IFRAMES = PL + 2, PL + 15
NR43 = 0xFF22
RICOCHET, IMPACT = 0x19, 0x63               # sfx_impact.c's NR43 values


def hooks(pb):
    """Count sfx_play(SFX_WEAK), sfx_play_armour and sfx_play_boss_hit."""
    seen = {"weak": 0, "armour": 0, "hit": 0}

    def on_play(_):
        if pb.register_file.A == SFX_WEAK:
            seen["weak"] += 1

    def bump(key):
        def f(_):
            seen[key] += 1
        return f
    a = addr("_sfx_play")
    pb.hook_register(a >> 16, a & 0xFFFF, on_play, None)
    for name, key in (("_sfx_play_armour", "armour"), ("_sfx_play_boss_hit", "hit")):
        a = addr(name)
        pb.hook_register(a >> 16, a & 0xFFFF, bump(key), None)
    return seen


def hold_safe(pb):
    pb.memory[IFRAMES] = 255
    pb.memory[HP] = max(pb.memory[HP], 10)
    pb.memory[HK_NOISE] = 0                 # quiet: the long window


def clear_hostile_shots(pb):
    for i in range(32):
        e = EN + i * 28
        if pb.memory[e] == 1 and not pb.memory[e + 1] & 0x10:
            pb.memory[e] = pb.memory[e + 1] = 0


def park(pb):
    put16(pb, PL + 9, 8)
    put16(pb, PL + 11, 112)


def wait_landing(pb, boss, limit=260):
    start = pb.memory[boss + 15]
    for f in range(limit):
        hold_safe(pb)
        clear_hostile_shots(pb)
        park(pb)
        pb.tick()
        if pb.memory[boss + 15] != start:
            for _ in range(2):              # the landing's tick opens it
                hold_safe(pb)
                park(pb)
                pb.tick()
            return f + 3
    raise AssertionError("the stone never landed")


def cadence():
    # #1657's bar: the stone opens on one landing in 2-3, for 1.5-2 s.
    assert BREATH_EVERY in (2, 3, 4), f"HK_BREATH_EVERY {BREATH_EVERY}: want 2-4"
    assert 90 <= PUNISH <= 120 and 90 <= QUIET <= 120, (
        f"windows {PUNISH}/{QUIET} ticks: want 1.5-2 s")
    pb, boss = enter_boss(0, keep_open=True)
    seen = hooks(pb)
    try:
        wait_landing(pb, boss)
        opened, gaps = [], []
        for _ in range(2 * BREATH_EVERY):
            weak0 = seen["weak"]
            gaps.append(wait_landing(pb, boss))
            opened.append(pb.memory[HK_WINDOW])
            # The far well can be off camera. Check the actual health bar
            # cells on both guard and breath landings with the hero at left.
            prop = 0x0D if opened[-1] else 0x0C
            base = pb.memory[BAR_OAM]
            assert base <= 36
            attrs = [pb.memory[0xFE03 + 4 * (base + i)] for i in range(4)]
            assert attrs == [prop] * 4, (opened[-1], attrs)
            assert (seen["weak"] > weak0) == bool(pb.memory[HK_WINDOW]), (
                "the opening ping does not follow the window", opened)
        n_open = sum(1 for w in opened if w)
        assert n_open == 2, f"{n_open} of {len(opened)} landings opened: {opened}"
        k = next(i for i, w in enumerate(opened) if w)
        assert opened[k + BREATH_EVERY] if k + BREATH_EVERY < len(opened) else True, opened
        assert max(opened) >= QUIET - 3, f"a quiet window opened {max(opened)}, want {QUIET}"
        # The landing after an opening one comes HOLD ticks late.
        assert gaps[k + 1] >= 96 + HOLD - 3, f"gaps {gaps}, opened {opened}"
        # The glow burns while open and blinks in the last ticks.
        breathe_next(pb)
        while not pb.memory[HK_WINDOW]:
            hold_safe(pb)
            park(pb)
            pb.tick()
        early, late = [], []
        while pb.memory[HK_WINDOW]:
            hold_safe(pb)
            park(pb)
            pb.tick()
            w = pb.memory[HK_WINDOW]         # the palette shows this tick's
            if not w:
                break
            glow = pb.memory[GLOW] | pb.memory[GLOW + 1] << 8
            if pb.memory[boss + 24]:
                continue                    # a flash (the crack tell) owns it
            body = pb.memory[BODY] | pb.memory[BODY + 1] << 8
            if w < CLOSE_WARN or len(early) >= 16:
                assert (body, glow) in ((0x069F, LIT), (0x37BF, 0x7FFF)), (
                    "vulnerable armour lost its gold cue", w, hex(body), hex(glow))
            (late if w < CLOSE_WARN else early).append(glow == LIT)
        # The landing's white flash comes first; then the glow burns steady.
        # (it may hand over with a flicker in the first ticks).
        assert any(early[:16]), "the open glow never lit in the first 16 ticks"
        assert all(early[16:]), (
            f"the open glow went out before the closing blink: {early}")
        assert any(late) and not all(late), f"no closing blink: {late}"
        return n_open, max(opened)
    finally:
        pb.stop(save=False)


def stone_box(pb):
    w = pb.memory[HK_WELL]
    return WELL_TX[w] * 8, WELL_TY[w] * 8, SIDE


# The well, the hero's start (offsets from the stone's box) and the pad that
# walks them in; then where the stone's tiles stop them (measured).
FACES = (("left", 1, (-30, 16), "right", ("x", -14)),
         ("right", 1, (SIDE + 16, 16), "left", ("x", SIDE - 2)),
         ("bottom", 1, (16, SIDE + 16), "up", ("y", SIDE - 8)),
         ("top", 0, (16, -30), "down", ("y", -16)))


def hero_xy(pb):
    return (pb.memory[PL + 9] | pb.memory[PL + 10] << 8,
            pb.memory[PL + 11] | pb.memory[PL + 12] << 8)


def goto_well(pb, boss, want):
    for _ in range(8):
        if pb.memory[HK_WELL] == want:
            return
        wait_landing(pb, boss)
    raise AssertionError(f"the stone never stood at well {want}")


def walk_in(pb, boss, face, open_, back=0):
    """Walk the hero into a face; back > 0 stops them that many px short.
    The stone stays put (motion timer held), shut or open as asked."""
    name, _, (dx, dy), pad, (axis, stop) = face
    bx, by, _ = stone_box(pb)
    put16(pb, PL + 9, bx + dx)
    put16(pb, PL + 11, by + dy)
    pb.button_press(pad)
    for _ in range(40):
        pb.memory[IFRAMES] = 255
        pb.memory[HP] = 10
        pb.memory[HK_WINDOW] = 60 if open_ else 0
        pb.memory[HK_NOISE] = 0
        pb.memory[boss + 10] = 90
        pb.memory[boss + 18] = 150
        clear_hostile_shots(pb)
        pb.tick()
    pb.button_release(pad)
    for _ in range(2):                      # the release lands a tick late
        pb.memory[HK_WINDOW] = 60 if open_ else 0
        pb.memory[boss + 10] = 90
        pb.memory[IFRAMES] = 255
        pb.tick()
    x, y = hero_xy(pb)
    want = (bx if axis == "x" else by) + stop
    got = x if axis == "x" else y
    assert got == want, f"{name}: the stone stopped the hero at {got}, want {want}"
    if back:
        sign = -1 if (dx < 0 or dy < 0) else 1
        if axis == "x":
            put16(pb, PL + 9, x + sign * back)
        else:
            put16(pb, PL + 11, y + sign * back)


def plant_shot(pb, x, y, damage=3):
    """A plain hero shot at (x, y), flying up into the stone."""
    for slot in range(31, -1, -1):
        e = EN + slot * 28
        if pb.memory[e] == 0:
            break
    for k in range(28):
        pb.memory[e + k] = 0
    put16(pb, e + 3, x)
    put16(pb, e + 7, y)
    pb.memory[e + 10] = 0
    pb.memory[e + 11] = 0xFE                # vy -2
    pb.memory[e + 14] = 1
    pb.memory[e + 16] = 30
    pb.memory[e + 25] = 0x44
    pb.memory[e + 26] = damage
    pb.memory[e + 1] = 0x17                 # active, alive, on screen, player
    pb.memory[e] = 1
    return e


def armour_vs_hit():
    pb, boss = enter_boss(0, keep_open=True)
    seen = hooks(pb)
    try:
        wait_landing(pb, boss)

        def one(open_):
            guard = guard_next if not open_ else breathe_next
            for _ in range(400):
                hold_safe(pb)
                guard(pb)
                park(pb)
                pb.tick()
                if bool(pb.memory[HK_WINDOW]) == open_ and pb.memory[boss + 10] > 40:
                    break
            # The old Crystal volley's tell (enemy_ai.c, ai_data[7] = 8 at
            # volley timer 8) flashes the stone too: hold the volley off so
            # only a hit can set the flash byte.
            for _ in range(20):             # the bar settles, the flash ends
                hold_safe(pb)
                park(pb)
                pb.memory[boss + 18] = 150
                if open_:
                    pb.memory[HK_WINDOW] = 60
                pb.tick()
            bx, by, side = stone_box(pb)
            hp0, a0, h0 = pb.memory[boss + 14], seen["armour"], seen["hit"]
            flash = jolt = 0
            noise = set()
            plant_shot(pb, bx + side // 2, by + side - 4)
            for _ in range(12):
                hold_safe(pb)
                park(pb)
                pb.memory[boss + 18] = 150
                if open_:
                    pb.memory[HK_WINDOW] = 60
                pb.tick()
                flash = max(flash, pb.memory[boss + 24])
                jolt = max(jolt, pb.memory[BAR_Y] - BAR_Y0)
                noise.add(pb.memory[NR43])
            return (hp0 - pb.memory[boss + 14], seen["armour"] - a0,
                    seen["hit"] - h0, flash, jolt, noise)

        shut = one(False)
        opened = one(True)
        assert shut[0] == 0, f"a shot on the shut stone cost {shut[0]} HP"
        assert shut[1] >= 1 and shut[2] == 0, f"shut stone: armour {shut[1]}, hit {shut[2]}"
        assert shut[3] == 0, f"the shut stone flashed ({shut[3]})"
        assert shut[4] == 0, "the boss bar jolted on a clank"
        assert opened[0] > 0, "a shot on the open core cost nothing"
        assert opened[2] >= 1 and opened[1] == 0, (
            f"open core: hit {opened[2]}, armour {opened[1]}")
        assert opened[3] > 0, "the open core did not flash on a hit"
        assert opened[4] > 0, "the boss bar did not jolt on a hit"
        # The two reach the APU: the noise channel holds the ricochet's
        # 7-bit rattle on a clank and the impact's low crunch on a hit.
        assert RICOCHET in shut[5] and IMPACT not in shut[5], (
            f"shut stone NR43 {sorted(map(hex, shut[5]))}")
        assert IMPACT in opened[5], f"open core NR43 {sorted(map(hex, opened[5]))}"
        return shut, opened
    finally:
        pb.stop(save=False)


SYS_TIME = addr("_sys_time")
COST = touch_cost(0)                         # #1828


def touched(pb, boss, open_):
    """Hold still 6 ticks with the hero's i-frames off: 1 if anything set
    them (the stone's contact; hostile shots are cleared), and the HP lost."""
    pb.memory[HP] = 10
    hp0 = pb.memory[HP]
    if not open_:                      # shut long ago: past its free ticks (#1828)
        put16(pb, addr("_boss_open_at"), (pb.memory[SYS_TIME] | pb.memory[SYS_TIME + 1] << 8) - 200 & 0xFFFF)
    pb.memory[IFRAMES] = 0
    hit = 0
    for _ in range(6):
        pb.memory[HK_WINDOW] = 60 if open_ else 0
        pb.memory[boss + 10] = 90
        pb.memory[boss + 18] = 150
        clear_hostile_shots(pb)
        pb.tick()
        hit |= pb.memory[IFRAMES] > 0
    return hit, hp0 - pb.memory[HP]


def contact():
    pb, boss = enter_boss(0, keep_open=True)
    try:
        carry = addr("_colossus_soak_carry")
        for face in FACES:
            goto_well(pb, boss, face[1])
            walk_in(pb, boss, face, open_=False)
            pb.memory[carry] = 0
            shut = touched(pb, boss, False)
            assert pb.memory[carry] == 0, "body contact changed projectile damage carry"
            walk_in(pb, boss, face, open_=True)
            opened = touched(pb, boss, True)
            walk_in(pb, boss, face, open_=False, back=2)
            short = touched(pb, boss, False)
            assert shut == (1, COST), f"{face[0]}: expected {COST} half-hearts and recovery, got {shut}"
            assert opened == (0, 0), f"{face[0]}: hit during the melee window"
            assert short == (0, 0), f"{face[0]}: hit from two pixels away"
        goto_well(pb, boss, 1)
        walk_in(pb, boss, FACES[0], open_=False)
        pb.memory[PL] = 1  # Sauran
        shield = PL + 20
        pb.memory[shield] = 24
        assert touched(pb, boss, False) == (0, 0), "guarded contact damaged Sauran"
        pb.memory[shield] = 0
        assert touched(pb, boss, False) == (1, COST), "unguarded Sauran took no damage"
        goto_well(pb, boss, 2)
        bx, by, side = stone_box(pb)
        put16(pb, PL + 9, bx + 16)
        put16(pb, PL + 11, by + side - 8)
        assert touched(pb, boss, False) == (0, 0), "no escape under well 2"
        pb.button_press("up")
        assert touched(pb, boss, False) == (1, COST), "walking into well 2 from below"
        pb.button_release("up")
    finally:
        pb.stop(save=False)


def pressed_melee(cls):
    pb, boss = enter_boss(0, keep_open=True)
    try:
        pb.memory[PL] = cls
        landed = {}
        for face in FACES:
            goto_well(pb, boss, face[1])
            walk_in(pb, boss, face, open_=True)
            hp0 = pb.memory[boss + 14]
            for f in range(40):
                pb.memory[HK_WINDOW] = 60
                pb.memory[IFRAMES] = 255
                pb.memory[HP] = 10
                pb.memory[boss + 10] = 90
                pb.memory[boss + 18] = 150
                pb.memory[PL + 42] = 0              # no Will move
                clear_hostile_shots(pb)
                if f % 8 == 0:
                    pb.button_press("a")
                elif f % 8 == 3:
                    pb.button_release("a")
                pb.tick()
            pb.button_release("a")
            landed[face[0]] = hp0 - pb.memory[boss + 14]
            pb.memory[boss + 14] = hp0
        missed = [k for k, v in landed.items() if v <= 0]
        assert not missed, f"class {cls} pressed to the open stone missed on {missed}: {landed}"
        return landed
    finally:
        pb.stop(save=False)


def react_after_cue(easy):
    """Give the player half a second to react, then walk in and use A.

    Start 26 px from the left movement stop. Leave the opening timer and
    the boss motion alone. Clear bullets to isolate the approach.
    """
    pb, boss = enter_boss(0, keep_open=True, easy=easy)
    try:
        hp = pb.memory[boss + 14]
        share = int(re.search(r"#define HK_EASY_HP_PCT (\d+)u",
                              (ROOT / "src/game/harkstone.h").read_text()).group(1))
        assert hp == (190 * share // 100 if easy else 190), f"unexpected starting HP {hp}"
        for _ in range(10):
            wait_landing(pb, boss)
            if pb.memory[HK_WINDOW] and pb.memory[HK_WELL] != 0:
                break
        else:
            raise AssertionError("no accessible opening")
        bx, by, _ = stone_box(pb)
        put16(pb, PL + 9, bx - 40)
        put16(pb, PL + 11, by + 16)
        pb.memory[IFRAMES] = 0
        pb.memory[HP] = 10
        for frame in range(pb.memory[HK_WINDOW]):
            clear_hostile_shots(pb)
            if frame == 30:
                pb.button_press("right")
            if frame >= 46 and frame % 8 == 6:
                pb.button_press("a")
            if frame >= 49 and frame % 8 == 1:
                pb.button_release("a")
            pb.tick()
            if pb.memory[boss + 14] < hp:
                assert frame >= 46 and pb.memory[HK_WINDOW] > 0
                return
        raise AssertionError(f"missed the opening after a 30-frame reaction (easy={easy})")
    finally:
        pb.stop(save=False)


def main():
    n_open, window = cadence()
    shut, opened = armour_vs_hit()
    contact()
    react_after_cue(False)
    react_after_cue(True)
    wolf = pressed_melee(0)
    corv = pressed_melee(2)
    print(f"[harkstone-feedback] PASS {n_open} of {2 * BREATH_EVERY} landings open "
          f"(one in {BREATH_EVERY}), window {window} ticks, ping on opening, closing "
          f"blink; shut: clank, 0 HP, no flash, bar still; open: impact, "
          f"{opened[0]} HP, flash {opened[3]}, bar jolt {opened[4]} px; contact "
          f"on all shut faces costs {COST} HP, safe while open or 2 px off; "
          f"pressed hits Wolfkin {wolf}, Corvin {corv}")


if __name__ == "__main__":
    main()
