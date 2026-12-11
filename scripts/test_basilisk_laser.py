#!/usr/bin/env python3
"""Basilisk laser art (#322): while a beam is live, VRAM bank 1 BG 62..63
hold this tier's laser frames for the beam's orientation, and the glow
pulses through all four frames.

Also checks that src/game/basilisk_beam_art.c matches its generator.
"""
import subprocess
import sys
from pathlib import Path

from quintra_new_monsters import (
    boot, spawn_arena, poke_enemy, PLAYER, OFF_AI2,
    ENEMY_LEYBEAM, ENEMY_SUN_BASILISK, ENEMY_NOX_BASILISK,
)
from test_will_max import put16
import gen_basilisk_beam_art as art

ROOT = Path(__file__).resolve().parent.parent
EDGE_SLOT = 62
TIERS = [(ENEMY_LEYBEAM, "Ley", 100), (ENEMY_SUN_BASILISK, "Sun", 96),
         (ENEMY_NOX_BASILISK, "Nox", 90)]
# Caster at (40,72). East: hero level with the mouth. South: hero below.
DIRECTIONS = [("east", False, (112, 66)), ("south", True, (40, 120))]


def expected(tier, vertical):
    """{bytes: frame} for this tier and orientation, from the generator."""
    out = {}
    for f in range(art.FRAMES):
        e, c = art.edge_h(tier, f), art.core_h(tier, f)
        if vertical:
            e, c = art.transpose(e), art.transpose(c)
        out[bytes(art.pack(e) + art.pack(c))] = f
    return out


def slot_bytes(pb):
    # BG tiles 0..127 sit at 0x8000 with LCDC.4 set, else at 0x9000.
    base = 0x8000 if pb.memory[0xFF40] & 0x10 else 0x9000
    addr = base + EDGE_SLOT * 16
    return bytes(pb.memory[1, addr:addr + 32])


def run(enemy_id, tier, cool, vertical, hero):
    want = expected(tier, vertical)
    pb = boot(0)
    spawn_arena(pb)
    e = poke_enemy(pb, enemy_id, 40, 72, hp=30, timer=cool - 2)
    seen, beam_frames = set(), 0
    for _ in range(240):
        put16(pb, PLAYER + 9, hero[0])
        put16(pb, PLAYER + 11, hero[1])
        pb.memory[PLAYER + 15] = 0
        pb.memory[PLAYER + 2] = 14
        pb.tick()
        phase = pb.memory[e + OFF_AI2]
        if phase == 2:
            beam_frames += 1
            # The first frames of a beam may still show the tell until the
            # VBlank flush lands; after that, only laser art is allowed.
            if beam_frames > 2:
                got = slot_bytes(pb)
                assert got in want, (
                    f"{tier}: beam frame {beam_frames} shows tiles that are not a "
                    f"{tier} {'vertical' if vertical else 'horizontal'} laser frame")
                seen.add(want[got])
        elif beam_frames:
            break
    pb.stop(save=False)
    assert beam_frames > 8, f"{tier}: beam never fired"
    assert seen == set(range(art.FRAMES)), f"{tier}: glow frames seen {sorted(seen)}"
    return beam_frames


def main():
    check = subprocess.run([sys.executable, str(ROOT / "scripts/gen_basilisk_beam_art.py"),
                            "--check"], capture_output=True, text=True)
    assert check.returncode == 0, check.stdout + check.stderr
    for enemy_id, tier, cool in TIERS:
        for name, vertical, hero in DIRECTIONS:
            n = run(enemy_id, tier, cool, vertical, hero)
            print(f"[basilisk-laser] PASS {tier} {name}: {n} beam frames, 4 glow frames")


if __name__ == "__main__":
    main()
