#!/usr/bin/env python3
"""#2052: the B tools take their hero's element and colours.

Each hero in turn (and Solmar, carrying Picsean's magic) uses each tool on a
flat court of tough bodies:
  Morningstar  6 bodies on its orbit, 10 swings;
  Boomerang    4 bodies on its line, 10 throws;
  Hookshot     1 body, 24 latches (the body's status is cleared after each);
  Bombs        4 bodies around the blast, 8 bombs.
Checks, per hero and tool:
  rider      tool_rider_rolls > 0 for every tool, procs > 0 over the
             hero's four tools, and every rider kind the bodies were seen to
             carry, and tool_rider_last, is
             the hero's element (Wolfkin Burn, Sauran Stop, Corvin
             Blind/Confusion/Mute/Inversion, Picsean Slow, Vespine Poison or
             Curse);
  once       the Morningstar rolls at most once per body a swing, the
             Boomerang once per body a throw, the Hookshot once a latch;
  landing    the Boomerang's and Hookshot's rider lands after their Stop:
             a body is seen with the rider's kind, over those two tools (not
             Sauran, whose rider is a Stop itself);
  colour     the tool entity draws in OBJ palette 1 (the hero's), seen on
             its OAM entry; and OBJ palette 1 differs for each hero.
Then: a Stone Sentinel (mini-boss) struck by the Morningstar rolls nothing,
and per element the tools' proc rate stays below the magic's chance (it is
half of it by design). Brittle and Bleed, the tools' old physical roll, are
not riders and are ignored.

    PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
        uv run --with "pyboy==2.7.0" --with pillow python scripts/test_tool_riders.py
"""
import sys

from test_will_max import ENTITY_SIZE, addr, boot, clear_arena, put16
from test_will_b_weapons import (
    AUX_BOOM, AUX_HOOK, AUX_STAR, ITEM_BOOM, ITEM_HOOK, ITEM_STAR, E, P,
    fire_b, fire_right, shots)

ITEM_BOMBS = 48
AUX_BOMB = 0xF7
SOLMAR = 52                      # player_state_t.solmar
LCK, MP, IFRAMES, COOLDOWN = 8, 4, 15, 19

POISON, BURN, SLOW, STOP, BLIND, CONF, MUTE, CURSE, INVERSION = 1, 2, 3, 4, 5, 6, 7, 10, 13
KINDS = {0: {BURN}, 1: {STOP}, 2: {BLIND, CONF, MUTE, INVERSION},
         3: {SLOW}, 4: {POISON, CURSE}}
NAMES = ("Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine")
# Magic's chance per element (status_try_player_shot); the tool's is half.
MAGIC = {0: 32, 1: 24, 2: 38, 3: 32, 4: 40}
STONE_SENTINEL = 1
BRITTLE, BLEED, FUSE_FLASH = 8, 9, 13 & 7
PHYSICAL = {BRITTLE, BLEED}
TOOL_TILES = {AUX_STAR: range(241, 245), AUX_BOOM: (128,), AUX_HOOK: (206,),
              AUX_BOMB: (240,)}


def sym(pb, name):
    return pb.memory[addr(name)]


def reset_counters(pb):
    for name in ("_tool_rider_rolls", "_tool_rider_procs", "_tool_rider_last"):
        pb.memory[addr(name)] = 0


def place(pb, slot, x, y, eid=0, hp=250):
    e = E + slot * ENTITY_SIZE
    for k in range(ENTITY_SIZE):
        pb.memory[e + k] = 0
    pb.memory[e] = 2                     # ENT_ENEMY
    pb.memory[e + 1] = 0x07
    put16(pb, e + 3, x)
    put16(pb, e + 7, y)
    pb.memory[e + 14] = hp
    pb.memory[e + 17] = eid
    pb.memory[e + 25] = 0x88
    return e


def hold_bodies(pb, bodies):
    """Keep the bodies where they were put and alive: the test is about the
    rider, not chasing or killing."""
    for e, x, y in bodies:
        put16(pb, e + 3, x)
        put16(pb, e + 7, y)
        pb.memory[e + 14] = 250
        pb.memory[e + 1] |= 0x07


class Watch:
    """Rider kinds seen on the bodies, and the tool's palette and OAM."""

    def __init__(self, pb, slots, aux):
        self.pb, self.slots, self.aux = pb, slots, aux
        self.kind = addr("_enemy_status_kind")
        self.seen = set()
        self.palettes = set()
        self.oam = set()

    def look(self):
        pb = self.pb
        for s in self.slots:
            k = pb.memory[self.kind + s]
            if k:
                self.seen.add(k)
        for e in shots(pb, self.aux):
            self.palettes.add(pb.memory[e + 13] & 7)
        tiles = TOOL_TILES[self.aux]
        for i in range(40):
            o = 0xFE00 + i * 4
            if pb.memory[o] and pb.memory[o + 2] in tiles:
                self.oam.add(pb.memory[o + 3] & 7)


def settle(pb, bodies, slots, w):
    """A status tick runs every 8 frames: a tool's Stop of 14-60 ticks runs
    112-480 frames. Wait it out, then watch the rider land."""
    kind = addr("_enemy_status_kind")
    for _ in range(700):
        hold_bodies(pb, bodies)
        w.look()
        pb.tick()
        if all(pb.memory[kind + s] != STOP for s in slots):
            break
    for _ in range(24):
        hold_bodies(pb, bodies)
        w.look()
        pb.tick()


def clear_status(pb, slots):
    kind, ticks, aux = (addr("_enemy_status_kind"), addr("_enemy_status_ticks"),
                        addr("_enemy_status_aux"))
    for s in slots:
        pb.memory[kind + s] = pb.memory[ticks + s] = pb.memory[aux + s] = 0


def arm(pb, item, x, y, facing=1):
    clear_arena(pb)
    pb.memory[addr("_entity_enemy_count")] = 0
    pb.memory[P + 44] |= 0x10 << (item - 45)
    pb.memory[P + 18] = item
    pb.memory[P + 13] = facing
    pb.memory[P + LCK] = 0
    put16(pb, P + 9, x)
    put16(pb, P + 11, y)
    pb.tick(2)


def ready(pb, x, y):
    put16(pb, P + 9, x)
    put16(pb, P + 11, y)
    pb.memory[P + COOLDOWN] = 0
    pb.memory[P + MP] = max(pb.memory[P + MP], 8)
    pb.memory[P + 3] = max(pb.memory[P + 3], 8)
    pb.memory[P + IFRAMES] = 200
    pb.memory[P + 2] = max(pb.memory[P + 2], 6)


def run_star(pb, eid=0, uses=10):
    arm(pb, ITEM_STAR, 72, 64)
    cx, cy = 76, 68
    spots = ((24, 0), (-24, 0), (0, 24), (0, -24), (17, 17), (-17, -17))
    bodies = [(place(pb, 4 + n, cx + dx - 4, cy + dy - 4, eid), cx + dx - 4, cy + dy - 4)
              for n, (dx, dy) in enumerate(spots[:1 if eid else 6])]
    slots = [4 + n for n in range(len(bodies))]
    w = Watch(pb, slots, AUX_STAR)
    reset_counters(pb)
    worst = 0
    for _ in range(uses):
        ready(pb, 72, 64)
        before = sym(pb, "_tool_rider_rolls")
        fire_b(pb)
        for _ in range(120):
            hold_bodies(pb, bodies)
            w.look()
            pb.tick()
            if not shots(pb, AUX_STAR):
                break
        worst = max(worst, sym(pb, "_tool_rider_rolls") - before)
        clear_status(pb, slots)
    return w, worst, len(bodies)


def run_boom(pb, uses=10):
    arm(pb, ITEM_BOOM, 24, 64)
    bodies = [(place(pb, 4 + n, x, 64), x, 64) for n, x in enumerate((44, 60, 76, 92))]
    slots = [4 + n for n in range(4)]
    w = Watch(pb, slots, AUX_BOOM)
    reset_counters(pb)
    worst = 0
    for _ in range(uses):
        ready(pb, 24, 64)
        before = sym(pb, "_tool_rider_rolls")
        fire_right(pb)
        for _ in range(200):
            hold_bodies(pb, bodies)
            w.look()
            pb.tick()
            if not shots(pb, AUX_BOOM):
                break
        settle(pb, bodies, slots, w)
        worst = max(worst, sym(pb, "_tool_rider_rolls") - before)
        clear_status(pb, slots)
    return w, worst, len(bodies)


def run_hook(pb, uses=24):
    arm(pb, ITEM_HOOK, 24, 64)
    bodies = [(place(pb, 4, 64, 64), 64, 64)]
    w = Watch(pb, [4], AUX_HOOK)
    reset_counters(pb)
    worst = 0
    for _ in range(uses):
        ready(pb, 24, 64)
        before = sym(pb, "_tool_rider_rolls")
        fire_right(pb)
        for _ in range(240):
            hold_bodies(pb, bodies)
            w.look()
            pb.tick()
            if not shots(pb, AUX_HOOK):
                break
        settle(pb, bodies, [4], w)
        worst = max(worst, sym(pb, "_tool_rider_rolls") - before)
        clear_status(pb, [4])
    return w, worst, 1


def run_bombs(pb, uses=8):
    arm(pb, ITEM_BOMBS, 64, 72)
    spots = ((66, 74), (78, 74), (66, 86), (78, 86))
    bodies = [(place(pb, 4 + n, x, y), x, y) for n, (x, y) in enumerate(spots)]
    slots = [4 + n for n in range(4)]
    w = Watch(pb, slots, AUX_BOMB)
    reset_counters(pb)
    worst = 0
    for _ in range(uses):
        ready(pb, 64, 72)
        before = sym(pb, "_tool_rider_rolls")
        fire_b(pb)
        for _ in range(110):
            hold_bodies(pb, bodies)
            w.look()
            pb.tick()
        worst = max(worst, sym(pb, "_tool_rider_rolls") - before)
        clear_status(pb, slots)
    return w, worst, len(bodies)


def obj_palette1(pb):
    out = []
    for k in range(8):
        pb.memory[0xFF6A] = 8 + k        # OBJ palette 1, byte k
        out.append(pb.memory[0xFF6B])
    return tuple(out)


TOOLS = (("Morningstar", run_star), ("Boomerang", run_boom),
         ("Hookshot", run_hook), ("Bombs", run_bombs))


def main() -> int:
    fails = []
    obj1 = {}
    totals = {}
    heroes = [(c, c, NAMES[c]) for c in range(5)] + [(0, 3, "Solmar (Picsean magic)")]
    for class_id, magic, name in heroes:
        pb = boot(class_id)
        try:
            if name.startswith("Solmar"):
                pb.memory[P + SOLMAR] = 0x80 | magic
            else:
                obj1[class_id] = obj_palette1(pb)
            want = KINDS[magic]
            hero_procs, landed, stun_procs = 0, set(), 0
            for tool, run in TOOLS:
                w, worst, n = run(pb)
                rolls, procs, last = (sym(pb, "_tool_rider_rolls"),
                                      sym(pb, "_tool_rider_procs"),
                                      sym(pb, "_tool_rider_last"))
                # Brittle and Bleed are the tools' old physical roll, kept.
                riders = w.seen - PHYSICAL - ({STOP} if magic != 1 else set())
                print(f"[tool-riders] {name:24} {tool:11} rolls {rolls:3} procs {procs:2} "
                      f"last {last:2} seen {sorted(w.seen)} pal {sorted(w.palettes)} "
                      f"oam {sorted(w.oam)} max/use {worst}")
                tag = f"{name} {tool}"
                # A single tool's 20-60 rolls at 12-20% can miss by chance:
                # procs and landings are judged over the hero's tools below.
                if not rolls:
                    fails.append(f"{tag}: the tool never rolled a rider")
                hero_procs += procs
                if tool in ("Boomerang", "Hookshot"):
                    stun_procs += procs
                    landed |= riders & want
                if procs and last not in want:
                    fails.append(f"{tag}: rider {last}, want one of {sorted(want)}")
                if not riders <= want:
                    fails.append(f"{tag}: bodies carried {sorted(riders)}, want {sorted(want)}")
                if worst > n:
                    fails.append(f"{tag}: {worst} rolls in one use on {n} bodies")
                # 6: the Morningstar's max-Will gold flicker (kept, #2053).
                if w.palettes - {FUSE_FLASH, 6} != {1}:
                    fails.append(f"{tag}: tool palette {sorted(w.palettes)}, want OBJ 1")
                if 1 not in w.oam or w.oam - {1, 6, FUSE_FLASH}:
                    fails.append(f"{tag}: tool OAM palettes {sorted(w.oam)}, want OBJ 1")
                r, p = totals.get(magic, (0, 0))
                totals[magic] = (r + rolls, p + procs)
            if not hero_procs:
                fails.append(f"{name}: no tool ever applied a rider")
            if stun_procs and magic != 1 and not landed:
                fails.append(f"{name}: the Boomerang's and Hookshot's riders never landed")
            if class_id == 0 and not name.startswith("Solmar"):
                w, worst, n = run_star(pb, eid=STONE_SENTINEL, uses=4)
                rolls = sym(pb, "_tool_rider_rolls")
                print(f"[tool-riders] {name} Morningstar on a Stone Sentinel: rolls {rolls}")
                if rolls:
                    fails.append(f"the Stone Sentinel rolled a rider {rolls} times")
        finally:
            pb.stop(save=False)
    if len(set(obj1.values())) != 5:
        fails.append(f"OBJ palette 1 is not one per hero: {obj1}")
    for magic, (r, p) in sorted(totals.items()):
        rate = 100 * p / r if r else 0
        print(f"[tool-riders] {NAMES[magic]} element: {p}/{r} = {rate:.0f}% "
              f"(magic {MAGIC[magic]}%, tool {MAGIC[magic] // 2}%)")
        # Half the magic's chance; past the magic's own (4+ sd at these n)
        # the tool would outdo the spell it replaces.
        if r >= 60 and rate >= MAGIC[magic]:
            fails.append(f"{NAMES[magic]}: tool rider rate {rate:.0f}% reaches the magic's")
    if fails:
        print("[tool-riders] FAIL", fails)
        return 1
    print("[tool-riders] PASS every tool carries its hero's element and colours")
    return 0


if __name__ == "__main__":
    sys.exit(main())
