//! Per-stage dungeon terrain: each of the nine dungeons gets its own floor,
//! wall, hidden bomb wall, door frame, clay pot and pushable block, so a
//! stage reads as a different place by shape and not only by palette.
//!
//! The tiles keep the shared gameplay grammar:
//! - floors stay mostly palette colour 2 so bullets and pickups read on top;
//! - every door keeps two posts and an open (colour 0) passage below its
//!   two lintel rows;
//! - every block keeps the shared 2px outer frame and 2px dark ring, only its
//!   8x8 centre emblem changes;
//! - every bomb wall is its own stage wall with the same hairline crack
//!   (#173), so it hides in that stage's masonry instead of standing out as
//!   the old brick.
//!
//! Index 9 is the shared look (the original art) for towns and the
//! Riftwild, which also undoes a dungeon's look after a streamed step out.

use crate::gbc::{parse_grid, scale2x, sprite_to_tiles, tile_2bpp_bytes};
use crate::grids;

/// ROM bank for the generated table and loader. Banks 1-31 are full; 44 had
/// about 12.9 KB free (Dec 2026), so the 1.8 KB table cannot crowd another file.
pub const STAGE_LOOK_BANK: u8 = 44;

/// Nine stage looks plus the shared one.
pub const LOOKS: usize = 10;
/// floor, crack, pebble, wall, bomb wall, door, pot, block TL/TR/BL/BR.
pub const TILES_PER_LOOK: usize = 11;

pub struct StageLook {
    pub name: &'static str,
    pub floor: [&'static str; 8],
    pub crack: [&'static str; 8],
    pub pebble: [&'static str; 8],
    pub wall: [&'static str; 8],
    /// The two lintel rows; the six rows below are always the open passage.
    pub door_top: [&'static str; 2],
    pub pot: [&'static str; 8],
    /// Centre of the 16x16 block (rows/columns 4..11).
    pub emblem: [&'static str; 8],
}

/// Pixels the #173 bomb crack overwrites: (row, col, colour). Colour 0 is
/// the hairline, colour 3 the two chips that keep it findable on dark stages.
pub const BOMB_CRACK: [(usize, usize, u8); 8] = [
    (1, 5, 0), (2, 4, 0), (3, 4, 0), (3, 5, 3),
    (4, 3, 0), (5, 2, 0), (5, 3, 3), (6, 2, 0),
];

pub const DOOR_PASSAGE: &str = "30000003";

pub const STAGE_LOOKS: [StageLook; 9] = [
    // 0 — Crystal Caverns: faceted geode blocks, crystal grit, gem block.
    StageLook {
        name: "crystal_caverns",
        floor: [
            "22222222",
            "22222222",
            "22232222",
            "22212222",
            "22222222",
            "22222212",
            "22222222",
            "12222222",
        ],
        crack: [
            "22222222",
            "22222212",
            "22222132",
            "22221222",
            "22213222",
            "22122222",
            "21222222",
            "22222222",
        ],
        pebble: [
            "22222222",
            "22232222",
            "22313222",
            "22232222",
            "22222222",
            "22222232",
            "22222222",
            "22222222",
        ],
        wall: [
            "33333333",
            "13222231",
            "12322321",
            "12233221",
            "12233221",
            "12322321",
            "13222231",
            "11111111",
        ],
        door_top: ["33133133", "30300303"],
        pot: [
            "...22...",
            "..2332..",
            ".231132.",
            "23111132",
            "21111112",
            ".211112.",
            "..2112..",
            "...22...",
        ],
        emblem: [
            "22233222",
            "22311322",
            "23111132",
            "31111113",
            "31111113",
            "23111132",
            "22311322",
            "22233222",
        ],
    },
    // 1 — Verdant Hollow: log palisade, grass tufts and roots, leaf block.
    StageLook {
        name: "verdant_hollow",
        floor: [
            "22222222",
            "22222222",
            "23232222",
            "22322222",
            "22222222",
            "22222232",
            "22222323",
            "22222222",
        ],
        crack: [
            "22222222",
            "11222222",
            "22122222",
            "22211222",
            "22222122",
            "22222211",
            "22222222",
            "22222222",
        ],
        pebble: [
            "22222222",
            "22232222",
            "22333222",
            "22232222",
            "22221222",
            "22222222",
            "22222222",
            "22222222",
        ],
        wall: [
            "12321232",
            "12321232",
            "12321222",
            "12321232",
            "12221232",
            "12321232",
            "12321232",
            "12321232",
        ],
        door_top: ["23333332", "32222223"],
        pot: [
            "...33...",
            "..2112..",
            ".211112.",
            "21311112",
            "21111112",
            "21111112",
            ".211112.",
            "..2222..",
        ],
        emblem: [
            "22222333",
            "22233313",
            "22331132",
            "23311322",
            "23113322",
            "23133222",
            "21332222",
            "12222222",
        ],
    },
    // 2 — Ember Depths: rounded basalt boulders, glowing fissures, flame.
    StageLook {
        name: "ember_depths",
        floor: [
            "22222222",
            "22222222",
            "22222122",
            "22221222",
            "22222222",
            "22222222",
            "12222222",
            "22222222",
        ],
        crack: [
            "22222222",
            "22221222",
            "22213222",
            "22132222",
            "22213222",
            "22221322",
            "22222122",
            "22222222",
        ],
        pebble: [
            "22222222",
            "22322222",
            "22222222",
            "22222232",
            "22222222",
            "23222222",
            "22222322",
            "22222222",
        ],
        wall: [
            "10333301",
            "13222231",
            "32222223",
            "32222221",
            "32222221",
            "32222211",
            "13222111",
            "01111110",
        ],
        door_top: ["13333331", "33211233"],
        pot: [
            "........",
            "2......2",
            "23333332",
            "21111112",
            "21311112",
            "21111112",
            ".211112.",
            ".2.22.2.",
        ],
        emblem: [
            "22223222",
            "22233222",
            "22313322",
            "23113132",
            "23111332",
            "31111113",
            "31111113",
            "23333332",
        ],
    },
    // 3 — Frost Vault: bevelled ice blocks with a shine, snow, snowflake.
    StageLook {
        name: "frost_vault",
        floor: [
            "22222222",
            "22222232",
            "22222322",
            "22222222",
            "22222222",
            "22222222",
            "23222222",
            "22222222",
        ],
        crack: [
            "22222222",
            "22122222",
            "22212212",
            "22221122",
            "22211222",
            "21222122",
            "22222212",
            "22222222",
        ],
        pebble: [
            "22222222",
            "23222222",
            "22222322",
            "22222222",
            "22322222",
            "22222223",
            "22222222",
            "22222222",
        ],
        wall: [
            "33333331",
            "32222321",
            "32223221",
            "32232221",
            "32322221",
            "32222221",
            "32222221",
            "11111111",
        ],
        door_top: ["33333333", "33030303"],
        pot: [
            "...22...",
            "..2332..",
            "...21...",
            "..2112..",
            ".231132.",
            ".211112.",
            ".211112.",
            "..2222..",
        ],
        emblem: [
            "22232222",
            "23232322",
            "22333222",
            "33313332",
            "22333222",
            "23232322",
            "22232222",
            "22222222",
        ],
    },
    // 4 — Toxic Mire: mossy slabs with drips, ripples and bubbles, bubble.
    StageLook {
        name: "toxic_mire",
        floor: [
            "22222222",
            "22222222",
            "22211122",
            "22122212",
            "22222222",
            "22222222",
            "22222222",
            "22222222",
        ],
        crack: [
            "22222222",
            "22232222",
            "22323222",
            "22232222",
            "22222222",
            "22222322",
            "22222222",
            "22222222",
        ],
        pebble: [
            "22222222",
            "21122222",
            "21112222",
            "22222222",
            "22222112",
            "22221112",
            "22222222",
            "22222222",
        ],
        wall: [
            "32333233",
            "23232323",
            "22222222",
            "21222212",
            "21222212",
            "22222212",
            "21222222",
            "11111111",
        ],
        door_top: ["23333332", "31000013"],
        pot: [
            "...22...",
            "..2112..",
            "..2112..",
            ".231112.",
            ".211112.",
            "21111112",
            "21111112",
            ".222222.",
        ],
        emblem: [
            "22333322",
            "23111132",
            "31311113",
            "31111113",
            "31111113",
            "31111113",
            "23111132",
            "22333322",
        ],
    },
    // 5 — Shadow Keep: riveted ashlar, flagstones, iron cross-banded block.
    StageLook {
        name: "shadow_keep",
        floor: [
            "11111111",
            "22222222",
            "12222222",
            "22222222",
            "12222222",
            "22222222",
            "12222222",
            "22222222",
        ],
        crack: [
            "11111111",
            "22222222",
            "12212222",
            "22221222",
            "12222122",
            "22221222",
            "12222222",
            "22222222",
        ],
        pebble: [
            "11111111",
            "23222222",
            "12222222",
            "22222222",
            "12222222",
            "22222232",
            "12222222",
            "22222222",
        ],
        wall: [
            "33333332",
            "32222221",
            "32122121",
            "32222221",
            "32222221",
            "32122121",
            "32222221",
            "21111111",
        ],
        door_top: ["33311333", "33100133"],
        pot: [
            "..2222..",
            ".211112.",
            "21211212",
            "21111112",
            "21111112",
            ".211112.",
            "..2112..",
            ".222222.",
        ],
        emblem: [
            "31222213",
            "13122131",
            "21311312",
            "22133122",
            "22133122",
            "21311312",
            "13122131",
            "31222213",
        ],
    },
    // 6 — Golden Temple: fluted frieze, mosaic inlays, sun block.
    StageLook {
        name: "golden_temple",
        floor: [
            "32222222",
            "22222222",
            "22222222",
            "22222222",
            "22221222",
            "22212122",
            "22221222",
            "22222222",
        ],
        crack: [
            "32222222",
            "22222222",
            "22212222",
            "22212222",
            "21131122",
            "22212222",
            "22212222",
            "22222222",
        ],
        pebble: [
            "32222222",
            "22222222",
            "22111222",
            "22131222",
            "22111222",
            "22222222",
            "22222222",
            "22222222",
        ],
        wall: [
            "33333333",
            "11111111",
            "32123212",
            "32123212",
            "32123212",
            "32123212",
            "32123212",
            "22222222",
        ],
        door_top: ["33333333", "33222233"],
        pot: [
            "..2222..",
            "...22...",
            "2.2112.2",
            "22111122",
            ".213112.",
            ".211112.",
            "..2112..",
            "..2222..",
        ],
        emblem: [
            "22212222",
            "21233212",
            "22333322",
            "13333331",
            "13333331",
            "22333322",
            "21233212",
            "22212222",
        ],
    },
    // 7 — Bloodmoon: skull ossuary, bone dust and claw cracks, skull block.
    StageLook {
        name: "bloodmoon",
        floor: [
            "22222222",
            "22222222",
            "22222222",
            "22233222",
            "22222222",
            "22222122",
            "22222222",
            "22222222",
        ],
        crack: [
            "22221222",
            "22221222",
            "22212222",
            "11122222",
            "22212222",
            "22221111",
            "22221222",
            "22221222",
        ],
        pebble: [
            "22222222",
            "23222222",
            "22222222",
            "22222232",
            "22322222",
            "22222222",
            "22222222",
            "22223222",
        ],
        wall: [
            "13333331",
            "32222223",
            "32112113",
            "32112113",
            "32222223",
            "13211231",
            "11323231",
            "11111111",
        ],
        door_top: ["13311331", "33000033"],
        pot: [
            "...22...",
            "..2332..",
            ".222222.",
            ".211112.",
            ".212212.",
            ".211112.",
            ".211112.",
            "..2222..",
        ],
        emblem: [
            "22333322",
            "23333332",
            "31133113",
            "31133113",
            "33311333",
            "23333332",
            "23131312",
            "22233222",
        ],
    },
    // 8 — Void Sanctum: engraved rune slabs, star specks and rifts, eye.
    StageLook {
        name: "void_sanctum",
        floor: [
            "22222222",
            "22222222",
            "22222322",
            "22222222",
            "22222222",
            "23222222",
            "22222222",
            "22222222",
        ],
        crack: [
            "22222222",
            "22222222",
            "21222222",
            "22112222",
            "22221122",
            "22222212",
            "22222222",
            "22222222",
        ],
        pebble: [
            "22222222",
            "22232222",
            "22333222",
            "22232222",
            "22222222",
            "22222222",
            "22222232",
            "22222222",
        ],
        wall: [
            "32222221",
            "22222221",
            "22121221",
            "22212221",
            "22212221",
            "22222221",
            "22222221",
            "11111111",
        ],
        door_top: ["33333333", "30333303"],
        pot: [
            "..2222..",
            ".211112.",
            "21311112",
            "21111112",
            ".211112.",
            "..2222..",
            "...22...",
            "..2222..",
        ],
        emblem: [
            "22222222",
            "22333322",
            "23111132",
            "31100113",
            "31100113",
            "23111132",
            "22333322",
            "22222222",
        ],
    },
];

fn grid(lines: &[&str]) -> Vec<Vec<u8>> {
    let g = parse_grid(lines);
    assert!(g.len() == 8 && g.iter().all(|r| r.len() == 8), "stage tiles are 8x8");
    g
}

pub fn bomb_wall(wall: &[Vec<u8>]) -> Vec<Vec<u8>> {
    let mut out = wall.to_vec();
    for (row, col, colour) in BOMB_CRACK {
        out[row][col] = colour;
    }
    out
}

pub fn door(top: &[&str; 2]) -> Vec<Vec<u8>> {
    let mut lines: Vec<&str> = top.to_vec();
    lines.extend(std::iter::repeat(DOOR_PASSAGE).take(6));
    grid(&lines)
}

/// The shared 16x16 block (scale2x of the 8x8 crate) with its centre
/// replaced by the stage emblem.
pub fn block(emblem: &[&str; 8]) -> Vec<Vec<u8>> {
    let mut big = scale2x(&parse_grid(&grids::BGT_BLOCK));
    let e = grid(emblem);
    for y in 0..8 {
        for x in 0..8 {
            big[y + 4][x + 4] = e[y][x];
        }
    }
    big
}

/// The eleven tiles of one look, in loader order.
pub fn look_tiles(look: usize) -> Vec<Vec<Vec<u8>>> {
    let (floor, crack, pebble, wall, door_tile, pot, blk) = if look < 9 {
        let s = &STAGE_LOOKS[look];
        (grid(&s.floor), grid(&s.crack), grid(&s.pebble), grid(&s.wall),
         door(&s.door_top), grid(&s.pot), block(&s.emblem))
    } else {
        (grid(&grids::BGT_FLOOR_PLAIN), grid(&grids::BGT_FLOOR_CRACK),
         grid(&grids::BGT_FLOOR_PEBBLE), grid(&grids::BGT_WALL_BRICK),
         grid(&grids::BGT_DOOR_FRAME), grid(&grids::BGT_POT),
         scale2x(&parse_grid(&grids::BGT_BLOCK)))
    };
    let bomb = if look < 9 { bomb_wall(&wall) } else { grid(&grids::BGT_WALL_BOMB) };
    let mut tiles = vec![floor, crack, pebble, wall, bomb, door_tile, pot];
    tiles.extend(sprite_to_tiles(&blk, 16, 16));
    assert_eq!(tiles.len(), TILES_PER_LOOK);
    tiles
}

pub fn generate() -> String {
    let mut bytes = Vec::with_capacity(LOOKS * TILES_PER_LOOK * 16);
    for look in 0..LOOKS {
        for tile in look_tiles(look) {
            bytes.extend(tile_2bpp_bytes(&tile));
        }
    }
    let per_look = TILES_PER_LOOK * 16;
    let mut o = format!(
        "// Auto-generated by quintra-assets (stage_looks.rs) — do not edit by hand.\n\
         #pragma bank {STAGE_LOOK_BANK}\n\
         #include <gb/gb.h>\n\
         #include \"core/types.h\"\n\
         #include \"render/tiles.h\"\n\n\
         // {LOOKS} looks (nine stages, then the shared town/Riftwild look) of\n\
         // {TILES_PER_LOOK} tiles each: floor, crack, pebble, wall, bomb wall, door,\n\
         // pot, block TL, TR, BL, BR. One flat table, like sprite_boss_stages:\n\
         // indexed pointer tables collapsed to entry 0 on cartridge.\n");
    let body = bytes.chunks(per_look).enumerate().map(|(look, chunk)| {
        let name = if look < 9 { STAGE_LOOKS[look].name } else { "shared" };
        let row = chunk.iter().map(|b| format!("0x{b:02X}")).collect::<Vec<_>>().join(", ");
        format!("    // {look}: {name}\n    {row}")
    }).collect::<Vec<_>>().join(",\n");
    o.push_str(&format!("static const u8 stage_look_art[{}] = {{\n{body}\n}};\n\n", bytes.len()));
    o.push_str(&format!(
        "// A same-stage door step streams with the LCD on, so skip copies that\n\
         // VRAM already holds. Every look has its own floor and wall (pinned by\n\
         // test), and anything that overwrites the other slots (the shared\n\
         // dungeon atlas, the Compass, a Colossus arena) rewrites these too.\n\
         static u8 stage_look_resident(u8 tile, const u8 *src) {{\n\
         \x20   u8 vram[16];\n\
         \x20   u8 i;\n\
         \x20   get_bkg_data(tile, 1, vram);\n\
         \x20   for (i = 0; i != 16; ++i)\n\
         \x20       if (vram[i] != src[i]) return 0;\n\
         \x20   return 1;\n\
         }}\n\n\
         // Writes one look. Floors are optional so a Colossus arena keeps its\n\
         // quiet plane.\n\
         void stage_look_write(u8 look, u8 floors) BANKED {{\n\
         \x20   const u8 *t;\n\
         \x20   if (look >= {LOOKS}) look = {shared};\n\
         \x20   t = stage_look_art + (u16)look * {per_look}u;\n\
         \x20   VBK_REG = 0;\n\
         \x20   if (floors && !stage_look_resident(BGT_FLOOR, t)) {{\n\
         \x20       set_bkg_data(BGT_FLOOR, 1, t);\n\
         \x20       set_bkg_data(BGT_FLOOR2, 2, t + 16);\n\
         \x20   }}\n\
         \x20   if (stage_look_resident(BGT_WALL, t + 48)) return;\n\
         \x20   set_bkg_data(BGT_WALL, 1, t + 48);\n\
         \x20   set_bkg_data(BGT_WALL_BOMB, 1, t + 64);\n\
         \x20   set_bkg_data(BGT_DOOR, 1, t + 80);\n\
         \x20   set_bkg_data(BGT_POT, 1, t + 96);\n\
         \x20   set_bkg_data(BGT_BLOCK, 1, t + 112);\n\
         \x20   set_bkg_data(BGT_BLOCK_TR, 3, t + 128);\n\
         }}\n\n\
         // The look whose wall VRAM holds, else the shared look. Every look's\n\
         // wall is its own (pinned by test) and an arena writes its stage's walls\n\
         // but never its floors, so the floor restore on the way out of an arena\n\
         // finds the stage's look without keeping a WRAM byte for it.\n\
         u8 stage_look_in_vram(void) BANKED {{\n\
         \x20   u8 look;\n\
         \x20   VBK_REG = 0;\n\
         \x20   for (look = 0; look != {LOOKS}; ++look)\n\
         \x20       if (stage_look_resident(BGT_WALL,\n\
         \x20               stage_look_art + (u16)look * {per_look}u + 48u)) return look;\n\
         \x20   return {shared};\n\
         }}\n",
        shared = LOOKS - 1));
    o
}

#[cfg(test)]
mod tests {
    use super::*;

    fn count(tile: &[Vec<u8>], colour: u8) -> usize {
        tile.iter().flatten().filter(|&&p| p == colour).count()
    }

    #[test]
    fn floors_stay_quiet_under_bullets() {
        for look in 0..LOOKS {
            for (i, tile) in look_tiles(look).iter().take(3).enumerate() {
                assert!(count(tile, 2) >= 48,
                    "look {look} floor {i} is too busy: {} base pixels", count(tile, 2));
                assert_eq!(count(tile, 0), 0, "look {look} floor {i} uses the void colour");
            }
        }
    }

    #[test]
    fn doors_keep_posts_and_an_open_passage() {
        for look in 0..LOOKS {
            let d = &look_tiles(look)[5];
            for row in &d[2..] {
                assert!(row[0] != 0 && row[7] != 0, "look {look} door lost a post");
                assert!(row[1..7].iter().all(|&p| p == 0), "look {look} door passage is not open");
            }
        }
    }

    #[test]
    fn bomb_walls_hide_in_their_own_masonry() {
        for look in 0..9 {
            let t = look_tiles(look);
            let differ = t[3].iter().flatten().zip(t[4].iter().flatten())
                .filter(|(a, b)| a != b).count();
            assert!((4..=8).contains(&differ),
                "look {look} bomb wall differs from its wall in {differ} pixels");
        }
    }

    #[test]
    fn blocks_share_the_frame_and_differ_by_emblem() {
        let shared = scale2x(&parse_grid(&grids::BGT_BLOCK));
        let mut emblems = std::collections::HashSet::new();
        for look in 0..9 {
            let b = block(&STAGE_LOOKS[look].emblem);
            for y in 0..16 {
                for x in 0..16 {
                    let inside = (4..12).contains(&y) && (4..12).contains(&x);
                    if !inside {
                        assert_eq!(b[y][x], shared[y][x], "look {look} block frame changed at {x},{y}");
                    }
                }
            }
            assert!(emblems.insert(STAGE_LOOKS[look].emblem), "look {look} reuses an emblem");
        }
    }

    #[test]
    fn every_stage_has_its_own_floor_wall_door_and_pot() {
        for kind in [0usize, 3, 5, 6] {
            let mut seen = std::collections::HashSet::new();
            for look in 0..LOOKS {
                let bytes = tile_2bpp_bytes(&look_tiles(look)[kind]);
                assert!(seen.insert(bytes), "tile kind {kind} of look {look} repeats another look");
            }
        }
    }

    #[test]
    fn no_floor_matches_the_colossus_arena_plane() {
        // tiles.c's bgt_arena_quiet: a flat colour-2 tile. The loader's
        // resident check must never mistake an arena plane for a look.
        let quiet = vec![vec![2u8; 8]; 8];
        for look in 0..LOOKS {
            assert_ne!(look_tiles(look)[0], quiet, "look {look} floor is the arena plane");
        }
    }

    #[test]
    fn shared_look_is_the_original_art() {
        let t = look_tiles(LOOKS - 1);
        assert_eq!(tile_2bpp_bytes(&t[0]), tile_2bpp_bytes(&parse_grid(&grids::BGT_FLOOR_PLAIN)));
        assert_eq!(tile_2bpp_bytes(&t[3]), tile_2bpp_bytes(&parse_grid(&grids::BGT_WALL_BRICK)));
        assert_eq!(tile_2bpp_bytes(&t[4]), tile_2bpp_bytes(&parse_grid(&grids::BGT_WALL_BOMB)));
    }

    #[test]
    fn golden_matches_checked_in_source() {
        let root = concat!(env!("CARGO_MANIFEST_DIR"), "/../../..");
        let path = format!("{root}/src/render/tiles_stage_look_gen.c");
        let checked_in = std::fs::read_to_string(&path)
            .unwrap_or_else(|e| panic!("read {path}: {e}"));
        assert_eq!(generate(), checked_in,
            "stage looks differ from the checked-in tiles_stage_look_gen.c — \
             regenerate via `cargo run -p quintra-assets` and commit both");
    }
}
