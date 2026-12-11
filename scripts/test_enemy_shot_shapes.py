#!/usr/bin/env python3
"""Enemy shot shapes (#508): each stage's hostile shots draw their own 8x8
shape from OBJ VRAM bank 1, tiles 10-18, borrowed from the Basilisk.

Shots spawn as the capsule (SPR_BULLET_B, bank 0); the hostile-shot update
turns them into the room's shape and keeps the palette's VRAM-bank bit in
step with the tile. For every stage (1-9), in a generated dungeon court:
- room entry loaded the nine shapes into bank 1 tiles 10-18, byte for byte
  as src/render/enemy_shot_art.c authors them;
- a shot from the real constructor (projectile_spawn_enemy_v, called
  through the banked-call trampoline) becomes that stage's tile in bank 1,
  and the drawn OAM entry has the tile, palette 3 and the bank-1 bit;
- a recolour that drops the bank bit (as Hornet volleys and Oath Arts
  write) is repaired on the next frame, keeping the new colour.
In stage 1 a real Hornet fires on its own and its shot draws the shape.
Then a Basilisk takes the tiles back: a shot already in flight and every
new shot fall back to the capsule in bank 0.
"""
import re
from pathlib import Path

from test_stage_archetypes import addr, generated_room

ROOT = Path(__file__).resolve().parent.parent
ART = ROOT / "src/render/enemy_shot_art.c"
ENTITIES = addr("_entities")
PLAYER = addr("_player")
ESHOT_TILE_ADDR = addr("_eshot_tile")
HOOK = addr("_input_poll")
BCALL = addr("___sdcc_bcall_ehl")
SPAWN = addr("_projectile_spawn_enemy_v")
ENEMY_SPAWN = addr("_enemy_spawn")
ENT, MAX_ENTITIES = 28, 32
ENT_PROJECTILE, EF_ACTIVE, EF_PLAYER_PROJ = 1, 0x01, 0x10
ESHOT_TILE, SPR_BULLET_B = 10, 29
PAL_SHAPE, PAL_PLAIN = 0x0B, 0x03
SUN_BASILISK = 42
HORNET = 2
SEED = 0xCAFE1234


def authored_art():
    body = re.search(r"eshot_art\[[^\]]*\] = \{(.*?)\};", ART.read_text(), re.S)
    data = [int(h, 16) for h in re.findall(r"0x([0-9A-Fa-f]{2})", body.group(1))]
    assert len(data) == 9 * 16, f"{len(data)} art bytes"
    return data


class Caller:
    """Queue one native banked call at the next input poll (the same
    trampoline capture_roster_sheets.py uses); returns A."""

    def __init__(self, pb):
        self.pb, self.job, self.busy, self.result = pb, None, None, None
        pb.hook_register(0, HOOK, self._hook, None)

    def _hook(self, _ctx):
        rf = self.pb.register_file
        if self.busy is not None:
            self.result = rf.A
            rf.SP = (rf.SP + self.busy) & 0xFFFF
            self.busy = None
            return
        if self.job is None:
            return
        target, args = self.job
        self.job = None
        blob = bytearray()
        for value, size in args:
            blob += (value & ((1 << (8 * size)) - 1)).to_bytes(size, "little")
        sp = rf.SP - len(blob)
        for i, b in enumerate(blob):
            self.pb.memory[sp + i] = b
        sp -= 2
        self.pb.memory[sp] = HOOK & 0xFF
        self.pb.memory[sp + 1] = HOOK >> 8
        rf.SP = sp
        rf.E = target >> 16
        rf.HL = target & 0xFFFF
        rf.PC = BCALL
        self.busy = len(blob)

    def call(self, target, *args):
        self.result = None
        self.job = (target, args)
        for _ in range(240):
            self.pb.memory[PLAYER + 15] = 120      # i-frames
            self.pb.tick()
            if self.result is not None and self.busy is None:
                return self.result
        raise AssertionError(f"call to {target:#x} never returned")


def get16(pb, at):
    v = pb.memory[at] | (pb.memory[at + 1] << 8)
    return v - 0x10000 if v & 0x8000 else v


def spawn_shot(pb, caller):
    """A hostile shot near the hero, flying away from it (so it cannot hit
    the hero and free its slot); the first spot that is not inside a wall."""
    hx, hy = get16(pb, PLAYER + 9), get16(pb, PLAYER + 11)
    for dx, dy in ((-24, 0), (24, 0), (0, -24), (0, 24), (-16, -16), (16, 16)):
        vx = (dx > 0) - (dx < 0)
        vy = (dy > 0) - (dy < 0)
        idx = caller.call(SPAWN, (hx + dx, 2), (hy + dy, 2), (vx, 1), (vy, 1),
                          (1, 1))
        assert idx < MAX_ENTITIES, f"no shot spawned ({idx})"
        e = ENTITIES + idx * ENT
        if pb.memory[e] == ENT_PROJECTILE and pb.memory[e + 1] & EF_ACTIVE:
            assert not pb.memory[e + 1] & EF_PLAYER_PROJ, "shot is player-owned"
            return e
    raise AssertionError("every spawn spot killed the shot at once")


def oam_entry(pb, tile):
    """Attr of a visible OAM entry drawing `tile` from VRAM bank 1. A bank-0
    sprite can use the same tile number (stage 5 has one at 14)."""
    for i in range(40):
        y, x, t, a = (pb.memory[0xFE00 + i * 4 + k] for k in range(4))
        if 0 < y < 160 and 0 < x < 168 and t == tile and a & 0x08:
            return a
    return None


def settle_shape(pb, e, want):
    """One or two frames for the hostile update to give the shot its shape."""
    for _ in range(3):
        pb.memory[PLAYER + 15] = 120
        pb.tick()
        if pb.memory[e + 12] == want:
            return
    raise AssertionError(f"shot kept tile {pb.memory[e + 12]}, want {want}")


def drawn_attr(pb, tile):
    for _ in range(4):
        attr = oam_entry(pb, tile)
        if attr is not None:
            return attr
        pb.tick()
    return None


def check_stage(stage, art):
    pb = generated_room(stage, SEED, keep_running=True)
    try:
        caller = Caller(pb)
        pb.tick(30)
        want = ESHOT_TILE + stage
        have = pb.memory[ESHOT_TILE_ADDR]
        if have == SPR_BULLET_B:
            raise AssertionError(f"stage {stage + 1}: shapes off on entry "
                                 "(a Basilisk court? pick another seed)")
        assert have == want, f"stage {stage + 1}: eshot_tile {have}, want {want}"
        vram = [pb.memory[1, 0x8000 + ESHOT_TILE * 16 + i] for i in range(9 * 16)]
        assert vram == art, f"stage {stage + 1}: bank-1 tiles 10-18 differ"

        e = spawn_shot(pb, caller)
        settle_shape(pb, e, want)
        pal = pb.memory[e + 13]
        assert pal == PAL_SHAPE, f"stage {stage + 1}: shot palette {pal:#04x}"
        # A bank-1 OAM entry draws the shape. The room's own shooters may
        # share the tile in their own colour (Hornets recolour to palette 4),
        # so the entity check above pins the palette, not this one.
        attr = drawn_attr(pb, want)
        assert attr is not None, f"stage {stage + 1}: shape never reached OAM"

        # A recolour without the bank bit (Hornet: palette 4; Oath Arts
        # rewrite every live shot) must not leave the shape in bank 0.
        pb.memory[e + 13] = 4
        # One tick is not always one game update: PyBoy can return mid-loop,
        # past this shot's update (#572). Give the shot up to four frames;
        # a recolour that never regains the bank still fails.
        for _ in range(4):
            pb.tick()
            if pb.memory[e + 13] == 0x0C:
                break
        assert pb.memory[e + 12] == want and pb.memory[e + 13] == 0x0C, (
            f"stage {stage + 1}: recolour left tile {pb.memory[e + 12]} "
            f"palette {pb.memory[e + 13]:#04x}")
        pb.screen.image.save(ROOT / "tmp" / f"eshot-stage{stage + 1}.png")
        print(f"[eshot] stage {stage + 1}: shot becomes tile {want} in bank 1; "
              "a recolour keeps the bank")
        return pb, caller
    except BaseException:
        pb.stop(save=False)
        raise


def check_real_enemy(pb, caller):
    """A Hornet fires its own volley (enemy_weak_pattern.c recolours it to
    palette 4 at spawn); its shots must draw the stage-1 shape."""
    for i in range(MAX_ENTITIES):
        e = ENTITIES + i * ENT
        if pb.memory[e] == ENT_PROJECTILE and not pb.memory[e + 1] & EF_PLAYER_PROJ:
            pb.memory[e + 1] = 0                    # clear test shots
    hx, hy = get16(pb, PLAYER + 9), get16(pb, PLAYER + 11)
    slot = caller.call(ENEMY_SPAWN, (HORNET, 1), (max(1, (hx - 32) // 8), 1),
                       (max(1, hy // 8), 1))
    assert slot < MAX_ENTITIES, f"Hornet did not spawn ({slot})"
    for _ in range(600):
        pb.memory[PLAYER + 15] = 120
        pb.tick()
        for i in range(MAX_ENTITIES):
            e = ENTITIES + i * ENT
            if (pb.memory[e] == ENT_PROJECTILE and pb.memory[e + 1] & EF_ACTIVE
                    and not pb.memory[e + 1] & EF_PLAYER_PROJ
                    and pb.memory[e + 12] == ESHOT_TILE):
                assert pb.memory[e + 13] & 0x08, (
                    f"Hornet shot in bank 0: palette {pb.memory[e + 13]:#04x}")
                attr = drawn_attr(pb, ESHOT_TILE)
                assert attr is not None and attr & 0x08, "Hornet shot not drawn"
                print(f"[eshot] a real Hornet volley draws the stage-1 shape "
                      f"(palette {pb.memory[e + 13] & 7}, bank 1)")
                return
    raise AssertionError("the Hornet never fired a shaped shot in 600 frames")


def check_basilisk_fallback(pb, caller):
    e = spawn_shot(pb, caller)
    settle_shape(pb, e, ESHOT_TILE)
    hx, hy = get16(pb, PLAYER + 9), get16(pb, PLAYER + 11)
    tx, ty = max(1, (hx + 48) // 8), max(1, hy // 8)
    slot = caller.call(ENEMY_SPAWN, (SUN_BASILISK, 1), (tx, 1), (ty, 1))
    assert slot < MAX_ENTITIES, f"Basilisk did not spawn ({slot})"
    for _ in range(120):
        pb.memory[PLAYER + 15] = 120
        pb.tick()
        if pb.memory[ESHOT_TILE_ADDR] == SPR_BULLET_B:
            break
    assert pb.memory[ESHOT_TILE_ADDR] == SPR_BULLET_B, (
        "a Basilisk loaded its poses but shots kept the borrowed tiles")
    pb.tick(2)
    if pb.memory[e] == ENT_PROJECTILE and pb.memory[e + 1] & EF_ACTIVE:
        assert (pb.memory[e + 12], pb.memory[e + 13] & 0x08) == (SPR_BULLET_B, 0), (
            "a shot in flight kept a borrowed tile after the Basilisk loaded")
        print("[eshot] the shot in flight went back to the capsule")
    e = spawn_shot(pb, caller)
    pb.tick(2)
    tile, pal = pb.memory[e + 12], pb.memory[e + 13]
    assert (tile, pal) == (SPR_BULLET_B, PAL_PLAIN), (
        f"Basilisk room shot tile {tile} palette {pal:#04x}")
    print("[eshot] a Basilisk takes tiles 10-18 back: shots draw the capsule")


def main():
    art = authored_art()
    for stage in range(9):
        pb, caller = check_stage(stage, art)
        try:
            if stage == 0:
                check_real_enemy(pb, caller)
                check_basilisk_fallback(pb, caller)
        finally:
            pb.stop(save=False)
    print("[eshot] PASS nine stage shapes load and draw from bank 1, survive a "
          "recolour, a real Hornet volley is shaped, a Basilisk room falls "
          "back to the capsule")


if __name__ == "__main__":
    main()
