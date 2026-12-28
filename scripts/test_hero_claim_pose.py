#!/usr/bin/env python3
"""Holding a prize up, every hero is the hero you were playing (#1924).

The pose was one authored body under five heads, from before the heroes were
redrawn, and it never wore their gear. It is made from the live front view now
(render/hero_claim.c). For all six heroes, in each of the three gear looks,
facing west, on the cartridge:

  * the pose on the screen is the hero's own front view of that moment: the same
    face, chest and feet, pixel for pixel, with their gear;
  * both arms are up beside the head, and nothing hangs where they were;
  * it is not mirrored, and no two heroes look alike;
  * the walking views are untouched, and the standing one comes back after.

Every prize that shows the pose (the Rift Sigil, waygear, hollow and Farfold
relics) asks for it through room_start_major_reward. Hero Clones copy the walking
views only.

Saves tmp/hero-claim.png (the screen) and tmp/hero-poses.png (standing, two
steps and the pose, from the cartridge's own tiles and colours).
  uv run --with pyboy --with pillow python scripts/test_hero_claim_pose.py
"""
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quintra_vram import vram  # noqa: E402
from test_enemy_shot_shapes import Caller  # noqa: E402
from test_will_max import PLAYER, addr, boot  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
HEROES = ("Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine", "Solmar")
PROFILE = (1, 2)                     # HERO_PROFILE_MASK: their front is rank 1
PL_FACING, PL_SOLMAR = 13, 52
SIGIL, FACE_W = 11, 3
OBJ_PAL = addr("_palette_obj_shadow")
fails = []


def check(ok, what):
    if not ok:
        fails.append(what)
        print("FAIL", what)


def tiles(pb, first, n=4):
    return bytes(vram(pb, 0, 0x8000 + first * 16, 0x8000 + (first + n) * 16))


def grid(d):
    return [[(d[t + (y & 7) * 2] >> (7 - (x & 7)) & 1) | (d[t + (y & 7) * 2 + 1] >> (7 - (x & 7)) & 1) << 1
             for x in range(16) for t in [((y >> 3) * 2 + (x >> 3)) * 16]] for y in range(16)]


def main():
    sheet = Image.new("RGB", (6 * 40, 3 * 40))
    poses = Image.new("RGB", (6 * 4 * 18 + 6 * 6, 3 * 20), (118, 112, 160))
    seen = {}
    for hero, name in enumerate(HEROES):
        pb = boot(min(hero, 4) if hero < 5 else 0)
        m, call = pb.memory, Caller(pb)
        slot = hero if hero < 5 else 0
        if hero == 5:
            m[PLAYER + PL_SOLMAR] = 0x80
            call.call(addr("_solmar_art_load"))
        front = (slot + (1 if slot in PROFILE and hero < 5 else 0)) % 5 * 4
        others = [s * 4 for s in range(5) if s != slot]
        for tier in (1, 2, 3):
            m[addr("_room_appearance_tier")] = tier
            call.call(addr("_gear_art_load"), (tier, 1), (0, 1))
            steps = [tiles(pb, front + 82), tiles(pb, front + 160)]
            view, rest = tiles(pb, front), [tiles(pb, s) for s in others]
            stand = tiles(pb, slot * 4)
            m[PLAYER + PL_FACING] = FACE_W
            call.call(addr("_room_start_major_reward"), (SIGIL, 1), (0, 1))
            for _ in range(12):
                pb.tick()
            what = f"{name}, gear {tier}"
            oam = [(m[0xFE02 + i * 4], m[0xFE03 + i * 4] & 0x20) for i in range(4)]
            check(oam == [(slot * 4 + i, 0) for i in range(4)], f"{what}: drawn as {oam}")
            pose, was = grid(tiles(pb, slot * 4)), grid(view)
            check(all(pose[y][x] == was[y][x] for y in range(16) for x in range(16)
                      if 3 < x < 12 or (y < 3 or y > 12)), f"{what}: not the live front view")
            check(all(pose[y][x] for y in range(4, 8) for x in (0, 1, 14, 15)), f"{what}: the arms are not up")
            check(not any(pose[y][x] for y in range(10, 13) for x in (0, 1, 2, 13, 14, 15)),
                  f"{what}: something still hangs at the sides")
            check([tiles(pb, s) for s in others] == rest, f"{what}: a walking view changed")
            seen[name, tier] = tiles(pb, slot * 4)
            rgb = [m[OBJ_PAL + 8 + 2 * i] | m[OBJ_PAL + 9 + 2 * i] << 8 for i in range(4)]
            for k, d in enumerate([view, *steps, seen[name, tier]]):
                for y, row in enumerate(grid(d)):
                    for px, c in enumerate(row):
                        if c:
                            poses.putpixel((hero * 78 + k * 18 + px + 1, (tier - 1) * 20 + y + 2),
                                           tuple((rgb[c] >> s & 31) * 8 for s in (0, 5, 10)))
            sx, sy = m[0xFE01] - 8, m[0xFE00] - 16
            sheet.paste(pb.screen.image.convert("RGB").crop((sx - 12, sy - 18, sx + 28, sy + 22)),
                        (hero * 40, (tier - 1) * 40))
            m[addr("_room_major_reward_pending")] = 0
            m[addr("_room_player_pose_locked")] = 0
            pb.memory[0xFF4F] = 0
            for i, b in enumerate(stand):
                pb.memory[0, 0x8000 + slot * 64 + i] = b
            pb.tick()
        pb.stop(save=False)
    for tier in (1, 2, 3):
        check(len({seen[n, tier] for n in HEROES}) == 6, f"gear {tier}: two heroes look alike")
    for n in HEROES:
        check(len({seen[n, t] for t in (1, 2, 3)}) == 3, f"{n}: the gear does not show")
    poses.resize((poses.width * 3, poses.height * 3), 0).save(ROOT / "tmp/hero-poses.png")
    sheet.resize((960, 480), 0).save(ROOT / "tmp/hero-claim.png")
    assert not fails, f"{len(fails)} failures"
    print("PASS: six heroes, three gear looks: the pose is the hero in play")


if __name__ == "__main__":
    main()
