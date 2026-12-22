#!/usr/bin/env python3
"""Max-Will levels for Picsean's Tide Vortex, Corvin's Murderstorm Eclipse
and Vespine's Royal Stinger.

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
- their first Will pips charge faster at L1 (spend 16 vs 40), while another
  hero keeps the full-art clock at any level;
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
from test_sauran_aftershock import pin, press_max_held, run_art_by_pass
from test_will_max import clear_arena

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
        body = make_crawler(pb, 10, 96, 64)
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
        near = make_crawler(pb, 10, 96, 64)
        far = make_crawler(pb, 11, 140, 116)
        weak = make_crawler(pb, 12, 60, 64, hp=1)
        shot = make_shot(pb, 22, 100, 70)
        pb.memory[COUNT] = 3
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
    # lane: straight ahead. reach: 62 px, past L1's 40 + 12 px. edge: 20 px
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
            check(f"Corvin L{level} reach", other == (lane if level == 2 else 0),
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
    # In the short dart's reach; beside it (pincers' 14px nip only); at the
    # far end of the full flight; on a droplet; and past the whole ring.
    near, nip = (26, 0), (26, 13)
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
        lodged = max(got["carrier"])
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
    check("Wolfkin keeps the full-art clock at L1", w1 == w4,
          f"l1={w1} l4={w4}")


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
    charge_clock()
    continue_compat()
    print("[will-max-levels] PASS Corvin, Picsean and Vespine L1-L4 mastery: XP, art scale, "
          "charge clock and Continue")


if __name__ == "__main__":
    main()
