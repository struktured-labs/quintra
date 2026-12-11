#!/usr/bin/env python3
"""Sauran's Tail Spike and Vespine's Stinger have their own strike art (#508).

Both strikes draw the multiplexed swing tile (122, SPR_FX_SWING), which
tiles_load_weapon_sprite fills for the equipped weapon. They used to load
the same wedge (sprite_fx_spike). The Stinger now loads its own banded
needle (sprite_fx_stinger, quintra-assets grids.rs). Live ROM, first room:

  * VRAM bank 0 tile 122 holds sprite_fx_spike for Sauran and
    sprite_fx_stinger for Vespine, and the two differ;
  * the strike art points along the aim: a strike to the left carries
    PROJ_VIS_FLIP_X (ai_data[4] bit 0) and is drawn with OAM X-flip, and a
    strike to the right is not flipped. Only Wolfkin's blade was flipped
    before, so Sauran's and Vespine's strikes pointed up-right whichever way
    they flew.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_melee_visual import addr  # noqa: E402
from test_will_max import boot  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
GEN = ROOT / "src/render/sprites_gen.c"
SWING = 122
ENT = 28
FAIL = []


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


def art(name):
    m = re.search(rf"{name}\[16\] = \{{([^}}]*)\}}", GEN.read_text())
    assert m, name
    return [int(h, 16) for h in re.findall(r"0x([0-9A-Fa-f]{2})", m.group(1))]


def strike(pb, direction):
    """Clear the room, face `direction`, press A; the strike's entity base
    and the OAM attr of a sprite drawing tile 122 (None if not drawn)."""
    player, entities = addr("_player"), addr("_entities")
    tilemap = addr("_room_tilemap")
    for i in range(32 * ENT):
        pb.memory[entities + i] = 0
    for i in range(20 * 17):
        pb.memory[tilemap + i] = 1
    pb.memory[player + 22] = 0
    pb.memory[player + 2] = max(1, pb.memory[player + 1] - 1)
    pb.button_press(direction)
    for _ in range(4):
        pb.tick()
    pb.button_press("a")
    shot = attr = None
    for _ in range(6):
        pb.tick()
        for i in range(32):
            e = entities + i * ENT
            if pb.memory[e] == 1 and pb.memory[e + 1] & 0x10 and pb.memory[e + 12] == SWING:
                shot = e
        if shot is not None:
            for i in range(40):
                y, x, t, a = (pb.memory[0xFE00 + i * 4 + k] for k in range(4))
                if 0 < y < 160 and 0 < x < 168 and t == SWING and not a & 0x08:
                    attr = a
            if attr is not None:
                break
    pb.button_release("a")
    pb.button_release(direction)
    pb.tick(30)
    return shot, attr


def main() -> int:
    spike, stinger = art("sprite_fx_spike"), art("sprite_fx_stinger")
    check(spike != stinger, "the Stinger's art differs from the Tail Spike's")
    for class_id, name, want in ((1, "Sauran", spike), (4, "Vespine", stinger)):
        pb = boot(class_id)
        try:
            pb.tick(20)
            vram = [pb.memory[0, 0x8000 + SWING * 16 + i] for i in range(16)]
            check(vram == want, f"{name}: tile 122 holds its own strike art")
            for direction, flipped in (("left", True), ("right", False)):
                shot, attr = strike(pb, direction)
                check(shot is not None, f"{name}: a {direction} strike draws tile 122")
                if shot is None:
                    continue
                vis = pb.memory[shot + 21] & 1
                check(bool(vis) == flipped,
                      f"{name}: {direction} strike flip bit {vis} (want {int(flipped)})")
                check(attr is not None and bool(attr & 0x20) == flipped,
                      f"{name}: {direction} strike drawn with OAM X-flip "
                      f"{None if attr is None else bool(attr & 0x20)}")
            pb.screen.image.save(ROOT / "tmp" / f"hswing-{name.lower()}.png")
        finally:
            pb.stop(save=False)
    if FAIL:
        print(f"[hswing] FAIL {len(FAIL)}: " + "; ".join(FAIL))
        return 1
    print("[hswing] PASS Sauran's Tail Spike and Vespine's Stinger load their own "
          "tile-122 art and point along the aim")
    return 0


if __name__ == "__main__":
    sys.exit(main())
