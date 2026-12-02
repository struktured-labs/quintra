#!/usr/bin/env python3
"""Rift Sigil claim ceremony: the key is held above the hero and reads on
every stage's floor (#313).

On the real ROM, for Crystal Caverns, Shadow Keep and Bloodmoon: enter the
seeded Sigil cell, walk onto the Sigil, and watch the 120-frame raised-arm
ceremony. Every frame the icon sprite (OAM 39) must show the Sigil tile in
the fixed coin-gold OBJ palette, centred over the 16x16 hero and wholly
above it with a gap. The rendered icon must also stand out from the floor
around it: before #313 the stage-tinted palette drew it red on Bloodmoon's
red floor.

  python scripts/test_claim_icon.py                 # contract
  python scripts/test_claim_icon.py --captures DIR  # also save 6x crops
"""
import sys
from pathlib import Path

from quintra_topology import dungeon_size, mission_graph
from test_stage_archetypes import EN, PL, addr, generated_room

SEED = 0xCAFE1234
STAGES = {0: "Crystal Caverns", 5: "Shadow Keep", 7: "Bloodmoon"}
ENT_PICKUP, PICKUP_RIFT_SIGIL = 3, 11
OAM_ICON = 39
SPR_ITEM_RIFT_SIGIL = 151
COIN_PAL = 5
MIN_GAP, MAX_GAP = 2, 8          # px between icon bottom and hero top
MIN_CONTRAST = 80                # summed RGB distance to every floor colour
# Of the icon's 64 pixels. Measured with this seed: stage-tinted OBJ 6 gave
# 32 / 22 / 15 (Caverns / Keep / Bloodmoon); coin gold gives 30 / 25 / 30.
MIN_CONTRAST_PIXELS = 24

REWARD = addr("_room_major_reward_pending")


def put16(pb, a, v):
    pb.memory[a] = v & 0xFF
    pb.memory[a + 1] = (v >> 8) & 0xFF


def oam(pb, i):
    y, x, tile, prop = (pb.memory[0xFE00 + 4 * i + k] for k in range(4))
    return x - 8, y - 16, tile, prop


def contrast_pixels(img, ix, iy):
    """Icon pixels whose colour is far from every floor colour around it."""
    px = img.load()
    floor = set()
    for x in range(ix - 6, ix + 14):
        for y in (iy - 6, iy - 5):
            if 0 <= x < 160 and 0 <= y < 144:
                floor.add(px[x, y][:3])
    good = 0
    for x in range(ix, ix + 8):
        for y in range(iy, iy + 8):
            c = px[x, y][:3]
            if min(sum(abs(a - b) for a, b in zip(c, f)) for f in floor) >= MIN_CONTRAST:
                good += 1
    return good


def check_stage(stage, out):
    local = mission_graph(dungeon_size(stage), SEED, stage)["sigil"]
    pb = generated_room(stage, SEED, local_room=local, keep_running=True)
    pb.tick(60)
    sigils = [EN + i * 28 for i in range(32)
              if pb.memory[EN + i * 28] == ENT_PICKUP
              and pb.memory[EN + i * 28 + 17] == PICKUP_RIFT_SIGIL]
    assert len(sigils) == 1, f"{STAGES[stage]}: {len(sigils)} Rift Sigils in its cell"
    ep = sigils[0]
    for i in range(32):          # no enemy may interrupt the claim
        e = EN + i * 28
        if e != ep and pb.memory[e] == 2:
            pb.memory[e] = pb.memory[e + 1] = 0
    put16(pb, PL + 9, (pb.memory[ep + 3] - 2) & 0xFF)
    put16(pb, PL + 11, (pb.memory[ep + 7] - 9) & 0xFF)
    for _ in range(30):
        if pb.memory[REWARD]:
            break
        pb.tick()
    assert pb.memory[REWARD], f"{STAGES[stage]}: walking onto the Sigil started no ceremony"

    worst = None
    frames = 0
    while pb.memory[REWARD] > 2:
        pb.tick(1, True)
        frames += 1
        hx, hy, _, _ = oam(pb, 0)
        ix, iy, tile, prop = oam(pb, OAM_ICON)
        where = f"{STAGES[stage]} frame {frames}"
        assert tile == SPR_ITEM_RIFT_SIGIL, f"{where}: icon tile {tile}"
        assert prop & 0x07 == COIN_PAL and not prop & 0x08, (
            f"{where}: icon prop 0x{prop:02X}, want coin-gold OBJ {COIN_PAL}, VRAM bank 0")
        gap = hy - (iy + 8)
        assert MIN_GAP <= gap <= MAX_GAP, (
            f"{where}: icon bottom {iy + 8}, hero top {hy}: gap {gap} px "
            f"not in {MIN_GAP}..{MAX_GAP}")
        assert abs((ix + 4) - (hx + 8)) <= 2, (
            f"{where}: icon centre x {ix + 4} vs hero centre {hx + 8}")
        good = contrast_pixels(pb.screen.image.convert("RGB"), ix, iy)
        worst = good if worst is None else min(worst, good)
        if out and frames == 40:
            out.mkdir(parents=True, exist_ok=True)
            img = pb.screen.image.crop((hx - 24, hy - 24, hx + 40, hy + 24))
            img.resize((img.width * 6, img.height * 6), 0).save(  # nearest
                out / f"claim_stage{stage + 1}.png")
    assert frames >= 100, f"{STAGES[stage]}: ceremony lasted only {frames} frames"
    assert worst >= MIN_CONTRAST_PIXELS, (
        f"{STAGES[stage]}: only {worst} icon pixels stand out from the floor "
        f"(need {MIN_CONTRAST_PIXELS})")
    pb.stop(save=False)
    return worst


def main():
    out = None
    if len(sys.argv) > 2 and sys.argv[1] == "--captures":
        out = Path(sys.argv[2])
    results = {STAGES[s]: check_stage(s, out) for s in STAGES}
    print("[claim-icon] PASS Rift Sigil held 2-8 px above the hero, centred, "
          "coin-gold on every frame; icon pixels standing out from the floor: "
          + ", ".join(f"{k} {v}/64" for k, v in results.items()))


if __name__ == "__main__":
    main()
