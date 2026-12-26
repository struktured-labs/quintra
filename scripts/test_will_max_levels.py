#!/usr/bin/env python3
"""Max-Will levels for Picsean's Tide Vortex, Corvin's Murderstorm Eclipse,
Vespine's Royal Stinger, Wolfkin's Sword Dive and Whirlwind, and Sauran's
Thunderline.

Spec: docs/superpowers/specs/2026-11-21-max-will-levels.md (§3.3-§3.8, §4).

Checks on the live ROM:
- a new run starts at L1 with 0 XP;
- an L1 vortex is the small art: at most 48 px, 24 ticks, at most 4 cels,
  no shot wash, a far body untouched, and a 180-frame recast lock;
- L1 damage is about 30% of L4's on the same body;
- a cap-level cast pays +2 XP and a kill +1, and 80 XP crosses to L2 with
  the leftover kept;
- at L4 XP stays 0;
- Corvin (#1681): L1 two and L2 four feathers fanned ahead, no veil, Effigy
  or eclipse; L3 adds the veil, a 24-tick Effigy, the snap and a 14 px
  eclipse; L4 is the full 48-tick art with a 26 px eclipse, the Mark
  extension and the corona in OAM 24..31;
- Vespine (#1680) grows from a short dart (L1) to a lodged stinger (L2), the
  Venom Sac (L3) and Brood Rupture's four droplet pops (L4);
- Wolfkin's Sword Dive flies 32 / 48 / 68 / 104 px; L1 is one claw lane
  behind a frontal guard, L2 adds the full fan, wave and i-frames, L3 the
  small shear, L4 the 32 px shear with hit-stop and six lingering scars;
- his Whirlwind's hold cap is 120 / 240 / 360 / 480 ticks, and a level
  gained by the cast (or mid-spin) never changes the art or lock in flight;
- Sauran (#1679) grows from a short fault (L1) to the full spear (L2), the
  shot-blocking pylons and slam (L3) and the lateral Aftershock (L4);
- every hero's first Will pip charges faster at L1 (spend 16 vs 40);
- Continue keeps the level and XP, an older 49-byte player save resumes
  at L1 / 0, and an out-of-range level is clamped to L4.
"""
import io

from pyboy import PyBoy

from quintra_vignettes import reach_title
from test_will_max import (
    MAXWILL_OFFSET, MAXWILL_XP_OFFSET, ROM, SCREEN, press, put16,
)
from test_picsean_tide_vortex import (
    COUNT, PLAYER, RADIUS, TICKS, WILL_OFFSET, LEVEL_OFFSET, addr, arm,
    OAM, boot, check, fire_max, make_crawler, make_shot,
)

import test_will_max_v2 as fx
import test_wolfkin_max_dive_spin as wolf
from test_sauran_aftershock import pin, press_max_held, run_art_by_pass
from test_will_max import clear_arena, player_shots

LEVEL = PLAYER + MAXWILL_OFFSET
XP = PLAYER + MAXWILL_XP_OFFSET
FRAME = addr("_loop_frame_counter")
READY_AT = addr("_picsean_vortex_ready_at")
FRACTION = addr("_will_charge_fraction")
SUSPEND_BANK = 0
HDR_SIZE = 5
SRAM_BANKS = 4


def get16(pb, address):
    return pb.memory[address] | (pb.memory[address + 1] << 8)


def set_level(pb, level, xp=0):
    pb.memory[LEVEL] = level
    put16(pb, XP, xp)


def arm_cels(pb):
    """Arm cels drawn in the vortex OAM window (tiles 200-202). The eye
    tile (203) also marks hit impacts, so it is not an arm cel."""
    return [k for k in range(24, 36)
            if pb.memory[OAM + k * 4] and 200 <= pb.memory[OAM + k * 4 + 2] <= 202]


def run_vortex(pb):
    """Tick until the vortex ends; return (max radius, max cels, ticks)."""
    max_r, max_cels, ticks = 0, 0, 0
    for _ in range(200):
        if not pb.memory[TICKS]:
            break
        max_r = max(max_r, pb.memory[RADIUS])
        max_cels = max(max_cels, len(arm_cels(pb)))
        pb.tick()
        ticks += 1
    return max_r, max_cels, ticks


def near_damage(level):
    """HP a near body loses to one vortex at the given level."""
    pb = boot(3, maxwill=level)
    try:
        arm(pb)
        body = make_crawler(pb, 10, 76, 44)
        pb.memory[COUNT] = 1
        hp0 = pb.memory[body + 14]
        fire_max(pb)
        run_vortex(pb)
        return hp0 - pb.memory[body + 14]
    finally:
        pb.stop(save=False)


def new_run():
    pb = boot(3, maxwill=None)
    try:
        check("new run starts at L1 with 0 XP",
              pb.memory[LEVEL] == 1 and get16(pb, XP) == 0,
              f"level={pb.memory[LEVEL]} xp={get16(pb, XP)}")
    finally:
        pb.stop(save=False)


def l1_vortex():
    pb = boot(3, maxwill=1)
    try:
        arm(pb)
        set_level(pb, 1, 77)
        near = make_crawler(pb, 10, 76, 44)
        far = make_crawler(pb, 11, 140, 116)
        weak = make_crawler(pb, 12, 60, 64, hp=1)
        # fire_max aims east. Only the normal shot can reach this target
        # beyond the L1 radius. Keep vortex-only targets out of its lane.
        lane = make_crawler(pb, 13, 144, 64)
        lane_hp = pb.memory[lane + 14]
        shot = make_shot(pb, 22, 100, 70)
        pb.memory[COUNT] = 4
        far_hp, near_hp = pb.memory[far + 14], pb.memory[near + 14]
        fire_max(pb)
        lock = (get16(pb, READY_AT) - get16(pb, FRAME)) & 0xFFFF
        start_ticks = pb.memory[TICKS]
        max_r, max_cels, _ = run_vortex(pb)
        check("L1 lives 24 ticks", 20 <= start_ticks <= 24,
              f"ticks={start_ticks}")
        check("L1 reach is capped at 48 px", 0 < max_r <= 48, f"r={max_r}")
        check("L1 draws at most 4 cels", 0 < max_cels <= 4,
              f"cels={max_cels}")
        check("L1 recast lock is ~180 frames", 160 <= lock <= 180,
              f"lock={lock}")
        check("L1 hits a near body", pb.memory[near + 14] < near_hp)
        check("L1 leaves a far corner body alone",
              pb.memory[far + 14] == far_hp)
        check("L1 does not wash hostile shots",
              pb.memory[shot] == 1 and pb.memory[shot + 1] & 0x01)
        pb.tick(20)
        check("L1 aimed shot reaches beyond the vortex",
              pb.memory[lane + 14] < lane_hp and pb.memory[far + 14] == far_hp)
        # 77 + 2 (cap-level cast) + 1 (the weak body's kill) = 80 -> L2.
        check("cast +2 and kill +1 cross 80 XP to L2 with 0 left",
              not pb.memory[weak + 1] & 0x02
              and pb.memory[LEVEL] == 2 and get16(pb, XP) == 0,
              f"level={pb.memory[LEVEL]} xp={get16(pb, XP)}")
    finally:
        pb.stop(save=False)


def damage_ratio():
    l1, l4 = near_damage(1), near_damage(4)
    check("L1 damage is about 30% of L4",
          l4 > 0 and 0.18 <= l1 / l4 <= 0.45, f"l1={l1} l4={l4}")


def l4_caps_xp():
    pb = boot(3, maxwill=4)
    try:
        arm(pb)
        make_crawler(pb, 10, 96, 64, hp=1)
        pb.memory[COUNT] = 1
        fire_max(pb)
        run_vortex(pb)
        check("L4 earns no further XP",
              pb.memory[LEVEL] == 4 and get16(pb, XP) == 0,
              f"level={pb.memory[LEVEL]} xp={get16(pb, XP)}")
    finally:
        pb.stop(save=False)


def charge_gain(class_id, level, frames=40):
    pb = boot(class_id, maxwill=level)
    try:
        arm(pb)
        pb.memory[COUNT] = 0
        pb.memory[PLAYER + WILL_OFFSET] = 0
        pb.memory[PLAYER + LEVEL_OFFSET] = 0
        pb.memory[FRACTION] = 0
        # The pokes above can race a write the frame still owes (PyBoy stops
        # mid-frame): on one build the first frame after them banked 16 extra
        # charge at L1 (64 vs 48-49 from any later start). Measure the gain
        # from a fresh read one frame on instead of from the poked zero.
        pb.tick(1)
        start = pb.memory[PLAYER + WILL_OFFSET]
        pb.tick(frames)
        return pb.memory[PLAYER + WILL_OFFSET] - start
    finally:
        pb.stop(save=False)


CORONA_TILES = (201, 202)


def lit(pb, lo, hi):
    return [k for k in range(lo, hi) if pb.memory[OAM + k * 4]]


def eaten(pb, shot):
    return not (pb.memory[shot] == 1 and pb.memory[shot + 1] & 1)


def corvin_cast(level, bodies, dirs=("right",), hero=(32, 72), xp=0,
                sample=None, mark=False):
    """One MAX at the level; bodies are (dx, dy) from the hero's centre.
    Returns (HP lost per body, last art tick, recast lock)."""
    pb = boot(2, maxwill=level)
    try:
        clear_arena(pb)
        put16(pb, PLAYER + 9, hero[0])
        put16(pb, PLAYER + 11, hero[1])
        cx, cy = hero[0] + 8, hero[1] + 8
        # A crawler's centre is 3 px in from its corner.
        at = [(cx + dx - 3, cy + dy - 3) for dx, dy in bodies]
        slots = [fx.crawler(pb, 10 + i, x, y) for i, (x, y) in enumerate(at)]
        fx.arm(pb)
        set_level(pb, level, xp)
        if mark:
            pb.memory[fx.MARK_SLOT], pb.memory[fx.MARK_TICKS] = 10, 120
        assert press_max_held(pb, *dirs), f"Corvin L{level} MAX did not fire"
        lock = (get16(pb, READY_AT) - get16(pb, FRAME)) & 0xFFFF

        def each():
            for e, (x, y) in zip(slots, at):
                pin(pb, e, x, y)
            if sample and pb.memory[fx.LIVE]:
                sample(pb, pb.memory[fx.TICK], slots, cx, cy)
        run_art_by_pass(pb, each)
        assert not pb.memory[fx.LIVE], f"Corvin L{level} art never ended"
        check(f"Corvin L{level} leaves no cel behind",
              not lit(pb, 32, 36) and not [
                  k for k in range(24, 32) if pb.memory[OAM + k * 4]
                  and pb.memory[OAM + k * 4 + 2] in CORONA_TILES])
        return ([200 - pb.memory[e + 14] for e in slots], pb.memory[fx.TICK],
                lock, pb.memory[LEVEL], get16(pb, XP), pb.memory[fx.MARK_TICKS])
    finally:
        pb.stop(save=False)


def corvin_levels():
    # lane: straight ahead. reach: 62 px, inside both fans' 60 + 12 px (L1
    # flew 40 until #1736, short of a Colossus from range). edge: 20 px
    # below the lane body, between L3's 14 px eclipse and L4's 26 px one.
    base = None
    for level, life in enumerate((20, 28, 40, 48), 1):
        # The eclipse's tick; the HP just before it splits the two beats.
        snap = {3: 34, 4: 40}.get(level)
        seen = {"wash": set(), "feathers": 0, "corona": 0, "pre": None,
                "shot": None, "late": None}

        def sample(pb, t, slots, cx, cy):
            seen["wash"].add(fx.floor_colour(pb))
            if t < 20:
                seen["feathers"] = max(seen["feathers"], len(lit(pb, 32, 36)))
            corona = [k for k in lit(pb, 24, 32)
                      if pb.memory[OAM + k * 4 + 2] in CORONA_TILES]
            if snap is None or t > snap:
                seen["corona"] = max(seen["corona"], len(corona))
            if t == snap:
                seen["pre"] = [200 - pb.memory[e + 14] for e in slots]
            # Beside the Effigy, clear of the hero's own body.
            if t >= 2 and seen["shot"] is None:
                seen["shot"] = fx.hostile_shot(pb, 20, cx - 27, cy - 3)
            elif t == 8:
                seen["ate"] = eaten(pb, seen["shot"])
            if t == 26 and level >= 3 and seen["late"] is None:
                pb.memory[seen["shot"] + 1] = 0
                seen["late"] = fx.hostile_shot(pb, 21, cx - 27, cy - 3)
            elif t == 30 and level >= 3:
                seen["ate_late"] = eaten(pb, seen["late"])

        bodies = [(32, 0)] + ([(62, 0)] if level < 3 else [(32, 20)])
        (lane, other), ticks, lock, lv, xp, _ = corvin_cast(
            level, bodies, xp=78 if level == 1 else 0, sample=sample)
        if level == 1:
            base = lane - 1
            check("Corvin's cap cast pays 2 XP, and the art stays L1",
                  lv == 2 and xp == 0, f"level={lv} xp={xp}")
        check(f"Corvin L{level} lasts {life} ticks", ticks == life,
              f"ticks={ticks}")
        want = 120 + 60 * level
        check(f"Corvin L{level} recast lock is {want}",
              want - 20 <= lock <= want, f"lock={lock}")
        check(f"Corvin L{level} flies {2 if level == 1 else 4} feathers",
              seen["feathers"] == (2 if level == 1 else 4),
              f"cels={seen['feathers']}")
        check(f"Corvin L{level} Effigy", seen["ate"] == (level >= 3))
        check(f"Corvin L{level} room dim", (len(seen["wash"]) > 1) == (level >= 3),
              f"floor colours {len(seen['wash'])}")
        check(f"Corvin L{level} corona", seen["corona"] == (8 if level == 4 else 0),
              f"cells={seen['corona']}")
        if level < 3:
            check(f"Corvin L{level} feather damage", lane == base + level,
                  f"lane={lane} base={base}")
            check(f"Corvin L{level} reach", other == lane,
                  f"far={other}")
        else:
            pre, eclipse = seen["pre"][0], lane - seen["pre"][0]
            check(f"Corvin L{level} feather + eclipse damage",
                  pre == base + 3 and eclipse == base + (4 if level == 3 else 7),
                  f"feather={pre} eclipse={eclipse} base={base}")
            check(f"Corvin L{level} eclipse edge at 20 px",
                  other - seen["pre"][1] == (eclipse if level == 4 else 0),
                  f"edge={other - seen['pre'][1]}")
            check(f"Corvin L{level} Effigy past f24",
                  seen["ate_late"] == (level == 4))
    # The Mark runs down one a tick; the eclipse pays 45 back.
    marked = [corvin_cast(n, [(32, 0)], mark=True)[5] for n in (3, 4)]
    check("only L4's eclipse extends the Mark", marked[0] <= 80 and marked[1] >= 100,
          f"L3={marked[0]} L4={marked[1]}")
    # The L1 and L2 fan follows the aim: a body 28 px ahead takes one feather
    # in every direction, and one the same distance behind takes none.
    for dirs, dx, dy in ((("right",), 1, 0), (("left",), -1, 0), (("up",), 0, -1),
                         (("down",), 0, 1), (("right", "down"), 1, 1),
                         (("right", "up"), 1, -1), (("left", "down"), -1, 1),
                         (("left", "up"), -1, -1)):
        r = 20 if dx and dy else 28
        for level in (1, 2):
            (hit, back), *_ = corvin_cast(
                level, [(dx * r, dy * r), (-dx * r, -dy * r)], dirs, (72, 64))
            check(f"Corvin L{level} fans {'+'.join(dirs)}",
                  hit == base + level and back == 0, f"ahead={hit} behind={back}")


# Vespine's cast centre in the flat 160x136 court, and the crawler fixture's
# body point: a 0x77 hitbox puts it (+3, +3) from the entity's x, y.
VX, VY = 48, 72
BODY = 3
POISON = 1
STATUS_KIND = addr("_enemy_status_kind")


def vespine_cast(level, bodies, on_pass=None, xp=0, shots=()):
    """One right-facing MAX at `level`. bodies are body points relative to
    the cast centre, held still for the whole art. Returns a dict with each
    body's HP loss by tick, the poisoned slots, and the art's telemetry."""
    pb = boot(4, maxwill=level)
    try:
        clear_arena(pb)
        put16(pb, PLAYER + 9, VX - 8)
        put16(pb, PLAYER + 11, VY - 8)
        spots = [(VX + dx - BODY, VY + dy - BODY) for dx, dy in bodies]
        ents = [fx.crawler(pb, i, x, y) for i, (x, y) in enumerate(spots, 10)]
        fx.arm(pb)
        set_level(pb, level, xp)
        assert press_max_held(pb, "right"), f"Vespine L{level} did not fire"
        lock = (get16(pb, READY_AT) - get16(pb, FRAME)) & 0xFFFF
        planted = [fx.hostile_shot(pb, 24 + i, VX + dx - 3, VY + dy - 3)
                   for i, (dx, dy) in enumerate(shots)]
        hits = [[] for _ in ents]
        last = [200] * len(ents)
        out = {"poison": set(), "cels": {}, "carrier": set()}

        def sample():
            t = pb.memory[fx.TICK]
            for i, (e, (x, y)) in enumerate(zip(ents, spots)):
                hp = pb.memory[e + 14]
                if hp != last[i]:
                    # room_tick entry: this pass still has to run tick t, so
                    # the loss belongs to the tick before it.
                    hits[i].append((t - 1, last[i] - hp))
                    last[i] = hp
                if pb.memory[STATUS_KIND + 10 + i] == POISON:
                    out["poison"].add(i)
                    # Poison's own damage would blur the art's hits.
                    pb.memory[STATUS_KIND + 10 + i] = 0
                pin(pb, e, x, y)
            if pb.memory[fx.LIVE]:
                for c in fx.carriers(pb):
                    out["carrier"].add(t)
                out["cels"][t] = sum(bool(pb.memory[OAM + k * 4])
                                     for k in range(32, 36))
            if on_pass:
                on_pass(pb, t)

        run_art_by_pass(pb, sample)
        assert not pb.memory[fx.LIVE], f"Vespine L{level} never ended"
        sample()
        out.update(hits=hits, lock=lock, life=pb.memory[fx.TICK],
                   level=pb.memory[LEVEL], xp=get16(pb, XP),
                   eaten=[not (pb.memory[s] == 1 and pb.memory[s + 1] & 1
                               and not pb.memory[s + 1] & 0x10)
                          for s in planted],
                   leaked=len(fx.carriers(pb)))
        return out
    finally:
        pb.stop(save=False)


def loss(hits, lo=0, hi=99):
    return sum(d for t, d in hits if lo <= t <= hi)


def vespine_levels():
    # In the short dart's reach; beside it (the pincers' 14px nip only, with
    # room for the pixel a crawler can step between pins); at the
    # far end of the full flight; on a droplet; and past the whole ring.
    near, nip = (26, 0), (26, 11)
    far = (60, 0)
    first = []
    for level, life in enumerate((18, 28, 54, 54), 1):
        # A cast pays its XP after the art latches: 78 + 2 crosses to L2 at
        # L1, and the art and the lock must still be L1's.
        got = vespine_cast(level, [near, nip], xp=78 if level == 1 else 0,
                           shots=[(18, -8)])
        check(f"Vespine L{level} lasts {life} ticks", got["life"] == life,
              f"ticks={got['life']}")
        want = 120 + 60 * level
        check(f"Vespine L{level} recast lock is ~{want} frames",
              want - 20 <= got["lock"] <= want, f"lock={got['lock']}")
        stinger = loss(got["hits"][0], hi=12)
        first.append(stinger)
        check(f"Vespine L{level} stinger poisons", 0 in got["poison"])
        check(f"Vespine L{level} pincers {'nip' if level >= 3 else 'absent'}",
              bool(loss(got["hits"][1], hi=12)) == (level >= 3),
              str(got["hits"][1]))
        check(f"Vespine L{level} front guard", got["eaten"] == [level >= 3])
        burst = loss(got["hits"][0], 40, 48)
        check(f"Vespine L{level} sac {'bursts' if level >= 3 else 'absent'}",
              burst == (stinger if level >= 3 else 0),
              f"stinger={stinger} burst={burst}")
        check(f"Vespine L{level} leaks no carrier", not got["leaked"])
        # Empty when an L1 stinger is spent before the first sampled tick.
        lodged = max(got["carrier"], default=0)
        check(f"Vespine L{level} {'lodges' if level > 1 else 'never lodges'}",
              lodged >= life - 2 if level > 1 else lodged <= 6,
              f"carrier last seen at tick {lodged}")
        if level == 1:
            check("Vespine cap cast pays 2 XP",
                  (got["level"], got["xp"]) == (2, 0),
                  f"level={got['level']} xp={got['xp']}")
        reach = vespine_cast(level, [far])
        check(f"Vespine L{level} dart reach", bool(
            loss(reach["hits"][0], hi=12)) == (level > 1),
            str(reach["hits"][0]))
    base = first[0] - 1
    check("Vespine stinger bonuses +1/+2/+4/+4",
          first == [base + n for n in (1, 2, 4, 4)], str(first))
    return base


def brood_rupture(base):
    # A miss plants the sac 56px ahead (8 + eight 6px steps).
    sx = 56
    ne, sw, se, nw = (sx + 24, -24), (sx - 24, 24), (sx + 24, 24), (sx - 24, -24)
    # Outside the 28px burst (vdist) but inside a 16px pop.
    drops = [ne, sw, se, nw]
    outside = (sx, 44)
    seen = {}

    def swarm(pb, t):
        # A live Swarm run nearly dry just before the droplets land.
        if t == 49 and "set" not in seen:
            pb.memory[fx.SWARM] = seen["set"] = 20
        elif t == 53:
            seen["after"] = pb.memory[fx.SWARM]

    for level in (3, 4):
        seen.clear()
        got = vespine_cast(level, drops + [outside], on_pass=swarm,
                           shots=[(sx + 24, -30)])
        pops = [loss(h, 49, 53) for h in got["hits"]]
        if level == 3:
            check("L3 droplets are visual only", pops == [0] * 5
                  and not got["poison"], f"{pops} {got['poison']}")
            check("L3 does not refresh the Swarm at the droplets",
                  seen["after"] < 20, str(seen))
            continue
        check("a missed L4 sac still pops all four droplets for MAX+1",
              pops[:4] == [base + 1] * 4, f"{pops} {got['hits']}")
        ticks = [[t for t, d in h if t >= 49] for h in got["hits"][:4]]
        check("the pops stagger NE/SW then NW/SE",
              ticks == [[50], [50], [51], [51]], str(ticks))
        check("every popped body is poisoned",
              got["poison"] == {0, 1, 2, 3}, str(got["poison"]))
        check("a body past the ring is safe", pops[4] == 0)
        check("the pops wash no shot", got["eaten"] == [False])
        check("a pop refreshes a live Swarm", 85 <= seen["after"] <= 97,
              str(seen))
        check("the droplets hold at the pops on the 32..35 tail",
              got["cels"].get(52) == 4, str(got["cels"]))
    # A body between two droplets of different ticks is popped once, and no
    # Swarm is started where none was live.
    got = vespine_cast(4, [(sx + 32, 0)],
                       on_pass=lambda pb, t: seen.__setitem__(
                           "idle", pb.memory[fx.SWARM]))
    late = [d for t, d in got["hits"][0] if t >= 49]
    check("a body between two droplets is popped at most once",
          len(late) <= 1, str(got["hits"]))
    check("the pops do not start a Swarm", seen["idle"] == 0)
    # Lodged in a body: that body takes the stinger and the burst, no pop.
    got = vespine_cast(4, [(40, 0), (64, 24)])
    check("a lodged sac rings its host with pops",
          loss(got["hits"][0], 49) == 0
          and loss(got["hits"][1], 49, 53) == base + 1, str(got["hits"]))



DIVE_REACH = (32, 48, 68, 104)
ART_TICKS = (16, 24)                 # L1 and L2 end with the flight
SHEAR_NEAR, SHEAR_FAR = 12, 28       # px off the turn point: L3 / L4 only
ART_T = addr("_will_maxfx_t")
HITSTOP = addr("_g_hitstop")
SCAR_TILE, ART_OAM = 200, 32


def scars(pb):
    """Lingering lane scars as drawn, by place: claw cels below the art's own
    cells, once the Will wave (same tile numbers, gone by f14) is over."""
    if not pb.memory[wolf.LIVE] or pb.memory[ART_T] < 18:
        return set()
    return {(pb.memory[OAM + k * 4], pb.memory[OAM + k * 4 + 1])
            for k in range(4, ART_OAM)
            if 0 < pb.memory[OAM + k * 4] < 160
            and pb.memory[OAM + k * 4 + 2] == SCAR_TILE}


def lock_left(pb):
    return (get16(pb, READY_AT) - get16(pb, FRAME)) & 0xFFFF


def wolfkin_dive(level, reach):
    """One dive along a clear lane, with two bodies beside its turn point."""
    pb = boot(0, maxwill=level)
    try:
        wolf.arm(pb)
        set_level(pb, level, 78 if level == 1 else 0)
        pin = wolf.PX + 8 + reach + 20       # wolfkin_max.c dive_turn
        pin = min(pin, 160 - 12)
        cy = wolf.PY + 8
        near = wolf.crawler(pb, 10, pin - 3, cy + SHEAR_NEAR - 3)
        far = wolf.crawler(pb, 11, pin - 3, cy - SHEAR_FAR - 3)
        wolf.cast(pb, "right")
        pb.button_release("a")
        x0, _ = wolf.cast_origin(pb, (wolf.PX, wolf.PY))
        fan, lock = len(wolf.spikes(pb)), lock_left(pb)
        lanes = len([s for s in player_shots(pb)
                     if s not in wolf.blade(pb)])
        after_cast = pb.memory[LEVEL], get16(pb, XP)
        seen_iframes, dx, most_scars, stop, late = 0, 0, 0, 0, set()
        blinks = 0            # frames with no scar between the first and last
        gap = 0
        for _ in range(300):
            if not pb.memory[wolf.MODE] and not pb.memory[wolf.LIVE]:
                break
            dx = max(dx, wolf.pos(pb)[0] - x0)
            if pb.memory[wolf.MODE]:
                seen_iframes = max(seen_iframes, pb.memory[wolf.IFRAMES])
            drawn = scars(pb)
            n = len(drawn)
            if n:
                blinks, gap = blinks + (gap if most_scars else 0), 0
            else:
                gap += 1
            most_scars = max(most_scars, n)
            # The line cap takes turns with the sixth to third scar, so each is
            # looked for by its place, not all six in one frame.
            if pb.memory[ART_T] >= 40:
                late |= drawn
            stop = max(stop, pb.memory[HITSTOP])
            pb.tick()
        art_t = pb.memory[ART_T]
        hits = 200 - pb.memory[near + 14], 200 - pb.memory[far + 14]
        print(f"      L{level}: dx={dx} lanes={lanes} fan={fan} lock={lock} "
              f"iframes={seen_iframes} shear={hits} scars={most_scars}"
              f" late={len(late)} hitstop={stop} art={art_t}")
        # A step is 4 px, so the turn lands on the reach exactly.
        check(f"Wolfkin L{level} dive reaches {reach} px", dx == reach,
              f"dx={dx}")
        check(f"Wolfkin L{level} lands on the origin",
              wolf.pos(pb)[0] == x0 and not pb.memory[wolf.MODE])
        check(f"Wolfkin L{level} i-frames", bool(seen_iframes) == (level > 1),
              f"iframes={seen_iframes}")
        check(f"Wolfkin L{level} lanes", lanes == (1 if level == 1 else 6),
              f"lanes={lanes}")
        want = 120 + 60 * level
        check(f"Wolfkin L{level} recast lock", want - 20 <= lock <= want,
              f"lock={lock}")
        check(f"Wolfkin L{level} shear reach",
              (hits[0] > 0, hits[1] > 0) == (level >= 3, level == 4),
              f"hits={hits}")
        check(f"Wolfkin L{level} lingering scars",
              most_scars == (6 if level == 4 else 0), f"{most_scars}")
        if level <= 2:
            check(f"Wolfkin L{level} art lasts {ART_TICKS[level - 1]} ticks",
                  art_t == ART_TICKS[level - 1], f"t={art_t}")
        if level == 4:
            check("Wolfkin L4 scars all linger to f40 or later",
                  len(late) == 6, f"{sorted(late)}")
            check("Wolfkin L4 scars never blink out once drawn", blinks == 0,
                  f"{blinks} empty frames")
            check("Wolfkin L4 shear stops the world 3 ticks on connect",
                  stop >= 2, f"hitstop={stop}")
        if level == 1:
            check("Wolfkin's cast pays 2 XP and only the next dive grows",
                  after_cast == (2, 0), f"{after_cast}")
        return hits[0]
    finally:
        pb.stop(save=False)


def fly(pb, on_tick=None):
    """Run the live dive and its art out. Returns (max |dx|, max |dy|,
    most scars drawn, max hit-stop, the art's tick at the landing)."""
    ox, oy = get16(pb, wolf.ORIGIN_X), get16(pb, wolf.ORIGIN_Y)
    dx = dy = most = stop = 0
    landed_t = None
    for _ in range(300):
        flying = pb.memory[wolf.MODE]
        if not flying and landed_t is None:
            landed_t = pb.memory[ART_T]
        if not flying and not pb.memory[wolf.LIVE]:
            break
        if on_tick:
            on_tick()
        x, y = wolf.pos(pb)
        dx, dy = max(dx, abs(x - ox)), max(dy, abs(y - oy))
        most, stop = max(most, len(scars(pb))), max(stop, pb.memory[HITSTOP])
        pb.tick()
    return dx, dy, most, stop, landed_t


def wolfkin_diagonal():
    for level, reach in enumerate((24, 36, 51, 72), 1):
        pb = boot(0, maxwill=level)
        try:
            wolf.arm(pb, x=40, y=24)
            pb.button_press("down")
            wolf.cast(pb, "right")
            pb.button_release("down")
            pb.button_release("a")
            dx, dy, most, stop, _ = fly(pb)
            check(f"Wolfkin L{level} diagonal dive reaches {reach} px an axis",
                  (dx, dy) == (reach, reach), f"dx={dx} dy={dy}")
            check(f"Wolfkin L{level} diagonal: no hit-stop on empty air",
                  stop == 0, f"hitstop={stop}")
            if level == 4:
                check("Wolfkin L4 diagonal draws its six scars", most == 6,
                      f"scars={most}")
        finally:
            pb.stop(save=False)


def wolfkin_wall():
    """A wall 40 px ahead turns L2-L4 early: the wake ends with the flight,
    and L4's scars still linger to f42."""
    for level in (2, 3, 4):
        pb = boot(0, maxwill=level)
        try:
            wolf.arm(pb)
            for row in range(17):
                pb.memory[wolf.TILEMAP + row * 20 + 9] = wolf.WALL_TILE
            wolf.cast(pb, "right")
            pb.button_release("a")
            dx, _, most, _, landed_t = fly(pb)
            end = pb.memory[ART_T]
            check(f"Wolfkin L{level} wall turn", 0 < dx < 48, f"dx={dx}")
            if level == 2:
                check("Wolfkin L2 wake ends with a cut-short flight",
                      end <= landed_t + 1 and end < 24,
                      f"landed at {landed_t}, art ended at {end}")
            else:
                check(f"Wolfkin L{level} wall art end",
                      end == (42 if level == 4 else 32), f"t={end}")
            check(f"Wolfkin L{level} wall scars",
                  most == (6 if level == 4 else 0), f"scars={most}")
        finally:
            pb.stop(save=False)


def wolfkin_no_connect():
    """A shear that reaches a body but cannot hurt it (no free slot for the
    carrier here; a shut Colossus takes the same early return) does not stop
    the world."""
    pb = boot(0, maxwill=4)
    try:
        wolf.arm(pb)
        near = wolf.crawler(pb, 10, 148 - 3, wolf.PY + 8 + SHEAR_NEAR - 3)
        wolf.cast(pb, "right")
        pb.button_release("a")

        def fill():
            if not 26 <= pb.memory[ART_T] <= 34:
                return
            for k in range(32):
                e = wolf.ENTITIES + k * wolf.ENTITY_SIZE
                if not pb.memory[e + 1] & 1:
                    for i in range(wolf.ENTITY_SIZE):
                        pb.memory[e + i] = 0
                    pb.memory[e], pb.memory[e + 1] = 4, 0x01   # inert FX
                    pb.memory[e + 16] = 40
        _, _, most, stop, _ = fly(pb, fill)
        check("Wolfkin L4 shear with no carrier does no damage",
              pb.memory[near + 14] == 200, f"hp={pb.memory[near + 14]}")
        check("Wolfkin L4 shear that does not connect has no hit-stop",
              stop == 0, f"hitstop={stop}")
    finally:
        pb.stop(save=False)


def wolfkin_lane_damage(level):
    """HP a body in the lane loses to the whole dive."""
    pb = boot(0, maxwill=level)
    try:
        wolf.arm(pb)
        body = wolf.crawler(pb, 10, wolf.PX + 30, wolf.PY + 4)
        wolf.cast(pb, "right")
        pb.button_release("a")
        for _ in range(300):
            if not pb.memory[wolf.MODE] and not pb.memory[wolf.LIVE]:
                break
            pb.tick()
        return 200 - pb.memory[body + 14]
    finally:
        pb.stop(save=False)


def wolfkin_guard():
    """L1 has a frontal guard, not i-frames: only a shot from behind lands."""
    for level, side, hurt in ((1, 1, False), (1, -1, True), (2, -1, False)):
        pb = boot(0, maxwill=level)
        try:
            wolf.arm(pb)
            hp0 = pb.memory[wolf.HP]
            wolf.cast(pb, "right")
            pb.button_release("a")
            hit = False
            for _ in range(120):
                if not pb.memory[wolf.MODE]:
                    break                    # landed: both legs covered
                x, y = wolf.pos(pb)
                wolf.hostile_shot(pb, 14, x + 5 + 6 * side, y + 9)
                pb.tick()
                # The landing tick ends the guard and the i-frames.
                hit = hit or (pb.memory[wolf.HP] < hp0
                              and pb.memory[wolf.MODE] != 0)
            check(f"Wolfkin L{level}: a shot from {'ahead' if side > 0 else 'behind'}"
                  f" {'lands' if hurt else 'does nothing'}", hit == hurt)
        finally:
            pb.stop(save=False)


def wolfkin_spin(level):
    pb = boot(0, maxwill=level)
    try:
        wolf.arm(pb, x=72)
        set_level(pb, level)
        wolf.cast(pb, None)
        cap = get16(pb, wolf.SPIN_TICKS)
        check(f"Wolfkin L{level} whirlwind cap", 0 <= 120 * level - cap <= 6,
              f"cap={cap}")
        if level < 4:
            check(f"Wolfkin L{level} whirlwind pays 2 XP", get16(pb, XP) == 2)
            pb.memory[LEVEL] = level + 1    # a kill mid-spin levels him up
        put16(pb, wolf.SPIN_TICKS, 4)
        for _ in range(60):
            pb.tick()
            if not pb.memory[wolf.MODE]:
                break
        lock, want = lock_left(pb), 120 + 60 * level
        check(f"Wolfkin L{level} whirlwind locks for the level cast",
              pb.memory[wolf.SLOW] == 1 and want - 6 <= lock <= want,
              f"lock={lock}")
        pb.button_release("a")
    finally:
        pb.stop(save=False)


def wolfkin_levels():
    shear = [wolfkin_dive(lv, r) for lv, r in enumerate(DIVE_REACH, 1)]
    check("Wolfkin L4 shears harder than L3", shear[3] > shear[2], str(shear))
    dmg = [wolfkin_lane_damage(lv) for lv in (1, 2, 3, 4)]
    # Beat one (lanes and wave) is whole from L2, so only the blade and the
    # shear grow after it: about 22 / 76 / 88 / 100% of L4 on this body.
    share = [d / dmg[3] for d in dmg]
    check("Wolfkin dive damage climbs with every level, L1 clearly modest",
          dmg == sorted(set(dmg)) and 0.15 <= share[0] <= 0.35, f"{dmg}")
    print(f"      lane damage {dmg}")
    wolfkin_diagonal()
    wolfkin_wall()
    wolfkin_no_connect()
    wolfkin_guard()
    for level in (1, 2, 3, 4):
        wolfkin_spin(level)


def sauran_levels():
    spear = []
    for level, life in enumerate((18, 28, 52, 64), 1):
        pb = boot(1, maxwill=level)
        try:
            clear_arena(pb)
            put16(pb, PLAYER + 9, 32)
            cx, cy = 40, 80
            points = [(cx + 32, cy), (cx + 84, cy), (cx + 32, cy - 40)]
            bodies = [fx.crawler(pb, i, x, y) for i, (x, y) in enumerate(points, 10)]
            fx.arm(pb)
            if level == 1:
                set_level(pb, 1, 78)  # Cast XP must only upgrade the next art.
            assert press_max_held(pb, "right")
            lock = (get16(pb, READY_AT) - get16(pb, FRAME)) & 0xFFFF
            expected = 120 + 60 * level
            check(f"Sauran L{level} recast", expected - 20 <= lock <= expected,
                  f"lock={lock}")
            shot = fx.hostile_shot(pb, 20, cx + 21, cy + 7)
            hit = late_shot = None

            def sample():
                nonlocal hit, late_shot
                for body, (x, y) in zip(bodies, points):
                    pin(pb, body, x, y)
                t = pb.memory[fx.TICK]
                if t == 15:
                    hit = 200 - pb.memory[bodies[0] + 14]
                if level == 4 and t == 50:
                    # Pylon B still guards its spot during the lateral wall.
                    late_shot = fx.hostile_shot(pb, 21, cx + 37, cy - 13)

            run_art_by_pass(pb, sample)
            lane, far, flank = [200 - pb.memory[e + 14] for e in bodies]
            assert hit is not None, "missed the post-spear sample"
            spear.append(hit)
            eaten = not (pb.memory[shot] == 1 and pb.memory[shot + 1] & 1)
            check(f"Sauran L{level} lasts {life} ticks",
                  not pb.memory[fx.LIVE] and pb.memory[fx.TICK] == life)
            check(f"Sauran L{level} pylon gate", eaten == (level >= 3))
            if level == 4:
                check("L4 pylon B still blocks shots after the slam",
                      late_shot is not None and not pb.memory[late_shot + 1] & 1)
            check(f"Sauran L{level} spear reach",
                  hit > 0 and far == (hit if level > 1 else 0),
                  f"near={hit} far={far}")
            check(f"Sauran L{level} slam and aftershock",
                  lane == (2 * hit - 2 if level >= 3 else hit)
                  and flank == (hit - 3 if level == 4 else 0),
                  f"spear={hit} lane={lane} flank={flank}")
            if level == 1:
                check("Sauran cap cast pays 2 XP", pb.memory[LEVEL] == 2 and get16(pb, XP) == 0)
        finally:
            pb.stop(save=False)
    base = spear[0] - 1
    check("Sauran spear bonuses +1/+2/+4/+4",
          spear == [base + n for n in (1, 2, 4, 4)], str(spear))


def charge_clock():
    c1, c4 = charge_gain(2, 1), charge_gain(2, 4)
    check("Corvin L1 charges ~2.5x faster than L4",
          c4 > 0 and 2.0 <= c1 / c4 <= 3.0, f"l1={c1} l4={c4}")
    l1, l4 = charge_gain(3, 1), charge_gain(3, 4)
    check("Picsean L1 charges ~2.5x faster than L4",
          l4 > 0 and 2.0 <= l1 / l4 <= 3.0, f"l1={l1} l4={l4}")
    v1, v4 = charge_gain(4, 1), charge_gain(4, 4)
    check("Vespine L1 charges ~2.5x faster than L4",
          v4 > 0 and 2.0 <= v1 / v4 <= 3.0, f"l1={v1} l4={v4}")
    w1, w4 = charge_gain(0, 1), charge_gain(0, 4)
    check("Wolfkin L1 charges ~2.5x faster than L4",
          w4 > 0 and 2.0 <= w1 / w4 <= 3.0, f"l1={w1} l4={w4}")
    s1, s4 = charge_gain(1, 1), charge_gain(1, 4)
    check("Sauran L1 charges ~2.5x faster than L4",
          s4 > 0 and 2.0 <= s1 / s4 <= 3.0, f"l1={s1} l4={s4}")


def dump_sram(pb):
    return b"".join(bytes(pb.memory[bank, 0xA000 + i] for i in range(0x2000))
                    for bank in range(SRAM_BANKS))


def forge(sram, level, xp, pl_size=None):
    """Rewrite the suspend in bank 0: set the cap fields, optionally cut
    the player record to an older pl_size, and refresh the checksum."""
    s = bytearray(sram)
    rs, pl = s[3], s[4]
    payload = bytearray(s[HDR_SIZE:HDR_SIZE + rs + pl])
    payload[rs + MAXWILL_OFFSET] = level
    payload[rs + MAXWILL_XP_OFFSET] = xp & 0xFF
    payload[rs + MAXWILL_XP_OFFSET + 1] = xp >> 8
    if pl_size is not None:
        payload = payload[:rs + pl_size]
        s[4] = pl_size
    s[HDR_SIZE:HDR_SIZE + len(payload)] = payload
    s[HDR_SIZE + len(payload)] = sum(payload) & 0xFF
    return bytes(s)


def continue_run(sram):
    pb = PyBoy(str(ROM), window="null", cgb=True, ram_file=io.BytesIO(sram))
    reach_title(pb, ROM)
    press(pb, "a")
    for _ in range(600):
        if pb.memory[SCREEN] == 5:
            break
        pb.tick()
    assert pb.memory[SCREEN] == 5, "CONTINUE did not resume the run"
    level, xp = pb.memory[LEVEL], get16(pb, XP)
    pb.stop(save=False)
    return level, xp


def continue_compat():
    pb = boot(3, maxwill=None)
    try:
        pb.tick(30)
        sram = dump_sram(pb)
    finally:
        pb.stop(save=False)
    assert sram[:2] == b"QS", "no suspend save after the first room"
    assert sram[4] == 53, f"player record is {sram[4]} bytes, expected 53"
    got = continue_run(forge(sram, 3, 100))
    check("Continue keeps L3 / 100 XP", got == (3, 100), f"got={got}")
    got = continue_run(forge(sram, 3, 100, pl_size=49))
    check("a 49-byte (pre-max-Will) save resumes at L1 / 0", got == (1, 0),
          f"got={got}")
    got = continue_run(forge(sram, 9, 50))
    check("an out-of-range level is clamped to L4 with 0 XP", got == (4, 0),
          f"got={got}")


def main():
    new_run()
    l1_vortex()
    damage_ratio()
    l4_caps_xp()
    corvin_levels()
    brood_rupture(vespine_levels())
    wolfkin_levels()
    sauran_levels()
    charge_clock()
    continue_compat()
    print("[will-max-levels] PASS all five heroes' L1-L4 mastery: XP, art "
          "scale, charge clock and Continue")


if __name__ == "__main__":
    main()
