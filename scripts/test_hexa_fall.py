#!/usr/bin/env python3
"""Hexa Dragmar's death beat (#1300; #1306's parts art), headless.

The heart is killed in a qualified sanctum (as test_hexa_dragmar's kill test
does). Then:
  * the beat starts and holds the victory card while it runs; START and
    SELECT do not open the Pack or the map;
  * each head, once knocked out, shows exactly its broken art in VRAM: the
    art's cells carry the generated (tile, attr), its clear cells and its
    floored face cells are the sanctum floor, and the ids it reuses hold its
    tiles; once it pops, its box is the idle coil with the face floored;
  * a popped head's debris (the chunk tile, OBJ 3) is drawn while it flies;
  * on every frame from t 10, over the whole 31x31 map: a cell showing an id
    the beat reloaded is an art cell of the head that last loaded it, and a
    cell outside every head's box and floored face is the idle sanctum (a
    stray writer, such as the kill's door unseal, shows foreign art);
  * the heart's cells are floor once it has shattered, last;
  * the same scan holds for a heart killed mid-fight, with limbs posed, and for
    one that opened as in a run, with the five heads out: they stay broken
    until each drops (#1818);
  * the card follows with Hexa's ending beat and clean attributes.
"""
import re
import sys
from pathlib import Path

import test_hexa_dragmar as th

ROOT = Path(__file__).resolve().parent.parent
ART_C = (ROOT / "src/render/hexa_ko_art.c").read_text()
ART_H = (ROOT / "src/render/hexa_ko_art.h").read_text()
FALL_H = (ROOT / "src/game/hexa_fall.h").read_text()
OPEN_C = (ROOT / "src/render/hexa_open_art.c").read_text()

FALL_T = th.addr("_hexa_fall_t")


def define(text, name):
    return int(re.search(rf"#define {name}\s+\(?(\d+)", text).group(1))


def array(name):
    body = re.search(rf"\b{name}\[\d+\] = \{{([^}}]*)\}}", ART_C).group(1)
    return [int(v, 0) for v in body.replace("\n", " ").split(",") if v.strip()]


HEAD0 = define(FALL_H, "HEXA_FALL_HEAD0")
GAP = define(FALL_H, "HEXA_FALL_GAP")
KO = define(FALL_H, "HEXA_FALL_KO")
CELLS = define(ART_H, "HEXA_KO_CELLS")
FLOOR_ID = define(ART_H, "HEXA_KO_FLOOR_ID")
FLOOR_ATTR = define(ART_H, "HEXA_KO_FLOOR_ATTR")
ORDER = [int(v) for v in re.search(r"HEXA_KO_ORDER \{([^}]*)\}", ART_H).group(1).split(",")]
DEBRIS_TILE = define(FALL_H, "DEBRIS_TILE")
DARK = HEAD0 + 5 * GAP + KO          # HEXA_FALL_DARK: the heart shatters
TILES = array("hexa_ko_tiles")
IDS = array("hexa_ko_ids")
TOFS = array("hexa_ko_tile_ofs")
MAP = array("hexa_ko_map")
POP = array("hexa_ko_pop")
ORIGIN = array("hexa_ko_origin")
FLOOR = array("hexa_ko_floor")
FOFS = array("hexa_ko_floor_ofs")
DEBRIS = array("hexa_ko_debris")
NAMES = ["Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine"]
SANCTUM_C = (ROOT / "src/render/hexa_sanctum_art.c").read_text()
N = 31


def sanctum_array(name):
    body = re.search(rf"\b{name}\[\d+\] = \{{([^}}]*)\}}", SANCTUM_C).group(1)
    return [int(v, 0) for v in body.replace("\n", " ").split(",") if v.strip()]


IDLE_MAP = sanctum_array("hexa31_map")
IDLE_ATTR = sanctum_array("hexa31_attr")
# Per head: the (bank, id) pairs its art reuses, and its box cells.
REUSED = {h: {(IDS[2 * t + 1], IDS[2 * t]) for t in range(TOFS[h], TOFS[h + 1])} for h in range(5)}
BOXES = {h: {(ORIGIN[2 * h] + cx, ORIGIN[2 * h + 1] + cy): cy * CELLS + cx
             for cy in range(CELLS) for cx in range(CELLS)} for h in range(5)}
FACES = {(FLOOR[2 * k], FLOOR[2 * k + 1]) for h in range(5) for k in range(FOFS[h], FOFS[h + 1])}
_HEART = [int(v, 0) for v in re.search(r"hexa_open_heart\[\d+\] = \{([^}]*)\}", OPEN_C).group(1)
          .replace("\n", " ").split(",") if v.strip()]
HEART_CELLS = {(_HEART[i], _HEART[i + 1]) for i in range(0, len(_HEART), 3)}
OWN_CELLS = set().union(*[set(b) for b in BOXES.values()]) | FACES


def bg_base(pb):
    return 0x9C00 if pb.memory[0xFF40] & 0x08 else 0x9800


def map_cell(pb, x, y):
    # The sanctum sits at the BG map's origin (hexa_sanctum_enter sets
    # room_bg_origin_x/y to 0), so world cell (x, y) is map cell (x, y).
    a = bg_base(pb) + y * 32 + x
    return pb.memory[0, a], pb.memory[1, a]


def tile_bytes(pb, bank, vid):
    # BG ids use the signed 0x8800 window (LCDC bit 4 clear in the sanctum):
    # ids 0..127 are at 0x9000.
    if pb.memory[0xFF40] & 0x10:
        base = 0x8000 + vid * 16
    else:
        base = (0x9000 + vid * 16) if vid < 128 else (0x8800 + (vid - 128) * 16)
    return [pb.memory[bank, base + i] for i in range(16)]


def check_head(pb, h):
    errs = []
    ox, oy = ORIGIN[2 * h], ORIGIN[2 * h + 1]
    art = set()
    for cy in range(CELLS):
        for cx in range(CELLS):
            i = (h * CELLS * CELLS + cy * CELLS + cx) * 2
            want = (FLOOR_ID, FLOOR_ATTR) if MAP[i] == 0xFF else (MAP[i], MAP[i + 1])
            got = map_cell(pb, ox + cx, oy + cy)
            art.add((ox + cx, oy + cy))
            if got != want:
                errs.append(f"art cell {ox + cx},{oy + cy}: {got} want {want}")
    for k in range(FOFS[h], FOFS[h + 1]):
        x, y = FLOOR[2 * k], FLOOR[2 * k + 1]
        if (x, y) in art:
            continue
        got = map_cell(pb, x, y)
        if got != (FLOOR_ID, FLOOR_ATTR):
            errs.append(f"face cell {x},{y} not floored: {got}")
    for t in range(TOFS[h], TOFS[h + 1]):
        vid, bank = IDS[2 * t], IDS[2 * t + 1]
        got = tile_bytes(pb, bank, vid)
        if got != TILES[16 * t:16 * t + 16]:
            errs.append(f"tile {t} (bank {bank} id {vid}) not loaded")
    return errs


def check_popped(pb, h):
    ox, oy = ORIGIN[2 * h], ORIGIN[2 * h + 1]
    bad = []
    for cy in range(CELLS):
        for cx in range(CELLS):
            i = (h * CELLS * CELLS + cy * CELLS + cx) * 2
            want = (FLOOR_ID, FLOOR_ATTR) if POP[i] == 0xFF else (POP[i], POP[i + 1])
            if map_cell(pb, ox + cx, oy + cy) != want:
                bad.append((ox + cx, oy + cy))
    for k in range(FOFS[h], FOFS[h + 1]):
        x, y = FLOOR[2 * k], FLOOR[2 * k + 1]
        if map_cell(pb, x, y) != (FLOOR_ID, FLOOR_ATTR):
            bad.append((x, y))
    return [f"popped box not the faceless coil at {bad[:4]}"] if bad else []


def scan_map(pb, t, owner, bad):
    """The whole map against the reuse rule (owner: (bank, id) -> the head
    that last loaded it) and the idle sanctum outside the heads' cells.

    A cell counts once it is wrong on two frames running. hexa_fall_t steps
    as the beat's tick begins, so a frame can end inside a head's own redraw:
    a sweep of 61 kill times found such cells in half of them, each for one
    frame only, and the fixed kill time below just missed them."""
    now = {}
    for k, h in enumerate(ORDER):
        if t > HEAD0 + k * GAP + 2:
            for p in REUSED[h]:
                owner[p] = h
    base = bg_base(pb)
    for y in range(N):
        for x in range(N):
            a = base + y * 32 + x
            tid, attr = pb.memory[0, a], pb.memory[1, a]
            h = owner.get(((attr >> 3) & 1, tid))
            if h is not None:
                i = BOXES[h].get((x, y))
                if i is None or MAP[h * CELLS * CELLS * 2 + 2 * i] != tid:
                    now[(x, y)] = f"t {t}: shows {NAMES[h]}'s reused id {tid}"
            elif t >= DARK and (x, y) in HEART_CELLS:
                if t > DARK + 1 and (tid, attr) != (FLOOR_ID, FLOOR_ATTR):
                    now[(x, y)] = f"t {t}: the heart has not shattered"
            elif (x, y) not in OWN_CELLS and (tid, attr) != (IDLE_MAP[y * N + x], IDLE_ATTR[y * N + x]):
                now[(x, y)] = f"t {t}: ({tid},{attr}) is not the idle sanctum"
    for c in now:
        if c in bad.get("last", {}):
            bad.setdefault(c, now[c])
    bad["last"] = now


def debris_drawn(pb):
    for s in range(4, 24):
        y, x, tile, prop = (pb.memory[0xFE00 + 4 * s + i] for i in range(4))
        if tile == DEBRIS_TILE and (prop & 7) == 3 and 0 < y < 160 and 0 < x < 168:
            return True
    return False


def kill_heart(pb):
    core = th.EN + pb.memory[th.HEXA_CORE] * th.ENTITY
    pb.memory[th.PHASE] = 2
    pb.memory[th.HEART] = 1
    pb.memory[core + 14] = 1
    slot = th.EN + 4 * th.ENTITY
    for off in range(th.ENTITY):
        pb.memory[slot + off] = 0
    pb.memory[slot] = 1
    pb.memory[slot + 1] = 0x13
    pb.memory[slot + 3] = pb.memory[core + 3] + 4
    pb.memory[slot + 7] = pb.memory[core + 7] + 4
    pb.memory[slot + 14] = 1
    pb.memory[slot + 16] = 90
    pb.memory[slot + 25] = 0xFF
    pb.memory[slot + 26] = 255


def main():
    pb = th.qualified_sanctum()
    fails = []
    try:
        kill_heart(pb)
        for _ in range(60):
            pb.tick()
            if pb.memory[FALL_T]:
                break
        assert pb.memory[FALL_T], "the heart died but no death beat started"
        assert pb.memory[th.HEXA_ON], "the sanctum let go at the kill"
        # The start repaints the whole sanctum (a few frames), and the kill's
        # hit-stop holds the room tick: wait for the beat to move.
        for _ in range(60):
            if pb.memory[FALL_T] >= 2:
                break
            pb.tick()
        assert DEBRIS == tile_bytes_obj(pb, DEBRIS_TILE), "debris tile not loaded"
        broken = set()
        popped = set()
        owner, bad = {}, {}
        debris = 0
        pressed = 0
        frames = 0
        for frames in range(1200):
            t = pb.memory[FALL_T]
            if pb.memory[th.SCREEN] != th.SCREEN_ROOM:
                break
            # START and SELECT mid-beat: the room must keep the beat.
            if t and t in (HEAD0 + 5, HEAD0 + 3 * GAP + 5) and pressed < 2:
                th.press(pb, "start" if pressed == 0 else "select")
                pressed += 1
                assert pb.memory[th.SCREEN] == th.SCREEN_ROOM, (
                    f"{'START' if pressed == 1 else 'SELECT'} left the room mid-beat "
                    f"(screen {pb.memory[th.SCREEN]})")
                continue
            if t and debris_drawn(pb):
                debris += 1
            # The start's repaint and the first load span frame boundaries.
            if t >= 10:
                scan_map(pb, t, owner, bad)
            # A head shows its broken art from 2 ticks after its stamp (d 7)
            # until it pops (d KO); its box is floor from 2 ticks after that.
            for k, h in enumerate(ORDER):
                at = HEAD0 + k * GAP
                if h not in broken and at + 9 <= t < at + KO:
                    errs = check_head(pb, h)
                    if errs:
                        fails.append(f"{NAMES[h]} broken: " + "; ".join(errs[:4]))
                    broken.add(h)
                if h not in popped and t >= at + KO + 2:
                    errs = check_popped(pb, h)
                    if errs:
                        fails.append(f"{NAMES[h]} popped: " + "; ".join(errs[:4]))
                    popped.add(h)
            pb.tick()
        for (x, y), why in [(c, w) for c, w in bad.items() if c != "last"][:6]:
            fails.append(f"entry kill: cell ({x},{y}) {why}")
        assert pb.memory[th.SCREEN] == th.SCREEN_VICTORY, (
            f"no victory card after the beat (screen {pb.memory[th.SCREEN]}, t={pb.memory[FALL_T]})")
        assert broken == set(range(5)), f"heads checked broken: {sorted(broken)}"
        assert popped == set(range(5)), f"heads checked popped: {sorted(popped)}"
        assert debris > 0, "no debris was drawn"
        assert pressed == 2, "START/SELECT were not exercised"
        pb.tick(8)
        assert pb.memory[th.BEAT] == 4, f"Hexa card missing ({pb.memory[th.BEAT]})"
        th.assert_clean_victory_attrs(pb, "Hexa card after the beat", ending=True)
    finally:
        pb.stop(save=False)
    fails += warm_kill()
    fails += real_kill()
    if fails:
        for f in fails:
            print(f"[hexa-fall] FAIL {f}")
        return 1
    print(f"[hexa-fall] PASS five heads show their broken art then pop, debris drawn on {debris} frames, "
          f"START/SELECT held, card after {frames} frames; the map held the reuse rule "
          f"for a kill at entry and one after {WARM} frames of fight")
    return 0


WARM = 900


def warm_kill():
    """A heart killed after WARM frames of fight, limbs mid-pose: the
    start's repaint must leave no live pose cell on an id a head reuses."""
    pb = th.qualified_sanctum()
    fails = []
    try:
        for _ in range(WARM):
            th.hold_safe(pb)
            pb.tick()
        posed = sum(1 for i in range(6) if pb.memory[th.LIMB_STATE + i])
        kill_heart(pb)
        owner, bad = {}, {}
        started = False
        for _ in range(1200):
            pb.tick()
            t = pb.memory[FALL_T]
            started = started or bool(t)
            if started and not t:
                break
            if t >= 10:
                scan_map(pb, t, owner, bad)
        if not started:
            fails.append("warm kill: no death beat")
        for (x, y), why in [(c, w) for c, w in bad.items() if c != "last"][:6]:
            fails.append(f"warm kill ({posed} limbs posed): cell ({x},{y}) {why}")
    finally:
        pb.stop(save=False)
    return fails


def real_kill():
    """As a fight ends (#1818): the five heads are out before the heart dies.
    They stay broken until each drops, and only then goes."""
    pb = th.qualified_sanctum()
    fails = []
    try:
        th.clear_to_phase(pb, 3)
        for _ in range(60):
            th.hold_safe(pb)
            pb.tick()
        kill_heart(pb)
        seen = {h: [0, 0] for h in range(5)}
        owner = {p: h for h in range(5) for p in REUSED[h]}
        bad = {}
        for _ in range(1200):
            pb.tick()
            t = pb.memory[FALL_T]
            if pb.memory[th.SCREEN] != th.SCREEN_ROOM:
                break
            if t < 10:
                continue
            scan_map(pb, t, dict(owner), bad)
            for k, h in enumerate(ORDER):
                at = HEAD0 + k * GAP + KO
                if t < at - 1:
                    seen[h][0] += 1
                    fails += [f"real kill, t {t}: {NAMES[h]} {e}" for e in check_head(pb, h)[:1]]
                elif t >= at + 2:
                    seen[h][1] += 1
                    fails += [f"real kill, t {t}: {NAMES[h]} {e}" for e in check_popped(pb, h)[:1]]
        if min(min(v) for v in seen.values()) < 5:
            fails.append(f"real kill: frames broken and gone {seen}")
        for (x, y), why in [(c, w) for c, w in bad.items() if c != "last"][:6]:
            fails.append(f"real kill: cell ({x},{y}) {why}")
    finally:
        pb.stop(save=False)
    return fails[:8]


def tile_bytes_obj(pb, tile):
    return [pb.memory[0, 0x8000 + tile * 16 + i] for i in range(16)]


if __name__ == "__main__":
    sys.exit(main())
