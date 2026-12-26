#!/usr/bin/env python3
"""Live-ROM contract for huge boss wrecks (#1443).

After a real kill, a huge Golem's statue (stage 6) and a huge Hydra's coil
(stage 7) stay in the arena redrawn as their wrecks
(src/game/boss_wreck.c, art from scripts/gen_boss_wreck_art.py):
  - the collapse slumps the live body into the floor before it breaks: some
    frame shows the box's top row as floor while live body tiles remain;
  - once it settles, every body cell shows the wreck map's ids and attrs,
    the rest of the box is floor, and the VRAM tile data behind those ids is
    the wreck's, not the live body's (the shapes change, not only colours);
  - it stays so for ten seconds: no arrival card of the room before runs out
    over it (a warp from a room whose card is still up, as enter_boss does);
  - the wreck does not collide: the hero walks north through the box;
  - the wreck draws in BG palette 2, which nothing else in the arena uses
    (the live body's 5 is the HUD's, and turned the dead body purple);
  - a redraw of the same arena (the Pack round trip) keeps the wreck, and
    puts back exactly what the collapse left;
  - 600 frames on, palette 2 still holds the wreck's colours.
"""
import re
import sys
from pathlib import Path

from test_boss_identity import PL, addr, enter_boss, put16
from quintra_vram import vram

ROOT = Path(__file__).resolve().parent.parent
GEN = (ROOT / "src/render/boss_wreck_gen.c").read_text()
GEN_H = (ROOT / "src/render/boss_wreck_gen.h").read_text()
ROOM_W = 20
TILE_IDS = list(range(40, 55)) + list(range(9, 21)) + list(range(55, 64))
EN = addr("_entities")
TILEMAP = addr("_room_tilemap")
SHOTS = ROOT / "tmp"
BGT_DOOR = 3        # render/tiles.h
BGPAL_CRACK = 4     # render/tiles.h, the amber slot
DIR_N = 0           # game/run_state.h
QSTATUS_BLIND = 5   # game/status.h


def array(name):
    body = re.search(rf"{name}\[\d+\] = \{{(.*?)\}};", GEN, re.S).group(1)
    return [int(v, 16) for v in re.findall(r"0x([0-9A-F]{2})", body)]


def boss_art(name):
    w = int(re.search(rf"#define BW_{name.upper()}_W (\d+)", GEN_H).group(1))
    h = int(re.search(rf"#define BW_{name.upper()}_H (\d+)", GEN_H).group(1))
    p = f"bw_{name}"
    count = int(re.search(rf"{p}_count = (\d+);", GEN).group(1))
    return dict(w=w, h=h, x0=(28 - w) // 2, y0=1, count=count,
                tiles=array(f"{p}_tiles"), map=array(f"{p}_map"),
                attr=array(f"{p}_attr"), live_map=array(f"{p}_live_map"))


def ent16(pb, e, off):
    return pb.memory[e + off] | pb.memory[e + off + 1] << 8


def cell(pb, x, y):
    return (vram(pb, 0, 0x9800 + y * 32 + x), vram(pb, 1, 0x9800 + y * 32 + x))


def box(pb, art):
    return [cell(pb, art["x0"] + x, art["y0"] + y)
            for y in range(art["h"]) for x in range(art["w"])]


def tile_bytes(pb, tid):
    # BG tile data: $8000 addressing when LCDC bit 4 is set, else $8800
    # (ids under 128 at $9000).
    base = 0x8000 if pb.memory[0xFF40] & 0x10 else 0x9000
    return vram(pb, 1, base + tid * 16, base + tid * 16 + 16)


def hold_safe(pb):
    pb.memory[PL + 2] = max(pb.memory[PL + 2], 10)   # the probe must not die


def clear_hostile_shots(pb):
    for i in range(32):
        e = EN + i * 28
        if pb.memory[e] == 1 and not pb.memory[e + 1] & 0x10:
            pb.memory[e] = pb.memory[e + 1] = 0


def kill(pb, boss, stage, art, frames):
    """Shoot the boss down from 1 HP; `frames` collects each box after the kill."""
    pb.memory[boss + 14] = 1
    if stage == 6:
        # #1583: 1 HP is the Sun Golem's Act IV, whose change adds phase HP
        # back. Let the act settle, then set 1 HP again.
        for _ in range(8):
            hold_safe(pb)
            pb.tick()
        pb.memory[boss + 14] = 1
    hydra_head = None
    if stage == 7:
        import test_huge_hydra as th
        from quintra_harkstone import keep_open
        hydra_head = th.head
        keep_open(pb, 7)     # #1659: the idle heads are shut
    dead_at = None
    for f in range(900):
        hold_safe(pb)
        if dead_at is None:
            pb.memory[boss + 14] = 1    # an act's refill (#1659) must not lift it
        clear_hostile_shots(pb)
        if dead_at is None:
            if hydra_head:   # only the heads take hits (#1306)
                x, y = hydra_head(pb, 1)[0], hydra_head(pb, 1)[1]
                put16(pb, PL + 9, x)
                put16(pb, PL + 11, min(y + 40, 112))
            else:            # under the core, firing up into the statue
                put16(pb, PL + 9, ent16(pb, boss, 3) + 8)
                put16(pb, PL + 11, min(ent16(pb, boss, 7) + 48, 112))
            if f % 2 == 0:
                pb.button_press("up")
                pb.button_press("a")
            else:
                pb.button_release("a")
                pb.button_release("up")
        pb.tick()
        # The kill frees the slot, and a reward pickup may take it at once.
        if dead_at is None and (not (pb.memory[boss + 1] & 1) or pb.memory[boss] != 2
                                or pb.memory[boss + 17] != 1):
            dead_at = f
            pb.button_release("a")
            pb.button_release("up")
        if dead_at is not None:
            frames.append(box(pb, art))
            if f - dead_at >= 120:
                return
    raise AssertionError(f"stage {stage}: the boss never fell")


def check(stage, name):
    art = boss_art(name)
    pb, boss = enter_boss(stage, keep_open=True)
    try:
        live = box(pb, art)
        live_ids = {t for t, _ in live if t in TILE_IDS}
        assert live_ids, f"{name}: no live body on screen before the kill"
        frames = []
        kill(pb, boss, stage, art, frames)
        floor = [pb.memory[TILEMAP + (art["y0"] + y) * ROOM_W + art["x0"] + x]
                 for y in range(art["h"]) for x in range(art["w"])]

        # 1. The slump: a frame where the box's top row is all floor while
        # live body ids are still drawn lower down.
        w = art["w"]
        top_live = any(art["live_map"][i] for i in range(w))
        slumped = any(all(fr[i][0] == floor[i] for i in range(w))
                      and any(t in live_ids for t, _ in fr[w:])
                      for fr in frames[:60])
        if top_live:
            assert slumped, f"{name}: the body never slumped before it broke"

        # 2. The settled wreck: wreck cells as authored, the rest floor.
        settled = box(pb, art)
        for i, (t, a) in enumerate(settled):
            at = (art["x0"] + i % w, art["y0"] + i // w)
            if art["map"][i]:
                assert (t, a) == (art["map"][i], art["attr"][i]), (
                    f"{name}: wreck cell {at} is {(t, a)}, want {(art['map'][i], art['attr'][i])}")
            else:
                assert t == floor[i], f"{name}: box cell {at} is tile {t}, not the floor {floor[i]}"
        # ...and the tile data behind the ids is the wreck's.
        for k in range(art["count"]):
            got = tile_bytes(pb, TILE_IDS[k])
            assert got == art["tiles"][16 * k:16 * k + 16], (
                f"{name}: VRAM tile {TILE_IDS[k]} is not wreck tile {k}")
        assert settled != live, f"{name}: the box still shows the live body"
        # The wreck's palette (BG 2) is its own: nothing else on the arena
        # map uses it, and it holds the floor shade plus the boss's ramp.
        # Only the arena's own columns: its world width plus the one
        # shake-overscan column (tiles_colossus.c); the map's other columns
        # never scroll into view.
        def pal2_users():
            cols = min(32, (pb.memory[addr("_room_world_width")] >> 3) + 1)
            return [(x, y) for y in range(18) for x in range(cols)
                    if not (art["x0"] <= x < art["x0"] + w and art["y0"] <= y < art["y0"] + art["h"])
                    and vram(pb, 1, 0x9800 + y * 32 + x) & 7 == 2]
        others = pal2_users()
        assert not others, f"{name}: arena cells outside the wreck use its palette 2: {others[:6]}"
        want_pal2 = wreck_palette(pb, stage)
        assert pal2(pb) == want_pal2, f"{name}: palette 2 is {pal2(pb)}, want the wreck's {want_pal2}"

        SHOTS.mkdir(exist_ok=True)
        pb.screen.image.save(SHOTS / f"boss-wreck-{name}.png")

        for f in range(600):
            hold_safe(pb)
            pb.tick()
            now = box(pb, art) if f % 4 == 0 else settled
            lost = [(art["x0"] + i % w, art["y0"] + i // w) for i in range(len(now)) if now[i] != settled[i]]
            assert not lost, f"{name}: {f + 1} frames after it settled the wreck changed at {lost[:6]}"

        # 3. No collision: walk north from under the box to its top half.
        put16(pb, PL + 9, art["x0"] * 8 + w * 4 - 8)
        put16(pb, PL + 11, (art["y0"] + art["h"]) * 8 + 8)
        pb.button_press("up")
        for _ in range(art["h"] * 8 + 20):
            hold_safe(pb)
            pb.tick()
        pb.button_release("up")
        y = ent16(pb, PL, 11)
        assert y + 8 < (art["y0"] + art["h"] // 2) * 8, (
            f"{name}: the hero stopped at y={y} under the wreck (it collides)")

        # 4. A redraw of the same arena keeps the wreck, cell for cell. The
        # map can point the route at a door of the cleared arena
        # (dungeon_director_refresh_route); with one set, that door must not
        # take the wreck's palette 2 either.
        pb.memory[addr("_room_objective_dir")] = DIR_N
        put16(pb, PL + 9, art["x0"] * 8 + w * 4 - 8)
        put16(pb, PL + 11, (art["y0"] + art["h"]) * 8 + 16)
        for _ in range(10):
            pb.tick()
        for btn in ("start", "start"):
            pb.button_press(btn)
            for _ in range(4):
                pb.tick()
            pb.button_release(btn)
            for _ in range(60):
                pb.tick()
        again = box(pb, art)
        assert again == settled, (
            f"{name}: the redraw changed the wreck at "
            f"{[(art['x0'] + i % w, art['y0'] + i // w) for i in range(len(again)) if again[i] != settled[i]][:6]}")
        others = pal2_users()
        assert not others, f"{name}: after the redraw, arena cells outside the wreck use palette 2: {others[:6]}"
        north = [vram(pb, 1, 0x9800 + x) & 7 for x in range(min(32, ROOM_W))
                 if pb.memory[TILEMAP + x] == BGT_DOOR]
        assert north and all(v == BGPAL_CRACK for v in north), (
            f"{name}: the objective (north) door's palettes are {north}, want amber {BGPAL_CRACK}")
        assert pal2(pb) == want_pal2, f"{name}: after the redraw palette 2 is {pal2(pb)}"

        # 5. The loaders that put the stage's palette 2 back (here Blind
        # wearing off, room_status_blind_visual) leave the wreck's.
        pb.memory[addr("_player_status_kind")] = QSTATUS_BLIND
        pb.memory[addr("_player_status_ticks")] = 3
        for _ in range(600):
            hold_safe(pb)
            pb.tick()
        assert pb.memory[addr("_player_status_kind")] == 0, f"{name}: Blind never wore off"
        assert pal2(pb) == want_pal2, (
            f"{name}: palette 2 under the wreck became {pal2(pb)} (want {want_pal2}) after Blind")
        assert box(pb, art) == settled, f"{name}: the wreck changed in the 600 frames after the redraw"
        pb.screen.image.save(SHOTS / f"boss-wreck-{name}-later.png")
        print(f"[boss-wreck] {name}: slumped, settled into {sum(1 for v in art['map'] if v)} wreck cells "
              f"({art['count']} tiles), walkable, kept by a redraw")
    finally:
        pb.stop(save=False)


def pal2(pb):
    sh = addr("_palette_bg_shadow") + 2 * 8
    return [pb.memory[sh + k] | pb.memory[sh + k + 1] << 8 for k in range(0, 8, 2)]


def wreck_palette(pb, stage):
    """BG 2 while a wreck stands: the arena floor shade, then the boss's
    ramp (boss_wreck.c load_palette). Both tables are in bank 0."""
    floor = addr("_boss_arena_floor_palette") + 2 * 2
    ramp = addr("_boss_stage_pal") + stage * 8
    rd = lambda a: pb.memory[a] | pb.memory[a + 1] << 8
    return [rd(floor)] + [rd(ramp + 2 * k) for k in (1, 2, 3)]


def main():
    check(6, "golem")
    check(7, "hydra")
    print("[boss-wreck] PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
