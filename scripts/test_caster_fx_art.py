#!/usr/bin/env python3
"""Caster FX art (#1304): the Hex Walker's wave head and trail, its aim
spark and the ring bead draw their own art from OBJ VRAM bank 1, tiles
26-29, borrowed from the Basilisk blast.

In a generated stage-1 court (real room entry):
- room entry left bas_art_have 0 (cfx_loaded is derived from it) and wrote the four tiles into bank 1 26-29,
  byte for byte as src/render/caster_fx_art.c authors them;
- a Hex Walker's tell shows the aim spark (28), its wave is the head (26)
  with the trail (27) behind it, and its ring throws four beads (29). Every
  one has palette 3 with the bank-1 bit, and reaches OAM from bank 1;
Then a Sun Basilisk arrives and takes tiles 26-39: bas_art_have turns nonzero, an
orphaned wave in flight (its walker gone) goes back to the shared head
(158, bank 0) on the frame of the load, and the next
tell, wave and trail use the shared tiles (32, 158, 159) in palette 3.

    PYTHONPATH=scripts/quintra_sitecustomize uv run --with "pyboy==2.7.0" \\
        python scripts/test_caster_fx_art.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from quintra_tmp import tmp_path
from test_enemy_shot_shapes import Caller, get16, ENEMY_SPAWN, SUN_BASILISK
from test_stage_archetypes import addr, generated_room, ROOM_W, ROOM_H, TM

ROOT = Path(__file__).resolve().parent.parent
ART = ROOT / "src/render/caster_fx_art.c"
ENTITIES, PLAYER = addr("_entities"), addr("_player")
BAS_ART_HAVE = addr("_bas_art_have")   # cfx_loaded == (bas_art_have == 0)
NM_BUSY = addr("_new_monsters_busy")
ENT, MAX_ENTITIES = 28, 32
ENT_PROJECTILE, ENT_ENEMY, ENT_FX = 1, 2, 4
EF_ACTIVE, EF_PLAYER_PROJ = 0x01, 0x10
OFF_TILE, OFF_PAL, OFF_ID, OFF_AI1, OFF_AI2, OFF_AUX = 12, 13, 17, 18, 19, 23
ENEMY_HEX_WALKER, HEX_WALK, PROJ_AUX_HEX_WAVE = 36, 48, 0xE2
HEAD, TRAIL, SPARK, BEAD = 26, 27, 28, 29
OLD_HEAD, OLD_TRAIL, OLD_SPARK = 158, 159, 32
PAL_ART, PAL_OLD = 0x0B, 0x03
WALKABLE = {1, 3, 19, 20, 23, 33}
SEED = 0xCAFE1234
SHOTS = tmp_path("caster-fx")


def authored_art():
    body = re.search(r"caster_fx_tiles\[[^\]]*\] = \{(.*?)\};", ART.read_text(), re.S)
    data = [int(h, 16) for h in re.findall(r"0x([0-9A-Fa-f]{2})", body.group(1))]
    assert len(data) == 4 * 16, f"{len(data)} art bytes"
    return data


def live(pb, kind):
    for i in range(MAX_ENTITIES):
        e = ENTITIES + i * ENT
        if pb.memory[e] == kind and pb.memory[e + 1] & EF_ACTIVE:
            yield e


def clear_room(pb):
    """Despawn the court's own enemies and hostile shots, so only the
    walker draws FX tiles."""
    for kind in (ENT_ENEMY, ENT_PROJECTILE, ENT_FX):
        for e in list(live(pb, kind)):
            if kind == ENT_PROJECTILE and pb.memory[e + 1] & EF_PLAYER_PROJ:
                continue
            pb.memory[e + 1] = 0


def open_lane(pb):
    """A floor row with ten walkable tiles in a row, away from the rails:
    (tile x, tile y) of its west end."""
    tiles = [pb.memory[TM + i] for i in range(ROOM_W * ROOM_H)]
    for y in range(3, ROOM_H - 3):
        for x in range(2, ROOM_W - 11):
            if all(tiles[y * ROOM_W + x + k] in WALKABLE for k in range(10)) and \
               all(tiles[(y - 1) * ROOM_W + x + k] in WALKABLE for k in range(10)):
                return x, y
    raise AssertionError("no open ten-tile lane in this court")


def put16(pb, at, v):
    pb.memory[at] = v & 0xFF
    pb.memory[at + 1] = (v >> 8) & 0xFF


def hold(pb, hx, hy):
    put16(pb, PLAYER + 9, hx)
    put16(pb, PLAYER + 11, hy)
    pb.memory[PLAYER + 15] = 120
    pb.memory[PLAYER + 1] = pb.memory[PLAYER + 2] = 40
    pb.memory[NM_BUSY] = 1


def in_oam(pb, tile):
    """Attr of a visible OAM entry drawing `tile`, or None."""
    for i in range(40):
        y, x, t, a = (pb.memory[0xFE00 + i * 4 + k] for k in range(4))
        if 0 < y < 160 and 0 < x < 168 and t == tile:
            return a
    return None


def spawn_walker(pb, caller, tx, ty):
    slot = caller.call(ENEMY_SPAWN, (ENEMY_HEX_WALKER, 1), (tx, 1), (ty, 1))
    assert slot < MAX_ENTITIES, f"Hex Walker did not spawn ({slot})"
    e = ENTITIES + slot * ENT
    assert pb.memory[e + OFF_ID] == ENEMY_HEX_WALKER
    return e


def watch_cast(pb, e, hx, hy, label, frames=60):
    """Start the tell and watch it through the wave: the tiles and palettes
    seen for the spark, head and trail, and whether each reached OAM in
    bank 1 (attr bit 3)."""
    pb.memory[e + OFF_AI2] = 0
    pb.memory[e + OFF_AI1] = HEX_WALK - 1
    seen = {"spark": set(), "head": set(), "trail": set(), "oam": {}}
    shots, pending = set(), []
    for f in range(frames):
        hold(pb, hx, hy)
        pb.tick()
        for fx in live(pb, ENT_FX):
            t, p = pb.memory[fx + OFF_TILE], pb.memory[fx + OFF_PAL]
            if t in (SPARK, OLD_SPARK):
                seen["spark"].add((t, p))
            if t in (TRAIL, OLD_TRAIL):
                seen["trail"].add((t, p))
        for s in live(pb, ENT_PROJECTILE):
            if pb.memory[s + OFF_AUX] == PROJ_AUX_HEX_WAVE:
                seen["head"].add((pb.memory[s + OFF_TILE], pb.memory[s + OFF_PAL]))
        for t in (SPARK, OLD_SPARK, HEAD, OLD_HEAD, TRAIL, OLD_TRAIL):
            a = in_oam(pb, t)
            if a is not None:
                seen["oam"][t] = a
        # Evidence frames: the screen a frame after OAM first holds each
        # (the picture PyBoy returns lags the OAM it just wrote).
        for name in pending:
            pb.screen.image.save(SHOTS / f"{label}-{name}.png")
        pending = []
        for name, tiles in (("tell", (SPARK, OLD_SPARK)), ("wave", (HEAD, OLD_HEAD))):
            out = name == "tell" or any(
                get16(pb, w + 3) - get16(pb, e + 3) >= 20 for w in live(pb, ENT_PROJECTILE)
                if pb.memory[w + OFF_AUX] == PROJ_AUX_HEX_WAVE)
            if name not in shots and out and any(in_oam(pb, t) is not None for t in tiles):
                shots.add(name)
                pending.append(name)
    return seen


FAILS: list[str] = []


def check(ok, what):
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        FAILS.append(what)


def main() -> int:
    SHOTS.mkdir(parents=True, exist_ok=True)
    art = authored_art()
    pb = generated_room(0, SEED, keep_running=True)
    try:
        caller = Caller(pb)
        pb.tick(30)
        print("[caster-fx] room entry")
        check(pb.memory[BAS_ART_HAVE] == 0, "room entry: no Basilisk art, so the caster art is loaded")
        vram = [pb.memory[1, 0x8000 + HEAD * 16 + i] for i in range(4 * 16)]
        check(vram == art, "bank-1 tiles 26-29 hold the authored art")

        clear_room(pb)
        tx, ty = open_lane(pb)
        wx = tx * 8
        hx, hy = wx + 56, ty * 8 - 9          # due east, as test_wizrobe_casters
        e = spawn_walker(pb, caller, tx, ty)
        hold(pb, hx, hy)
        pb.tick(2)

        print("[caster-fx] the art")
        seen = watch_cast(pb, e, hx, hy, "art")
        check(seen["spark"] == {(SPARK, PAL_ART)}, f"aim spark tile 28, bank 1: {seen['spark']}")
        check(seen["head"] == {(HEAD, PAL_ART)}, f"wave head tile 26, bank 1: {seen['head']}")
        check(seen["trail"] == {(TRAIL, PAL_ART)}, f"trail tile 27, bank 1: {seen['trail']}")
        for t, name in ((SPARK, "spark"), (HEAD, "head"), (TRAIL, "trail")):
            a = seen["oam"].get(t)
            check(a is not None and a & 0x0F == PAL_ART, f"{name} drawn from bank 1 in palette 3 (attr {a})")

        # The ring: the hero steps in beside the walker.
        ring, ring_attr = set(), None
        for f in range(60):
            ex, ey = get16(pb, e + 3), get16(pb, e + 7)
            hold(pb, ex + 6, ey - 9)
            pb.tick()
            beads = [b for b in live(pb, ENT_FX) if pb.memory[b + OFF_TILE] in (BEAD, OLD_SPARK)]
            if beads:
                ring |= {(pb.memory[b + OFF_TILE], pb.memory[b + OFF_PAL]) for b in beads}
                if len(beads) == 4 and ring_attr is None:
                    ring_attr = in_oam(pb, BEAD)
                    pb.tick(4)
                    pb.screen.image.save(SHOTS / "art-ring.png")
        check(ring == {(BEAD, PAL_ART)}, f"ring beads tile 29, bank 1: {ring}")
        check(ring_attr is not None and ring_attr & 0x0F == PAL_ART, f"ring bead drawn from bank 1 (attr {ring_attr})")

        print("[caster-fx] a Basilisk takes the tiles")
        clear_room(pb)
        e = spawn_walker(pb, caller, tx, ty)
        # A wave in flight when the Basilisk loads.
        pb.memory[e + OFF_AI2] = 0
        pb.memory[e + OFF_AI1] = HEX_WALK - 1
        wave = None
        for _ in range(40):
            hold(pb, hx, hy)
            pb.tick()
            wave = next((s for s in live(pb, ENT_PROJECTILE)
                         if pb.memory[s + OFF_AUX] == PROJ_AUX_HEX_WAVE), None)
            if wave:
                break
        check(wave is not None and pb.memory[wave + OFF_TILE] == HEAD, "a wave is in flight with the art")
        # Orphan it: the walker is gone (so its trail tick cannot repair the
        # wave), and the wave holds still so it outlives the Basilisk load.
        pb.memory[e + 1] = 0
        if wave is not None:
            pb.memory[wave + 10] = pb.memory[wave + 11] = 0
        bx, by = tx + 9, max(1, ty - 4)
        slot = caller.call(ENEMY_SPAWN, (SUN_BASILISK, 1), (bx, 1), (by, 1))
        check(slot < MAX_ENTITIES, f"Basilisk spawned ({slot})")
        orphan = None
        for _ in range(60):
            hold(pb, hx, hy)
            pb.tick()
            if pb.memory[BAS_ART_HAVE] != 0:
                # Checked on the frame the load lands: only caster_fx_off
                # can have reverted it.
                if wave is not None and pb.memory[wave + 1] & EF_ACTIVE \
                        and pb.memory[wave + OFF_AUX] == PROJ_AUX_HEX_WAVE:
                    orphan = (pb.memory[wave + OFF_TILE], pb.memory[wave + OFF_PAL])
                break
        check(pb.memory[BAS_ART_HAVE] != 0, "the Basilisk load took the tiles (bas_art_have set)")
        check(orphan is not None and (orphan[0], orphan[1] & 0x08) == (OLD_HEAD, 0),
              f"an orphaned wave in flight went back to the shared head in bank 0: {orphan}")
        # Keep the Basilisk out of the picture: it only had to load.
        pb.memory[ENTITIES + slot * ENT + 1] = 0
        for w in list(live(pb, ENT_PROJECTILE)):
            if pb.memory[w + OFF_AUX] == PROJ_AUX_HEX_WAVE:
                pb.memory[w + 1] = 0
        e = spawn_walker(pb, caller, tx, ty)
        hold(pb, hx, hy)
        pb.tick(2)
        seen = watch_cast(pb, e, hx, hy, "fallback")
        check(seen["spark"] == {(OLD_SPARK, PAL_OLD)}, f"fallback spark 32 bank 0: {seen['spark']}")
        check(seen["head"] == {(OLD_HEAD, PAL_OLD)}, f"fallback head 158 bank 0: {seen['head']}")
        check(seen["trail"] == {(OLD_TRAIL, PAL_OLD)}, f"fallback trail 159 bank 0: {seen['trail']}")
    finally:
        pb.stop(save=False)
    if FAILS:
        print(f"[caster-fx] FAIL {len(FAILS)}: " + "; ".join(FAILS))
        return 1
    print(f"[caster-fx] PASS art loads into bank 1 26-29, the spark, wave, trail "
          f"and ring draw it, a Basilisk room falls back (screens in {SHOTS})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
