#!/usr/bin/env python3
"""Live-ROM contract: elemental hero magic (2026-11-17 spec).

B tap casts the hero's attack spell, B hold (>= 24 frames) casts the ward,
and A+B in either order stays the special (Oath / Spirit Convergence) and
never casts a spell.
"""

from test_will_max import (ENTITIES, ENTITY_SIZE, PLAYER, addr, boot, put16,
                           MAXWILL_OFFSET, MAXWILL_XP_OFFSET, reset_shot_box)

HEROES = ("Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine")
SPELLS = ("MOONFIRE", "FLAME WARD", "THUNDER", "STONESKIN", "HEX",
          "SHADOW VEIL", "BLIZZARD", "CURE", "BRAMBLE", "THORN MIRROR")
WARD_COST = (2, 2, 2, 5, 2)
HOLD_FRAMES = 24

PL_HP_MAX, PL_HP, PL_MP_MAX, PL_MP = 1, 2, 3, 4
PL_X, PL_Y, PL_FACING, PL_IFRAMES = 9, 11, 13, 15
PL_ITEM, PL_ACTIVE_CHARGE, PL_SHIELD, PL_WILL = 18, 19, 20, 42
PL_ATK, PL_LCK, PL_WAYGEAR, PL_LEVEL = 5, 8, 44, 48
RS_BOSSES, RS_KILLS = 11, 16

LAST = addr("_magic_last_spell")
CASTS = addr("_magic_casts")
WARD_TICKS = addr("_magic_ward_ticks")
TAP_CD = addr("_magic_tap_cd")
WARD_CD = addr("_magic_ward_cd")
CURE_USED = addr("_magic_cure_used")
HOLD = addr("_magic_hold")
LAST_TIER = addr("_magic_last_tier")
CONV_TIER = addr("_magic_conv_tier")
CONV_SHARDS = addr("_magic_conv_shards")
CONV_GIANT = addr("_magic_conv_giant")
AIM = addr("_player_aim_dir")
TRANSFORM = addr("_room_transform_ticks")
PSTATUS_TICKS = addr("_player_status_ticks")
ROOM_SERIAL = addr("_magic_room_serial")
RUN = addr("_run_state")
ENEMY_COUNT = addr("_entity_enemy_count")
ESTATUS = addr("_enemy_status_kind")
PSTATUS = addr("_player_status_kind")
TILEMAP = addr("_room_tilemap")
LARGE = addr("_procgen_current_room_is_large")
WORLD_W, WORLD_H = addr("_room_world_width"), addr("_room_world_height")
CAM_X, CAM_Y = addr("_room_camera_x"), addr("_room_camera_y")

ST_POISON, ST_BURN, ST_SLOW, ST_STOP, ST_CONFUSION, ST_MUTE = 1, 2, 3, 4, 6, 7
ST_HASTE = 12


def get16(pb, at):
    return pb.memory[at] | (pb.memory[at + 1] << 8)


def signed(b):
    return b - 256 if b & 0x80 else b


def slot(i):
    return ENTITIES + i * ENTITY_SIZE


def entity(pb, i, kind, x, y, hp=40, vx=0, vy=0, enemy_id=10):
    e = slot(i)
    for k in range(ENTITY_SIZE):
        pb.memory[e + k] = 0
    pb.memory[e] = kind
    pb.memory[e + 1] = 0x07
    put16(pb, e + 3, x)
    put16(pb, e + 7, y)
    pb.memory[e + 10] = vx & 0xFF
    pb.memory[e + 11] = vy & 0xFF
    pb.memory[e + 14] = hp
    pb.memory[e + 16] = 90
    pb.memory[e + 25] = 0x77
    pb.memory[e + 26] = 1
    if kind == 2:
        pb.memory[e + 17] = enemy_id
        if enemy_id == 10:
            # A Sentry spawned at cooldown 0 fires its 4-way cross at once,
            # and the leftward bullet runs down the cast lane. Whether a
            # 1-HP orb meets that bullet or the body first then hangs on
            # the room-loop phase (#556 moved it a pass). Hold its fire for
            # the length of a spell check.
            pb.memory[e + 18] = 250
        pb.memory[ENEMY_COUNT] = (pb.memory[ENEMY_COUNT] + 1) & 0xFF
    return e


def arena(pb, mp=None):
    """Compact empty floor, hero centred facing right, spells ready."""
    for i in range(32 * ENTITY_SIZE):
        pb.memory[ENTITIES + i] = 0
    for i in range(32):
        pb.memory[ESTATUS + i] = 0
    pb.memory[ENEMY_COUNT] = 0
    pb.memory[LARGE] = 0
    pb.memory[WORLD_W] = 160
    pb.memory[WORLD_H] = 136
    pb.memory[CAM_X] = pb.memory[CAM_Y] = 0
    pb.memory[0xFF43] = pb.memory[0xFF42] = 0
    for i in range(20 * 17):
        pb.memory[TILEMAP + i] = 1
    put16(pb, PLAYER + PL_X, 72)
    put16(pb, PLAYER + PL_Y, 64)
    pb.memory[PLAYER + PL_IFRAMES] = 250
    pb.memory[PLAYER + PL_ACTIVE_CHARGE] = 0
    pb.memory[PLAYER + PL_WILL] = 0
    pb.memory[PLAYER + PL_LEVEL] = 0   # the shipped kit (L1) is the baseline
    pb.memory[PLAYER + PL_HP] = pb.memory[PLAYER + PL_HP_MAX]
    pb.memory[PLAYER + PL_MP] = pb.memory[PLAYER + PL_MP_MAX] if mp is None else mp
    pb.memory[TAP_CD] = pb.memory[WARD_CD] = pb.memory[WARD_TICKS] = 0
    pb.memory[CURE_USED] = 0   # a fresh room for Cure's once-per-room rule
    pb.memory[PSTATUS] = 0
    # entity_init_room bumps this so magic.c drops tracked shots and pending
    # strikes. A bare entity-table wipe leaves Convergence/ward/thunder
    # statics live; those leftovers can eat the Thunder ST_STOP apply.
    pb.memory[ROOM_SERIAL] = (pb.memory[ROOM_SERIAL] + 1) & 0xFF
    # A lagging frame can end mid combat_resolve; the stale stroke box then
    # chips the freshly planted body for 1 and a "spell landed" wait fires
    # before the spell does (Hex read status 0 off that chip).
    reset_shot_box(pb)
    # A distant durable body keeps the room's clear reward (MP refund) away.
    entity(pb, 31, 2, 150, 8, hp=200)
    pb.memory[slot(31) + 1] = 0x03   # off screen: no spell targets it


def tap(pb, aim="right", held=3):
    pb.button_press(aim)
    pb.tick(2)
    pb.button_press("b")
    pb.tick(held)
    pb.button_release("b")
    pb.tick(1)
    pb.button_release(aim)
    pb.tick(3)   # input is sampled a frame late; the cast lands on release


def hold(pb, frames=HOLD_FRAMES + 6):
    pb.button_press("b")
    for _ in range(frames):
        pb.tick()
    charged = pb.memory[HOLD]
    pb.button_release("b")
    pb.tick(4)
    return charged


def chord(pb, b_first):
    first, second = ("b", "a") if b_first else ("a", "b")
    pb.button_press(first)
    pb.tick(2)
    pb.button_press(second)
    pb.tick(5)
    pb.button_release(second)
    pb.tick(2)
    pb.button_release(first)
    pb.tick(8)


def check_inputs(pb, c):
    name = HEROES[c]
    assert pb.memory[PLAYER + PL_ITEM] >= 10, f"{name} hero power not selected"

    # Tap: attack spell, 1 MP.
    arena(pb)
    mp, casts = pb.memory[PLAYER + PL_MP], pb.memory[CASTS]
    tap(pb)
    assert pb.memory[LAST] == c * 2, f"{name} tap cast {pb.memory[LAST]}"
    assert pb.memory[CASTS] == (casts + 1) & 0xFF
    assert pb.memory[PLAYER + PL_MP] == mp - 1, f"{name} tap did not cost 1 MP"
    assert pb.memory[PLAYER + PL_ACTIVE_CHARGE] == 0, "spell locked A+B"

    # Hold: ward, its own cost; the charge tell reached the threshold.
    arena(pb)
    pb.memory[PLAYER + PL_HP] = pb.memory[PLAYER + PL_HP_MAX] - 2   # Cure
    mp, casts = pb.memory[PLAYER + PL_MP], pb.memory[CASTS]
    charged = hold(pb)
    assert charged >= HOLD_FRAMES, f"{name} hold only reached {charged}"
    assert pb.memory[LAST] == c * 2 + 1, f"{name} hold cast {pb.memory[LAST]}"
    assert pb.memory[PLAYER + PL_MP] == mp - WARD_COST[c], f"{name} ward cost"

    # Too little MP: refusal, nothing spent.
    arena(pb, mp=0)
    casts = pb.memory[CASTS]
    tap(pb)
    assert pb.memory[CASTS] == casts and pb.memory[PLAYER + PL_MP] == 0
    arena(pb, mp=1)
    pb.memory[PLAYER + PL_HP] = pb.memory[PLAYER + PL_HP_MAX] - 2
    hold(pb)
    assert pb.memory[CASTS] == casts and pb.memory[PLAYER + PL_MP] == 1, (
        f"{name} ward cast without MP: casts {pb.memory[CASTS]} vs {casts}, "
        f"mp {pb.memory[PLAYER + PL_MP]}")

    # A+B in both orders is the special, never a spell. Below full MP it is
    # the Oath (Shard Wake known from the start), at full MP Convergence.
    for b_first in (True, False):
        arena(pb, mp=pb.memory[PLAYER + PL_MP_MAX] - 1)
        pb.memory[RUN + RS_BOSSES] = 0
        mp, casts = pb.memory[PLAYER + PL_MP], pb.memory[CASTS]
        chord(pb, b_first)
        assert pb.memory[CASTS] == casts, f"{name} A+B cast a spell"
        assert pb.memory[PLAYER + PL_MP] == mp - 1, (
            f"{name} A+B (b_first={b_first}) did not run the Oath")
        assert pb.memory[PLAYER + PL_ACTIVE_CHARGE] > 0
    arena(pb)
    casts = pb.memory[CASTS]
    chord(pb, True)
    assert pb.memory[CASTS] == casts
    assert pb.memory[PLAYER + PL_MP] == 0, f"{name} full-MP A+B not Convergence"


def run_until(pb, frames, cond):
    for _ in range(frames):
        pb.tick()
        if cond():
            return True
    return False


def check_spells(pb, c):
    m = pb.memory
    if c == 0:
        # Moonfire homes onto an off-axis body and burns it.
        arena(pb)
        foe = entity(pb, 0, 2, 124, 30)
        tap(pb)
        turned = run_until(pb, 70, lambda: any(
            m[slot(i)] == 1 and m[slot(i) + 1] & 0x10 and signed(m[slot(i) + 11]) < 0
            for i in range(31)))
        assert turned, "Moonfire did not turn toward the body"
        assert run_until(pb, 70, lambda: m[foe + 14] < 40), "Moonfire missed"
        pb.tick(2)
        assert m[ESTATUS] == ST_BURN, f"Moonfire status {m[ESTATUS]}"
        # Flame Ward erases a hostile shot flying at the hero.
        arena(pb)
        shot = entity(pb, 0, 1, 140, 64, hp=1, vx=-1)
        casts = m[CASTS]
        charged = hold(pb)
        assert m[CASTS] == (casts + 1) & 0xFF, (
            f"Flame Ward not cast: hold {charged} mp {m[PLAYER + PL_MP]} "
            f"last {m[LAST]} cd {m[WARD_CD]}")
        run_until(pb, 90, lambda: not (m[shot + 1] & 1))
        assert not (m[shot + 1] & 1), "Flame Ward did not eat the shot"
    elif c == 1:
        # Thunder: sure strike + stun, then a chain that slows a neighbour.
        arena(pb)
        # tick_live drops room-bound leftovers (Convergence, pending thunder)
        # on a new magic_room_serial before this cast's FX shares the table.
        pb.tick()
        foe = entity(pb, 0, 2, 120, 64)
        near = entity(pb, 1, 2, 136, 80)
        tap(pb)
        assert run_until(pb, 14, lambda: m[foe + 14] < 40), "Thunder missed"
        assert m[ESTATUS] == ST_STOP, f"Thunder status {m[ESTATUS]}"
        assert run_until(pb, 20, lambda: m[near + 14] < 40), "Thunder no chain"
        assert m[ESTATUS + 1] == ST_SLOW
        # Stoneskin raises the shot/body shield.
        arena(pb)
        hold(pb)
        assert m[PLAYER + PL_SHIELD] > 0, "Stoneskin raised no shield"
    elif c == 2:
        # Hex: the struck body is confused, its neighbour takes the burst.
        arena(pb)
        foe = entity(pb, 0, 2, 112, 64)
        tap(pb)
        assert run_until(pb, 50, lambda: m[foe + 14] < 40), "Hex missed"
        pb.tick(2)
        assert m[ESTATUS] == ST_CONFUSION, f"Hex status {m[ESTATUS]}"
        # Shadow Veil hastes the hero.
        arena(pb)
        hold(pb)
        assert m[PSTATUS] == ST_HASTE, f"Veil status {m[PSTATUS]}"
    elif c == 3:
        # Blizzard follows a held D-pad and freezes what it hits.
        arena(pb)
        tap(pb)
        pb.button_press("up")
        steered = run_until(pb, 24, lambda: any(
            m[slot(i)] == 1 and m[slot(i) + 1] & 0x10 and signed(m[slot(i) + 11]) < 0
            for i in range(31)))
        pb.button_release("up")
        assert steered, "Blizzard ignored the D-pad"
        arena(pb)
        foe = entity(pb, 0, 2, 112, 64)
        tap(pb)
        assert run_until(pb, 30, lambda: m[foe + 14] < 40), "Blizzard missed"
        pb.tick(2)
        assert m[ESTATUS] == ST_STOP, f"Blizzard status {m[ESTATUS]}"
        # Cure heals one heart, once per room.
        arena(pb)
        m[PLAYER + PL_HP] = m[PLAYER + PL_HP_MAX] - 3
        hp = m[PLAYER + PL_HP]
        hold(pb)
        assert m[PLAYER + PL_HP] == hp + 2 and m[CURE_USED] == 1, "Cure"
        m[WARD_CD] = 0
        mp = m[PLAYER + PL_MP]
        hold(pb)
        assert m[PLAYER + PL_MP] == mp and m[PLAYER + PL_HP] == hp + 2, (
            "Cure cast twice in one room")
    else:
        # Bramble poisons each body along the line once.
        arena(pb)
        a = entity(pb, 0, 2, 98, 64)
        b = entity(pb, 1, 2, 126, 64)
        tap(pb)
        pb.tick(30)
        for i, e in ((0, a), (1, b)):
            loss = 40 - m[e + 14]
            assert 1 <= loss <= 9, f"Bramble body {i} lost {loss}"
            assert m[ESTATUS + i] == ST_POISON, f"Bramble status {m[ESTATUS + i]}"
        # Thorn Mirror turns a hostile shot into her own.
        arena(pb)
        shot = entity(pb, 0, 1, 96, 64, hp=1, vx=-1)
        hold(pb)
        assert run_until(pb, 40, lambda: m[shot + 1] & 0x10), "no reflection"
        assert signed(m[shot + 10]) > 0


# ---- Will levels (#319) ------------------------------------------------------
# A spell cast at will_b_tier() 0..3 is L1..L4 (2026-11-21 spec section 9.4).
# Every cast spends Will by its tier: 0-1 the partial bar, 2 one banked level,
# 3 (cap-full) two levels.
WAYGEAR_CAP_BITS = {1: 0, 2: 1, 3: 3, 4: 7}
SPENT_LEVELS = (0, 0, 1, 2)


def seed_will(pb, tier, cap=4):
    """Seed the live gauge so will_b_tier() reads `tier` under `cap`."""
    m = pb.memory
    m[PLAYER + PL_WAYGEAR] = (m[PLAYER + PL_WAYGEAR] & 0xF8) | WAYGEAR_CAP_BITS[cap]
    level, charge = ((0, 0), (0, 45), (min(2, cap - 1), 10), (cap, 90))[tier]
    m[PLAYER + PL_LEVEL] = level
    m[PLAYER + PL_WILL] = charge
    m[PLAYER + PL_LCK] = 0   # no crit noise in damage steps
    return level


def tier_arena(pb, tier, hero_x=72, cap=4):
    arena(pb)
    pb.tick()   # drop room-bound leftovers on the new serial
    # arena()'s zero can land between the game's test of a cooldown and its
    # decrement, which wraps it to 255 (a torn poke, #1758). Put it back.
    for _ in range(4):
        if not (pb.memory[TAP_CD] or pb.memory[WARD_CD]):
            break
        pb.memory[TAP_CD] = pb.memory[WARD_CD] = 0
        pb.tick()
    put16(pb, PLAYER + PL_X, hero_x)
    return seed_will(pb, tier, cap)


def check_drain(pb, c, waygear):
    """Taps and wards spend Will by tier; a live ward drains only once."""
    m = pb.memory
    name = HEROES[c]
    for tier in range(4):
        # The arena's pokes can land in the middle of a pass that then writes
        # its own cooldown back, so one refusal says nothing: ask again from a
        # fresh arena. (main refused tier 2 too, three ticks later in boot.)
        for _ in range(3):
            level = tier_arena(pb, tier)
            casts = m[CASTS]
            tap(pb)
            if m[CASTS] != casts:
                break
        assert m[CASTS] == (casts + 1) & 0xFF, f"{name} tier {tier} tap refused"
        assert m[LAST_TIER] == tier, f"{name} tap cast at L{m[LAST_TIER] + 1}, want L{tier + 1}"
        want = max(0, level - SPENT_LEVELS[tier])
        assert m[PLAYER + PL_LEVEL] == want, (
            f"{name} tier {tier} tap left Will level {m[PLAYER + PL_LEVEL]}, want {want}")
        assert m[PLAYER + PL_WILL] <= 6, (
            f"{name} tier {tier} tap kept partial charge {m[PLAYER + PL_WILL]}")
    # Cap 1: a cap-full cast spends the whole (one-level) gauge.
    tier_arena(pb, 3, cap=1)
    tap(pb)
    assert m[LAST_TIER] == 3 and m[PLAYER + PL_LEVEL] == 0, f"{name} cap-1 drain"
    # Ward at cap-full: spend once at cast, never again while it lives.
    tier_arena(pb, 3)
    m[PLAYER + PL_HP] = m[PLAYER + PL_HP_MAX] - 2   # Cure has work to do
    casts = m[CASTS]
    hold(pb)
    assert m[CASTS] == (casts + 1) & 0xFF and m[LAST_TIER] == 3, f"{name} L4 ward"
    assert m[PLAYER + PL_LEVEL] == 2, f"{name} ward left level {m[PLAYER + PL_LEVEL]}"
    pb.tick(40)
    assert m[PLAYER + PL_LEVEL] == 2, f"{name} live ward kept draining Will"
    m[PLAYER + PL_WAYGEAR] = waygear


def check_spell_xp(pb, c):
    """#1684: casting cannot farm mastery. A spell kill still pays one XP."""
    m = pb.memory
    name = HEROES[c]
    level, xp = PLAYER + MAXWILL_OFFSET, PLAYER + MAXWILL_XP_OFFSET
    # boot() normally pins mastery at L4, where even a stray XP award
    # would be invisible. Start one ordinary kill short of the first pip.
    m[level] = 1
    put16(pb, xp, 79)
    for tier in (0, 3):
        for cast in (tap, hold):
            tier_arena(pb, tier)
            m[PLAYER + PL_HP] = m[PLAYER + PL_HP_MAX] - 2  # Cure needs a wound
            casts = m[CASTS]
            cast(pb)
            label = f"{name} {cast.__name__} from tier {tier}"
            assert m[CASTS] == (casts + 1) & 0xFF, f"{label} refused"
            # A hold can charge the first partial bar before the ward fires.
            if tier == 3 or cast is tap:
                assert m[LAST_TIER] == tier, f"{label} cast at tier {m[LAST_TIER]}"
            pb.tick(40)
            assert (m[level], get16(pb, xp)) == (1, 79), f"{label} gave XP"

    tier_arena(pb, 3, hero_x=16)
    foe = entity(pb, 0, 2, 49, 64, hp=1)
    kills, casts = m[RUN + RS_KILLS], m[CASTS]
    tap(pb)
    assert m[CASTS] == (casts + 1) & 0xFF, f"{name} killing tap refused"
    assert run_until(pb, 90, lambda: m[RUN + RS_KILLS] != kills), f"{name} spell missed"
    pb.tick(4)  # a frame can end between recording the kill and paying XP
    assert m[RUN + RS_KILLS] == (kills + 1) & 0xFF, f"{name} expected one kill"
    assert m[foe] != 2 or not (m[foe + 1] & 1), f"{name} sentry survived"
    assert (m[level], get16(pb, xp)) == (2, 0), f"{name} spell kill should give one XP"


def first_loss(pb, e, frames):
    """HP lost on the first frame a body is struck (before any DoT)."""
    m = pb.memory
    if not run_until(pb, frames, lambda: m[e + 14] < 40):
        return 0
    return 40 - m[e + 14]


def wisp_radius(pb):
    m = pb.memory
    hx, hy = get16(pb, PLAYER + PL_X) + 6, get16(pb, PLAYER + PL_Y) + 6
    rs = []
    for i in range(32):
        e = slot(i)
        if m[e] == 4 and m[e + 1] & 1 and m[e + 12] == 170:
            dx = signed16(get16(pb, e + 3)) + 4 - hx
            dy = signed16(get16(pb, e + 7)) + 4 - hy
            rs.append(round((dx * dx + dy * dy) ** 0.5))
    return max(rs) if rs else 0


def signed16(v):
    return v - 65536 if v & 0x8000 else v


TAP_BASE = (4, 5, 3, 3, 3)   # Moonfire, Thunder, Hex, Blizzard, Bramble


def lv_dmg(base, tier):
    """magic.c lv_spell_dmg: the lv_dmg curve (1.00/1.15/1.30/1.45x,
    rounded) with a floor of +1 damage per Will tier (#488)."""
    return base + max(tier, (base * 3 * tier + 10) // 20)


def check_will_damage(pb, c):
    """#319 (Carmelo, Dec 7): every hero's tap spell hits harder with Will.

    One body 30 px out, LCK 0 (no crits); the first-frame HP loss at each
    tier must rise at every tier (#488), and L4 must beat L1 by at least the
    lv_spell_dmg step.
    """
    m = pb.memory
    loss = []
    for tier in range(4):
        tier_arena(pb, tier, hero_x=16)
        foe = entity(pb, 0, 2, 22 + 30 - 3, 64)
        tap(pb)
        loss.append(first_loss(pb, foe, 90))
    name = HEROES[c]
    assert loss[0] > 0, f"{name} tap spell never hit at L1: {loss}"
    # #488: every Will tier adds at least one damage, so the hit must rise
    # at each step, not merely never fall.
    assert all(a < b for a, b in zip(loss, loss[1:])), (
        f"{name} spell damage did not rise at every Will tier: {loss}")
    want = lv_dmg(TAP_BASE[c], 3) - lv_dmg(TAP_BASE[c], 0)
    # Elemental affinity and DEF scale the hit after lv_dmg, so the step on
    # the body is at least the raw spell step, never less.
    assert loss[3] - loss[0] >= want, (
        f"{name} L1->L4 damage {loss[0]}->{loss[3]}, want >= +{want}")
    print(f"[magic] {name} Will scales {SPELLS[c * 2]} damage L1..L4 {loss}")
    return loss


def check_levels(pb, c):
    """Per-hero L1 vs L4 (and L2 where cheap): size, reach and damage."""
    m = pb.memory
    out = []
    if c == 0:
        loss = []
        for tier in (0, 3):
            tier_arena(pb, tier)
            foe = entity(pb, 0, 2, 112, 64)
            tap(pb)
            loss.append(first_loss(pb, foe, 70))
        assert 0 < loss[0] < loss[1], f"Moonfire damage L1 {loss[0]} L4 {loss[1]}"
        out.append(f"Moonfire hit {loss[0]}->{loss[1]}")
        radius = []
        for tier in (0, 3):
            tier_arena(pb, tier)
            hold(pb, HOLD_FRAMES + 2)
            pb.tick(2)
            radius.append(wisp_radius(pb))
        assert 17 <= radius[0] <= 23 and 32 <= radius[1] <= 38, (
            f"Flame Ward orbit L1 {radius[0]} L4 {radius[1]} (want 20 / 35)")
        out.append(f"Flame Ward orbit {radius[0]}->{radius[1]} px")
    elif c == 1:
        # Aim range 104 / 130 / ... : a body 120 px out is out of L1's reach.
        hit = []
        for tier in (0, 1, 3):
            tier_arena(pb, tier, hero_x=16)
            foe = entity(pb, 0, 2, 22 + 120 - 3, 64)
            tap(pb)
            pb.tick(16)
            hit.append(40 - m[foe + 14])
        assert hit[0] == 0 and hit[1] > 0 and hit[2] > hit[1], (
            f"Thunder at 120 px: L1 {hit[0]} L2 {hit[1]} L4 {hit[2]}")
        out.append(f"Thunder @120px {hit[0]}/{hit[1]}/{hit[2]}")
        # Stoneskin pulse 28 -> 49 px and a longer shield.
        res = []
        for tier in (0, 3):
            tier_arena(pb, tier)
            foe = entity(pb, 0, 2, 78 + 40 - 3, 64)
            hold(pb, HOLD_FRAMES + 2)
            res.append((40 - m[foe + 14], m[PLAYER + PL_SHIELD]))
        assert res[0][0] == 0 and res[1][0] > 0, f"Stoneskin pulse @40px {res}"
        assert res[0][1] <= 90 and res[1][1] >= 120, f"Stoneskin shield {res}"
        out.append(f"Stoneskin pulse@40 {res[0][0]}->{res[1][0]} shield "
                   f"{res[0][1]}->{res[1][1]}")
    elif c == 2:
        # Hex travel 64 -> 112 px: a body 95 px out is past L1's burst.
        hit = []
        for tier in (0, 3):
            tier_arena(pb, tier, hero_x=16)
            foe = entity(pb, 0, 2, 22 + 95 - 3, 64)
            tap(pb)
            pb.tick(70)
            hit.append(40 - m[foe + 14])
        assert hit[0] == 0 and hit[1] > 0, f"Hex @95px L1 {hit[0]} L4 {hit[1]}"
        out.append(f"Hex @95px {hit[0]}->{hit[1]}")
        ticks = []
        for tier in (0, 3):
            tier_arena(pb, tier)
            hold(pb, HOLD_FRAMES + 2)
            ticks.append(m[PSTATUS_TICKS])
        assert ticks[1] > ticks[0], f"Veil haste ticks L1 {ticks[0]} L4 {ticks[1]}"
        out.append(f"Veil haste {ticks[0]}->{ticks[1]}")
    elif c == 3:
        # Blizzard pierces twice at L1, three times at L4. The first body
        # takes at most two of them, so L4's third reaches the next body.
        struck = []
        for tier in (0, 3):
            tier_arena(pb, tier, hero_x=16)
            foes = [entity(pb, i, 2, 60 + 20 * i, 64) for i in range(3)]
            tap(pb)
            pb.tick(40)
            struck.append(sum(1 for e in foes if m[e + 14] < 40))
        assert struck[1] > struck[0] >= 1, f"Blizzard bodies struck L1/L4 {struck}"
        out.append(f"Blizzard pierce {struck[0]}->{struck[1]}")
        # One icicle lands at most two hits on one body: L1 keeps its
        # shipped pair, and L4's third pierce never stacks on the same foe.
        hits = []
        for tier in (0, 3):
            tier_arena(pb, tier, hero_x=16)
            foe = entity(pb, 0, 2, 80, 64, hp=40)
            tap(pb)
            pb.tick(40)
            per_hit = lv_dmg(3, tier) + (m[PLAYER + PL_ATK] >> 1)
            hits.append((40 - m[foe + 14], per_hit))
        for loss, per_hit in hits:
            assert per_hit <= loss < 3 * per_hit, f"Blizzard one body {hits}"
        out.append(f"Blizzard one body L1 {hits[0][0]} L4 {hits[1][0]} (max 2 hits)")
        heal = []
        for tier in (0, 3):
            tier_arena(pb, tier)
            m[PLAYER + PL_HP] = m[PLAYER + PL_HP_MAX] - 4
            hp = m[PLAYER + PL_HP]
            hold(pb)
            heal.append(m[PLAYER + PL_HP] - hp)
        assert heal == [2, 3], f"Cure heal L1/L4 {heal}"
        out.append(f"Cure +{heal[0]}->+{heal[1]}")
    else:
        # Bramble reaches 58 px at L1, 128 at L4.
        hit = []
        for tier in (0, 3):
            tier_arena(pb, tier, hero_x=16)
            foe = entity(pb, 0, 2, 22 + 85 - 3, 64)
            tap(pb)
            pb.tick(40)
            hit.append(40 - m[foe + 14])
        assert hit[0] == 0 and hit[1] > 0, f"Bramble @85px L1 {hit[0]} L4 {hit[1]}"
        out.append(f"Bramble @85px {hit[0]}->{hit[1]}")
        # Thorn Mirror radius 14 -> 25: a still shot 20 px out.
        flipped = []
        for tier in (0, 3):
            tier_arena(pb, tier)
            shot = entity(pb, 0, 1, 78 + 20 - 3, 64 + 3, hp=1)
            hold(pb, HOLD_FRAMES + 2)
            flipped.append(1 if m[shot + 1] & 0x10 else 0)
        assert flipped == [0, 1], f"Thorn Mirror @20px L1/L4 {flipped}"
        out.append("Thorn Mirror 14->25 px")
    print(f"[magic] {HEROES[c]} levels: " + ", ".join(out))


# ---- Spirit Convergence takes the hero's B magic (#440) ----------------------
# Direct-hit rider per hero (the B attack spell's condition).
CONV_STATUS = (ST_BURN, ST_STOP, ST_CONFUSION, ST_STOP, ST_POISON)
MAGIC_TILES = range(160, 176)
SKELETON = 3   # a plain body (10, the Sentry, guards against frontal hits)


def converge(pb):
    """Full-MP A+B, B first (A first would also swing the A weapon)."""
    chord(pb, True)


def lane_art(pb):
    """(spell-art lanes, total live player shots) right now."""
    m = pb.memory
    art = total = 0
    for i in range(32):
        e = slot(i)
        if m[e] == 1 and m[e + 1] & 0x11 == 0x11:
            total += 1
            if m[e + 12] in MAGIC_TILES and m[e + 13] & 0x08:
                art += 1
    return art, total


def check_convergence(pb, c):
    m = pb.memory
    name = HEROES[c]
    out = []
    # Lanes wear the spell art in VRAM bank 1; a struck body takes the spell
    # condition; damage and reach grow with the Will level.
    loss, far_hit = [], []
    for tier in (0, 3):
        # Hero near the top-left: the east lane strikes `near`, the south
        # lane must fly 75 px to reach `far` (L1 falls short, L4 lands).
        tier_arena(pb, tier, hero_x=16)
        put16(pb, PLAYER + PL_Y, 24)
        # Corvin's Convergence is a volley along the aim (#214 gap 6): aim
        # it south at `far`, and put `near` on the south-east diagonal
        # where its side lanes fly. The ring and Sauran's cross keep the
        # east `near`.
        near = (entity(pb, 0, 2, 40, 48, enemy_id=SKELETON) if c == 2
                else entity(pb, 0, 2, 40, 24, enemy_id=SKELETON))
        if c == 2:
            m[AIM] = 4
        far = entity(pb, 1, 2, 16, 26 + 75, enemy_id=SKELETON)
        pb.button_press("b")
        pb.tick(2)
        pb.button_press("a")
        pb.tick(3)
        art, total = lane_art(pb)
        assert total >= 4 and art == total, (  # west lanes hit the wall
            f"{name} L{tier + 1} Convergence lanes {art}/{total} wear spell art")
        pb.button_release("a")
        pb.button_release("b")
        assert m[PLAYER + PL_MP] == 0, f"{name} Convergence did not dump MP"
        assert m[CONV_TIER] == tier, f"{name} Convergence tier {m[CONV_TIER]}"
        assert run_until(pb, 20, lambda: m[near + 14] < 40), f"{name} lane missed"
        loss.append(40 - m[near + 14])
        pb.tick(1)
        assert m[ESTATUS] == CONV_STATUS[c], (
            f"{name} L{tier + 1} Convergence status {m[ESTATUS]}, "
            f"want {CONV_STATUS[c]}")
        for _ in range(40):   # a Skeleton walks: hold `far` where it stands
            put16(pb, far + 3, 16)
            put16(pb, far + 7, 26 + 75)
            pb.tick()
        far_hit.append(40 - m[far + 14])
        assert m[PLAYER + PL_LEVEL] == (0, 0, 0, 4)[tier], (
            f"{name} Convergence spent Will")
    assert loss[1] > loss[0] > 0, f"{name} Convergence damage L1/L4 {loss}"
    assert far_hit[0] == 0 and far_hit[1] > 0, (
        f"{name} Convergence @75px L1/L4 {far_hit}")
    out.append(f"hit {loss[0]}->{loss[1]}, reach@75 {far_hit[0]}->{far_hit[1]}")

    if c == 1:
        # One chain hop per cast: a neighbour off every lane, half + SLOW.
        tier_arena(pb, 0)
        a = entity(pb, 0, 2, 100, 64, enemy_id=SKELETON)
        b = entity(pb, 1, 2, 112, 92, enemy_id=SKELETON)
        pb.button_press("b")
        pb.tick(2)
        pb.button_press("a")
        for f in range(14):   # hold `b` off every lane
            if f == 5:
                pb.button_release("a")
                pb.button_release("b")
            put16(pb, b + 3, 112)
            put16(pb, b + 7, 92)
            pb.tick()
        assert m[a + 14] < 40, "Sauran lane missed"
        assert m[b + 14] < 40, f"Sauran chain missed: b hp {m[b + 14]}"
        assert m[ESTATUS + 1] == ST_SLOW, f"chain status {m[ESTATUS + 1]}"
        out.append(f"chain {40 - m[b + 14]} + SLOW")
    elif c == 3:
        shards = []
        for tier in (0, 3):
            tier_arena(pb, tier)
            converge(pb)
            pb.tick(40)
            shards.append(m[CONV_SHARDS])
        assert shards == [2, 8], f"Picsean shatter L1/L4 {shards} (want 2 / 8)"
        out.append(f"shards {shards[0]}->{shards[1]}")
        # A burst that touches a Colossus stops shattering (chord cap).
        tier_arena(pb, 3)
        giant = entity(pb, 0, 2, 96, 60, hp=200, enemy_id=1)
        m[giant + 17 + 3] = 1          # giant flag: the chord-capped body
        converge(pb)
        pb.tick(40)
        assert m[CONV_GIANT] >= 1 and m[CONV_SHARDS] == 0, (
            f"Colossus burst: giant hits {m[CONV_GIANT]}, shards {m[CONV_SHARDS]}")
        out.append("no shards on a Colossus")
    elif c in (0, 4):
        motes = []
        for tier in (0, 3):
            tier_arena(pb, tier)
            pb.button_press("b")
            pb.tick(2)
            pb.button_press("a")
            seen = peak = 0
            for _ in range(20):
                pb.tick()
                live = sum(1 for i in range(32)
                           if m[slot(i)] == 4 and m[slot(i) + 1] & 1
                           and m[slot(i) + 12] in (161, 171))
                seen = max(seen, 1 if live else seen)
                peak = max(peak, live)
            pb.button_release("a")
            pb.button_release("b")
            pb.tick(10)
            motes.append(peak)
        assert 1 <= motes[0] <= motes[1] <= 5, f"{name} lane motes L1/L4 {motes}"
        out.append(f"trail motes {motes[0]}->{motes[1]}")
    # End the 18 s ascended pose so later checks see the ordinary kit.
    m[TRANSFORM] = 1
    pb.tick(10)
    print(f"[magic] {name} Convergence: " + ", ".join(out))


def player_projectiles(pb):
    return sum(1 for i in range(32)
               if pb.memory[slot(i)] == 1 and pb.memory[slot(i) + 1] & 0x11 == 0x11)


def check_wolfkin_claw(pb):
    """Wolfkin's A is the Claw Sword (#197): a contact blade, never a shot.

    A with the d-pad held is the stab (9 dmg, 32 px past the body edge,
    narrow boxes that grow out from the hand); at full hearts it also throws
    a beam, so this check starts below full. The detailed blade contract
    (spin on 8 sides, 48 px spin limit, stab reach/damage) lives in
    test_wolfkin_longsword.py; here we only pin that the blade stays a
    melee art. The hero walks forward while right is held, so the
    untouched body sits well past stab reach plus that walk.
    """
    m = pb.memory
    arena(pb)
    m[PLAYER + 8] = 0                       # no LCK crit noise
    m[PLAYER + PL_HP] = m[PLAYER + PL_HP_MAX] - 2   # no full-hearts beam
    near = entity(pb, 0, 2, 92, 64, enemy_id=3)   # light Skeleton, ~6 px out
    far = entity(pb, 1, 2, 152, 64)         # 80 px: past stab reach + walk
    hero_x = get16(pb, PLAYER + PL_X)
    reach, life, pushed = 0, 0, 0
    last_x = get16(pb, near + 3)
    hold = addr("_room_continue_hold")
    pb.button_press("right")
    pb.button_press("a")
    for f in range(30):
        pb.memory[hold] = 200     # enemy AI holds still (#472); combat still knocks
        if f == 5:
            pb.button_release("a")
            pb.button_release("right")
        pb.tick()
        live = [slot(i) for i in range(31)
                if m[slot(i)] == 1 and m[slot(i) + 1] & 0x11 == 0x11]
        if live:
            life += 1
        for e in live:
            reach = max(reach, get16(pb, e + 3) + (m[e + 25] >> 4) - hero_x)
        x = get16(pb, near + 3)
        pushed = max(pushed, x - last_x)
        last_x = x
    loss = 40 - m[near + 14]
    assert loss >= 5, f"claw dealt {loss}"
    assert m[far + 14] == 40, "claw blade reached a body 80 px away"
    # 32 px past the body edge, plus the 8 px body and the walk.
    assert reach <= 56, f"claw hitbox reached {reach} px: a ranged shot"
    assert 0 < life <= 21, f"claw lived {life} frames"
    # #447: parented blade segments have vx = vy = 0, so a hit used to
    # knock 0 px. It now pushes the body 3 px away from the hero (east,
    # along the stab). Enemy AI is held, so the jump is the push alone.
    assert pushed >= 3, f"claw knocked the light Skeleton back {pushed} px"
    print(f"[magic] Wolfkin claw: {loss} dmg, reach {reach} px, {life} f, "
          f"knockback {pushed} px")

def main():
    import sys
    if "--will-only" in sys.argv:
        for c in range(len(HEROES)):
            pb = boot(c)
            check_will_damage(pb, c)
            pb.stop(save=False)
        print("[magic] PASS Will scales tap-spell damage for all five heroes")
        return
    for c, name in enumerate(HEROES):
        pb = boot(c)
        check_inputs(pb, c)
        check_spells(pb, c)
        waygear = pb.memory[PLAYER + PL_WAYGEAR]
        check_drain(pb, c, waygear)
        check_levels(pb, c)
        check_will_damage(pb, c)
        pb.memory[PLAYER + PL_WAYGEAR] = waygear
        check_convergence(pb, c)
        pb.memory[PLAYER + PL_WAYGEAR] = waygear
        if c == 0:
            check_wolfkin_claw(pb)
        check_spell_xp(pb, c)
        pb.stop(save=False)
        print(f"[magic] {name}: {SPELLS[c * 2]} / {SPELLS[c * 2 + 1]} / A+B ok")
    print("[magic] PASS tap spell, hold ward and A+B for all five heroes")


if __name__ == "__main__":
    main()
