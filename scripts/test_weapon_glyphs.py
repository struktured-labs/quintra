#!/usr/bin/env python3
"""Each weapon orb draws its own glyph (#507).

Before, every PICKUP_WEAPON orb drew the one generic SPR_ITEM_WEAPON tile,
so the seven weapons were indistinguishable on the floor. Now:
  * src/render/weapon_glyphs_art.h matches assets/pickup_glyphs/ (--check);
  * in a real stage-1 room, the ROM's own pickup_spawn_weapon() gives each
    weapon a distinct OAM tile (204..207, 252..254) with the VRAM bank-1 bit
    and the red weapon palette 4;
  * VRAM bank 1 holds exactly the generated glyph bytes at that tile.

  PYTHONPATH=scripts/quintra_sitecustomize \
      uv run --with pyboy==2.7.0 --with pillow python scripts/test_weapon_glyphs.py
"""
import io
import os
import re
import subprocess
import sys
from pathlib import Path

from pyboy import PyBoy

# The Makefile exports PYTHONPATH=scripts/quintra_sitecustomize, which mutes
# the lore intro and title attract (CLAUDE.md); set it when running by hand.
ROOT = Path(__file__).resolve().parent.parent

ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc"))
NOI = ROM.with_suffix(".noi").read_text()
ENT = 28
ROOM_SCREEN = 5
# content id -> (name, expected OBJ tile); ids from content/src/ids.rs
WEAPONS = {0: ("claw-sword", 204), 1: ("tail-spike", 205), 2: ("featherbarb", 206),
           3: ("bubblebolt", 207), 4: ("stinger", 252), 30: ("rift-flail", 253),
           31: ("astral-spear", 254)}
ORDER = ("claw-sword", "tail-spike", "featherbarb", "bubblebolt",
         "stinger", "rift-flail", "astral-spear")
failures = []


def sym(name):
    m = re.search(rf"DEF {re.escape(name)} 0x([0-9A-Fa-f]+)", NOI)
    if not m:
        raise SystemExit(f"missing symbol {name}")
    return int(m.group(1), 16)


def check(ok, msg):
    print(("PASS " if ok else "FAIL ") + msg)
    if not ok:
        failures.append(msg)


def item_indices():
    """content id -> index in the generated items[] table."""
    text = (ROOT / "src/generated/items.c").read_text()
    ids = [int(v, 0) for v in re.findall(r"\.id\s*=\s*(0x[0-9A-Fa-f]+|\d+)", text)]
    return {cid: i for i, cid in enumerate(ids)}


def glyph_bytes():
    text = (ROOT / "src/render/weapon_glyphs_art.h").read_text()
    rows = re.findall(r"\{([^{}]+)\},\s*// ([a-z-]+)", text)
    return {name: [int(v, 16) for v in data.split(",")] for data, name in rows}


class Rom:
    """PyBoy session that can run one native banked call from the input poll."""

    def __init__(self):
        self.pb = PyBoy(str(ROM), window="null", cgb=True, sound_emulated=False,
                        ram_file=io.BytesIO(bytes(32768)))
        self.hook = sym("_input_poll")
        self.bcall = sym("___sdcc_bcall_ehl")
        self.queue, self.busy, self.results = [], None, []
        self.pb.hook_register(0, self.hook, self._hook, None)

    def _hook(self, _ctx):
        rf = self.pb.register_file
        if self.busy is not None:
            self.results.append(rf.A)
            rf.SP = (rf.SP + self.busy) & 0xFFFF
            self.busy = None
            return
        if not self.queue:
            return
        target, args = self.queue.pop(0)
        blob = bytearray()
        for value, size in args:
            blob += (value & ((1 << (8 * size)) - 1)).to_bytes(size, "little")
        sp = rf.SP - len(blob)
        for i, b in enumerate(blob):
            self.pb.memory[sp + i] = b
        sp -= 2
        self.pb.memory[sp] = self.hook & 0xFF
        self.pb.memory[sp + 1] = self.hook >> 8
        rf.SP = sp
        rf.E, rf.HL, rf.PC = target >> 16, target & 0xFFFF, self.bcall
        self.busy = len(blob)

    def call(self, name, *args):
        n = len(self.results)
        self.queue.append((sym(name), args))
        for _ in range(300):
            self.pb.tick(1, False)
            if len(self.results) > n:
                return self.results[n]
        return None

    def tap(self, button, hold=4, after=20):
        self.pb.button_press(button)
        self.pb.tick(hold, False)
        self.pb.button_release(button)
        self.pb.tick(after, False)

    def vram1_tile(self, tile):
        m = self.pb.memory
        vbk = m[0xFF4F]
        m[0xFF4F] = 1
        data = [m[0x8000 + tile * 16 + i] for i in range(16)]
        m[0xFF4F] = vbk
        return data


def main():
    r = subprocess.run([sys.executable, str(ROOT / "scripts/gen_weapon_glyphs.py"), "--check"],
                       capture_output=True, text=True)
    check(r.returncode == 0, f"weapon glyph art header is up to date ({r.stdout.strip() or r.stderr.strip()})")
    art = glyph_bytes()
    check(sorted(art) == sorted(ORDER) and len({tuple(v) for v in art.values()}) == 7,
          f"seven distinct glyphs in the header ({sorted(art)})")

    rom = Rom()
    screen = sym("_loop_current_screen")
    ents, player = sym("_entities"), sym("_player")
    rom.pb.tick(240, False)
    rom.tap("start", after=60)
    rom.tap("a", after=20)                       # Wolfkin
    for _ in range(1500):
        rom.pb.tick(1, False)
        if rom.pb.memory[screen] == ROOM_SCREEN:
            break
    check(rom.pb.memory[screen] == ROOM_SCREEN, "reached the first stage-1 room")
    rom.pb.tick(120, False)

    index = item_indices()
    for cid, (name, tile) in WEAPONS.items():
        rom.pb.memory[player + 15] = 200         # i-frames: nothing interrupts
        idx = rom.call("_pickup_spawn_weapon", (index[cid], 1), (72 << 8, 2), (56 << 8, 2))
        check(idx is not None and idx < 32, f"{name}: pickup_spawn_weapon spawned an orb (slot {idx})")
        if idx is None or idx >= 32:
            continue
        base = ents + idx * ENT
        rom.pb.tick(4, False)
        oam = [tuple(rom.pb.memory[0xFE00 + 4 * k + j] for j in range(4)) for k in range(40)]
        hits = [o for o in oam if o[2] == tile and 0 < o[0] < 160]
        check(bool(hits), f"{name}: orb drawn with OBJ tile {tile} (entity tile {rom.pb.memory[base + 12]})")
        if hits:
            prop = hits[0][3]
            check(prop & 0x08 and prop & 0x07 == 4,
                  f"{name}: OAM prop 0x{prop:02X} = VRAM bank 1, palette 4")
        check(rom.vram1_tile(tile) == art.get(name),
              f"{name}: VRAM bank 1 tile {tile} holds the generated glyph")
        rom.pb.memory[base + 1] = 0               # retire the orb
        rom.pb.tick(2, False)
    rom.pb.stop(save=False)

    if failures:
        print(f"[weapon-glyphs] FAIL ({len(failures)})")
        sys.exit(1)
    print("[weapon-glyphs] PASS")


if __name__ == "__main__":
    main()
