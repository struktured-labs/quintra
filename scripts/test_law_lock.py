#!/usr/bin/env python3
"""Live-ROM contract for Law Lock (Dungeon Law WAX/WANE doorway gates).

For Stages 2, 5 and 8 (one gate, two gates, three gates on most seeds):

* the cart's generated gates/altars equal the Rust reference
  (`lawlock-dump`), which also proves the cart's maze, mission roles and
  cache cell match `quintra-procgen::topology` for that seed;
* a gated doorway is a solid pillar pair while closed, tinted with the
  colour of the state that opens it, and an ordinary door while open;
  presetting the other Law state opens it (both states checked);
* an altar room holds a 2x2 face of BGT_SWITCH three tiles inside its first
  doorway (#2007): steadily in its state's colour, never flashing gold, drawn
  from VRAM bank 1 with that state's art (a gem for WAX, a ring for WANE),
  also after the Compass;
  contextual A flips the persistent Law bit and the save byte (no new SRAM);
* the Spirit Compass shows the LAW legend in the active state's colour.

Writes PNGs to $LAW_LOCK_PREVIEW_DIR (default tmp/).
Run: uv run --with pyboy --with pillow python scripts/test_law_lock.py
"""
import os
import subprocess
from pathlib import Path

from quintra_sram import SUSPEND_BANK, sram_byte
from quintra_topology import dungeon_predecessor, dungeon_size
from test_stage_archetypes import generated_room, addr
from test_law_switch_hitbox import face_art, shining_art

ROOT = Path(__file__).resolve().parent.parent
DUMP = ROOT / "target/release/lawlock-dump"
OUT = Path(os.environ.get("LAW_LOCK_PREVIEW_DIR", ROOT / "tmp"))
RS, PL, TM = addr("_run_state"), addr("_player"), addr("_room_tilemap")
EXT, BOTTOM = addr("_room_world_extension"), addr("_room_world_bottom")
WORLD_W, WORLD_H = addr("_room_world_width"), addr("_room_world_height")
SCREEN = addr("_loop_current_screen")
RS_LAW = 36
WANE = 0x80
PL_IFRAMES = 15
DOOR, PILLAR, SWITCH = 3, 21, 33
BGPAL_CRYSTAL, BGPAL_DOOR, BGPAL_CRACK = 2, 3, 4
SCREEN_ROOM, SCREEN_MAP = 5, 8
DIRS = "NESW"


def sym(name, n=1):
    a = addr(name)
    return a if n == 1 else [a + i for i in range(n)]


def put16(pb, address, value):
    pb.memory[address] = value & 0xFF
    pb.memory[address + 1] = (value >> 8) & 0xFF


def reference(seed, bb):
    out = subprocess.run([str(DUMP), hex(seed), str(bb)], check=True,
                         capture_output=True, text=True).stdout.split()
    i = out.index("G")
    n = int(out[i + 1])
    gates = [tuple(map(int, g.split(","))) for g in out[i + 2:i + 2 + n]]
    j = out.index("A")
    altars = [int(a) for a in out[j + 2:j + 2 + int(out[j + 1])]]
    return gates, altars


def tile(pb, x, y):
    if y < 17:
        if x < 20:
            return pb.memory[TM + y * 20 + x]
        return pb.memory[EXT + y * 11 + (x - 20)] & 0x7F
    return pb.memory[BOTTOM + (y - 17) * 31 + x] & 0x7F


def full_attr(pb, x, y):
    ox = pb.memory[addr("_room_bg_origin_x")]
    oy = pb.memory[addr("_room_bg_origin_y")]
    return pb.memory[1, 0x9800 + ((oy + y) & 31) * 32 + ((ox + x) & 31)]


def attr(pb, x, y):
    ox = pb.memory[addr("_room_bg_origin_x")]
    oy = pb.memory[addr("_room_bg_origin_y")]
    return pb.memory[1, 0x9800 + ((oy + y) & 31) * 32 + ((ox + x) & 31)] & 7


def altar_colours(pb, ax, ay, frames=128):
    """#2007: the altar's four tiles over 128 frames (a whole glint cycle):
    the palettes seen, and whether every tile kept bank 1 and its flips."""
    seen, steady = set(), True
    for _ in range(frames):
        pb.tick()
        for dx in (0, 1):
            for dy in (0, 1):
                a = full_attr(pb, ax + dx, ay + dy)
                seen.add(a & 7)
                steady &= a & 0x68 == (0x08 | (0x20 if dx else 0) | (0x40 if dy else 0))
    return seen, steady


def bank1_face(pb):
    return [pb.memory[1, 0x9000 + SWITCH * 16 + k] for k in range(16)]


def shows_art(pb, name):
    """Bank-1 BG 33 holds this art, or the same with the glint's two pixels."""
    return bank1_face(pb) in (face_art(name), shining_art(name))


def door_cells(pb, d):
    east = (pb.memory[WORLD_W] >> 3) - 1
    south = (pb.memory[WORLD_H] >> 3) - 1
    if d == 0:
        return [(9, 0), (10, 0)]
    if d == 2:
        return [(9, south), (10, south)]
    if d == 1:
        return [(east, 8), (east, 9)]
    return [(0, 8), (0, 9)]


def gated_cells(gates):
    """(cell, dir-from-cell, open-state) for both ends of every gate."""
    out = []
    for a, b, d, o in gates:
        out.append((a, d, o))
        out.append((b, (d + 2) & 3, o))
    return out


def entry_is_free(seed, stage, cell, gates):
    src, d = dungeon_predecessor(cell, dungeon_size(stage), seed, stage)
    return not any({a, b} == {src, cell} for a, b, _, _ in gates)


def find_case(stage, want_gates):
    for n in range(3000):
        seed = (0x1A71C0DE + n * 2654435761) & 0xFFFFFFFF
        gates, altars = reference(seed, stage)
        if len(gates) < want_gates:
            continue
        gate = next(((c, d, o) for c, d, o in gated_cells(gates)
                     if entry_is_free(seed, stage, c, gates)), None)
        altar = next((a for a in altars
                      if entry_is_free(seed, stage, a, gates)), None)
        if gate and altar is not None:
            return seed, gates, altars, gate, altar
    raise AssertionError(f"no Law Lock seed for stage {stage + 1}")


def check_cart_matches(pb, gates, altars, label):
    n = pb.memory[sym("_ll_gate_n")]
    cart = [(pb.memory[sym("_ll_gate_a") + i], pb.memory[sym("_ll_gate_b") + i],
             pb.memory[sym("_ll_gate_dir") + i], pb.memory[sym("_ll_gate_open") + i])
            for i in range(n)]
    assert cart == gates, f"{label}: cart gates {cart} != Rust {gates}"
    an = pb.memory[sym("_ll_altar_n")]
    cart_alt = [pb.memory[sym("_ll_altar") + i] for i in range(an)]
    assert cart_alt == altars, f"{label}: cart altars {cart_alt} != Rust {altars}"


def check_gate(pb, d, opens, state, label):
    closed = opens != state
    for x, y in door_cells(pb, d):
        t = tile(pb, x, y)
        want = PILLAR if closed else DOOR
        assert t == want, (f"{label}: {DIRS[d]} doorway {x},{y} tile {t}, "
                           f"want {'pillar' if closed else 'door'}")
        if closed:
            pal = attr(pb, x, y)
            want_pal = BGPAL_CRACK if opens else BGPAL_CRYSTAL
            assert pal == want_pal, (f"{label}: closed gate palette {pal} "
                                     f"!= opening-state colour {want_pal}")
    mask = pb.memory[sym("_law_lock_closed_dirs")]
    assert bool(mask & (1 << d)) == closed, f"{label}: closed mask {mask:#x}"


def open_compass(pb, png):
    pb.button_press("select")
    for _ in range(120):
        pb.tick()
        if pb.memory[SCREEN] == SCREEN_MAP:
            break
    pb.button_release("select")
    pb.tick(40)
    assert pb.memory[SCREEN] == SCREEN_MAP, "SELECT did not open the Compass"
    pb.screen.image.save(png)
    legend = [pb.memory[1, 0x9800 + 16 * 32 + x] & 7 for x in (16, 17, 18)]
    pb.button_press("b")
    for _ in range(120):
        pb.tick()
        if pb.memory[SCREEN] == SCREEN_ROOM:
            break
    pb.button_release("b")
    return legend


def run_stage(stage, want_gates):
    seed, gates, altars, gate, altar = find_case(stage, want_gates)
    cell, d, opens = gate
    tag = f"stage{stage + 1}"
    law_kind = {}

    def gate_probe(state):
        def probe(pb, _tiles):
            pb.tick(30)
            check_cart_matches(pb, gates, altars, tag)
            law = pb.memory[RS + RS_LAW]
            assert (law & WANE) == (WANE if state else 0), f"law {law:#x}"
            law_kind["kind"] = law & 3
            check_gate(pb, d, opens, state, f"{tag} cell {cell}")
            name = "closed" if opens != state else "open"
            # Walk the camera to the gated doorway for the capture.
            for i in range(32):
                e = addr("_entities") + i * 28
                if pb.memory[e] == 2:
                    pb.memory[e] = pb.memory[e + 1] = 0
            (x0, y0), _ = door_cells(pb, d)
            ix, iy = {0: (0, 3), 1: (-4, 0), 2: (0, -4), 3: (3, 0)}[d]
            put16(pb, PL + 9, (x0 + ix) * 8)
            put16(pb, PL + 11, (y0 + iy) * 8)
            away = ("down", "left", "up", "right")[d]
            pb.button_press(away)  # a step lets the camera follow
            for _ in range(60):
                pb.memory[PL + PL_IFRAMES] = 120
                pb.tick()
                if _ == 4:
                    pb.button_release(away)
            check_gate(pb, d, opens, state, f"{tag} cell {cell} (near)")
            pb.screen.image.save(OUT / f"law-lock-{tag}-gate-{name}.png")
        return probe

    # WAX: the dungeon's first state.
    generated_room(stage, seed, local_room=cell, probe=gate_probe(0))

    # WANE preset before crossing: the same doorway flips.
    def pre(pb, _addrs):
        pb.memory[RS + RS_LAW] = 0x40 | law_kind["kind"] | WANE
    generated_room(stage, seed, local_room=cell, probe=gate_probe(1),
                   pre_cross=pre)

    # Altar room: contextual A flips the Law and the suspend copy.
    def altar_probe(pb, _tiles):
        pb.tick(30)
        assert pb.memory[sym("_law_lock_has_altar")], f"{tag}: no altar in {altar}"
        ax = pb.memory[sym("_law_lock_altar_x")]
        ay = pb.memory[sym("_law_lock_altar_y")]
        face = [tile(pb, ax + dx, ay + dy) for dy in (0, 1) for dx in (0, 1)]
        assert face == [SWITCH] * 4, f"{tag}: altar face tiles {face}"
        wax, steady = altar_colours(pb, ax, ay)
        assert wax == {BGPAL_CRYSTAL} and steady, \
            f"WAX altar should be steadily cyan, one face (#2007), saw {sorted(wax)} steady={steady}"
        assert shows_art(pb, "WAX"), f"{tag}: the WAX altar's art {bank1_face(pb)}"
        pb.screen.image.save(OUT / f"law-lock-{tag}-altar-wax.png")
        before = pb.memory[RS + RS_LAW]
        for i in range(32):  # this test owns the altar, not combat
            e = addr("_entities") + i * 28
            if pb.memory[e] == 2:
                pb.memory[e] = pb.memory[e + 1] = 0
        # Put the feet on the last pixel of the lower-right quarter.
        put16(pb, PL + 9, ax * 8 + 15 - 8)
        put16(pb, PL + 11, ay * 8 + 15 - 12)
        pb.memory[PL + PL_IFRAMES] = 120
        pb.button_press("a")
        pb.tick(24)
        pb.button_release("a")
        pb.tick(40)
        law = pb.memory[RS + RS_LAW]
        assert law == before ^ WANE, f"{tag}: altar did not flip ({before:#x}->{law:#x})"
        saved = sram_byte(pb, SUSPEND_BANK, 0xA005 + RS_LAW)
        assert saved == law, "Law flip was not suspend-saved"
        wane, steady = altar_colours(pb, ax, ay)
        assert wane == {BGPAL_CRACK} and steady, \
            f"WANE altar should be steadily warm, one face (#2007), saw {sorted(wane)} steady={steady}"
        assert shows_art(pb, "WANE"), f"{tag}: the WANE altar's art {bank1_face(pb)}"
        pb.screen.image.save(OUT / f"law-lock-{tag}-altar-wane.png")
        legend = open_compass(pb, OUT / f"law-lock-{tag}-compass-wane.png")
        assert legend == [BGPAL_CRACK] * 3, f"WANE LAW legend palette {legend}"
        # Flip back to WAX and check the legend follows.
        pb.tick(60)
        assert pb.memory[sym("_law_lock_has_altar")], "altar lost after Compass"
        assert shows_art(pb, "WANE"), f"{tag}: the altar's art after the Compass {bank1_face(pb)}"
        put16(pb, PL + 9, ax * 8 - 4)
        put16(pb, PL + 11, ay * 8 - 8)
        pb.memory[PL + PL_IFRAMES] = 120
        pb.button_press("a")
        pb.tick(24)
        pb.button_release("a")
        pb.tick(40)
        assert pb.memory[RS + RS_LAW] == before, "second flip did not return to WAX"
        # #226: DISARM locks the weapon, not the hands -- the altar still
        # answers a Disarmed hero's A.
        pb.tick(30)
        put16(pb, PL + 9, ax * 8 - 4)
        put16(pb, PL + 11, ay * 8 - 8)
        pb.memory[PL + PL_IFRAMES] = 120
        pb.memory[sym("_player_status_kind")] = 14   # QSTATUS_DISARM
        pb.memory[sym("_player_status_ticks")] = 30
        pb.button_press("a")
        pb.tick(24)
        pb.button_release("a")
        pb.tick(40)
        assert pb.memory[RS + RS_LAW] == before ^ WANE, (
            f"{tag}: a Disarmed hero could not flip the altar")
        pb.tick(40)
        put16(pb, PL + 9, ax * 8 - 4)
        put16(pb, PL + 11, ay * 8 - 8)
        pb.memory[sym("_player_status_kind")] = 0
        pb.button_press("a")
        pb.tick(24)
        pb.button_release("a")
        pb.tick(40)
        assert pb.memory[RS + RS_LAW] == before, "flip back after DISARM failed"
        legend = open_compass(pb, OUT / f"law-lock-{tag}-compass-wax.png")
        assert legend == [BGPAL_DOOR] * 3, f"WAX LAW legend palette {legend}"

        # Stage 8 has Sun Turn unlocked. Cast from outside the face so
        # contextual A cannot mask a broken remote activation.
        if stage == 7:
            from test_oath_arts import chord, PL_OATH, PL_ACTIVE_CHARGE, PL_MP, PL_MP_MAX
            pb.tick(60)
            put16(pb, PL + 9, 72)
            put16(pb, PL + 11, 60)
            pb.memory[PL + PL_OATH] = 6
            pb.memory[PL + PL_ACTIVE_CHARGE] = 0
            pb.memory[PL + PL_MP] = pb.memory[PL + PL_MP_MAX] - 1
            chord(pb, settle=60)
            assert pb.memory[RS + RS_LAW] == before ^ WANE, "Sun Turn missed the altar"
            assert shows_art(pb, "WANE"), "Sun Turn left stale altar art"

    generated_room(stage, seed, local_room=altar, probe=altar_probe)
    print(f"  {tag} seed {seed:#010x}: {len(gates)} gate(s) {gates}, altars "
          f"{altars}; cart == Rust, gate {cell}{DIRS[d]} pillar/door in both "
          f"states, altar {altar} flips + saves, Compass legend")


def main():
    # Always let cargo decide (fast when fresh); an existence check reused
    # a binary built from another branch (#475).
    subprocess.run(["cargo", "build", "--release", "-q", "-p",
                    "quintra-procgen", "--bin", "lawlock-dump"],
                   cwd=ROOT, check=True)
    OUT.mkdir(parents=True, exist_ok=True)
    for stage, want in ((1, 1), (4, 2), (7, 3)):
        run_stage(stage, want)
    from PIL import Image
    for stage in (2, 5, 8):
        frames = []
        for name in (f"law-lock-stage{stage}-gate-closed.png",
                     f"law-lock-stage{stage}-altar-wax.png",
                     f"law-lock-stage{stage}-compass-wax.png",
                     f"law-lock-stage{stage}-altar-wane.png",
                     f"law-lock-stage{stage}-gate-open.png",
                     f"law-lock-stage{stage}-compass-wane.png"):
            path = OUT / name
            if path.exists():
                frames.append(Image.open(path).copy())
        if frames:
            frames[0].save(OUT / f"law-lock-stage{stage}.gif", save_all=True,
                           append_images=frames[1:], duration=700, loop=0)
    print("[law-lock] PASS cart == Rust gates/altars, doorway pillars in the "
          "opening colour, altar flip + save, Compass legend, Stages 2/5/8")


if __name__ == "__main__":
    main()
