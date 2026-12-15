#!/usr/bin/env python3
"""Corvin's Feather Shuriken and Picsean's Bubble Bolt have their own shapes (#508).

docs/obj-slot-audit-2026-12-11.md option 1, as #731 did for enemy shots:
two frames each in OBJ VRAM bank 1 tiles 19-22 (Basilisk fire-pose tiles),
loaded on room entry with the enemy shapes. Live ROM, stage 1 court:

  * bank-1 tiles 19-22 hold the authored art (hshot_art in
    src/render/enemy_shot_art.c);
  * a shuriken (projectile_spawn_player kind 11) spins through tiles 19
    and 20, a bubble (kind 9) wobbles through 21 and 22, each with the
    palette's VRAM-bank bit set and drawn that way in OAM; the palette row
    stays 2 (#689's per-class colour);
  * a plain bullet (kind 0, the control) keeps the shared bank-0 shimmer;
  * a Basilisk arriving mid-room takes tiles 10-25 back: a shuriken in
    flight turns into the shared bullet with the bank bit cleared, and a
    new one is the shared bullet.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_enemy_shot_shapes import (  # noqa: E402
    ENTITIES, ENT, ENT_PROJECTILE, EF_ACTIVE, EF_PLAYER_PROJ, ENEMY_SPAWN,
    ESHOT_TILE_ADDR, MAX_ENTITIES, PLAYER, SEED, SPR_BULLET_B, SUN_BASILISK,
    Caller, get16)
from test_stage_archetypes import addr, generated_room  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ART = ROOT / "src/render/enemy_shot_art.c"
PSPAWN = addr("_projectile_spawn_player")
HSHOT_TILE, STAR, BUBBLE = 19, 19, 21
SPR_BULLET = 28
KIND_BULLET, KIND_BUBBLE, KIND_SHURIKEN = 0, 9, 11
FAIL = []


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


def authored_art():
    body = re.search(r"hshot_art\[[^\]]*\] = \{(.*?)\};", ART.read_text(), re.S)
    data = [int(h, 16) for h in re.findall(r"0x([0-9A-Fa-f]{2})", body.group(1))]
    assert len(data) == 4 * 16, f"{len(data)} art bytes"
    return data


def fire(pb, caller, kind):
    """A player shot of `kind` flying right from the hero; its entity base."""
    for dx, dy in ((1, 0), (-1, 0), (0, -1), (0, 1)):
        idx = caller.call(PSPAWN, (dx, 1), (dy, 1), (1, 1), (kind, 1))
        if idx < MAX_ENTITIES:
            e = ENTITIES + idx * ENT
            if pb.memory[e] == ENT_PROJECTILE and pb.memory[e + 1] & EF_PLAYER_PROJ:
                return e
    raise AssertionError(f"no kind-{kind} shot spawned")


def watch(pb, e, frames=10):
    """(tile, palette) of the shot each frame while it lives, plus whether an
    OAM entry drew each tile from VRAM bank 1."""
    seen, drawn = [], set()
    for _ in range(frames):
        pb.memory[PLAYER + 15] = 120
        pb.tick()
        if not (pb.memory[e] == ENT_PROJECTILE and pb.memory[e + 1] & EF_ACTIVE):
            break
        seen.append((pb.memory[e + 12], pb.memory[e + 13]))
        for i in range(40):
            y, x, t, a = (pb.memory[0xFE00 + i * 4 + k] for k in range(4))
            if 0 < y < 160 and 0 < x < 168 and a & 0x08:
                drawn.add(t)
    return seen, drawn


def clear_shots(pb):
    for i in range(MAX_ENTITIES):
        e = ENTITIES + i * ENT
        if pb.memory[e] == ENT_PROJECTILE:
            pb.memory[e + 1] = 0


def main() -> int:
    art = authored_art()
    pb = generated_room(0, SEED, keep_running=True)
    try:
        caller = Caller(pb)
        pb.tick(30)
        check(pb.memory[ESHOT_TILE_ADDR] != SPR_BULLET_B,
              "shapes are loaded in the stage 1 court (no Basilisk)")
        vram = [pb.memory[1, 0x8000 + HSHOT_TILE * 16 + i] for i in range(4 * 16)]
        check(vram == art, "bank-1 tiles 19-22 hold the hero shot art")

        for kind, base, name in ((KIND_SHURIKEN, STAR, "shuriken"),
                                 (KIND_BUBBLE, BUBBLE, "bubble")):
            clear_shots(pb)
            e = fire(pb, caller, kind)
            seen, drawn = watch(pb, e)
            tiles = {t for t, _ in seen}
            check(tiles == {base, base + 1},
                  f"{name}: animates through tiles {base}-{base + 1} ({sorted(tiles)})")
            check(all(p == 0x0A for _, p in seen),
                  f"{name}: palette 2 with the bank-1 bit ({sorted({p for _, p in seen})})")
            check({base, base + 1} <= drawn,
                  f"{name}: both frames reach OAM from bank 1 ({sorted(drawn)})")

        clear_shots(pb)
        e = fire(pb, caller, KIND_BULLET)
        seen, _ = watch(pb, e)
        check({t for t, _ in seen} == {SPR_BULLET, SPR_BULLET_B}
              and all(p == 0x02 for _, p in seen),
              f"a plain bullet keeps the shared bank-0 shimmer ({sorted(set(seen))})")

        # A Basilisk arriving mid-room loads its poses over tiles 10-25.
        clear_shots(pb)
        e = fire(pb, caller, KIND_SHURIKEN)
        hx, hy = get16(pb, PLAYER + 9), get16(pb, PLAYER + 11)
        slot = caller.call(ENEMY_SPAWN, (SUN_BASILISK, 1),
                           (max(1, (hx - 48) // 8), 1), (max(1, hy // 8), 1))
        check(slot < MAX_ENTITIES, f"a Basilisk spawned ({slot})")
        for _ in range(120):
            pb.memory[PLAYER + 15] = 120
            pb.tick()
            if pb.memory[ESHOT_TILE_ADDR] == SPR_BULLET_B:
                break
        check(pb.memory[ESHOT_TILE_ADDR] == SPR_BULLET_B, "the Basilisk took the tiles back")
        # The swap lands within a frame or two of the tiles going back; how
        # many depends on the room's CPU load (#1176 added a frame), so
        # poll instead of checking one fixed frame.
        for _ in range(6):
            pb.tick()
            if not (pb.memory[e] == ENT_PROJECTILE and pb.memory[e + 1] & EF_ACTIVE):
                break
            if pb.memory[e + 12] in (SPR_BULLET, SPR_BULLET_B):
                break
        if pb.memory[e] == ENT_PROJECTILE and pb.memory[e + 1] & EF_ACTIVE:
            t, p = pb.memory[e + 12], pb.memory[e + 13]
            check(t in (SPR_BULLET, SPR_BULLET_B) and not p & 0x08,
                  f"the shuriken in flight became the shared bullet (tile {t}, palette {p:#04x})")
        e = fire(pb, caller, KIND_SHURIKEN)
        seen, _ = watch(pb, e, 4)
        check(seen and all(t in (SPR_BULLET, SPR_BULLET_B) and not p & 0x08 for t, p in seen),
              f"a new shuriken in a Basilisk room is the shared bullet ({seen})")
        pb.screen.image.save(ROOT / "tmp" / "hshot-basilisk.png")
    finally:
        pb.stop(save=False)
    if FAIL:
        print(f"[hshot] FAIL {len(FAIL)}: " + "; ".join(FAIL))
        return 1
    print("[hshot] PASS shuriken spins (19-20) and bubble wobbles (21-22) from bank 1 "
          "in each class's palette; plain bullets unchanged; a Basilisk room falls back")
    return 0


if __name__ == "__main__":
    sys.exit(main())
