#!/usr/bin/env python3
"""Hue Mimic (docs/superpowers/specs/2026-12-14-hue-mimic.md).

  1. Colour clock: each colour lasts 60-120 frames, never repeats, the open
     colour (the hero's starting colour, OBJ 1) comes by the third change
     unless the mimic is telling an attack, and it never opens during its attack tell nor starts one open.
  2. Hit rule: shots bounce off (no damage, shot spent) while closed and
     land while open.
  3. Every hero, at tier 0 and with tier-2 armour: open = that hero's
     starting palette on OBJ 1, the body draws OBJ 1 with the open frame;
     closing and dying both put the worn tier back; decoys never use the
     tier-specific excluded colour.
  4. Real rooms: mimics appear only in stages 5-9, one at most, only in
     rooms the placement hash picks, with the slot-B art resident.

  uv run --with pyboy==2.7.0 --with pillow python scripts/test_hue_mimic.py
"""
import re
import sys
from pathlib import Path

from quintra_new_monsters import (
    boot, spawn_arena, poke_enemy, pos, slot, PLAYER, OFF_X, OFF_Y, OFF_HP,
    OFF_ID,
)
from test_will_max import addr

ROOT = Path(__file__).resolve().parent.parent
HUE = 51
SLOT_B = 120
OFF_TILE, OFF_PAL = 12, 13
OFF_PHASE, OFF_CD = 17 + 2, 17 + 5
P_HP, P_IFRAMES = 2, 15
FAILS = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg, flush=True)
    if not cond:
        FAILS.append(msg)


def bgr(r, g, b):
    return (b << 10) | (g << 5) | r


def class_palettes():
    src = (ROOT / "src/render/class_palettes.c").read_text()

    def rows(name):
        body = src.split(name)[1].split("};\n")[0]
        cols = [bgr(*map(int, m)) for m in
                re.findall(r"BGR555\(\s*(\d+),\s*(\d+),\s*(\d+)\)", body)]
        return [tuple(cols[i:i + 4]) for i in range(0, len(cols), 4)]
    base = rows("class_obj_palettes[5][4] =")
    up = rows("class_obj_upgrade_palettes[5][3][4] =")
    return base, [up[c * 3:c * 3 + 3] for c in range(5)]


BASE, UPGRADE = class_palettes()
# hue_mimic.c: decoy preference per hero; rotate one decoy out per gear tier.
PREFS = [(3, 4, 7, 0), (3, 0, 4, 5), (0, 5, 7, 4), (0, 4, 5, 7), (3, 0, 4, 7)]
TIER_SKIP = {0: None, 1: 3, 2: 4, 3: 0}


def decoys(cls, tier):
    return [p for p in PREFS[cls] if p != TIER_SKIP[tier]][:3]


def obj_pal(pb, n):
    m = pb.memory
    saved = m[0xFF6A]
    out = []
    for i in range(4):
        m[0xFF6A] = n * 8 + i * 2
        lo = m[0xFF6B]
        m[0xFF6A] = n * 8 + i * 2 + 1
        out.append((lo | (m[0xFF6B] << 8)) & 0x7FFF)
    m[0xFF6A] = saved & 0xBF
    return tuple(out)


def safe(pb):
    pb.memory[PLAYER + P_IFRAMES] = 120
    pb.memory[PLAYER + P_HP] = max(pb.memory[PLAYER + P_HP], 12)


def poke_hue(pb, x=48, y=40, i=0, hp=18):
    e = poke_enemy(pb, HUE, x, y, hp=hp, i=i, hitbox=0xDD, damage=2)
    pb.memory[e + OFF_TILE] = SLOT_B
    pb.memory[e + OFF_PAL] = 3 | 0x08
    # Its first game pass picks the first colour; on a slow pass the first
    # frame ends before that, with the variables still at their reset values.
    for _ in range(8):
        if pb.memory[addr("_hue_slot")] == i:
            return e
        safe(pb)
        pb.tick()
    raise AssertionError("the mimic never took its colour clock")


def poke_player_shot(pb, x, y, i=30, dmg=4):
    e = slot(i)
    for n in range(28):
        pb.memory[e + n] = 0
    pb.memory[e] = 1
    pb.memory[e + 1] = 0x13
    pb.memory[e + 3], pb.memory[e + 4] = x & 0xFF, x >> 8
    pb.memory[e + 7], pb.memory[e + 8] = y & 0xFF, y >> 8
    pb.memory[e + 14] = 1
    pb.memory[e + 16] = 20
    pb.memory[e + 25] = 0x44
    pb.memory[e + 26] = dmg
    return e


def colour(pb):
    return pb.memory[addr("_hue_colour")]


def timer(pb):
    return pb.memory[addr("_hue_timer")]


def runs(seq):
    out = []
    for v in seq:
        if out and out[-1][0] == v:
            out[-1][1] += 1
        else:
            out.append([v, 1])
    return out


# ------------------------------------------------------------ 1. clock

def test_clock():
    print("[clock] 40 s in an arena, Wolfkin tier 0")
    pb = boot(0)
    spawn_arena(pb)
    tier_addr = addr("_room_appearance_tier")
    tier = pb.memory[tier_addr]
    e = poke_hue(pb)
    seq, bad_tell, bad_frame, bad_pal, tells = [], 0, 0, 0, []
    for f in range(2400):
        safe(pb)
        pb.memory[e + OFF_HP] = 18          # keep it alive through embers
        pb.tick()
        c = colour(pb)
        seq.append(c)
        tells.append(pb.memory[e + OFF_PHASE] == 1)
        open_ = c == 1
        if open_ and pb.memory[e + OFF_PHASE] == 1:
            bad_tell += 1
        want_tile = SLOT_B + (4 if open_ else 0)
        if pb.memory[e + OFF_TILE] != want_tile:
            bad_frame += 1
        if (pb.memory[e + OFF_PAL] & 7) != c:
            bad_pal += 1
        if f >= 3 and seq[-4] != 1 and seq[-3:] == [1, 1, 1] \
                and obj_pal(pb, 1) != BASE[0]:
            bad_pal += 1
    pb.stop(save=False)
    r = runs(seq)
    middle = [n for _, n in r[1:-1]]
    check(len(middle) >= 15, f"{len(middle)} full colour spans in 40 s")
    check(all(60 <= n <= 120 for n in middle),
          f"every span 60-120 frames ({min(middle)}..{max(middle)})")
    cols = [v for v, _ in r]
    check(all(a != b for a, b in zip(cols, cols[1:])), "never the same colour twice")
    # Two closed colours in a row force the open one, unless it is mid
    # attack tell (it never opens then): only a tell may add a third.
    starts = [i for i in range(1, len(seq)) if seq[i] != seq[i - 1]]
    gap = longest = bad_third = 0
    for i in starts:
        gap = 0 if seq[i] == 1 else gap + 1
        longest = max(longest, gap)
        if gap >= 3 and not (tells[i] or tells[i - 1]):
            bad_third += 1
    check(longest <= 4 and bad_third == 0,
          f"open by the third change unless it is telling an attack "
          f"(longest closed run {longest}, {bad_third} untold)")
    share = seq.count(1) / len(seq)
    check(0.2 <= share <= 0.5, f"open {share:.0%} of the time")
    used = set(cols) - {1}
    check(used <= set(decoys(0, tier)), f"decoys {sorted(used)} within {decoys(0, tier)}")
    check(bad_tell == 0, f"never open during its attack tell ({bad_tell} frames)")
    check(bad_frame == 0, f"closed frame A / open frame B ({bad_frame} bad frames)")
    check(bad_pal == 0, f"body palette follows the clock ({bad_pal} bad frames)")


# ---------------------------------------------------------- 2. hit rule

def test_hits():
    print("[hits] closed shots bounce, open shots land")
    pb = boot(0)
    spawn_arena(pb)
    e = poke_hue(pb, hp=200)
    bounced = landed = closed_tries = open_tries = 0
    for _ in range(1800):
        safe(pb)
        pb.memory[e + OFF_HP] = max(pb.memory[e + OFF_HP], 100)
        pb.tick()
        if timer(pb) < 12 or not (pb.memory[e + 1] & 1):
            continue
        is_open = colour(pb) == 1
        if (is_open and open_tries >= 4) or (not is_open and closed_tries >= 4):
            continue
        hp0 = pb.memory[e + OFF_HP]
        s = poke_player_shot(pb, pos(pb, e, OFF_X) + 4, pos(pb, e, OFF_Y) + 4)
        for _ in range(4):
            safe(pb)
            pb.tick()
        hp1 = pb.memory[e + OFF_HP]
        spent = not (pb.memory[s + 1] & 1) or pb.memory[s] != 1
        if is_open:
            open_tries += 1
            landed += hp1 < hp0
        else:
            closed_tries += 1
            bounced += (hp1 == hp0 and spent)
        if open_tries >= 4 and closed_tries >= 4:
            break
    pb.stop(save=False)
    check(closed_tries == 4 and bounced == 4,
          f"closed: {bounced}/{closed_tries} shots bounced, no damage")
    check(open_tries == 4 and landed == 4, f"open: {landed}/{open_tries} shots hurt it")


# ------------------------------------------------------------ 3. heroes

def test_hero(cls, tier):
    names = ["Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine"]
    print(f"[hero] {names[cls]}, armour tier {tier}")
    pb = boot(cls)
    spawn_arena(pb)
    if tier:
        # Wear tier `tier` as a run would: the appearance tier and OBJ 1.
        pb.memory[addr("_room_appearance_tier")] = tier
    worn = BASE[cls] if not tier else UPGRADE[cls][tier - 1]
    e = poke_hue(pb, hp=200)
    opened = closed_ok = 0
    bad_open = bad_close = 0
    used = set()
    seq = []
    for _ in range(900):
        safe(pb)
        pb.memory[e + OFF_HP] = 200
        pb.tick()
        c = colour(pb)
        seq.append(c)
        if c != 1:
            used.add(c)
        # Three frames into a colour: OBJ 1 has settled.
        if len(seq) >= 4 and seq[-4] != c and seq[-3:] == [c, c, c]:
            if c == 1:
                opened += 1
                bad_open += obj_pal(pb, 1) != BASE[cls]
            elif seq[-4] == 1 and tier:
                closed_ok += 1
                bad_close += obj_pal(pb, 1) != worn
    want = set(decoys(cls, tier))
    check(opened >= 2 and bad_open == 0,
          f"open shows the starting colour on OBJ 1 ({opened} opens, {bad_open} wrong)")
    if tier:
        check(closed_ok >= 1 and bad_close == 0,
              f"closing puts tier {tier} back ({closed_ok} closes, {bad_close} wrong)")
        check(TIER_SKIP[tier] not in used, f"tier rotation excludes its skipped decoy (used {sorted(used)})")
    check(used <= want, f"decoys {sorted(used)} within {sorted(want)}")
    if tier:
        # Kill it while open: the worn tier comes back.
        for _ in range(400):
            safe(pb)
            pb.tick()
            if colour(pb) == 1 and timer(pb) > 20:
                break
        pb.memory[e + OFF_HP] = 1
        poke_player_shot(pb, pos(pb, e, OFF_X) + 4, pos(pb, e, OFF_Y) + 4, dmg=10)
        for _ in range(12):
            safe(pb)
            pb.tick()
        dead = not (pb.memory[e + 1] & 1) or pb.memory[e + OFF_ID] != HUE
        check(dead, "dies to an open-window shot")
        check(obj_pal(pb, 1) == worn, "dying while open puts the worn colour back")
    pb.stop(save=False)


# -------------------------------------------------------- 4. real rooms

def test_rooms():
    import test_stage_archetypes as tsa
    print("[rooms] placement in generated dungeon rooms")
    art = gen_art()
    rs = addr("_run_state")
    found = {}
    seed = int(__import__("os").environ.get("HUE_SEED", "CAFE1234"), 16)
    for stage in (3, 4, 6, 8):
        tsa.select_rom_topology(tsa.ROM)
        addrs = tsa.symbol_addresses(tsa.ROM)
        pb, _ram, _entry = tsa.boot_to_stage(tsa.ROM, addrs, stage, "normal", 0)
        rooms = picked_rooms = 0
        for cell in range(1, 13):
            try:
                tsa.enter_cell(pb, addrs, stage, seed, cell)
            except Exception as exc:                # unreachable cell
                print(f"    stage {stage + 1} cell {cell}: skipped ({exc})")
                continue
            for _ in range(8):
                pb.tick()
            rooms += 1
            rc = pb.memory[rs + 1]
            picked = ((rc * 7 + (seed & 0xFF)) & 3) == 0
            n = sum(1 for i in range(32)
                    if pb.memory[slot(i)] == 2 and pb.memory[slot(i) + 1] & 1
                    and pb.memory[slot(i) + OFF_ID] == HUE)
            found[(stage, cell)] = n
            if n:
                vb = [pb.memory[1, 0x8000 + SLOT_B * 16 + k] for k in range(128)]
                check(vb == art, f"stage {stage + 1} room {rc}: slot-B art resident")
                check(n == 1 and stage >= 4 and picked,
                      f"stage {stage + 1} room {rc}: one mimic, placed by the hash")
            picked_rooms += picked
        print(f"    stage {stage + 1}: {rooms} rooms, {picked_rooms} hash-picked, "
              f"{sum(v for (s_, _), v in found.items() if s_ == stage)} mimics")
        pb.stop(save=False)
    late = sum(v for (s_, _), v in found.items() if s_ >= 4)
    check(late >= 1, f"{late} mimic(s) across the stage 5-9 rooms")
    check(sum(v for (s_, _), v in found.items() if s_ < 4) == 0, "none in stage 4")


def gen_art():
    src = (ROOT / "src/render/odd_art.c").read_text()
    body = re.search(r"odd_hue_mimic\[\d+\] = \{(.*?)\};", src, re.S).group(1)
    return [int(b, 16) for b in re.findall(r"0x([0-9A-Fa-f]{2})", body)]


def main():
    test_clock()
    test_hits()
    for cls in range(5):
        test_hero(cls, 0)
        test_hero(cls, 2)
    test_rooms()
    if FAILS:
        print(f"[hue-mimic] FAIL {len(FAILS)}: " + "; ".join(FAILS))
        sys.exit(1)
    print("[hue-mimic] PASS")


if __name__ == "__main__":
    main()
