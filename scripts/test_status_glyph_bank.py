#!/usr/bin/env python3
"""Every status glyph on screen is drawn from VRAM bank 1.

The fourteen status glyphs are loaded into OBJ tiles 224..237 of VRAM bank 1
(status_effects_load). A sprite that names one of those tiles without the
bank bit shows whatever bank-0 art has the same number. Confusion did that
twice: its orbiting stars (tile 229) and the swirl over the hero (tile 237)
were garbage tiles, which is what "the Confusion sprite looks wonky" was.

For each status in turn, every OAM entry and every live FX entity that uses
a glyph tile must carry the bank bit.
"""
from test_will_max import ENTITIES as E, PLAYER as P, addr, boot, clear_arena

GLYPH_FIRST, GLYPH_LAST = 224, 237
BANK1 = 0x08
ENT_FX = 4
NAMES = ("", "Poison", "Burn", "Slow", "Stop", "Blind", "Confusion", "Mute",
         "Brittle", "Bleed", "Curse", "Regen", "Haste", "Inversion")


def main():
    pb = boot(0)
    seen = {}
    try:
        for kind in range(1, 14):
            clear_arena(pb)
            pb.memory[P + 2] = 40
            pb.memory[addr("_player_status_kind")] = kind
            pb.memory[addr("_player_status_ticks")] = 12
            glyphs = 0
            for _ in range(150):
                pb.tick()
                for i in range(40):
                    o = 0xFE00 + i * 4
                    y, tile, prop = pb.memory[o], pb.memory[o + 2], pb.memory[o + 3]
                    if not (0 < y < 160) or not GLYPH_FIRST <= tile <= GLYPH_LAST:
                        continue
                    glyphs += 1
                    assert prop & BANK1, (
                        f"{NAMES[kind]}: sprite {i} shows status glyph tile "
                        f"{tile} from VRAM bank 0 (prop {prop:#04x})")
                for slot in range(32):
                    e = E + slot * 28
                    if (pb.memory[e] == ENT_FX and pb.memory[e + 1] & 1
                            and GLYPH_FIRST <= pb.memory[e + 12] <= GLYPH_LAST):
                        assert pb.memory[e + 13] & BANK1, (
                            f"{NAMES[kind]}: FX {slot} uses glyph tile "
                            f"{pb.memory[e + 12]} without the bank bit")
            seen[NAMES[kind]] = glyphs
            assert glyphs, f"{NAMES[kind]} never showed a status glyph"
    finally:
        pb.stop(save=False)
    print("[status-glyph-bank] PASS all 13 statuses draw their glyphs from "
          "VRAM bank 1 (Confusion's stars and swirl included)")


if __name__ == "__main__":
    main()
