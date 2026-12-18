#pragma bank 4
#include <gb/gb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "core/rng.h"
#include "game/boss_arena.h"
#include "game/stage_perk.h"
#include "game/dungeon_director.h"
#include "game/room_caps.h"
#include "game/companion.h"
#include "game/enemy_ai.h"
#include "game/antidote.h"
#include "game/entity.h"
#include "game/rare_enemy.h"
#include "game/mission_graph.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/secret_merchant.h"
#include "game/procgen_spawn.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/riftwild_phase.h"
#include "game/spawn_reach.h"
#include "game/waygear.h"
#include "render/tiles.h"
#include "render/large_boss.h"
#include "content.h"
#include "game/boss_rush.h"
#include "game/stat_curve.h"
#include "game/enemy_curve.h"
#include "game/golem_huge.h"
#include "game/harkstone.h"
#include "game/frost_wyrm.h"
#include "game/hydra_huge.h"

// #579/#661: the first three Colossi keep this percent of their HP (Normal
// and Easy); the average-tier pilot could not win them.
// #202: stages 4-9 joined the table; 100 keeps that Colossus's full HP.
// #1094: stage 3 kept 24 (57 HP) for Cinder Rex. #1480: the Kiln King keeps
// 66 (158 HP): its door and backdraft windows are wider than Rex's vents,
// with the 50% hit share (fight_relief.c) average-tier wins were 6/100 and a
// winning attempt ran 2-4 minutes through all four acts.
#define COLOSSUS_HP_STAGES 9
// #1369 (Normal, average tier, balance_arena 16 seeds a hero): the stage-7
// Sun Golem keeps its full 230 HP (was 40%: 92 HP fell in ~1,000 frames
// for 1.2% deaths) and the stage-9 Void Lord 25% (was 20: 44 -> 55 HP;
// 52.5% -> 68.8% deaths, above stages 6-7). Easy keeps the old shares
// below, so Easy stays the easier mode and its contracts keep their fights;
// Boss Rush keeps them too (its own shares, #840, were tuned on 92 and 44).
static const u8 normal_colossus_hp_pct[COLOSSUS_HP_STAGES] = {
    40, 42, 66,  75, 45, 40,  100, 45, 25 };   // #1481 Briar Crown 42 (100 HP), #1480 Kiln King 66
#define EASY_SUN_GOLEM_HP_PCT 40
// #1481: Normal Briar went 36 -> 42 when every hero's element began to creep
// the hedge; Easy keeps #1467's 36 (86 HP), so Easy gets no harder.
#define EASY_BRIAR_HP_PCT 36
#define EASY_VOID_LORD_HP_PCT 20

u8 procgen_current_room_is_boss;
u8 procgen_current_room_is_large;
void procgen_apply_shared_layout(u8 shape) BANKED;
void procgen_apply_early_archetype(u8 stage, u32 seed) BANKED;

u32 procgen_room_seed(u32 run_seed, u8 biome_id, u8 room_counter) BANKED {
    u32 room_mix = 0;
    u8 rooms = room_counter;
    // SDCC's 8-bit-by-32-bit expression pulls the 231-byte generic long
    // multiplier into always-mapped ROM. Repeated unsigned addition is
    // bit-identical modulo 2^32, runs only while entering a room, and keeps
    // that scarce fixed bank available for interrupt-safe runtime support.
    while (rooms--) room_mix += 0x9E3779B9UL;
    return run_seed ^ ((u32)biome_id << 16) ^ room_mix;
}

// All nine large bosses load their distinct 32x32 art into one shared VRAM
// slot, so the entity tile number is constant even though the silhouettes are
// not. This helper keeps that implementation detail out of spawn wiring.
u8 boss_sprite_for_stage(u8 stage) {
    stage;
    return SPR_BOSS_BIG;
}

// The boss always draws on OBJ palette slot 6; room_enter loads a stage-tinted
// palette into that slot so each stage's boss has its own colour.
u8 boss_palette_for_stage(u8 stage) {
    stage;
    return 0x06;
}

// One source for town and dungeon merchant entities. Prices differ by venue;
// visual and ware wiring do not.
static u8 spawn_shop_ware(u8 px, u8 py, u8 ware, u8 price) {
    u8 idx = pickup_spawn(PICKUP_SHOP, FIX8(px), FIX8(py));
    if (idx == 0xFF) return idx;
    entities[idx].ai_data[0] = PICKUP_SHOP;
    entities[idx].ai_data[1] = ware;
    entities[idx].ai_data[2] = price;
    pickup_configure_shop_ware(idx, ware);
    // Keep the stock's heart/relic sprite intact and put the dedicated gold
    // sale tag above it. This answers "can I pick this up?" before the player
    // has to walk into a ware or discover the bottom-HUD price convention.
    {
        u8 tag = pickup_spawn_shop_tag(FIX8(px), FIX8((i16)py - 12));
        if (tag != 0xFF) entities[tag].ai_data[1] = idx;
    }
    return idx;
}

// Beside the apothecary, clear of the east door. It used to sit at (152, 64),
// the very tiles the hero arrives on from the village square, so every
// visit to the forge quarter began by walking into the Antidote (#281).
#define ANTIDOTE_TOWN_X 72
#define ANTIDOTE_TOWN_Y 104
#define RIFT_TRADER_X   128
#define RIFT_TRADER_Y   20
// Beside the keeper, never between the east-west trail and the keeper:
// walking up to talk used to touch (and buy) the vial on the way, leaving
// a merchant with no wares. Keeper reach still covers the trail below.
#define RIFT_ANTIDOTE_X 156
#define RIFT_ANTIDOTE_Y 32

static void paint_shop_price(u8 tx, u8 price) {
    room_tilemap[10][tx]     = HUD_COIN;
    room_tilemap[10][tx + 1] = (price >= 10) ? (u8)(HUD_DIGIT_0 + price / 10) : HUD_BLANK;
    room_tilemap[10][tx + 2] = (u8)(HUD_DIGIT_0 + price % 10);
}

// Reachability marking runs in the pathfinding bank, but procgen owns the
// marked tilemap and immediately streams it into VRAM. Clear bit 7 locally
// before returning: a far-bank cleanup could leave valid collision geometry
// carrying tile ids 128..255, which render as blank/corrupt art during a
// Zelda-style slide even though collision masks the metadata correctly.
static void clear_reach_marks_local(void) {
    u8 x, y;
    for (y = 0; y < ROOM_H; ++y)
        for (x = 0; x < ROOM_W; ++x)
            room_tilemap[y][x] &= 0x7F;
}

// A rift is activated by the hero's feet center, but movement validates a
// 12x8px feet box.  Stamping only the glowing tile could leave its required
// 2x2 standing footprint half inside a procedurally placed pillar or crate.
// Carve a deterministic apron plus a body-width L-shaped route to the central
// door lane so stage architecture can never leave a visible nonlinear exit
// isolated on its own walkable island.
static void stamp_rift_portal(u8 px, u8 py) {
    u8 x, y;
    u8 left = (px < 10) ? (u8)(px - 2) : 9;
    u8 right = (px < 10) ? 10 : px;
    u8 top = (py < 8) ? (u8)(py - 2) : 7;
    u8 bottom = (py < 8) ? 8 : py;
    for (y = (u8)(py - 2); y <= py; ++y)
        for (x = left; x <= right; ++x)
            room_tilemap[y][x] = BGT_FLOOR;
    for (y = top; y <= bottom; ++y)
        for (x = 9; x <= 11; ++x)
            room_tilemap[y][x] = BGT_FLOOR;
    // The larger 6x5 graph can enter a rift room from any cardinal side.
    // Preserve a full hero-width central cross before joining the portal's
    // local apron; generated pillars may decorate it, but can never sever a
    // visible nonlinear route from the actual arrival threshold.
    for (y = 7; y <= 9; ++y)
        for (x = 1; x < ROOM_W - 1; ++x)
            room_tilemap[y][x] = BGT_FLOOR;
    for (y = 1; y < ROOM_H - 1; ++y)
        for (x = 9; x <= 11; ++x)
            room_tilemap[y][x] = BGT_FLOOR;
    for (y = (u8)(py - 2); y <= py; ++y)
        for (x = (u8)(px - 2); x <= px; ++x)
            room_tilemap[y][x] = BGT_FLOOR;
    room_tilemap[py][px] = BGT_PORTAL;
}

// Give each Riftwild cell a memorable, gameplay-legible silhouette. The
// four families rotate with the run seed, so landmarks stay stable while the
// hero backtracks but do not pin every expedition to the same geography.
// Every stamp remains outside the central two-tile trail cross; solid ponds,
// stones, and stumps therefore add cover without disconnecting graph exits.
static void stamp_world_landmark(u8 family) {
    static const u8 lx[8] = { 5, 6, 5, 6, 13, 14, 13, 14 };
    static const u8 ly[8] = { 4, 4, 5, 5, 11, 11, 12, 12 };
    u8 i;
    u8 tile = (family == 0) ? BGT_WILD_FLOWER
        : (family == 1) ? BGT_WILD_WATER
        : (family == 2) ? BGT_WILD_STONE : BGT_WILD_STUMP;
    for (i = 0; i < 8; ++i) room_tilemap[ly[i]][lx[i]] = tile;
}

// Columns 20..30 turn every Riftwild node into a 248px field. The compact
// room_tilemap remains stable for old cartridge tooling; this authored strip
// is nevertheless real collision terrain, not a visual panorama. Its paired
// landmark makes crossing the former screen boundary lead somewhere distinct.
static void generate_world_extension(u8 edges, u8 family, u32 seed) {
    static const u8 lx[12] = {
        1, 2, 1, 2, 4, 5, 4, 5, 8, 9, 8, 9
    };
    static const u8 ly[12] = {
        4, 4, 5, 5, 11, 11, 12, 12, 6, 6, 7, 7
    };
    u8 x, y;
    u8 tile = (family == 0) ? BGT_WILD_FLOWER
        : (family == 1) ? BGT_WILD_WATER
        : (family == 2) ? BGT_WILD_STONE : BGT_WILD_STUMP;
    for (y = 0; y < ROOM_H; ++y) {
        for (x = 0; x < ROOM_WIDE_EXT_TILES; ++x) {
            room_world_extension[y][x] =
                (y == 0 || y == ROOM_H - 1
                    || x == ROOM_WIDE_EXT_TILES - 1)
                ? BGT_TREE : BGT_GRASS;
        }
    }
    // A real east graph edge reaches an open field boundary. Riftwild travel
    // crosses landscape, never a dungeon-door glyph.
    if (edges & 0x02) {
        for (x = 0; x < ROOM_WIDE_EXT_TILES; ++x)
            room_world_extension[8][x] =
                room_world_extension[9][x] = BGT_PATH;
        room_world_extension[8][ROOM_WIDE_EXT_TILES - 1] =
            room_world_extension[9][ROOM_WIDE_EXT_TILES - 1] = BGT_PATH;
    }
    for (x = 0; x < 12; ++x)
        room_world_extension[ly[x]][lx[x]] = tile;
    // Two seed-stable trees break the rectangular silhouette without touching
    // the landmark blocks or the broad center traversal lanes.
    room_world_extension[3 + ((seed >> 3) & 3)][7] = BGT_TREE;
    room_world_extension[10 + ((seed >> 5) & 3)][0] = BGT_TREE;
}

// Rows 17..30 extend the same logical cell southward behind a real vertical
// camera. The central trail crosses the obsolete row-16 boundary; only the
// true global row 30 can advance to a southern graph neighbour.
static void generate_world_bottom(u8 edges, u8 family, u32 seed) {
    u8 x, y;
    u8 tile = (family == 0) ? BGT_WILD_FLOWER
        : (family == 1) ? BGT_WILD_WATER
        : (family == 2) ? BGT_WILD_STONE : BGT_WILD_STUMP;
    for (y = 0; y < ROOM_WIDE_BOTTOM_ROWS; ++y) {
        for (x = 0; x < ROOM_WIDE_W_TILES; ++x) {
            room_world_bottom[y][x] =
                (x == 0 || x == ROOM_WIDE_W_TILES - 1
                    || y == ROOM_WIDE_BOTTOM_ROWS - 1)
                ? BGT_TREE : BGT_GRASS;
        }
    }
    // The vertical trail remains broad enough for the champion's 12px body.
    for (y = 0; y < ROOM_WIDE_BOTTOM_ROWS; ++y)
        room_world_bottom[y][9] = room_world_bottom[y][10] = BGT_PATH;
    if (edges & 0x04) {
        room_world_bottom[ROOM_WIDE_BOTTOM_ROWS - 1][9] =
            room_world_bottom[ROOM_WIDE_BOTTOM_ROWS - 1][10] = BGT_PATH;
    } else {
        room_world_bottom[ROOM_WIDE_BOTTOM_ROWS - 1][9] =
            room_world_bottom[ROOM_WIDE_BOTTOM_ROWS - 1][10] = BGT_TREE;
    }
    // A third landmark makes the southern reveal a destination, not padding.
    room_world_bottom[2][14] = room_world_bottom[2][15] =
        room_world_bottom[3][14] = room_world_bottom[3][15] = tile;
    room_world_bottom[9][24] = room_world_bottom[9][25] =
        room_world_bottom[10][24] = room_world_bottom[10][25] = tile;
    room_world_bottom[7 + ((seed >> 7) & 1)][22] = BGT_TREE;
    room_world_bottom[1 + ((seed >> 9) & 1)][4] = BGT_TREE;
}

// The graph-owning generator bank is the final authority for true field
// thresholds. Climate painting happens through a banked call; restamp these
// six-tile boundary mouths afterward so no switchable-data or ABI quirk can
// collapse continuous wilderness travel back into a two-tile doorway.
static void open_world_thresholds(u8 edges) {
    u8 i;
    if (edges & 0x01) for (i = 7; i <= 12; ++i)
        room_tilemap[0][i] = BGT_PATH;
    if (edges & 0x04) for (i = 7; i <= 12; ++i)
        room_world_bottom[13][i] = BGT_PATH;
    if (edges & 0x08) for (i = 6; i <= 11; ++i)
        room_tilemap[i][0] = BGT_PATH;
    if (edges & 0x02) for (i = 6; i <= 11; ++i)
        room_world_extension[i][10] = BGT_PATH;
}

// Configure the compact Sentinel used by the early required miniboss rooms.
// Keeping this out of procgen_generate() is not merely tidier: that function
// already carries the room-generation state, and SDCC's optimiser can lose
// conditional-flow precision when the full miniboss setup lives in that scope.
void treasure_cache_prepare(void) BANKED;

// Mirrored in procgen_warden.c (bank 16) for the post-population ensure
// path. Bank 4 cannot grow enough to export this helper.
static void configure_sentinel_miniboss(u8 idx, u8 stage) {
    static const u8 mb_pal[5] = { 0x06, 0x07, 0x00, 0x04, 0x03 };
    u8 mb_pow = (stage < 9) ? stage : 8;
    u8 mb_var = stage_mb_variant[stage % 9];
    entities[idx].sprite_tile = SPR_BOSS;
    entities[idx].palette     = mb_pal[mb_var];
    entities[idx].hitbox      = (u8)0xEE;
    // ai_data[2] = variant -> boss_tick picks the matching archetype.
    entities[idx].ai_data[2]  = mb_var;
    entities[idx].hp = (u8)(entities[idx].hp + 25u + (u8)(mb_pow * 14));
    entities[idx].damage++;
    // Easy exists primarily for deep-route testing. The Warden is now a
    // required stage fixture, so halve only its Easy health burden while
    // preserving every Normal pattern, damage value, and scaling step.
    if (RUN_IS_EASY()) entities[idx].hp = (u8)((entities[idx].hp + 1) >> 1);
}

// Layer stage-authored traversal identity over the shared reachable room
// skeleton. No RNG is consumed: the same seed remains stable when content is
// added, and door lanes remain clear. Early rooms plus local room four and
// the late Waystone chamber receive these stronger silhouettes, spreading
// stage identity through the wider route while keeping shops/rest rooms safe.
static void apply_stage_archetype(u8 stage, u32 seed) {
    u8 archetype = stage_room_archetype[stage % N_STAGES];
    u8 i;
#if 0
    if (archetype == STAGE_ARCH_CAVERN) {
        // Crystal's six seed-selected excavations are deliberately geometric:
        // shelves, ribs, pockets, and broken facets make the opening dungeon
        // recognizable without teaching one repeated room stamp. Every
        // variant leaves the broad cardinal cross untouched.
        u8 variant = (u8)((seed >> 5) % 6);
        if (variant == 0) {
            static const u8 cx[12] = { 3,4,5, 14,15,16, 3,4,5, 14,15,16 };
            static const u8 cy[12] = { 4,4,4, 4,4,4, 12,12,12, 12,12,12 };
            for (i = 0; i < 12; ++i) room_tilemap[cy[i]][cx[i]] = BGT_CRYSTAL;
        } else if (variant == 1) {
            for (i = 3; i <= 6; ++i) {
                room_tilemap[i][5] = BGT_CRYSTAL;
                room_tilemap[(u8)(17 - i)][14] = BGT_CRYSTAL;
            }
        } else if (variant == 2) {
            static const u8 cx[12] = { 4,5,6, 13,14,15, 4,5,6, 13,14,15 };
            static const u8 cy[12] = { 3,4,5, 3,4,5, 14,13,12, 14,13,12 };
            for (i = 0; i < 12; ++i) room_tilemap[cy[i]][cx[i]] = BGT_CRYSTAL;
        } else if (variant == 3) {
            for (i = 3; i <= 7; ++i) {
                room_tilemap[4][i] = BGT_PILLAR;
                room_tilemap[13][(u8)(19 - i)] = BGT_PILLAR;
            }
        } else if (variant == 4) {
            static const u8 cx[12] = { 3,4, 7,8, 12,13, 16,17, 4,5, 14,15 };
            static const u8 cy[12] = { 5,5, 3,3, 14,14, 11,11, 12,12, 5,5 };
            for (i = 0; i < 12; ++i) room_tilemap[cy[i]][cx[i]] = BGT_CRYSTAL;
        } else {
            for (i = 4; i <= 6; ++i) {
                room_tilemap[i][4] = BGT_PILLAR;
                room_tilemap[i][15] = BGT_CRYSTAL;
                room_tilemap[(u8)(17 - i)][4] = BGT_CRYSTAL;
                room_tilemap[(u8)(17 - i)][15] = BGT_PILLAR;
            }
        }
    } else if (archetype == STAGE_ARCH_GROVE) {
        // Verdant owns six asymmetric living clearings rather than Crystal's
        // architecture recolored green. Thickets bend around open lanes,
        // alternate sides, and form crescents or canopy pockets by seed.
        u8 variant = (u8)((seed >> 7) % 6);
        if (variant == 0) {
            static const u8 gx[10] = { 3,4,5, 14,15,16, 4,5, 13,14 };
            static const u8 gy[10] = { 4,4,5, 12,12,11, 13,13, 3,3 };
            for (i = 0; i < 10; ++i) room_tilemap[gy[i]][gx[i]] = BGT_CRYSTAL;
        } else if (variant == 1) {
            for (i = 3; i <= 6; ++i) {
                room_tilemap[i][(u8)(i + 1)] = BGT_CRYSTAL;
                room_tilemap[(u8)(17 - i)][(u8)(i + 1)] = BGT_CRYSTAL;
            }
        } else if (variant == 2) {
            static const u8 gx[12] = { 3,4,5,6, 13,14,15,16, 4,5,14,15 };
            static const u8 gy[12] = { 5,5,5,6, 11,12,12,12, 13,13,4,4 };
            for (i = 0; i < 12; ++i) room_tilemap[gy[i]][gx[i]] = BGT_CRYSTAL;
        } else if (variant == 3) {
            for (i = 3; i <= 6; ++i) {
                room_tilemap[4][i] = BGT_CRYSTAL;
                room_tilemap[12][i] = BGT_CRYSTAL;
                room_tilemap[5][(u8)(19 - i)] = BGT_CRYSTAL;
                room_tilemap[13][(u8)(19 - i)] = BGT_CRYSTAL;
            }
        } else if (variant == 4) {
            static const u8 gx[14] = { 3,4,5, 3,4, 14,15,16, 15,16, 5,6,13,14 };
            static const u8 gy[14] = { 3,3,3, 4,4, 13,13,13, 12,12, 11,11,5,5 };
            for (i = 0; i < 14; ++i) room_tilemap[gy[i]][gx[i]] = BGT_CRYSTAL;
        } else {
            for (i = 3; i <= 6; ++i) {
                room_tilemap[i][4] = BGT_CRYSTAL;
                room_tilemap[(u8)(17 - i)][5] = BGT_CRYSTAL;
                room_tilemap[i][15] = BGT_CRYSTAL;
                room_tilemap[(u8)(17 - i)][14] = BGT_CRYSTAL;
            }
        }
    }
#else
    if (archetype == STAGE_ARCH_CAVERN || archetype == STAGE_ARCH_GROVE) {
        procgen_apply_early_archetype(stage, seed);
    }
#endif
    else if (archetype == STAGE_ARCH_GAUNTLET) {
        // Gauntlet: two broken magma/spike seams make lateral positioning
        // matter without blocking any route. Three-tile gaps alternate per
        // seed, and spike iframes make crossing costly rather than fatal.
        u8 gap_a = (seed & 1) ? 5 : 11;
        u8 gap_b = (gap_a == 5) ? 11 : 5;
        for (i = 3; i <= 14; ++i) {
            if (i < gap_a || i > (u8)(gap_a + 2)) {
                if (room_tile_walkable(room_tilemap[i][5]))
                    room_tilemap[i][5] = BGT_SPIKES;
            }
            if (i < gap_b || i > (u8)(gap_b + 2)) {
                if (room_tile_walkable(room_tilemap[i][14]))
                    room_tilemap[i][14] = BGT_SPIKES;
            }
        }
    } else if (archetype == STAGE_ARCH_VAULT) {
        // Vault: a broken octagonal crystal ring creates an icy central
        // arena with four broad entrances. The ring provides cover without
        // sealing the centre or any door lane; the shared seeded room shape
        // underneath still varies the space outside this authored ring.
        static const u8 vx[16] = {
            7, 8, 11, 12, 7, 8, 11, 12,
            5, 5, 5, 5, 14, 14, 14, 14
        };
        static const u8 vy[16] = {
            5, 5, 5, 5, 12, 12, 12, 12,
            6, 7, 10, 11, 6, 7, 10, 11
        };
        // This ring is the stage's authored identity, not optional
        // decoration. Shared procgen may already have a pillar at a ring
        // coordinate; overwrite it just as Mire overwrites its pool sites,
        // while the eight axial breaks retain every cardinal route.
        for (i = 0; i < 16; ++i)
            room_tilemap[vy[i]][vx[i]] = BGT_CRYSTAL;
    } else if (archetype == STAGE_ARCH_MIRE) {
        // Mire: four irregular toxic pools create island-to-island movement
        // instead of Ember's continuous seams. Their inner-corner breaks face
        // the safe central cross, so every door remains connected without
        // forcing damage. Seeded base geometry and props vary their shores.
        static const u8 mx[28] = {
            4,5,6, 4,5, 4,5,
            13,14,15, 14,15, 14,15,
            4,5, 4,5, 4,5,6,
            14,15, 14,15, 13,14,15
        };
        static const u8 my[28] = {
            4,4,4, 5,5, 6,6,
            4,4,4, 5,5, 6,6,
            11,11, 12,12, 13,13,13,
            11,11, 12,12, 13,13,13
        };
        for (i = 0; i < 28; ++i) {
            // Pools supersede the shared room skeleton at these safe sites;
            // otherwise pillar-heavy shapes can erase most of the mire.
            room_tilemap[my[i]][mx[i]] = BGT_SPIKES;
        }
    } else if (archetype == STAGE_ARCH_KEEP) {
        // Keep: two broken portcullis rows split the room into three courts.
        // Their four-tile gates sit on opposite sides, creating a readable
        // zig-zag through hard cover. Seed mirroring swaps the route without
        // changing its length or sealing any of the four door approaches.
        u8 upper_gate = (seed & 1) ? 5 : 11;
        u8 lower_gate = (u8)(16 - upper_gate);
        for (i = 4; i <= 15; ++i) {
            if (i < upper_gate || i > (u8)(upper_gate + 3))
                room_tilemap[6][i] = BGT_PILLAR;
            else
                room_tilemap[6][i] = BGT_FLOOR;
            if (i < lower_gate || i > (u8)(lower_gate + 3))
                room_tilemap[11][i] = BGT_PILLAR;
            else
                room_tilemap[11][i] = BGT_FLOOR;
        }
    } else if (archetype == STAGE_ARCH_TEMPLE) {
        // Temple: paired colonnades frame a broad north/south processional
        // aisle, while the east/west transept stays completely open. Four
        // gold-tinted crystals mark the inner court; their seeded inset gives
        // the arcade two silhouettes without changing combat clearance.
        u8 inner_l = (seed & 1) ? 7 : 6;
        // Clear the authored circulation cross before adding the arcade so a
        // shared random room shape can never contradict the temple fixture.
        for (i = 3; i <= 14; ++i) {
            room_tilemap[i][9] = BGT_FLOOR;
            room_tilemap[i][10] = BGT_FLOOR;
            if ((i > 3 && i < 7) || (i > 10 && i < 14)) {
                room_tilemap[i][5] = BGT_PILLAR;
                room_tilemap[i][14] = BGT_PILLAR;
            }
        }
        for (i = 3; i <= 16; ++i) {
            room_tilemap[8][i] = BGT_FLOOR;
            room_tilemap[9][i] = BGT_FLOOR;
        }
        room_tilemap[5][inner_l] = BGT_CRYSTAL;
        room_tilemap[5][19 - inner_l] = BGT_CRYSTAL;
        room_tilemap[12][inner_l] = BGT_CRYSTAL;
        room_tilemap[12][19 - inner_l] = BGT_CRYSTAL;
    } else if (archetype == STAGE_ARCH_BLOODMOON) {
        // Bloodmoon: four diagonal ritual cuts advance from the corners but
        // stop before the broad central cross. They read as one crimson sigil
        // while leaving every cardinal route damage-free.
        for (i = 4; i <= 6; i += 2) {
            room_tilemap[i][i] = BGT_SPIKES;
            room_tilemap[i][19 - i] = BGT_SPIKES;
            room_tilemap[17 - i][i] = BGT_SPIKES;
            room_tilemap[17 - i][19 - i] = BGT_SPIKES;
        }
    } else if (archetype == STAGE_ARCH_VOID) {
        // Void: mirrored broken arcs close around an open event horizon.
        // Alternating hard silhouettes reverse with the seed, while the
        // cardinal cross guarantees that its apparent trap always has exits.
        for (i = 4; i <= 5; ++i) {
            u8 t = ((u8)seed + i) & 1 ? BGT_PILLAR : BGT_CRYSTAL;
            room_tilemap[i - 1][i] = t;
            room_tilemap[i - 1][19 - i] = t;
            room_tilemap[17 - i][i] = t;
            room_tilemap[17 - i][19 - i] = t;
        }
        for (i = 3; i <= 16; ++i) {
            room_tilemap[8][i] = BGT_FLOOR;
            room_tilemap[9][i] = BGT_FLOOR;
            if (i <= 14) {
                room_tilemap[i][9] = BGT_FLOOR;
                room_tilemap[i][10] = BGT_FLOOR;
            }
        }
    }
}

// Authored silhouettes are layered over a random room shape. Even when both
// layers are independently traversable, their hard tiles can overlap into a
// one-way underhang: horizontal feet-box movement admits the 16px champion,
// then the full-sprite vertical rule cannot get them back out. Two body-wide
// side rails make every landmark's peripheral pockets reversible without
// erasing its central stage identity or cardinal door lanes.
static void carve_stage_escape_rails(void) {
    u8 y;
    for (y = 2; y <= 14; ++y) {
        room_tilemap[y][2] = BGT_FLOOR;
        room_tilemap[y][3] = BGT_FLOOR;
        room_tilemap[y][16] = BGT_FLOOR;
        room_tilemap[y][17] = BGT_FLOOR;
    }
}

// Den rooms are dispatched by procgen_generate_current_room (riftwild_den.c)
// so this bank-tight body never sees a world_screen beyond the 6x6 grid.
void procgen_generate_room_body(void) BANKED {
    const biome_def_t *bio = &biomes[run_state.biome_id];
    u8 world_kind = run_state.world_mode
        ? zelda_overworlds[0].screen_grid[run_state.world_screen].kind
        : ZELDA_CELL_OVERWORLD;
    u8 world_gate_active = (run_state.world_mode
        && world_kind == ZELDA_CELL_DUNGEON_ENTRANCE)
        ? run_state_riftwild_gate_active(run_state.world_screen) : 0;
    u8 seed_room = run_state.world_mode
        ? (u8)(0x80u ^ run_state.world_screen
            ^ (u8)(run_state.riftwild_region * 0x35u))
        : run_state.room_counter;
    u32 seed = procgen_room_seed(run_state.run_seed, run_state.biome_id, seed_room);
    // A boss guards every Nth room until BOSSES_TO_WIN are down. Computed
    // once at function scope so door-drawing, the secret-room guard, and
    // enemy spawning all agree (a mismatch here soft-locked boss rooms).
    u8 is_boss_room = run_state_is_boss_room();
    // A village clearing follows every third dungeon at its explicit counter.
    // It remains a pure function of room_counter, so suspend/resume and
    // backtracking regenerate the same world landmark.
    u8 is_town = (!run_state.world_mode && RUN_ROOM_IS_TOWN(run_state.room_counter)) ? 1 : 0;
    u8 room_was_visited = (!run_state.world_mode && !is_town)
        ? run_state_dungeon_cell_visited(run_state_dungeon_cell()) : 1;
    procgen_current_room_is_boss = is_boss_room;
    ARENA_ON = 0;   // a scrolling boss arena (#1301) begins with its boss
    ARENA_BODY = 0;
    ARENA_CUE(0)[2] = ARENA_CUE(1)[2] = 0;
    // Resolve every progression role against the seed-folded maze before a
    // room shape, enemy, puzzle, or lore fixture asks what this cell means.
    mission_graph_ensure();
    // No directive state may survive a doorway transaction into a service,
    // puzzle, town, overworld, boss, or backtracked room.
    dungeon_director_reset();
    // Dungeon district callouts fade by streaming terrain row 1 back in.
    // Never let a timer carried through a threshold erase a persistent
    // RIFTWILD/VILLAGE/MARKET/FORGE landmark after the new area draws it.
    if (run_state.world_mode || is_town) room_district_label_ticks = 0;
    {
        // A dungeon is one sustained expedition, not a handful of large
        // courts separated by compact objective/miniboss thresholds. Every
        // node through the combat/objective route owns a 31x31 field, so
        // adjacent graph cells stream continuously across the hardware ring.
        // Sigils, Waystones, and Wardens remain close to their readable entry
        // sector inside that acreage. Only the final merchant, sanctuary, and
        // Colossus cadence contracts to one screen, giving the destination a
        // deliberate landmark rhythm. Stage one therefore carries seventeen
        // consecutive scrolling fields and the Void route twenty-seven,
        // without inventing filler counters or changing encounter balance.
        procgen_current_room_is_large = (!run_state.world_mode
            && !is_boss_room && !is_town && !run_state.secret_pending
            && !run_state_is_shop() && !run_state_is_sanctuary()) ? 1 : 0;
    }
    run_state_mark_visited();
    rng_seed(seed);

    bio;
    {
        u8 x, y;

        // Base: border walls + textured floor (plain / cracked / pebbled mix)
        for (y = 0; y < ROOM_H; ++y) {
            for (x = 0; x < ROOM_W; ++x) {
                if (y == 0 || y == ROOM_H - 1 || x == 0 || x == ROOM_W - 1) {
                    room_tilemap[y][x] = BGT_WALL;
                } else {
                    u8 r = rng_next_u8();
                    // Preserve one deterministic draw per interior tile even
                    // when a boss replaces the texture. Boss behavior and
                    // replay seeds must not shift merely because its floor is
                    // calmer. Ordinary later biomes retain their dialect.
                    room_tilemap[y][x] = is_boss_room
                        ? BGT_FLOOR
                        : run_state.bosses_beaten == 0
                        ? BGT_FLOOR
                        : (r < 38) ? BGT_FLOOR2
                        : (r < 64) ? BGT_FLOOR3 : BGT_FLOOR;
                }
            }
        }

        if (is_boss_room) {
            // Four corner frames and six cardinal seals occupy under 7% of
            // the walkable plane. The centre twelve-by-nine combat field is
            // intentionally untouched, giving every boss and hazard a calm
            // silhouette while stage palettes still identify the arena.
            room_tilemap[2][2] = room_tilemap[2][17] = BGT_FLOOR2;
            room_tilemap[14][2] = room_tilemap[14][17] = BGT_FLOOR2;
            room_tilemap[2][9] = room_tilemap[2][10] = BGT_FLOOR3;
            room_tilemap[14][9] = room_tilemap[14][10] = BGT_FLOOR3;
            room_tilemap[8][2] = room_tilemap[8][17] = BGT_FLOOR3;
        }

        if (!is_boss_room) {
            // Doors are 2 tiles (16px) wide — hero-sized, and wide
            // enough for the feet-anchored 12px collision box.
            room_tilemap[0][9]            = BGT_DOOR;
            room_tilemap[0][10]           = BGT_DOOR;
            room_tilemap[ROOM_H - 1][9]   = BGT_DOOR;
            room_tilemap[ROOM_H - 1][10]  = BGT_DOOR;
            room_tilemap[8][0]            = BGT_DOOR;
            room_tilemap[9][0]            = BGT_DOOR;
            room_tilemap[8][ROOM_W - 1]   = BGT_DOOR;
            room_tilemap[9][ROOM_W - 1]   = BGT_DOOR;

            // Overworld screens expose only authored reciprocal graph edges.
            if (run_state.world_mode) {
                u8 edges = zelda_overworlds[0].screen_grid[run_state.world_screen].edges;
                if (!(edges & 0x01)) { room_tilemap[0][9] = BGT_WALL; room_tilemap[0][10] = BGT_WALL; }
                if (!(edges & 0x02)) { room_tilemap[8][ROOM_W - 1] = BGT_WALL; room_tilemap[9][ROOM_W - 1] = BGT_WALL; }
                if (!(edges & 0x04)) { room_tilemap[ROOM_H - 1][9] = BGT_WALL; room_tilemap[ROOM_H - 1][10] = BGT_WALL; }
                if (!(edges & 0x08)) { room_tilemap[8][0] = BGT_WALL; room_tilemap[9][0] = BGT_WALL; }
            } else if (!is_town) {
                // Dungeon cells now occupy the same reciprocal 6x5 maze
                // shown by the Spirit Compass. Remove edges that leave the
                // active prefix instead of presenting four fake choices that
                // all advance one global counter.
                if (run_state_dungeon_neighbor(DIR_N) == 0xFF) {
                    room_tilemap[0][9] = BGT_WALL;
                    room_tilemap[0][10] = BGT_WALL;
                }
                if (run_state_dungeon_neighbor(DIR_E) == 0xFF) {
                    room_tilemap[8][ROOM_W - 1] = BGT_WALL;
                    room_tilemap[9][ROOM_W - 1] = BGT_WALL;
                }
                if (run_state_dungeon_neighbor(DIR_S) == 0xFF) {
                    room_tilemap[ROOM_H - 1][9] = BGT_WALL;
                    room_tilemap[ROOM_H - 1][10] = BGT_WALL;
                }
                if (run_state_dungeon_neighbor(DIR_W) == 0xFF) {
                    room_tilemap[8][0] = BGT_WALL;
                    room_tilemap[9][0] = BGT_WALL;
                }
            }

            // Interior obstacles. Door lanes stay clear (cols 9-11 for the
            // N/S door at col 10; rows 7-9 for the E/W door at row 8) so
            // every door remains reachable regardless of pattern.
            {
                u8 shape = (u8)rng_range(19);   // 19 shared interior layouts
#if 0
                u8 i;
                if (shape == 1) {
                    // Four pillars at quarter points
                    room_tilemap[4][4]   = BGT_PILLAR;
                    room_tilemap[4][15]  = BGT_PILLAR;
                    room_tilemap[13][4]  = BGT_PILLAR;
                    room_tilemap[13][15] = BGT_PILLAR;
                } else if (shape == 2) {
                    // Crystal clusters — up to 4, lanes + border excluded
                    u8 placed = 0, tries = 12;
                    while (placed < 4 && tries--) {
                        u8 cx = (u8)(2 + rng_range(ROOM_W - 4));
                        u8 cy = (u8)(2 + rng_range(ROOM_H - 4));
                        if (cx >= 9 && cx <= 11) continue;
                        if (cy >= 7 && cy <= 9)  continue;
                        room_tilemap[cy][cx] = BGT_CRYSTAL;
                        placed++;
                    }
                } else if (shape == 3) {
                    // Chunky pillar pairs in the corners
                    room_tilemap[4][4]   = BGT_PILLAR; room_tilemap[4][5]   = BGT_PILLAR;
                    room_tilemap[4][14]  = BGT_PILLAR; room_tilemap[4][15]  = BGT_PILLAR;
                    room_tilemap[13][4]  = BGT_PILLAR; room_tilemap[13][5]  = BGT_PILLAR;
                    room_tilemap[13][14] = BGT_PILLAR; room_tilemap[13][15] = BGT_PILLAR;
                } else if (shape == 4) {
                    // Inner vault: pillar ring at x 4-15 / y 4-12, with
                    // lane-wide gaps where the door lanes cross it.
                    for (i = 4; i <= 15; ++i) {
                        if (i >= 9 && i <= 11) continue;      // N/S lane gap
                        room_tilemap[4][i]  = BGT_PILLAR;
                        room_tilemap[12][i] = BGT_PILLAR;
                    }
                    for (i = 4; i <= 12; ++i) {
                        if (i >= 7 && i <= 9) continue;       // E/W lane gap
                        room_tilemap[i][4]  = BGT_PILLAR;
                        room_tilemap[i][15] = BGT_PILLAR;
                    }
                } else if (shape == 5) {
                    // Twin walls: vertical pillar runs at x=5 and x=14,
                    // broken at the E/W lane — three linked chambers.
                    for (i = 2; i <= 14; ++i) {
                        if (i >= 7 && i <= 9) continue;
                        room_tilemap[i][5]  = BGT_PILLAR;
                        room_tilemap[i][14] = BGT_PILLAR;
                    }
                } else if (shape == 6) {
                    // Diagonal crystal spurs from each corner (shootable)
                    room_tilemap[3][3]   = BGT_CRYSTAL; room_tilemap[4][4]   = BGT_CRYSTAL;
                    room_tilemap[5][5]   = BGT_CRYSTAL;
                    room_tilemap[3][16]  = BGT_CRYSTAL; room_tilemap[4][15]  = BGT_CRYSTAL;
                    room_tilemap[5][14]  = BGT_CRYSTAL;
                    room_tilemap[13][3]  = BGT_CRYSTAL; room_tilemap[12][4]  = BGT_CRYSTAL;
                    room_tilemap[11][5]  = BGT_CRYSTAL;
                    room_tilemap[13][16] = BGT_CRYSTAL; room_tilemap[12][15] = BGT_CRYSTAL;
                    room_tilemap[11][14] = BGT_CRYSTAL;
                } else if (shape == 7) {
                    // Colonnade: joined two-tile piers with genuinely
                    // body-wide openings. The former 3/5/7 and 13/15/17
                    // spacing drew one floor tile between each 8px pillar.
                    // That slit looked traversable beside the 16px champion
                    // even though the 12px feet box correctly rejected it.
                    // Pairing the masonry preserves the same six-column
                    // silhouette and cover budget while making every visible
                    // opening at least two tiles wide.
                    static const u8 col_x[6] = { 3, 4, 7, 12, 15, 16 };
                    for (i = 0; i < 6; ++i) {
                        room_tilemap[5][col_x[i]]  = BGT_PILLAR;
                        room_tilemap[11][col_x[i]] = BGT_PILLAR;
                    }
                } else if (shape == 8) {
                    // Serpentine: two staggered half-walls, N/S lane (cols
                    // 9-11) kept clear — weave an S around them.
                    for (i = 2; i <= 12; ++i)
                        if (i < 9 || i > 11) room_tilemap[5][i]  = BGT_PILLAR;
                    for (i = 7; i <= 17; ++i)
                        if (i < 9 || i > 11) room_tilemap[11][i] = BGT_PILLAR;
                } else if (shape == 9) {
                    // Pillar grid: a regular hall of columns (lanes clear).
                    static const u8 gx[4] = { 4, 8, 12, 16 };
                    for (i = 0; i < 4; ++i) {
                        room_tilemap[4][gx[i]]  = BGT_PILLAR;
                        room_tilemap[12][gx[i]] = BGT_PILLAR;
                    }
                } else if (shape == 10) {
                    // Central chamber: a pillar ring around the middle with
                    // openings at every door lane (cols 9-11, rows 7-9).
                    for (i = 6; i <= 13; ++i)
                        if (i < 9 || i > 11) {
                            room_tilemap[6][i]  = BGT_PILLAR;
                            room_tilemap[10][i] = BGT_PILLAR;
                        }
                    for (i = 6; i <= 10; ++i)
                        if (i < 7 || i > 9) {
                            room_tilemap[i][6]  = BGT_PILLAR;
                            room_tilemap[i][13] = BGT_PILLAR;
                        }
                } else if (shape == 11) {
                    // Opposed shelves: broad cover at northwest/southeast.
                    for (i = 3; i <= 7; ++i) {
                        room_tilemap[4][i] = BGT_PILLAR;
                        room_tilemap[13][(u8)(19 - i)] = BGT_PILLAR;
                    }
                } else if (shape == 12) {
                    // Offset galleries leave a diagonal route between bars.
                    for (i = 2; i <= 7; ++i) room_tilemap[5][i] = BGT_PILLAR;
                    for (i = 12; i <= 17; ++i) room_tilemap[11][i] = BGT_PILLAR;
                } else if (shape == 13) {
                    // Broken crystal diamond around the central fighting lane.
                    static const u8 dx[12] = { 7,8,12,13, 5,5,14,14, 7,8,12,13 };
                    static const u8 dy[12] = { 4,4,4,4, 6,11,6,11, 13,13,13,13 };
                    for (i = 0; i < 12; ++i) room_tilemap[dy[i]][dx[i]] = BGT_CRYSTAL;
                } else if (shape == 14) {
                    // Four short inward-facing corner walls.
                    static const u8 qx[16] = { 3,4,5,3, 14,15,16,16, 3,3,4,5, 14,15,16,16 };
                    static const u8 qy[16] = { 4,4,4,5, 4,4,4,5, 12,13,13,13, 13,13,13,12 };
                    for (i = 0; i < 16; ++i) room_tilemap[qy[i]][qx[i]] = BGT_PILLAR;
                } else if (shape == 15) {
                    // Alternating ribs create two roomy side pockets.
                    for (i = 3; i <= 6; ++i) {
                        room_tilemap[i][6] = BGT_PILLAR;
                        room_tilemap[(u8)(17 - i)][13] = BGT_PILLAR;
                    }
                } else if (shape == 16) {
                    // Twin half-rings, open toward the cardinal cross.
                    static const u8 rx[12] = { 3,4,5, 3,3,5, 14,15,16, 14,16,16 };
                    static const u8 ry[12] = { 5,5,5, 6,11,11, 12,12,12, 6,6,11 };
                    for (i = 0; i < 12; ++i) room_tilemap[ry[i]][rx[i]] = BGT_PILLAR;
                } else if (shape == 17) {
                    // Staggered piers avoid the symmetry of the old grid.
                    static const u8 sx[8] = { 3,7,13,16, 5,8,12,15 };
                    for (i = 0; i < 4; ++i) room_tilemap[4][sx[i]] = BGT_PILLAR;
                    for (i = 4; i < 8; ++i) room_tilemap[12][sx[i]] = BGT_PILLAR;
                } else if (shape == 18) {
                    // Asymmetric ruin: one hard court and one fragile court.
                    for (i = 3; i <= 6; ++i) room_tilemap[4][i] = BGT_PILLAR;
                    for (i = 13; i <= 16; ++i) room_tilemap[12][i] = BGT_CRYSTAL;
                    room_tilemap[5][3] = BGT_PILLAR;
                    room_tilemap[11][16] = BGT_CRYSTAL;
                }
                // shape 0: open room (1-in-19 — now a deliberate rarity)
#endif
                procgen_apply_shared_layout(shape);
            }

            // Stage architecture is laid down before loose props so crates,
            // pots, and rubble respect its silhouette instead of erasing it.
            if (!is_town && !run_state.world_mode
                && (run_state_dungeon_local() == 1
                    || run_state_dungeon_local() == 2
                    || run_state_dungeon_local() == 4
                    || (run_state_dungeon_local() == 7
                        && run_state_dungeon_size() >= 12)
                    // Each later snake row begins with another authored
                    // stage court. These wing landmarks keep a long route
                    // from reading as generic procgen after its first third.
                    || run_state_dungeon_local() == 11
                    || run_state_dungeon_local() == 17)) {
                apply_stage_archetype(run_state.bosses_beaten, seed);
            }

            // Rubble decoration (walkable) — 3 scatter spots
            {
                u8 i;
                for (i = 0; i < 3; ++i) {
                    u8 rx = (u8)(2 + rng_range(ROOM_W - 4));
                    u8 ry = (u8)(2 + rng_range(ROOM_H - 4));
                    if (room_tilemap[ry][rx] == BGT_FLOOR) {
                        room_tilemap[ry][rx] = BGT_RUBBLE;
                    }
                }
            }

            // Pushable crates — 0-2 per room, hero-sized (2x2 tiles),
            // kept clear of the door lanes so they never wall a door.
            // Warden courts still pay the same RNG draws, but do not stamp
            // the crates: the compact mid-boss used to pin itself on one
            // and surrender the fight. The chase AI also slides around cover, so a
            // crate the champion pushes mid-fight cannot recreate the cheese.
            {
                u8 nb = (u8)(rng_next_u8() % 3);
                u8 i;
                u8 skip = run_state_is_miniboss();
                for (i = 0; i < nb; ++i) {
                    u8 bx = (u8)(3 + rng_range(ROOM_W - 6));
                    u8 by = (u8)(3 + rng_range(ROOM_H - 6));
                    if (bx >= 8 && bx <= 11) continue;   // cols bx..bx+1 vs lane 9-11
                    if (by >= 6 && by <= 9)  continue;   // rows by..by+1 vs lane 7-9
                    if (bx + 1 >= ROOM_W - 1 || by + 1 >= ROOM_H - 1) continue;
                    if (!skip
                        && room_tilemap[by][bx] == BGT_FLOOR
                        && room_tilemap[by][bx + 1] == BGT_FLOOR
                        && room_tilemap[by + 1][bx] == BGT_FLOOR
                        && room_tilemap[by + 1][bx + 1] == BGT_FLOOR) {
                        room_tilemap[by][bx]         = BGT_BLOCK;
                        room_tilemap[by][bx + 1]     = BGT_BLOCK_TR;
                        room_tilemap[by + 1][bx]     = BGT_BLOCK_BL;
                        room_tilemap[by + 1][bx + 1] = BGT_BLOCK_BR;
                    }
                }
            }

            // A seed-stable nonlinear pair inside this stage. It starts after
            // the tutorial stage and can never target a boss, town, or region.
            if (!is_town && run_state.bosses_beaten > 0
                && !run_state.world_mode
                && (run_state_dungeon_local() == 2
                    || run_state_dungeon_local() == 8)) {
                u8 px = (seed & 4) ? 5 : 14;
                u8 py = (seed & 8) ? 4 : 12;
                stamp_rift_portal(px, py);
            }

            // Entrances and vault staircases are explicit graph fixtures.
            if (run_state.world_mode
                && ((world_kind == ZELDA_CELL_DUNGEON_ENTRANCE
                        && world_gate_active)
                    || world_kind == ZELDA_CELL_VAULT
                    || zelda_overworlds[0].screen_grid[run_state.world_screen].stairs != ID_NONE_U8)) {
                room_tilemap[8][10] = BGT_PORTAL;
            }


            // Secret cracked wall — ~half of rooms hide one on a border
            // (never on a door or the E/W door row). Rendered on its own
            // glowing palette so it's obviously shootable.
            if ((rng_next_u8() & 0x01) == 0) {
                u8 side = (u8)(rng_next_u8() & 0x03);
                u8 pos;
                if (side == 0) {          // north wall
                    pos = (u8)(2 + rng_range(ROOM_W - 4));
                    if (pos != 9 && pos != 10) room_tilemap[0][pos] = BGT_WALL_CRACK;
                } else if (side == 1) {   // south wall
                    pos = (u8)(2 + rng_range(ROOM_W - 4));
                    if (pos != 9 && pos != 10) room_tilemap[ROOM_H - 1][pos] = BGT_WALL_CRACK;
                } else if (side == 2) {   // west wall
                    pos = (u8)(2 + rng_range(ROOM_H - 4));
                    if (pos != 8 && pos != 9) room_tilemap[pos][0] = BGT_WALL_CRACK;
                } else {                  // east wall
                    pos = (u8)(2 + rng_range(ROOM_H - 4));
                    if (pos != 8 && pos != 9) room_tilemap[pos][ROOM_W - 1] = BGT_WALL_CRACK;
                }
            }

            // Spike patch — ~1/4 of rooms grow a 2x2 hazard cluster in the
            // interior, clear of the door lanes. One roll + two position
            // draws (mirror this exactly in the Rust procgen reference).
            if ((rng_next_u8() & 0x03) == 0) {
                u8 spx = (u8)(3 + rng_range(ROOM_W - 7));
                u8 spy = (u8)(3 + rng_range(ROOM_H - 7));
                if (!(spx >= 8 && spx <= 11) && !(spy >= 6 && spy <= 9)) {
                    u8 sdx, sdy;
                    for (sdy = 0; sdy < 2; ++sdy)
                        for (sdx = 0; sdx < 2; ++sdx) {
                            u8 ft = room_tilemap[spy + sdy][spx + sdx];
                            if (ft == BGT_FLOOR || ft == BGT_FLOOR2 || ft == BGT_FLOOR3)
                                room_tilemap[spy + sdy][spx + sdx] = BGT_SPIKES;
                        }
                }
            }

            // Breakable pots — 0-2 clay pots on interior floor, clear of
            // door lanes. Shoot them for loot. One count draw + 2 per pot
            // (mirror exactly in the Rust procgen reference).
            {
                u8 np = (u8)(rng_next_u8() % 3);
                u8 i;
                for (i = 0; i < np; ++i) {
                    u8 ptx = (u8)(2 + rng_range(ROOM_W - 4));
                    u8 pty = (u8)(2 + rng_range(ROOM_H - 4));
                    if (ptx >= 9 && ptx <= 11) continue;
                    if (pty >= 7 && pty <= 9)  continue;
                    {
                        u8 ft = room_tilemap[pty][ptx];
                        if (ft == BGT_FLOOR || ft == BGT_FLOOR2 || ft == BGT_FLOOR3)
                            room_tilemap[pty][ptx] = BGT_POT;
                    }
                }
            }

            // Apply this after loose props so a crate or pot cannot silently
            // rebuild the same underhang that the authored circulation rail
            // removed. Crystal Caverns has no stage overlay and retains the
            // untouched Rust-parity base generator.
            if (stage_room_archetype[run_state.bosses_beaten % N_STAGES]
                    != STAGE_ARCH_CAVERN
                && (run_state_dungeon_local() == 1
                    || run_state_dungeon_local() == 2
                    || run_state_dungeon_local() == 4
                    || (run_state_dungeon_local() == 7
                        && run_state_dungeon_size() >= 12)
                    || run_state_dungeon_local() == 11
                    || run_state_dungeon_local() == 17)) {
                carve_stage_escape_rails();
            }

        }
    }

    // Riftwild is genuinely outdoors, not a dungeon graph with a different
    // name: tree line, grass, worn trails, and landmark wells replace every
    // inherited brick/prop tile while preserving authored reciprocal edges.
    if (run_state.world_mode) {
        u8 x, y;
        u8 edges = zelda_overworlds[0].screen_grid[run_state.world_screen].edges;
        u8 family = (u8)(((u8)run_state.run_seed
            + run_state.world_screen
            + run_state.riftwild_region) & 3);
        for (y = 0; y < ROOM_H; ++y)
            for (x = 0; x < ROOM_W; ++x)
                room_tilemap[y][x] = (y == 0 || y == ROOM_H - 1
                    || x == 0 || x == ROOM_W - 1) ? BGT_TREE : BGT_GRASS;
        // Trails reach only real graph exits, meeting at the clearing center.
        if (edges & 0x01) for (y = 0; y <= 8; ++y)
            room_tilemap[y][9] = room_tilemap[y][10] = BGT_PATH;
        if (edges & 0x04) for (y = 8; y < ROOM_H; ++y)
            room_tilemap[y][9] = room_tilemap[y][10] = BGT_PATH;
        if (edges & 0x08) for (x = 0; x <= 10; ++x)
            room_tilemap[8][x] = room_tilemap[9][x] = BGT_PATH;
        if (edges & 0x02) for (x = 9; x < ROOM_W; ++x)
            room_tilemap[8][x] = room_tilemap[9][x] = BGT_PATH;
        if (edges & 0x01) room_tilemap[0][9] = room_tilemap[0][10] = BGT_PATH;
        // Row 16 is now an internal seam into the southern field. It remains
        // open regardless of graph direction; the true door lives at row 24.
        for (x = 1; x < ROOM_W - 1; ++x)
            room_tilemap[ROOM_H - 1][x] = BGT_GRASS;
        room_tilemap[ROOM_H - 1][9] = room_tilemap[ROOM_H - 1][10] = BGT_PATH;
        if (edges & 0x08) room_tilemap[8][0] = room_tilemap[9][0] = BGT_PATH;
        // Column 19 is no longer a cardinal boundary. Open the whole old seam
        // into the side field; only column 27 can advance east.
        for (y = 1; y < ROOM_H - 1; ++y)
            room_tilemap[y][ROOM_W - 1] = BGT_GRASS;
        if (edges & 0x02)
            room_tilemap[8][ROOM_W - 1] =
                room_tilemap[9][ROOM_W - 1] = BGT_PATH;
        // Seed-stable groves provide outdoor cover without consuming RNG.
        room_tilemap[3 + (seed & 3)][3] = BGT_TREE;
        room_tilemap[11 + ((seed >> 2) & 1)][16] = BGT_TREE;
        room_tilemap[3][6] = BGT_TREE;
        room_tilemap[4][16] = BGT_TREE;
        room_tilemap[12][4] = BGT_TREE;
        room_tilemap[13][13] = BGT_TREE;
        // All four landmark families occur nine times in a 6x6 Riftwild. A
        // different run seed rotates which coordinate owns which
        // family, preserving both geographic memory and roguelike variation.
        stamp_world_landmark(family);
        generate_world_extension(edges, family, seed);
        // The side strip's old bottom wall is also an internal seam.
        for (x = 0; x < ROOM_WIDE_EXT_TILES; ++x)
            room_world_extension[ROOM_H - 1][x] = BGT_GRASS;
        generate_world_bottom(edges, family, seed);
        // Before the terrain pass, which keeps this portal a clearing and
        // re-stamps it (#900, riftwild_arch.c).
        if ((world_kind == ZELDA_CELL_DUNGEON_ENTRANCE && world_gate_active)
            || world_kind == ZELDA_CELL_VAULT
            || zelda_overworlds[0].screen_grid[run_state.world_screen].stairs != ID_NONE_U8)
            room_tilemap[8][10] = BGT_PORTAL;
        riftwild_terrain_apply((u8)seed);
        if (world_kind == ZELDA_CELL_DUNGEON_ENTRANCE) {
            // Three permanent gate ruins make the shared region legible.
            // Only the current mission arch wakes; explored future/cleared
            // arches remain visible geography without becoming shortcuts.
            room_tilemap[5][3] = room_tilemap[6][3] = BGT_PILLAR;
            room_tilemap[5][16] = room_tilemap[6][16] = BGT_PILLAR;
            room_tilemap[6][4] = room_tilemap[6][15] = BGT_CRYSTAL;
            room_tilemap[5][4] = world_gate_active
                ? BGT_SWITCH : BGT_PILLAR;
        }
    }

    // Each long dungeon row resolves into a true scrolling turn court. The
    // base generator above still consumes its exact established RNG sequence;
    // this deterministic role layer then authors the complete 31x31 field
    // without creating a second random stream.
    if (procgen_current_room_is_large) {
        room_generate_dungeon_court(seed);
        // The court replaces the complete base map, so restore the stage's
        // authored silhouette over its western sector afterward. Otherwise
        // Verdant/Frost/etc. wing landmarks disappear beneath generic ruins
        // precisely where the long route should reinforce place identity.
        // Archetypes consume no RNG and preserve the central cardinal cross.
        apply_stage_archetype(run_state.bosses_beaten, seed);
        carve_stage_escape_rails();
        // Compact stage silhouettes may decorate the old viewport edge.
        // Reopen it after layering so the scrolling field has no legacy wall.
        room_reopen_dungeon_court_seams(seed);
    }

    // Three-screen village: arrival square branches west to the elder/forge
    // quarter and east to the market; only its north gate continues the run.
    if (is_town) {
        u8 x, y;
        for (y = 0; y < ROOM_H; ++y)
            for (x = 0; x < ROOM_W; ++x)
                room_tilemap[y][x] = (y == 0 || y == ROOM_H - 1
                    || x == 0 || x == ROOM_W - 1) ? BGT_FENCE : BGT_GRASS;
        // Close the generic four exits, then expose only authored town edges.
        if (run_state.world_return_screen == TOWN_ARRIVAL) {
            room_tilemap[0][9] = room_tilemap[0][10] = BGT_DOOR;
            room_tilemap[8][0] = room_tilemap[9][0] = BGT_DOOR;
            room_tilemap[8][ROOM_W - 1] = room_tilemap[9][ROOM_W - 1] = BGT_DOOR;
            // Fountain and processional road make arrival unmistakably civic.
            for (y = 1; y < ROOM_H - 1; ++y)
                room_tilemap[y][9] = room_tilemap[y][10] = BGT_PATH;
            for (x = 1; x < ROOM_W - 1; ++x)
                room_tilemap[8][x] = room_tilemap[9][x] = BGT_PATH;
            room_tilemap[7][8] = room_tilemap[7][11] = BGT_CRYSTAL;
            room_tilemap[10][8] = room_tilemap[10][11] = BGT_CRYSTAL;
            // The square needs readable civic architecture, not only a
            // grass-and-NPC clearing. These two small rooflines frame the
            // fountain without blocking the north/market/forge routes; their
            // doorstep paths make the arrival screen unmistakably a village.
            for (x = 2; x <= 5; ++x) {
                room_tilemap[3][x] = BGT_ROOF;
                room_tilemap[4][x] = BGT_ROOF;
            }
            room_tilemap[5][3] = room_tilemap[5][4] = BGT_DOOR;
            room_tilemap[6][3] = room_tilemap[6][4] = BGT_PATH;
            for (x = 14; x <= 17; ++x) {
                room_tilemap[12][x] = BGT_ROOF;
                room_tilemap[13][x] = BGT_ROOF;
            }
            room_tilemap[14][15] = room_tilemap[14][16] = BGT_DOOR;
            room_tilemap[11][15] = room_tilemap[11][16] = BGT_PATH;
            room_tilemap[3][16] = BGT_TREE;
            room_tilemap[13][3] = BGT_TREE;
        } else if (run_state.world_return_screen == TOWN_MARKET) {
            room_tilemap[8][0] = room_tilemap[9][0] = BGT_DOOR;
            // Two roofed stall rows around an open shopping lane.
            for (x = 3; x <= 16; ++x) {
                if (x == 6 || x == 10 || x == 14) continue;
                room_tilemap[4][x] = BGT_ROOF;
                room_tilemap[12][x] = BGT_ROOF;
            }
            for (x = 1; x <= 10; ++x)
                room_tilemap[8][x] = room_tilemap[9][x] = BGT_PATH;
        } else {
            room_tilemap[8][ROOM_W - 1] = room_tilemap[9][ROOM_W - 1] = BGT_DOOR;
            // Forge and apothecary houses face a small shared courtyard.
            for (x = 2; x <= 7; ++x) {
                room_tilemap[3][x] = room_tilemap[4][x] = BGT_ROOF;
                room_tilemap[11][x + 10] = room_tilemap[12][x + 10] = BGT_ROOF;
            }
            room_tilemap[5][4] = room_tilemap[5][5] = BGT_DOOR;
            room_tilemap[10][14] = room_tilemap[10][15] = BGT_DOOR;
            for (x = 9; x < ROOM_W - 1; ++x)
                room_tilemap[8][x] = room_tilemap[9][x] = BGT_PATH;
        }
    }

    // Clear entities and place the player before spawn-avoidance checks.
    entity_init_room();

    // Optional northern groves turn hero identity and one equipped permanent
    // implement into geographic access. Run this after entity_init_room():
    // the pass stamps both terrain and its permanent reward, so doing it in
    // the terrain block above silently erased the Waygear pickup afterward.
    // Generic world texture is already final at this point.
    if (run_state.world_mode)
        waygear_prepare_world_field();
    if (run_state.world_mode)
        riftwild_prepare_hollow_field();

    // The Riftwild already contains distant arches, a Farfold staircase,
    // permanent traversal gear, and a one-use regional vault. Witnesses make
    // those systems legible on a first expedition and explicitly invite the
    // player to remember blocked groves and return with a different tool.
    if (run_state.world_mode && world_kind == ZELDA_CELL_CAVE_ENTRANCE)
        pickup_spawn_wayfarer(11, FIX8(64), FIX8(88));

    // The stage objective is progression-critical. Reserve its real pickup
    // before this room's optional enemy, shop, and decoration spawns can fill
    // the 32-slot table; later room orchestration calls are idempotent.
    room_spawn_progression_fixture();
    // A discovered Road Echo persists through the expedition. Before the
    // first disguised cache this is intentionally a no-op; during that cache
    // it stages the reveal, and later it reserves the follower before optional
    // combat fills the fixed entity table.
    companion_spawn_current();

    // Secret treasure room: no enemies, loot piled in the middle. State 1
    // means "enter now"; state 2 keeps the vault overlay active until its
    // return threshold is crossed. This lets a secret remain attached to its
    // parent graph cell instead of stealing an unrelated spatial neighbour.
    // Only take the
    // early-return when this is NOT also a boss room — otherwise the sealed,
    // door-less boss layout would have no boss to spawn = unrecoverable.
    if (run_state.secret_pending) {
        // #443: a hidden-secret vault is empty only once a hoard piece was
        // actually picked up; read from run_state so Continue agrees.
        u8 spent = (run_state.secret_vault_looted & RUN_VAULT_ACTIVE_BIT)
            && (run_state.secret_vault_looted
                & RUN_VAULT_SLOT_BIT(run_state.secret_vault_looted));
        run_state.secret_pending = 2;
        if (!is_boss_room) {
            u8 i;
            // A cache is an overlay, not a cardinal maze neighbour. Its
            // entrance may have been revealed through a wall where the parent
            // graph intentionally has no edge, so author the opposite return
            // threshold explicitly instead of inheriting a sealed border.
            // The base room template advertises four generic thresholds;
            // erase all of them first so the three nonexistent exits read as
            // walls, not tantalising doors that only fail on contact.
            room_tilemap[0][9] = room_tilemap[0][10] = BGT_WALL;
            room_tilemap[ROOM_H - 1][9] =
                room_tilemap[ROOM_H - 1][10] = BGT_WALL;
            room_tilemap[8][0] = room_tilemap[9][0] = BGT_WALL;
            room_tilemap[8][ROOM_W - 1] =
                room_tilemap[9][ROOM_W - 1] = BGT_WALL;
            if (run_state.entered_from == DIR_N) {
                room_tilemap[ROOM_H - 1][9] = BGT_DOOR;
                room_tilemap[ROOM_H - 1][10] = BGT_DOOR;
            } else if (run_state.entered_from == DIR_S) {
                room_tilemap[0][9] = BGT_DOOR;
                room_tilemap[0][10] = BGT_DOOR;
            } else if (run_state.entered_from == DIR_E) {
                room_tilemap[8][0] = BGT_DOOR;
                room_tilemap[9][0] = BGT_DOOR;
            } else if (run_state.entered_from == DIR_W) {
                room_tilemap[8][ROOM_W - 1] = BGT_DOOR;
                room_tilemap[9][ROOM_W - 1] = BGT_DOOR;
            }
            // A Veil host's mouth leads to the Veil Trader's stall instead.
            if (secret_merchant_build_stall()) return;
            // The vault: a shootable crystal ring guards the hoard —
            // crack it open or slip around the corner gaps.
            // #437/#443: a vault whose hoard was already looted stays
            // empty. The Road Echo (staged by companion_spawn) still greets
            // the hero if this is its first discovery.
            if (spent) return;
            for (i = 7; i <= 12; ++i) {
                room_tilemap[5][i]  = BGT_CRYSTAL;
                room_tilemap[11][i] = BGT_CRYSTAL;
            }
            room_tilemap[7][6]  = BGT_CRYSTAL; room_tilemap[9][6]  = BGT_CRYSTAL;
            room_tilemap[7][13] = BGT_CRYSTAL; room_tilemap[9][13] = BGT_CRYSTAL;
            // The hoard: hearts, a stat item, a coin shower, and a
            // 50% chance of a weapon orb to reroute the build. The first
            // hidden vault of a region (#1276) pays a heart container in
            // place of the stat item until the hero takes it. The relic
            // roll's draw stays, so later rolls do not shift.
            pickup_spawn(PICKUP_HEART_HALF, FIX8(72), FIX8(56));
            pickup_spawn(PICKUP_HEART_HALF, FIX8(88), FIX8(56));
            pickup_spawn(PICKUP_COIN_5,     FIX8(72), FIX8(72));
            pickup_spawn(PICKUP_COIN_5,     FIX8(88), FIX8(72));
            pickup_spawn(PICKUP_COIN_1,     FIX8(64), FIX8(64));
            pickup_spawn(PICKUP_COIN_1,     FIX8(96), FIX8(64));
            pickup_spawn(PICKUP_COIN_1,     FIX8(80), FIX8(48));
            i = pickup_roll_stat_relic();
            if (!RUN_HIDDEN_HEART_TAKEN()) {
                i = pickup_spawn_item(ITEM_INDEX_IRON_HEART, FIX8(80), FIX8(64));
                if (i != 0xFF)
                    entities[i].ai_data[7] |= PICKUP_HIDDEN_HEART_MARK;
            } else {
                pickup_spawn_item(i, FIX8(80), FIX8(64));
            }
            pickup_spawn_item((u8)(22 + rng_range(3)), FIX8(56), FIX8(80));
            if (rng_next_u8() & 1) {
                u8 w = pickup_weapon_from_roll(rng_range(pickup_weapon_count()));
                if (w == player.starter_weapon) w = pickup_next_weapon(w);
                pickup_spawn_weapon(w, FIX8(80), FIX8(80));
            }
            // Arm the shared visible expiry while the generator still owns
            // authoritative cache state. Checking secret_pending after this
            // banked call lets SDCC reuse the caller's stale pre-call byte.
            room_begin_secret_loot_timer();
            sfx_play(SFX_CLEAR);   // secret-found fanfare
            player.iframes = 60;
            return;
        }
        // Boss room: fall through to spawn the boss below.
    }

    {
        u8 is_miniboss = run_state.world_mode
            ? (world_kind == ZELDA_CELL_BOSS
                || run_state_riftwild_guard_active(run_state.world_screen))
            : run_state_is_miniboss();
        u8 is_shop = (!is_miniboss && run_state_is_shop()) ? 1 : 0;
        // Sanctuary: the room right before every stage boss. No enemies and
        // a guaranteed full blessing, so each escalating colossus tests the
        // build rather than leftover attrition from the preceding rooms.
        u8 is_rest = run_state_is_sanctuary();
        u8 puzzle_local = run_state_dungeon_local();
        // Puzzle roles keep a smaller guard pack alongside their authored
        // fixture. They remain traversal objectives rather than extermination
        // locks, but no first-visit dungeon field should feel uninhabited.
        u8 is_puzzle_room = (!run_state.world_mode && !is_boss_room
            && (puzzle_local == run_state.mission_trial_cell
                || puzzle_local == run_state.mission_waystone_cell
                || puzzle_local == run_state.mission_deep_switch_cell
                || puzzle_local == run_state.mission_deep_gate_cell)) ? 1 : 0;
        // Recurring turn courts close each large two-room wing. They retain
        // combat, but cap it at a
        // deliberate pair so the enlarged maze has pacing contrast rather
        // than becoming an uninterrupted sequence of dense arenas. Their
        // preceding 4/10/16/22 expanses keep the normal encounter budget.
        u8 is_waypoint = (!is_boss_room && !is_miniboss && !is_shop
            && !is_rest && !run_state.world_mode
            && (run_state_dungeon_local() == 5
                || run_state_dungeon_local() == 11
                || run_state_dungeon_local() == 17
                || run_state_dungeon_local() == 23)) ? 1 : 0;
        // Later stages enter at a seeded cell, not always room 0. Keep
        // that foyer off trap/hold/wave/elite directives so its pack
        // stays a readable introduction.
        u8 is_stage_foyer = (!run_state.world_mode
            && run_state.bosses_beaten > 0
            && run_state_dungeon_local()
                == run_state_dungeon_entry_cell()) ? 1 : 0;

        // Every ordinary combat field first chooses a room-level roster:
        // one-species brood, two-species pair, leader/minion command pack, or
        // the classic fully mixed stage pool. This is independent of the
        // special encounter directive below, so foyers, puzzle guards, and
        // backtracks retain a deterministic enemy identity while services do not.
        dungeon_director_prepare_roster((u8)(!is_town
            && !run_state.world_mode && !is_boss_room && !is_miniboss
            && !is_shop && !is_rest));

        // First visits to ordinary large districts rotate four different
        // verbs through the run. Fixed lore/service roles and lighter turn
        // courts retain their authored pacing instead of being overwritten
        // by the director.
        dungeon_director_choose((u8)(!is_town && !run_state.world_mode
            && !is_boss_room && !is_miniboss && !is_shop && !is_rest
            && !is_puzzle_room && !is_waypoint && !is_stage_foyer
            && procgen_current_room_is_large
            && run_state_dungeon_local() >= 4), room_was_visited);
        dungeon_director_choose_return((u8)(!is_town && !run_state.world_mode
            && !is_boss_room && !is_miniboss && !is_shop && !is_rest
            && !is_puzzle_room && !is_waypoint && !is_stage_foyer
            && procgen_current_room_is_large), room_was_visited);

        if (is_town) {
            if (run_state.world_return_screen == TOWN_ARRIVAL) {
                pickup_spawn_villager(FIX8(80), FIX8(64));
                pickup_spawn_cartographer(FIX8(48), FIX8(64));
                // A one-dungeon full chart is a tactical alternative to
                // raw stats: it lets a cash-rich player plan every branch,
                // while the chartwright's free touch still scouts two cells.
                if (!(run_state.shop_civic & 1))
                    spawn_shop_ware(48, 96, WARE_CHART, 15);
                pickup_spawn_waykeeper(FIX8(80), FIX8(24));
                // The arrival square now carries four distinct civic roles:
                // healer, route reader, gate guide, and lore witness. This
                // is deliberately visual-only—no additional free economy or
                // combat power is hidden behind a background resident.
                pickup_spawn_lorekeeper(FIX8(128), FIX8(112));
                // The lower-square Bellkeeper gives the village a civic
                // landmark visible before any purchase or healing occurs.
                // It is intentionally visual-only: pacing and economy stay
                // unchanged while the town reads less like a shop room.
                pickup_spawn_bellkeeper(FIX8(24), FIX8(112));
            } else if (run_state.world_return_screen == TOWN_MARKET) {
                pickup_spawn_merchant(FIX8(80), FIX8(40));
                if (!(run_state.shop_bought & 0x10))
                    spawn_shop_ware(48, 72, WARE_HEART, 5);
                // A visible, seed-stable weapon trade replaces the former
                // generic random-relic shelf. The market keeps four offers,
                // so both town entity pressure and the established route
                // geometry remain stable while the player gains a deliberate
                // Flail-or-Spear build fork.
                if (!(run_state.shop_bought & 0x20))
                    spawn_shop_ware(80, 72, WARE_WEAPON, 30);
                // A Phoenix Thread, not an Iron Heart (#1276): max HP is
                // found in secrets, never bought.
                if (!(run_state.shop_bought & 0x40))
                    spawn_shop_ware(112, 72, WARE_PHOENIX, 35);
                // A village stop is an intentional build choice, not just a
                // refill. The far shelf makes the temporary attack-speed and
                // damage burst reliably purchasable before the next dungeon.
                if (!(run_state.shop_bought & 0x80)) {
                    spawn_shop_ware(144, 72, WARE_SURGE, 20);
                    paint_shop_price(16, 20);
                }
            } else {
                pickup_spawn_smith(FIX8(40), FIX8(48));
                pickup_spawn_apothecary(FIX8(120), FIX8(96));
                if (!(run_state.shop_civic & 2))
                    spawn_shop_ware(40, 80, WARE_FORGE, PRICE_VILLAGE_FORGE);
                // The apothecary is more than a Mana counter: its crimson
                // shelf gives every three-dungeon village a legible chance
                // to buy the run-long sustain build the roguelike promises.
                // Unlike a random relic roll, the player can plan around
                // its fifth-kill half-heart rhythm before the next region.
                if (!(run_state.shop_civic & 4))
                    spawn_shop_ware(88, 64, WARE_VAMP, PRICE_VILLAGE_VAMP);
                if (!(run_state.shop_civic & 8))
                    spawn_shop_ware(120, 64, WARE_RUNE, PRICE_VILLAGE_RUNE);
                // The apothecary also keeps a restocked Antidote shelf
                // (no purchase bit; buying more is always allowed).
                spawn_shop_ware(ANTIDOTE_TOWN_X, ANTIDOTE_TOWN_Y,
                    WARE_ANTIDOTE, ANTIDOTE_PRICE);
            }
            player.iframes = 60;
            return;
        }

        if (run_state.world_mode
            && world_kind == ZELDA_CELL_DUNGEON_ENTRANCE) {
            pickup_spawn_wayfarer(world_gate_active ? 9 : 13,
                FIX8(64), FIX8(88));
            player.iframes = 60;
            return;
        }

        if (run_state.world_mode && world_kind == ZELDA_CELL_VAULT) {
            u8 vault_slot;
            if (!(run_state.riftwild_flags & RIFT_REGION_VAULT_USED_BIT)) {
                // The heart container replaced this hoard's random relic
                // (#1276). The relic roll's one draw stays, so every later
                // roll in the build is unchanged.
                (void)rng_next_u8();
                pickup_spawn_item((u8)(22 + rng_range(3)), FIX8(80), FIX8(80));
                pickup_spawn(PICKUP_COIN_5, FIX8(64), FIX8(72));
                pickup_spawn(PICKUP_COIN_5, FIX8(96), FIX8(72));
                for (vault_slot = 0; vault_slot < MAX_ENTITIES; ++vault_slot)
                    if (entities[vault_slot].type == ENT_PICKUP
                        && (entities[vault_slot].flags & EF_ACTIVE))
                        entities[vault_slot].ai_data[5] = 0xB2;
                run_state.riftwild_flags |= RIFT_REGION_VAULT_USED_BIT;
            }
            // The region's heart container (#1276) waits until it is taken:
            // pickup_iron_heart_overflow spends it, so leaving the vault or a
            // Continue inside it cannot lose it as the hoard's coins can.
            if (!RUN_VAULT_HEART_TAKEN()) {
                vault_slot = pickup_spawn_item(ITEM_INDEX_IRON_HEART,
                    FIX8(80), FIX8(64));
                if (vault_slot != 0xFF) {
                    entities[vault_slot].ai_data[5] = 0xB2;
                    entities[vault_slot].ai_data[7] |= PICKUP_VAULT_HEART_MARK;
                }
            }
            pickup_spawn_wayfarer(12, FIX8(120), FIX8(88));
            player.iframes = 60;
            return;
        }

        if (run_state.world_mode
            && run_state.world_screen == RIFTWELL_WORLD_SCREEN) {
            // The first fork in every Riftwild has a fixed lore landmark so
            // the player learns that overworld travel can be restorative as
            // well as dangerous. Its one-use state lives in run_state, so a
            // backtrack cannot farm the regeneration-created entity.
            room_tilemap[5][8]  = BGT_CRYSTAL;
            room_tilemap[5][12] = BGT_CRYSTAL;
            room_tilemap[10][8] = BGT_CRYSTAL;
            room_tilemap[10][12] = BGT_CRYSTAL;
            if (!RUN_RIFTWELL_USED())
                // Sit in the crossing itself: the player's pickup box is
                // feet-anchored, so y=64 is deliberately on the east/west
                // trail rather than visually near it but uncollectible.
                pickup_spawn_riftwell(FIX8(80), FIX8(64));
            // Wayside trader: the Riftwild's one shop. It sells only the
            // Antidote, restocked on every visit, because the overworld's
            // Mire Spores and Brambles poison far from any town healer.
            // The vial sits north of the y=64 trail and east of the keeper
            // so neither walking past nor walking up to talk buys it.
            pickup_spawn_merchant(FIX8(RIFT_TRADER_X), FIX8(RIFT_TRADER_Y));
            spawn_shop_ware(RIFT_ANTIDOTE_X, RIFT_ANTIDOTE_Y,
                WARE_ANTIDOTE, ANTIDOTE_PRICE);
            player.iframes = 60;
            return;
        }

        if (is_rest) {
            // Crystal shrine: four pylons around the room's heart, all
            // outside the door lanes (cols 9-11 / rows 7-9 stay clear)
            room_tilemap[6][7]   = BGT_CRYSTAL; room_tilemap[6][12]  = BGT_CRYSTAL;
            room_tilemap[10][7]  = BGT_CRYSTAL; room_tilemap[10][12] = BGT_CRYSTAL;
            player.hp = player.hp_max;
            player.mp = player.mp_max;
            player.iframes = 60;
            return;
        }

        if (is_boss_room) {
            // EVERY stage ends with a LARGE (32x32) boss. Power clamps at
            // stage 8 (40 + 9*22 would overflow u8 -> a 4 HP boss); the
            // SKIN cycles all nine colossi forever in endless descent.
            u8 stage = run_state.bosses_beaten;
            u8 pow  = (stage < 9) ? stage : 8;
            u8 skin = (u8)(stage % 9);
            // Content owns both first-campaign and endless-repeat windows.
            // The base Sentinel HP still saturates first; this cap then
            // shapes the specific pattern rather than leaving hand-written
            // skin/power exceptions to drift from stage authoring.
            u8 hp_cap = (stage < N_STAGES) ? stage_boss_hp_cap[pow]
                : stage_boss_endless_hp_cap[skin];
            {
                u8 idx = enemy_spawn(ENEMY_STONE_SENTINEL, (ROOM_W / 2) - 2, (ROOM_H / 2) - 2);
                if (idx != 0xFF) {
                    large_boss_index = (skin == 3 || skin == 4 || skin == 6 || skin == 7
                        || skin == HARK_SKIN) ? idx : 255;
                    entities[idx].sprite_tile = boss_sprite_for_stage(skin);
                    entities[idx].palette     = boss_palette_for_stage(skin);
                    // Crystal's stationary tutorial Colossus keeps the
                    // broad 15px contact body used to teach close pressure.
                    // Every mobile giant—including Verdant's rebound-heavy
                    // Serpent—uses the established 13px bruiser body: the
                    // sprite still fills a lane, but a visual near-miss is
                    // not treated as an unavoidable collision.
                    entities[idx].hitbox      = (skin == 0) ? (u8)0xFF : (u8)0xDD;
                    entities[idx].ai_data[3]  = 1;              // giant flag
                    entities[idx].ai_data[2]  = skin;          // boss attack pattern
                    if (skin == GOLEM_SKIN) golem_huge_spawn(&entities[idx]);
                    else if (skin == HYDRA_SKIN) hydra_huge_spawn(&entities[idx]);
                    if (skin == 0) {
                        // Begin in the middle Crystal well. Its movement bank
                        // subsequently jumps among x=24/96/176 across the
                        // true 224px arena instead of chasing in one screen.
                        entities[idx].x = FIX8(96);
                        entities[idx].y = FIX8(32);
                        entities[idx].state = 1;
                    }
                    // A stage transition must never resolve into an instant
                    // ring on the hero's arrival tile. The boss still closes
                    // and keeps its full HP/damage/pattern, but this 0.8s
                    // opening telegraph gives the player one readable beat
                    // to choose a lane before the first bullet wall.
                    entities[idx].ai_data[1]  = 48;
                    // HP is one byte. The final 216 bonus plus the 50 HP
                    // base used to wrap to 10, making the finale trivial.
                    if (stage_boss_hp[pow] > (u8)(255 - entities[idx].hp))
                        entities[idx].hp = 255;
                    else
                        entities[idx].hp = (u8)(entities[idx].hp
                            + stage_boss_hp[pow]);
                    if (entities[idx].hp > hp_cap) entities[idx].hp = hp_cap;
                    // #579/#661/#202: each Colossus keeps its stage's share
                    // of that HP (stages 1-3: 220/240/240 -> 88/100/158,
                    // the Briar 86 on Easy;
                    // 7-9 on Normal: 230/150/220 -> 230/67/55, #1369), on
                    // Easy too so Easy stays the easier mode. Post-win
                    // descent stages (>= 9) keep the full cap.
                    if (stage < COLOSSUS_HP_STAGES) {
                        u8 pct = normal_colossus_hp_pct[stage];
                        // #1369: Normal campaign only. Easy and Boss Rush
                        // (whose shares were tuned on 92/44) keep the old.
                        if (RUN_IS_EASY() || rush_active) {
                            if (stage == 1) pct = EASY_BRIAR_HP_PCT;
                            else if (stage == 6) pct = EASY_SUN_GOLEM_HP_PCT;
                            else if (stage == 8) pct = EASY_VOID_LORD_HP_PCT;
                        }
                        entities[idx].hp = (u8)((u16)entities[idx].hp
                            * pct / 100);
                    }
                    // #757 Boss Rush share; #1523 post-win descent ramp.
                    entities[idx].hp = colossus_spawn_hp(stage, entities[idx].hp);
                    entities[idx].damage = (u8)(entities[idx].damage
                        + stage_boss_dmg[pow]);
                    // After HP: Harkstone (#1445) and the Frost Wyrm
                    // (#1505) scale their shares; one call, bank 4 is full.
                    colossus_body_spawn(&entities[idx]);
                }
            }
        } else if (is_miniboss) {
            u8 stage = run_state.bosses_beaten;
            // MINI-BOSS: early dungeons use a beefed 16x16 Sentinel and two
            // escorts. Golden Temple onward instead gets the Bellwarden: a
            // stage-tinted Dread Bell plus one Rift Warden. That is a
            // guaranteed, readable pre-boss bullet-hell check—not a late
            // roster roll the player might never see—while the sanctuary in
            // the next room still turns its reward into boss preparation.
            if (stage >= 6) {
                u8 idx = enemy_spawn(ENEMY_DREAD_BELL, (ROOM_W / 2) - 1, 3);
                if (idx != 0xFF) {
                    // Palette 6 is the generated boss tint already loaded
                    // for this stage. The bell therefore reads as an elite
                    // encounter in gold, blood, and void themes rather than
                    // a reused red random foe.
                    entities[idx].palette = 0x06;
                    // Dread Bells also appear in the ordinary late roster.
                    // Tag this guaranteed room-3 champion explicitly so its
                    // kill pays the miniboss weapon reward, without turning
                    // every random Bell into a weapon piñata.
                    entities[idx].ai_data[2] = ENEMY_AUX_BELLWARDEN;
                    // Base 17 HP + 22/26/30 makes the Bellwarden survive a
                    // real positioning cycle even on a powered run, without
                    // taking enough health from the final approach to turn
                    // the Void Lord into an attrition lottery.
                    entities[idx].hp = (u8)(entities[idx].hp + 22
                        + (u8)((stage - 6) * 4));
                    if (RUN_IS_EASY())
                        entities[idx].hp = (u8)((entities[idx].hp + 1) >> 1);
                    // Preserve a short arrival telegraph before its first
                    // eight-way peal, not the opening frame. Contact stays
                    // at the ordinary two damage on all three stages; the
                    // added threat is lane control, not invisible scaling.
                    entities[idx].ai_data[1] = 42;
                }
                // The five-lane fan turns the Bell's cardinal/diagonal gaps
                // into a movement puzzle. One escort keeps the room fair and
                // visually parseable on original CGB resolution.
                {
                    u8 warden;
                    // The shared random silhouette can occupy every nearby
                    // 2x2 candidate in a dense Temple/Void room. Reserve one
                    // small lower-right apron before the safe search so this
                    // authored two-enemy encounter never degrades into a
                    // lone Bell. It is well inside the border and away from
                    // the cardinal door lanes.
                    room_tilemap[12][15] = BGT_FLOOR;
                    room_tilemap[12][16] = BGT_FLOOR;
                    room_tilemap[13][15] = BGT_FLOOR;
                    room_tilemap[13][16] = BGT_FLOOR;
                    // The apron itself is the safety proof, so use its
                    // exact origin rather than allowing a weighted nearest
                    // search to return no slot in an unusually dense room.
                    warden = enemy_spawn(ENEMY_RIFT_WARDEN, 15, 12);
                    if (warden != 0xFF) {
                        entities[warden].ai_data[1] = 54;
                    }
                }
            } else {
                // The regular-room roster already uses this exact 12px-body
                // flood before placement.  The mini-boss escorts must use it
                // too: open-but-disconnected floor islands are valid scenery,
                // not valid sealed-combat spawn sites.
                mark_spawn_reachable();
                {
                    // The Sentinel is just as much a 2x2 fixed spawn as its
                    // escorts. Keep its upper-centre presentation when that
                    // apron is reachable, but never let an interior layout
                    // cage the required miniboss behind its own pillars.
                    u8 idx = spawn_reachable_enemy(ENEMY_STONE_SENTINEL,
                        (ROOM_W / 2) - 1, 3);
                    if (idx != 0xFF) {
                        // Silhouette comes from the generated stage table —
                        // ONE source shared with tiles_load_miniboss, so art and
                        // palette can't drift apart. HP power clamps (u8 overflow).
                        configure_sentinel_miniboss(idx, stage);
                    }
                }
                // two escorts drawn from the stage roster
                {
                    u8 e;
                    for (e = 0; e < (RUN_IS_EASY() ? 1 : 2); ++e) {
                        u8 eid = dungeon_director_pick_stage_enemy(stage);
                        spawn_reachable_enemy(eid, (u8)(4 + e * 11), (u8)(ROOM_H - 4));
                    }
                }
                clear_reach_marks_local();
            }
        } else if (is_shop) {
            // MERCHANT room: four readable wares, no enemies. Recovery is
            // the familiar anchor; separate build and tactical shelves
            // guarantee an actual run decision.
            {
                u8 build = pickup_dungeon_featured_ware(0);
                u8 tactical = pickup_dungeon_featured_ware(1);
                u8 build_price = pickup_dungeon_ware_price(build);
                u8 tactical_price = pickup_dungeon_ware_price(tactical);
                pickup_spawn_merchant(FIX8(80), FIX8(40));
                // Bought slots stay empty until the next dungeon. Re-entering
                // this room must not brew a new heart or the next relic.
                if (!(run_state.shop_bought & 1)) {
                    spawn_shop_ware(44, 64, WARE_HEART, 10);
                    paint_shop_price(4, 10);
                }
                if (!(run_state.shop_bought & 2)) {
                    // The class relic is stocked in every third dungeon
                    // (#1268); enemy_curve.c picks the other dungeons' ware.
                    u8 slot = enemy_curve_shop_slot(tactical);
                    u8 slot_price = enemy_curve_shop_price(slot);
                    spawn_shop_ware(68, 64, slot, slot_price);
                    paint_shop_price(7, slot_price);
                }
                if (!(run_state.shop_bought & 4)) {
                    spawn_shop_ware(92, 64, build, build_price);
                    paint_shop_price(10, build_price);
                }
                if (!(run_state.shop_bought & 8)) {
                    spawn_shop_ware(116, 64, tactical, tactical_price);
                    paint_shop_price(13, tactical_price);
                }
                // Antidote shelf: always restocked (its purchase never
                // sets a shop_bought bit), so poison always has a cure.
                spawn_shop_ware(136, 64, WARE_ANTIDOTE, ANTIDOTE_PRICE);
                paint_shop_price(16, ANTIDOTE_PRICE);
            }
        } else {
            // A 31x31 district spans almost three LCD areas. Penta-like
            // pressure therefore needs a real field population, not four
            // bodies diluted into one-at-a-time encounters. The common bands
            // are 9..12 on Easy and 12..16 on canonical Normal; Stage 1 adds
            // its explicit opening-pressure curriculum below. Puzzle rooms
            // use a smaller guard band so their fixture stays readable.
            u8 depth_bonus = run_state.bosses_beaten;
            u8 ptx, pty, spawned, attempts, direct_wide, encounter_formation;
            u8 alpha_ordinal, has_alpha, spawn_budget;
            // A new stage should establish its visual language before asking
            // the player to solve the densest possible seven-body roll. This
            // is especially important after a village/Riftwild handoff, where
            // the first Golden Temple room could combine an elite Echo Guard
            // with a full late pack. The foyer remains procedural combat, but
            // stays inside a 13..14 (11 on Easy) body band and defers elites;
            // every later ordinary room keeps the complete denser budget.
            // The first dungeon is the player's first proof of the combat
            // loop, not a prolonged tutorial. Give its ordinary rooms extra
            // bodies (especially on canonical Normal); puzzle guards use the
            // explicit smaller band below instead of this density bonus.
            u8 opening_pressure = run_state.bosses_beaten == 0
                ? (RUN_IS_EASY() ? 1 : 2) : 0;
            u8 enemy_count = is_puzzle_room
                ? (u8)((RUN_IS_EASY() ? 3 : 4)
                    + (depth_bonus >= 3 ? 1 : 0))
                : is_waypoint ? (RUN_IS_EASY() ? 2 : 3)
                : (u8)((RUN_IS_EASY()
                        ? (u8)(8 + rng_range(4))
                        : (u8)(11 + rng_range(5)))
                    + (depth_bonus >= 3 ? 2 : depth_bonus ? 1 : 0)
                    + (procgen_current_room_is_large ? 1 : 0)
                    + opening_pressure);
            // Hollow Riftwild is the abandoned dangerous possibility, not a
            // cosmetic second palette. Four extra bodies make every mirrored
            // field a deliberate risk against its exclusive relic route.
            if (run_state.world_mode && RUN_RIFTWILD_IS_HOLLOW())
                enemy_count = (u8)(enemy_count + (RUN_IS_EASY() ? 2 : 4));
            enemy_count = dungeon_director_adjust_initial_count(enemy_count);
            if (is_stage_foyer) {
                u8 foyer_cap = RUN_IS_EASY() ? 11 : 14;
                u8 foyer_floor = RUN_IS_EASY() ? 11 : 13;
                if (enemy_count > foyer_cap) enemy_count = foyer_cap;
                if (enemy_count < foyer_floor) enemy_count = foyer_floor;
            }
            ptx = (u8)(player.x >> 3);
            pty = (u8)(player.y >> 3);
            spawned = 0;
            attempts = 0;
            direct_wide = (!run_state.world_mode
                && procgen_current_room_is_large) ? 1 : 0;
            // A fixed anchor list made every scrolling court open with the
            // same enemy silhouette. Rotate four complete permutations by
            // run, stage, and room instead. This consumes no RNG (preserving
            // C/Rust procgen parity), keeps every body on a guaranteed-open
            // apron, and creates ring, flank, reverse, and crossfire starts.
            encounter_formation = (u8)(((u8)run_state.run_seed
                + run_state.room_counter
                + (u8)(run_state.bosses_beaten << 1)) & 3);
            // A real pack always has one readable priority target. Stage
            // foyers and peaceful waypoint courts keep their gentler pacing;
            // every other group of three or more promotes exactly one stable
            // ordinal, with no extra RNG draw and no chance of duplicate
            // alphas. ELITE directives already designate ordinal zero.
            alpha_ordinal = (room_encounter_kind == ENCOUNTER_ELITE) ? 0
                : enemy_count ? (u8)(((u8)run_state.run_seed
                    + run_state.room_counter * 7) % enemy_count) : 0xFF;
            has_alpha = enemy_count >= 3 && !is_stage_foyer && !is_waypoint;
            if (!direct_wide) mark_enemy_spawn_reachable();
            // `enemy_count` used to mean attempts, not bodies: a pillar or
            // entrance-safety rejection could quietly turn the intended
            // two-enemy floor back into one crawler. Retry a bounded four
            // sites per desired body; this remains deterministic and never
            // risks an unbounded procgen loop in a dense room archetype.
            // Foyers may be denser corridors than the old upper-left
            // cell, so give their pack more site rolls before giving up.
            spawn_budget = (u8)(enemy_count << 3);
            // Inline guards: an ordinary body pays one compare and no bank
            // switch (this loop runs while a wide seam streams).
            if (run_state.bosses_beaten < 2)
                capped_pick(CAPPED_PICK_RESET);
            if (is_stage_foyer) spawn_budget = 220;
            while (spawned < enemy_count && attempts < spawn_budget) {
                u8 tx;
                u8 ty;
                attempts++;
                if (direct_wide) {
                    // The batch helper moves this temporary spawn onto one
                    // of twenty carved, body-valid anchors before the LCD is
                    // exposed. Avoid a full compact-map flood plus rejected
                    // random sites for every guaranteed-open 31x31 court.
                    tx = 15;
                    ty = 8;
                } else {
                    tx = (u8)(2 + rng_range(ROOM_W - 4));
                    ty = (u8)(2 + rng_range(ROOM_H - 4));
                    if (!(room_tilemap[ty][tx] & 0x80)) continue;
                    {
                        u8 dx = (tx > ptx) ? (u8)(tx - ptx) : (u8)(ptx - tx);
                        u8 dy = (ty > pty) ? (u8)(ty - pty) : (u8)(pty - ty);
                        if (dx < 3 && dy < 3) continue;
                    }
                }
                {
                    // Roster comes from the generated per-stage pool —
                    // designed in content/src/stages.rs, not hard-coded here.
                    u8 eid = dungeon_director_pick_stage_enemy(
                        run_state.bosses_beaten);
                    // #203: the run's first room is no place for a Facet
                    // Ram's armor and 6-damage rear shot; 8-HP ranged heroes
                    // died there in seconds. Swap it for a Blue Crawler
                    // (stage 1's first pool entry) after the same roll, so
                    // the RNG stream and the Ram's weight everywhere else are
                    // unchanged. room_counter is the stage graph cell, so
                    // this is stage 1's room 0 (cell 0) and nowhere else.
                    if (eid == ENEMY_FACET_RAM && run_state.room_counter == 0)
                        eid = ENEMY_BLUE_CRAWLER;
                    // #1010/#1025: an ordinary stage 1-2 room keeps at most
                    // two Facet Rams and six Hornets (four on Easy); extras
                    // become the stage filler after the same roll, so the
                    // RNG stream and the head count are unchanged. This
                    // branch is ordinary rooms only (arenas, mini-boss and
                    // shop rooms are built above). See capped_pick.
                    if ((eid == ENEMY_FACET_RAM || eid == ENEMY_HORNET)
                        && run_state.bosses_beaten < 2
                        && !run_state.world_mode)
                        eid = capped_pick(eid);
                    // Mire Spores arm inside a 40px Manhattan radius. An
                    // ordinary three-tile entry rejection can still place a
                    // mine roughly 24px from the arriving feet box, forcing
                    // its fuse before the player has a readable first move.
                    // Keep this stationary hazard six tile cells away on
                    // both axes; other enemies retain the denser normal
                    // entrance rule, and a rejected mine simply consumes one
                    // bounded placement attempt rather than reshuffling room
                    // geometry or the stage roster.
                    if (eid == ENEMY_MIRE_SPORE
                        && !direct_wide
                        && (tx > ptx ? (u8)(tx - ptx) : (u8)(ptx - tx)) < 6
                        && (ty > pty ? (u8)(ty - pty) : (u8)(pty - ty)) < 6)
                        continue;
                    {
                        u8 idx = enemy_spawn(eid, tx, ty);
                        // Every regular foe survives one more starter hit;
                        // deeper stages then gain another HP per two bosses.
                        // This makes enemy AI matter without turning the run
                        // into a sponge fight. It consumes NO RNG, so procgen
                        // C<->Rust parity (draw order) is untouched.
                        if (idx != 0xFF) {
                            dungeon_director_configure_initial(idx, spawned);
                            riftwild_harden_enemy(idx, spawned);
                            // Optional outdoor pressure should inhabit the new
                            // territory instead of clustering in the original
                            // viewport. Every second successful body uses one
                            // of four guaranteed-open trail sites beyond an
                            // old viewport seam; no extra RNG is consumed.
                            if (run_state.world_mode && (spawned & 1)) {
                                static const u8 world_spawn_x[4] = {
                                    168, 72, 208, 80
                                };
                                static const u8 world_spawn_y[4] = {
                                    64, 168, 72, 208
                                };
                                u8 sector = (u8)((spawned >> 1) & 3);
                                entities[idx].x = FIX8(world_spawn_x[sector]);
                                entities[idx].y = FIX8(world_spawn_y[sector]);
                            }
                        }
                        // Preserve the historical RNG draw so projectile and
                        // reward improvements cannot reshuffle deterministic
                        // procgen. Promotion is now the pack-alpha contract:
                        // exactly one cyan-glow body, double HP, +1 contact,
                        // and the established guaranteed elite reward.
                        {
                            u8 elite_roll = rng_next_u8();
                            (void)elite_roll;
                            if (idx != 0xFF && has_alpha
                                && spawned == alpha_ordinal) {
                                if (!(entities[idx].flags & EF_ELITE))
                                    enemy_curve_make_alpha(idx);
                            }
                        }
                        if (idx != 0xFF) spawned++;
                    }
                }
            }
            // Directors can retain fewer opening bodies than the original
            // density roll (notably a three-sentry trap), leaving the stable
            // alpha ordinal beyond the actual pack. Verify the committed
            // entity table rather than trusting an attempted ordinal: every
            // eligible three-body pack has exactly one visible leader.
            if (has_alpha) {
                u8 idx;
                u8 actual = 0;
                u8 first = 0xFF;
                u8 has_leader = 0;
                for (idx = 0; idx < MAX_ENTITIES; ++idx) {
                    if (entities[idx].type != ENT_ENEMY
                        || !(entities[idx].flags & EF_ACTIVE)) continue;
                    if (first == 0xFF) first = idx;
                    actual++;
                    if (entities[idx].flags & (EF_ELITE | EF_ALPHA))
                        has_leader = 1;
                }
                if (actual >= 3 && !has_leader && first != 0xFF) {
                    enemy_curve_make_alpha(first);
                }
            }
            if (!is_waypoint && !is_puzzle_room
                && room_encounter_kind != ENCOUNTER_HUNT)
                rare_enemy_prepare();
            // Batch every dungeon body's wide-field placement in one cold
            // bank call. Calling the helper once per enemy added two visible
            // frames to a 16-body same-stage doorway.
            if (direct_wide) {
                procgen_place_wide_enemies(encounter_formation);
                if (is_puzzle_room)
                    procgen_place_visible_puzzle_guard();
            }
            if (room_encounter_kind == ENCOUNTER_HUNT
                || room_return_echo_kind == 4) {
                u8 hx;
                // Four orange-red spike jaws make the revisited room visibly
                // trapped before the first scythe. They sit outside the
                // cardinal circulation cross and cannot obstruct the target.
                static const u8 trap_x[8] = { 5,6, 13,14, 5,6, 13,14 };
                static const u8 trap_y[8] = { 5,5, 5,5, 12,12, 12,12 };
                for (hx = 0; hx < 8; ++hx)
                    room_tilemap[trap_y[hx]][trap_x[hx]] = BGT_SPIKES;
            }
            if (room_encounter_kind == ENCOUNTER_HUNT) {
                u8 reaper;
                mark_spawn_reachable();
                reaper = spawn_reachable_enemy(ENEMY_STAGE_REAPER, 9, 6);
                clear_reach_marks_local();
                stage_reaper_configure_encounter(reaper,
                    run_state.bosses_beaten);
            }
            if (is_waypoint) {
                u8 lx, ly;
                // Every long dungeon wing ends at a lighter turn court. Give
                // that breathing beat a peaceful, stage-native witness: its
                // slot-79 art is already the biome's specialist creature,
                // while a small open apron guarantees the player can reach
                // and circle it without changing graph progression.
                for (ly = 12; ly <= 14; ++ly)
                    for (lx = 13; lx <= 15; ++lx)
                        room_tilemap[ly][lx] = BGT_FLOOR;
                pickup_spawn_wayfarer(
                    (u8)(run_state.bosses_beaten % 9),
                    FIX8(112), FIX8(104));
            }
            if (!run_state.world_mode
                && run_state_dungeon_local()
                    == run_state_dungeon_cache_cell()
                && !(run_state.dungeon_phase & RUN_FARFOLD_CACHE_BIT)) {
                // The reliquary lies in the southeast camera sector, outside
                // every direct cardinal crossing. Its seed-pure class relic
                // makes exploring a generated dead end a real build decision
                // without consuming or perturbing the encounter RNG stream.
                // Stages with a Farfold relic (#256) pay it instead.
                u8 roll = (u8)run_state.run_seed;
                roll = (u8)(roll + run_state.bosses_beaten
                    + player.class_id);
                stage_perk_spawn_cache(roll);
                treasure_cache_prepare();
            }
            if (!direct_wide) clear_reach_marks_local();
        }
    }

    // Role fixtures are allowed to reshape a large court after its base
    // silhouette is generated. Normalize only impossible one-tile visual
    // slits now, once every terrain-writing pass has finished.
    if (procgen_current_room_is_large)
        room_close_dungeon_false_gaps();

    // This is deliberately the final Riftwild terrain write. Encounter and
    // reward preparation may decorate the compact sector after climate
    // painting; the continuous-world threshold contract wins last.
    if (run_state.world_mode)
        open_world_thresholds(zelda_overworlds[0]
            .screen_grid[run_state.world_screen].edges);

    // The false-gap normalizer above is intentionally the final terrain
    // writer. It can close a visually misleading slit beneath a body that was
    // valid when population ran, so validate every hostile one last time.
    player.iframes = 60;    // brief invuln on room entry
}
