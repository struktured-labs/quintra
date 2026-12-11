#!/usr/bin/env python3
"""ROM contract (#503): a specialist spawned mid-room draws its own art at once.

Specialists 35-39 and 41 share OBJ tiles 208..223 with town residents and boss
shots. Their art was only streamed by enemy_anim_tick, every 16th frame, so a
director wave that spawned one between beats drew the old tiles for up to 15
frames (the Bane Brute appeared as the elder). enemy_spawn now calls
enemy_anim_prime.

For each specialist: fill its slot with a poison pattern (the town-resident
leftovers), spawn it through the ROM's own enemy_spawn in a live room, and
check the slot holds frame A or B of its animation when enemy_spawn returns
and on every frame for the next 40.

Then the same spawn runs with enemy_anim_prime forced to return at entry. The
slot must still hold the poison, which shows the check can see the bug.
"""
import re
from pathlib import Path

from test_will_max import boot

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()
GEN = (ROOT / "src/render/enemy_anim_gen.c").read_text()
ENTITY_SIZE = 28
SPECIALISTS = (35, 36, 37, 38, 39, 41)
POISON = bytes([0xA5, 0x3C] * 8)
VBK = 0xFF4F


def addr(name):
    m = re.search(rf"DEF {re.escape(name)} 0x([0-9A-Fa-f]+)", NOI)
    if not m:
        raise RuntimeError(f"missing symbol {name}")
    return int(m.group(1), 16)


def table(name):
    m = re.search(rf"u8 {name}\[\d+\] = {{ ([^}}]*) }};", GEN)
    if not m:
        raise RuntimeError(f"missing table {name}")
    return [int(v, 16) for v in m.group(1).split(", ")]


ATLAS = bytes(table("enemy_anim_atlas"))
UNIT, TILES, SLOT = (table(n) for n in
                     ("enemy_anim_unit", "enemy_anim_tiles", "enemy_anim_slot"))
ENTITIES = addr("_entities")
HOOK = addr("_input_poll")
BCALL = addr("___sdcc_bcall_ehl")
SPAWN = addr("_enemy_spawn")
PRIME = addr("_enemy_anim_prime")
TILEMAP = addr("_room_tilemap")


def frames(eid):
    u, n = UNIT[eid], TILES[eid]
    a = ATLAS[u * 16:(u + n) * 16]
    b = ATLAS[(u + n) * 16:(u + 2 * n) * 16]
    return a, b


def vram0(pb, start, length):
    """Read OBJ VRAM bank 0, whatever bank the game has selected."""
    saved = pb.memory[VBK]
    pb.memory[VBK] = 0
    data = bytes(pb.memory[0x8000 + start:0x8000 + start + length])
    pb.memory[VBK] = saved
    return data


def poison(pb, slot, n):
    saved = pb.memory[VBK]
    pb.memory[VBK] = 0
    for t in range(n):
        for i, v in enumerate(POISON):
            pb.memory[0x8000 + (slot + t) * 16 + i] = v
    pb.memory[VBK] = saved


class Spawner:
    """Runs enemy_spawn as a native banked call detoured from input_poll."""

    def __init__(self, pb, skip_prime):
        self.pb = pb
        self.pending = None
        self.busy = False
        self.on_return = None
        pb.hook_register(0, HOOK, self._hook, None)
        if skip_prime:
            pb.hook_register(PRIME >> 16, PRIME & 0xFFFF, self._ret, None)

    def _ret(self, _ctx):
        rf = self.pb.register_file
        lo, hi = self.pb.memory[rf.SP], self.pb.memory[rf.SP + 1]
        rf.SP = (rf.SP + 2) & 0xFFFF
        rf.PC = lo | (hi << 8)

    def _hook(self, _ctx):
        rf = self.pb.register_file
        if self.busy:
            rf.SP = (rf.SP + 3) & 0xFFFF
            self.busy = False
            self.on_return(rf.A)
            return
        if self.pending is None:
            return
        blob, self.pending = self.pending, None
        sp = rf.SP - len(blob)
        for i, b in enumerate(blob):
            self.pb.memory[sp + i] = b
        sp -= 2
        self.pb.memory[sp] = HOOK & 0xFF
        self.pb.memory[sp + 1] = HOOK >> 8
        rf.SP = sp
        rf.E = SPAWN >> 16
        rf.HL = SPAWN & 0xFFFF
        rf.PC = BCALL
        self.busy = True

    def spawn(self, eid, tx, ty, on_return):
        self.on_return = on_return
        self.pending = bytes([eid, tx, ty])
        for _ in range(120):
            self.pb.tick()
            if self.on_return is None:
                return
        raise AssertionError(f"enemy_spawn({eid}) never returned")


def clear_room(pb):
    for i in range(32 * ENTITY_SIZE):
        pb.memory[ENTITIES + i] = 0
    for i in range(20 * 17):
        pb.memory[TILEMAP + i] = 1


def run(skip_prime):
    pb = boot(0)
    sp = Spawner(pb, skip_prime)
    seen = {}
    for eid in SPECIALISTS:
        slot, n = SLOT[eid], TILES[eid]
        a, b = frames(eid)
        assert POISON * n not in (a, b), f"poison matches enemy {eid} art"
        clear_room(pb)
        pb.tick(2)
        poison(pb, slot, n)
        got = {}

        def done(idx, eid=eid, slot=slot, n=n):
            got["idx"] = idx
            got["art"] = vram0(pb, slot * 16, n * 16)
            sp.on_return = None

        sp.spawn(eid, 6, 6, done)
        assert got["idx"] != 0xFF, f"enemy_spawn({eid}) found no slot"
        e = ENTITIES + got["idx"] * ENTITY_SIZE
        assert pb.memory[e + 12] == slot, \
            f"enemy {eid} sprite_tile {pb.memory[e + 12]} != slot {slot}"
        if skip_prime:
            seen[eid] = got["art"] == POISON * n
            continue
        assert got["art"] in (a, b), \
            f"enemy {eid}: slot {slot} lacks its art when enemy_spawn returns"
        for f in range(40):
            pb.tick()
            art = vram0(pb, slot * 16, n * 16)
            assert art in (a, b), f"enemy {eid}: slot {slot} wrong on frame {f}"
        seen[eid] = True
    pb.stop(save=False)
    return seen


def main():
    ok = run(skip_prime=False)
    assert all(ok.values()), ok
    control = run(skip_prime=True)
    assert all(control.values()), \
        f"control: with the prime skipped the poison should survive {control}"
    print(f"[specialist-spawn-art] PASS {len(ok)} specialists draw their own "
          "art on the spawn frame; control without the prime keeps the poison")


if __name__ == "__main__":
    main()
