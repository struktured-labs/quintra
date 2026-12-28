#!/usr/bin/env python3
"""Every hero walks up, down, left and right with that direction's own frames, in
every gear tier and in the MAX form (#1966), on the live cart.

Solmar's MAX form (Spirit Convergence) had one view: walking up or down or
sideways he always looked at the player. For all six heroes (Solmar with a
front-first and with a profile hero's attack), in gear tiers 0, 2 and 3 (tier 1
changes colours only) and in the MAX form, the hero walks in each direction and
the picture he shows is put together from OAM and VRAM:

  * it is one of the frames drawn for that hero, tier and direction: the walk
    art with the tier's own gear on its top half, or the MAX form's;
  * a walk shows at least two frames;
  * no frame of one direction is ever shown in another;
  * left is right, mirrored.

  uv run --with pyboy --with pillow python scripts/test_hero_turns.py [--sheet FILE]
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import gen_gear_art as gear  # noqa: E402
import test_ascended_walk_tiles as aw  # noqa: E402
import test_solmar_views as sv  # noqa: E402
from test_convergence_transform import PLAYER, TRANSFORM, addr, boot  # noqa: E402

HEROES = ("wolfkin", "sauran", "corvin", "picsean", "vespine", "solmar")
DIRS = ("down", "right", "up", "left")
FACES = re.findall(r"^\s*FACE_([NESW])\b", (ROOT / "src/game/player.h").read_text(), re.M)[:4]
FACE = {d: FACES.index(c) for d, c in zip(DIRS, "SENW")}   # player.facing
BEATS = ("idle", "walk_a", "walk_b")
LEVELS = (0, 2, 3)
MAX = "MAX"
SRC = "".join((ROOT / "src/render" / f).read_text() for f in (
    "sprites_gen.c", "sprites_motion_gen.c", "sprites_ascended_gen.c",
    "sprites_ascended_motion_gen.c", "sprites_hero_dir_gen.c", "solmar_art.c"))


def art(name):
    m = re.search(rf"const u8 {name}\[\d+\] = \{{([^}}]+)", SRC)
    assert m, f"no art called {name}"
    return bytes(int(v, 16) for v in re.findall(r"0x(..)", m[1]))


def grid(data):
    """2bpp tiles (TL, TR, BL, BR or a strip's L, R) as rows of 16 pixels."""
    rows = []
    for t in range(0, len(data), 32):
        for y in range(8):
            rows.append(tuple((data[t + side * 16 + y * 2] >> x & 1)
                              | (data[t + side * 16 + y * 2 + 1] >> x & 1) << 1
                              for side in (0, 1) for x in range(7, -1, -1)))
    return tuple(rows)


def mirror(g):
    return tuple(r[::-1] for r in g)


def drawn(hero):
    """{(tier, direction): the frames that may show}."""
    profile = hero in ("sauran", "corvin")
    views = ("side", "down", "up") if profile else ("down", "side", "up")   # by rank
    rows = [bytes(int(v, 16) for v in re.findall(r"0x(..)", line))
            for line in gear.build().splitlines() if "0x" in line]
    at = HEROES.index(hero) * len(LEVELS) * 9
    out = {}
    for level, tier in enumerate(LEVELS):
        for rank, view in enumerate(views):
            frames = set()
            for beat, name in enumerate(BEATS):
                if hero == "solmar":
                    stem = f"solmar_{name}" if not rank else f"solmar_{view}_{name}"
                elif rank:
                    stem = f"sprite_hero_{hero}_{view}_{name}"
                else:
                    stem = f"sprite_class_{hero}" + ("" if name == "idle" else "_" + name)
                top = rows[at + level * 9 + rank * 3 + beat]
                frames.add(grid(top + art(stem)[32:]))
            put(out, tier, view, frames)
    for rank, view in enumerate(views):
        stem = {("solmar", 0): "solmar_ascended", ("solmar", 1): f"solmar_{view}_ascended"}.get(
            (hero, min(rank, 1))) or (f"sprite_hero_{hero}_{view}_ascended" if rank else f"sprite_class_{hero}_ascended")
        whole, step = grid(art(stem)), grid(art(stem + "_step"))
        lower = (step, whole[8:]) if view == "side" else (step, mirror(step))
        put(out, MAX, view, {whole[:8] + low for low in lower} | {whole})
    return out


def put(out, tier, view, frames):
    if view == "side":
        out[tier, "right"] = frames
        out[tier, "left"] = {mirror(g) for g in frames}
    else:
        out[tier, view] = frames


def shown(pb):
    """The hero's 16x16 as the screen shows it, or None between two draws."""
    m = pb.memory
    oam = [tuple(m[0xFE00 + s * 4 + k] for k in range(4)) for s in range(4)]
    y0, x0 = oam[0][:2]
    if not y0 or [(y - y0, x - x0) for y, x, _t, _p in oam] != [(0, 0), (0, 8), (8, 0), (8, 8)]:
        return None
    g = [[0] * 16 for _ in range(16)]
    for s, (_y, _x, tile, prop) in enumerate(oam):
        if prop & 0x08:
            return None
        data = bytes(m[0, 0x8000 + tile * 16 + i] for i in range(16))
        for y in range(8):
            for x in range(8):
                sx = x if prop & 0x20 else 7 - x
                sy = 7 - y if prop & 0x40 else y
                g[(s >> 1) * 8 + y][(s & 1) * 8 + x] = (data[sy * 2] >> sx & 1) | (data[sy * 2 + 1] >> sx & 1) << 1
    return tuple(map(tuple, g))


def walk(pb, tier):
    m, out = pb.memory, {}
    for d in DIRS:
        seen, turned = {}, 0
        pb.button_press(d)
        for _ in range(80):
            pb.tick()
            m[PLAYER + 15] = 0
            m[PLAYER + 2] = m[PLAYER + 1]
            for i in range(32):                 # nobody may touch them: hurt has one view
                if m[aw_en + i * 28] in (1, 2):
                    m[aw_en + i * 28] = m[aw_en + i * 28 + 1] = 0
            if tier == MAX:
                m[TRANSFORM] = 100              # hold the 18 s form open
            # An attack holds the old facing for a moment; then they turn, and
            # the picture follows within two draws.
            turned = turned + 1 if m[PLAYER + 13] == FACE[d] else 0
            g = shown(pb)
            if g and turned > 4:
                seen[g] = seen.get(g, 0) + 1
        pb.button_release(d)
        pb.tick(4)
        assert sum(seen.values()) > 30, f"never turned {d}"
        out[d] = seen
    return out


aw_en = addr("_entities")


def check(hero, attack, sheet, bad):
    pb = sv.start_run(attack) if hero == "solmar" else boot(attack)
    m = pb.memory
    pb.tick(30)
    want = drawn(hero)
    caller = sv.Caller16(pb)
    for tier in (*LEVELS, MAX):
        if tier == MAX:
            m[PLAYER + 4], m[PLAYER + 19] = m[PLAYER + 3], 0
            pb.button_press("a")
            pb.button_press("b")
            pb.tick()
            pb.button_release("a")
            pb.button_release("b")
            for _ in range(12):
                if m[TRANSFORM]:
                    break
                pb.tick()
            assert m[TRANSFORM], f"{hero}: no MAX form"
            pb.tick(20)
        else:
            caller.call(sv.GEAR_ART, (tier, 1), (0, 1))
        seen = walk(pb, tier)
        tag = f"{hero}{f' ({HEROES[attack]} attack)' if hero == 'solmar' else ''}, {tier if tier == MAX else f'tier {tier}'}"
        for d in DIRS:
            wrong = [g for g in seen[d] if g not in want[tier, d]]
            if wrong:
                other = [x for x in DIRS if x != d and wrong[0] in want[tier, x]]
                bad.append(f"{tag}: walking {d} shows {f'the {other[0]} view' if other else 'art of no direction'}")
            if len(seen[d]) < 2:
                bad.append(f"{tag}: walking {d} shows {len(seen[d])} frame(s)")
        for i, a in enumerate(DIRS):
            for b in DIRS[i + 1:]:
                if set(seen[a]) & set(seen[b]):
                    bad.append(f"{tag}: {a} and {b} share a frame")
        if {mirror(g) for g in seen["right"]} != set(seen["left"]):
            bad.append(f"{tag}: left is not right mirrored")
        pal = [m[sv.ts.OBJ_PAL + 8 + 2 * i] | m[sv.ts.OBJ_PAL + 9 + 2 * i] << 8 for i in range(4)]
        sheet.append((tag, {d: sorted(seen[d], key=lambda g: -seen[d][g])[:3] for d in DIRS}, pal))
    pb.stop(save=False)
    print(f"ok   {hero}{'' if hero != 'solmar' else ', ' + HEROES[attack] + ' attack'}" if not any(
        b.startswith(hero) for b in bad) else f"FAIL {hero}", flush=True)


def save_sheet(path, sheet):
    from PIL import Image, ImageDraw
    s, cell = 3, 16 * 3 + 4
    im = Image.new("RGB", (150 + 12 * cell + 30, 16 + len(sheet) * cell), (74, 92, 58))
    d = ImageDraw.Draw(im)
    for k, name in enumerate(DIRS):
        d.text((150 + k * (3 * cell + 10), 2), name, fill="white")
    for r, (tag, seen, pal) in enumerate(sheet):
        d.text((4, 16 + r * cell + 14), tag.replace(" attack)", ")"), fill="white")
        rgb = [tuple((c >> sh & 31) * 255 // 31 for sh in (0, 5, 10)) for c in pal]
        for k, name in enumerate(DIRS):
            for f, g in enumerate(seen[name]):
                x0, y0 = 150 + k * (3 * cell + 10) + f * cell, 16 + r * cell
                for y, row in enumerate(g):
                    for x, v in enumerate(row):
                        if v:
                            im.paste(rgb[v], (x0 + x * s, y0 + y * s, x0 + x * s + s, y0 + y * s + s))
    im.save(path)


def main():
    bad, sheet = [], []
    for hero in range(5):
        check(HEROES[hero], hero, sheet, bad)
    for attack in (0, 1, 4):          # front-first, profile, and slots that wrap round
        check("solmar", attack, sheet, bad)
    if "--sheet" in sys.argv:
        save_sheet(sys.argv[sys.argv.index("--sheet") + 1], sheet)
    for b in bad:
        print("    ", b)
    assert not bad, f"{len(bad)} wrong walks"
    print("PASS: six heroes, every gear look and the MAX form, turn the way they walk")


if __name__ == "__main__":
    main()
