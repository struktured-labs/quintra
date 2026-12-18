#pragma bank 52
// #1533: the village as a 3x3 grid of screens, all as data in bank 52.
//
//   QUARTER(2) - ARRIVAL(0) - MARKET(1)      ARRIVAL north: the gate
//                    |
//   GARDEN(3)  -  GREEN(4)  -  ROW(5)
//       |            |           |
//    POND(6)   -   LANE(7)  -  MEADOW(8)
//
// The quarter and market keep their single door to the arrival square and
// their old layouts, wares and sold bits; the arrival gains a south road
// into the six new streets. Every door is an edge midpoint, so the room's
// ordinary door transition moves between screens. Text below is written
// with text_write (NONBANKED), which reads these strings while bank 52 is
// mapped.

#include <gb/gb.h>
#include <gbdk/console.h>

#include "core/types.h"
#include "game/entity.h"
#include "game/pickup.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/town_layout.h"
#include "render/text.h"
#include "render/tiles.h"

// Grid cell of each screen (row * 3 + column).
static const u8 cell_of[TOWN_SCREENS] = { 1, 2, 0, 3, 4, 5, 6, 7, 8 };

#define G TOWN_GATE
#define X TOWN_NO_LINK
// Neighbour through N, E, S, W. Links are two-way: the test walks them.
static const u8 links[TOWN_SCREENS][4] = {
    { G, 1, 4, 2 },     // 0 arrival square
    { X, X, X, 0 },     // 1 market
    { X, 0, X, X },     // 2 forge and apothecary quarter
    { X, 4, 6, X },     // 3 garden
    { 0, 5, 7, 3 },     // 4 well green
    { X, X, 8, 4 },     // 5 tanners' row
    { 3, 7, X, X },     // 6 pond
    { 4, 8, X, 6 },     // 7 lane
    { 5, X, X, 7 },     // 8 meadow
};
#undef G
#undef X

// Terrain after the fence border, grass and doors: fills of
// { tile, x0, y0, x1, y1 } (inclusive), ending at tile 0. Solid tiles are
// FENCE, ROOF, TREE, CRYSTAL and the Riftwild WILD_WATER/STONE/STUMP;
// GRASS, PATH and DOOR are walked on. (WILD_FLOWER shares the water's
// palette slot outdoors and reads as water, so the village never uses it.)
#define F(t, x0, y0, x1, y1) (t), (x0), (y0), (x1), (y1)
static const u8 terrain_arrival[] = {
    // Fountain and processional road make arrival unmistakably civic.
    F(BGT_PATH, 9, 1, 10, 15), F(BGT_PATH, 1, 8, 18, 9),
    F(BGT_CRYSTAL, 8, 7, 8, 7), F(BGT_CRYSTAL, 11, 7, 11, 7),
    F(BGT_CRYSTAL, 8, 10, 8, 10), F(BGT_CRYSTAL, 11, 10, 11, 10),
    // Two small rooflines frame the fountain without blocking a route.
    F(BGT_ROOF, 2, 3, 5, 4), F(BGT_DOOR, 3, 5, 4, 5), F(BGT_PATH, 3, 6, 4, 6),
    F(BGT_ROOF, 14, 12, 17, 13), F(BGT_DOOR, 15, 14, 16, 14),
    F(BGT_PATH, 15, 11, 16, 11),
    F(BGT_TREE, 16, 3, 16, 3), F(BGT_TREE, 3, 13, 3, 13),
    0
};
static const u8 terrain_market[] = {
    // Two roofed stall rows around an open shopping lane.
    F(BGT_ROOF, 3, 4, 5, 4), F(BGT_ROOF, 7, 4, 9, 4),
    F(BGT_ROOF, 11, 4, 13, 4), F(BGT_ROOF, 15, 4, 16, 4),
    F(BGT_ROOF, 3, 12, 5, 12), F(BGT_ROOF, 7, 12, 9, 12),
    F(BGT_ROOF, 11, 12, 13, 12), F(BGT_ROOF, 15, 12, 16, 12),
    F(BGT_PATH, 1, 8, 10, 9),
    0
};
static const u8 terrain_quarter[] = {
    // Forge and apothecary houses face a small shared courtyard.
    F(BGT_ROOF, 2, 3, 7, 4), F(BGT_ROOF, 12, 11, 17, 12),
    F(BGT_DOOR, 4, 5, 5, 5), F(BGT_DOOR, 14, 10, 15, 10),
    F(BGT_PATH, 9, 8, 18, 9),
    0
};
static const u8 terrain_garden[] = {
    // An orchard: four blocks of fruit trees, and old stumps.
    F(BGT_PATH, 9, 8, 18, 9), F(BGT_PATH, 9, 10, 10, 15),
    F(BGT_WILD_STUMP, 5, 10, 5, 10), F(BGT_WILD_STUMP, 15, 15, 15, 15),
    F(BGT_TREE, 3, 3, 3, 3), F(BGT_TREE, 6, 3, 6, 3),
    F(BGT_TREE, 3, 6, 3, 6), F(BGT_TREE, 6, 6, 6, 6),
    F(BGT_TREE, 13, 3, 13, 3), F(BGT_TREE, 16, 3, 16, 3),
    F(BGT_TREE, 13, 6, 13, 6), F(BGT_TREE, 16, 6, 16, 6),
    F(BGT_TREE, 3, 13, 3, 13), F(BGT_TREE, 6, 13, 6, 13),
    F(BGT_TREE, 14, 13, 14, 13), F(BGT_TREE, 17, 13, 17, 13),
    0
};
static const u8 terrain_green[] = {
    // A stone well on the green, ringed by the lanes it joins.
    F(BGT_PATH, 9, 1, 10, 4), F(BGT_PATH, 1, 8, 6, 9),
    F(BGT_PATH, 13, 8, 18, 9), F(BGT_PATH, 9, 12, 10, 15),
    F(BGT_PATH, 6, 5, 13, 5), F(BGT_PATH, 6, 11, 13, 11),
    F(BGT_PATH, 6, 5, 7, 11), F(BGT_PATH, 12, 5, 13, 11),
    F(BGT_WILD_STONE, 8, 6, 11, 10), F(BGT_WILD_WATER, 9, 7, 10, 9),
    F(BGT_WILD_STUMP, 3, 2, 3, 2), F(BGT_WILD_STUMP, 15, 14, 15, 14),
    F(BGT_TREE, 16, 2, 16, 2), F(BGT_TREE, 3, 13, 3, 13),
    F(BGT_TREE, 17, 4, 17, 4), F(BGT_TREE, 2, 14, 2, 14),
    0
};
static const u8 terrain_row[] = {
    // Workshops backing onto the market: three houses and a yard.
    F(BGT_PATH, 1, 8, 10, 9), F(BGT_PATH, 9, 10, 10, 15),
    F(BGT_ROOF, 2, 2, 7, 5), F(BGT_DOOR, 4, 6, 5, 6), F(BGT_PATH, 4, 7, 5, 7),
    F(BGT_ROOF, 12, 2, 17, 5), F(BGT_DOOR, 14, 6, 15, 6),
    F(BGT_PATH, 14, 7, 15, 7), F(BGT_PATH, 11, 8, 15, 9),
    F(BGT_ROOF, 12, 12, 17, 14), F(BGT_DOOR, 14, 11, 15, 11),
    F(BGT_PATH, 14, 10, 15, 10),
    F(BGT_FENCE, 2, 11, 7, 11), F(BGT_WILD_STUMP, 4, 13, 4, 13),
    F(BGT_TREE, 17, 8, 17, 8), F(BGT_TREE, 6, 14, 6, 14),
    0
};
static const u8 terrain_pond[] = {
    // A reed-fringed pond fills the south-west corner.
    F(BGT_PATH, 9, 1, 10, 9), F(BGT_PATH, 11, 8, 18, 9),
    F(BGT_WILD_WATER, 3, 10, 7, 10), F(BGT_WILD_WATER, 2, 11, 8, 14),
    F(BGT_WILD_WATER, 4, 15, 7, 15),
    F(BGT_WILD_STONE, 12, 13, 12, 13), F(BGT_WILD_STONE, 15, 14, 15, 14),
    F(BGT_TREE, 3, 3, 3, 3), F(BGT_TREE, 6, 4, 6, 4),
    F(BGT_TREE, 14, 3, 14, 3), F(BGT_TREE, 17, 5, 17, 5),
    F(BGT_TREE, 16, 12, 16, 12),
    0
};
static const u8 terrain_lane[] = {
    // A residential lane: two houses on each side face the road.
    F(BGT_PATH, 1, 8, 18, 9), F(BGT_PATH, 9, 1, 10, 7),
    F(BGT_ROOF, 2, 2, 6, 4), F(BGT_DOOR, 3, 5, 4, 5), F(BGT_PATH, 3, 6, 4, 7),
    F(BGT_ROOF, 13, 2, 17, 4), F(BGT_DOOR, 14, 5, 15, 5),
    F(BGT_PATH, 14, 6, 15, 7),
    F(BGT_ROOF, 2, 12, 6, 14), F(BGT_DOOR, 3, 11, 4, 11),
    F(BGT_PATH, 3, 10, 4, 10),
    F(BGT_ROOF, 12, 12, 17, 14), F(BGT_DOOR, 14, 11, 15, 11),
    F(BGT_PATH, 14, 10, 15, 10),
    F(BGT_TREE, 7, 3, 7, 3), F(BGT_TREE, 11, 3, 11, 3),
    F(BGT_FENCE, 8, 13, 10, 13),
    0
};
static const u8 terrain_meadow[] = {
    // Open meadow at the village edge: a copse, old stones and a mill.
    F(BGT_PATH, 9, 1, 10, 9), F(BGT_PATH, 1, 8, 8, 9),
    F(BGT_TREE, 13, 2, 13, 2), F(BGT_TREE, 16, 2, 16, 2),
    F(BGT_TREE, 14, 4, 14, 4), F(BGT_TREE, 17, 5, 17, 5),
    F(BGT_TREE, 12, 5, 12, 5), F(BGT_WILD_STUMP, 3, 12, 3, 12),
    F(BGT_WILD_STUMP, 6, 14, 6, 14),
    F(BGT_WILD_STONE, 3, 3, 3, 3), F(BGT_WILD_STONE, 6, 3, 6, 3),
    F(BGT_WILD_STONE, 3, 6, 3, 6), F(BGT_WILD_STONE, 6, 6, 6, 6),
    F(BGT_ROOF, 13, 10, 16, 12), F(BGT_DOOR, 14, 13, 15, 13),
    F(BGT_PATH, 14, 14, 15, 14), F(BGT_WILD_STUMP, 5, 13, 5, 13),
    F(BGT_TREE, 17, 9, 17, 9),
    0
};
#undef F

static const u8 *const terrain_of[TOWN_SCREENS] = {
    terrain_arrival, terrain_market, terrain_quarter, terrain_garden,
    terrain_green, terrain_row, terrain_pond, terrain_lane, terrain_meadow,
};

static u8 screen_now(void) {
    u8 s = run_state.world_return_screen;
    return s < TOWN_SCREENS ? s : TOWN_ARRIVAL;
}

void town_paint_terrain(void) BANKED {
    u8 s = screen_now();
    const u8 *op;
    u8 x, y;
    for (y = 0; y < ROOM_H; ++y)
        for (x = 0; x < ROOM_W; ++x)
            room_tilemap[y][x] = (y == 0 || y == ROOM_H - 1
                || x == 0 || x == ROOM_W - 1) ? BGT_FENCE : BGT_GRASS;
    // Only linked edges open; every other edge stays fence.
    if (links[s][DIR_N] != TOWN_NO_LINK)
        room_tilemap[0][9] = room_tilemap[0][10] = BGT_DOOR;
    if (links[s][DIR_E] != TOWN_NO_LINK)
        room_tilemap[8][ROOM_W - 1] = room_tilemap[9][ROOM_W - 1] = BGT_DOOR;
    if (links[s][DIR_S] != TOWN_NO_LINK)
        room_tilemap[ROOM_H - 1][9] = room_tilemap[ROOM_H - 1][10] = BGT_DOOR;
    if (links[s][DIR_W] != TOWN_NO_LINK)
        room_tilemap[8][0] = room_tilemap[9][0] = BGT_DOOR;
    for (op = terrain_of[s]; *op; op += 5)
        for (y = op[2]; y <= op[4]; ++y)
            for (x = op[1]; x <= op[3]; ++x)
                room_tilemap[y][x] = op[0];
}

// Townsfolk of the streets: { screen, x, y, sprite tile, OBJ palette }.
// OBJ palettes 0, 3, 4, 5 and 7 are reloaded on every room entry (#510).
// The folk id (1..) is the dialog topic, kept in ai_data[1].
#define FOLK_COUNT 7
static const u8 folk[FOLK_COUNT][5] = {
    { 3, 32, 88, SPR_TOWN_SAGE_BIG, 7 },        // 1 orchard keeper
    { 4, 40, 40, SPR_TOWN_RESIDENT_BIG, 3 },    // 2 well tender
    { 5, 104, 64, SPR_TOWN_ARTISAN_BIG, 4 },    // 3 tanner
    { 6, 96, 96, SPR_TOWN_RESIDENT_BIG, 7 },    // 4 fisher
    { 7, 56, 40, SPR_TOWN_MERCHANT_BIG, 5 },    // 5 lane neighbour
    { 7, 88, 104, SPR_TOWN_SAGE_BIG, 3 },       // 6 lamplighter
    { 8, 120, 64, SPR_TOWN_ARTISAN_BIG, 5 },    // 7 miller
};

void town_spawn_folk(void) BANKED {
    u8 s = screen_now();
    u8 i;
    for (i = 0; i < FOLK_COUNT; ++i) {
        u8 idx;
        if (folk[i][0] != s) continue;
        idx = pickup_spawn_bellkeeper(FIX8(folk[i][1]), FIX8(folk[i][2]));
        if (idx == 0xFF) continue;
        entities[idx].sprite_tile = folk[i][3];
        entities[idx].palette = folk[i][4];
        entities[idx].ai_data[1] = (u8)(i + 1);
    }
}

u8 town_step(u8 dir) BANKED {
    u8 to = dir < 4 ? links[screen_now()][dir] : TOWN_NO_LINK;
    if (to == TOWN_GATE) return 0;
    if (to != TOWN_NO_LINK) run_state.world_return_screen = to;
    return 1;
}

u8 town_cell(u8 screen) BANKED {
    return screen < TOWN_SCREENS ? cell_of[screen] : cell_of[0];
}

u8 town_link(u8 screen, u8 dir) BANKED {
    return (screen < TOWN_SCREENS && dir < 4) ? links[screen][dir]
        : TOWN_NO_LINK;
}

// Map centres: roof for the quarter and lane, floor for the square,
// crystal for the market (beneath its coin), then the streets' landmarks.
static const u8 icon_of[TOWN_SCREENS] = {
    BGT_FLOOR3, BGT_CRYSTAL, BGT_ROOF, BGT_TREE, BGT_WILD_WATER,
    BGT_ROOF, BGT_WILD_WATER, BGT_ROOF, BGT_TREE,
};

u8 town_icon(u8 screen) BANKED {
    return screen < TOWN_SCREENS ? icon_of[screen] : BGT_FLOOR;
}

// tiles_draw_area_label: 2 VILLAGE, 3 MARKET, 4 FORGE as before; the
// streets are 21 GARDEN .. 26 MEADOW.
u8 town_area_label(void) BANKED {
    u8 s = screen_now();
    return s < 3 ? (u8)(2 + s) : (u8)(18 + s);
}

// ---- Dialog ---------------------------------------------------------
// The dialog screen's line writer (dialog.c's dialog_line): ^0 resets,
// ^1 treasure, ^2 benefit, ^3 action, ^4 danger, as accent attributes.
static void line(u8 row, const char *text) {
    u8 col = 1;
    u8 accent = 0;
    gotoxy(col, row);
    while (*text && col < 20) {
        if (*text == '^' && text[1] >= '0' && text[1] <= '4') {
            accent = (u8)(text[1] - '0');
            text += 2;
        } else {
            text_putc(*text++);
            VBK_REG = 1;
            set_tiles(col++, row, 1, 1, (u8 *)0x9800, &accent);
            VBK_REG = 0;
        }
    }
}

static void lines3(const char *a, const char *b, const char *c) {
    line(5, a);
    line(7, b);
    line(9, c);
}

static const char *const folk_title[FOLK_COUNT + 1] = {
    "BELL KEEPER", "ORCHARD KEEPER", "WELL TENDER", "TANNER", "FISHER",
    "NEIGHBOUR", "LAMPLIGHTER", "MILLER",
};

// Two pages of three lines per townsperson; folk 0 is the Bellkeeper.
static const char *const folk_lines[FOLK_COUNT + 1][2][3] = {
    { { "BELLS NAME THE LOST", "SO VOID CANNOT", "MAKE THEM NEVER BE" },
      { "ODD WALLS MAY OPEN", "^3SHOOT PUSH OR WALK", "HEAR SECRET CHIME" } },
    { { "EVERY TREE HERE", "GREW FROM A SEED", "A HERO CARRIED" },
      { "THE ^1POND^0 LIES SOUTH", "THE ^1GREEN^0 LIES EAST", "PICK NOTHING GREEN" } },
    { { "THIS WELL NEVER", "RAN DRY IN THE RIFT", "SO WE STAYED" },
      { "^3NORTH^0 IS THE SQUARE", "THE LANE RUNS SOUTH", "TANNERS WORK EAST" } },
    { { "WE CURE THE HIDES", "THE MARKET SELLS", "WE NEVER HAGGLE" },
      { "THE ^1MEADOW^0 IS SOUTH", "THE GREEN IS WEST", "MIND THE OLD STUMP" } },
    { { "THE POND IS DEEP", "AND VERY PATIENT", "SO AM I" },
      { "FISH BITE AT DUSK", "BUT NEVER FOR ME", "^2REST^0 IS THE CATCH" } },
    { { "FIVE HOUSES STAND", "WHERE ONE WAS ASH", "WE BUILT THEM BACK" },
      { "THE SQUARE IS NORTH", "PAST THE ^1WELL", "THE ELDER ^2HEALS" } },
    { { "I LIGHT THE LANE", "EACH NIGHT THE RIFT", "TRIES TO DIM IT" },
      { "LIGHT IS A PROMISE", "THAT YOU RETURN", "WE KEEP IT LIT" } },
    { { "THE STONES WERE HERE", "BEFORE THE MILL", "BEFORE THE VILLAGE" },
      { "FLOUR FOR THE ROAD", "IS ALL I GRIND", "^3NORTH^0 TO THE ROW" } },
};

void town_dialog_title(u8 kind, u8 topic) BANKED {
    switch (kind) {
        case PICKUP_VILLAGER: text_write("HEARTH ELDER"); break;
        case PICKUP_MERCHANT: text_write("RIFT MERCHANT"); break;
        case PICKUP_SMITH: text_write("FORGE KEEPER"); break;
        case PICKUP_APOTHECARY: text_write("RUNE TENDER"); break;
        case PICKUP_CARTOGRAPHER: text_write("CHARTWRIGHT"); break;
        case PICKUP_WAYKEEPER: text_write("WAYKEEPER"); break;
        case PICKUP_LOREKEEPER: text_write("LORE WITNESS"); break;
        default:
            text_write(folk_title[topic <= FOLK_COUNT ? topic : 0]);
            break;
    }
}

// The merchant's second page (the live stock) stays in dialog.c.
void town_dialog_lines(u8 kind, u8 topic, u8 page) BANKED {
    if (!page) {
        switch (kind) {
            case PICKUP_VILLAGER: lines3("FIVE SPARKS PASS ON", "WE KEEP THEIR FIRE", "REST BEFORE NORTH"); return;
            case PICKUP_MERCHANT: lines3("STAND NEAR A WARE", "HUD SHOWS ICON+COST", "A TALKS TOUCH BUYS"); return;
            case PICKUP_SMITH: lines3("FANG ONCE CUT STONE", "STEEL REMEMBERS IT", "POWER SHAPES COLOR"); return;
            case PICKUP_APOTHECARY: lines3("FIN TAUGHT WATER", "TO CARRY MEMORY", "SIGILS DRINK MAGIC"); return;
            case PICKUP_CARTOGRAPHER: lines3("ROADS SHIFT PER RUN", "LANDMARKS HOLD FAST", "I MARK WHAT I CAN"); return;
            case PICKUP_WAYKEEPER: lines3("NORTH LEAVES HAVEN", "THE NEXT RIFT WAITS", "RETURN WHEN WEARY"); return;
            case PICKUP_LOREKEEPER: lines3("FANG SCALE WING FIN", "AND STING BORE FIRE", "FIVE DEFY UNNAMING"); return;
            default: break;
        }
    } else {
        switch (kind) {
            case PICKUP_VILLAGER: lines3("TOUCH ME FOR REST", "^2HP AND MAGIC^0 REFILL", "BLESSING IS FREE"); return;
            case PICKUP_SMITH: lines3("POWER RAISES ATTACK", "^1WEAPONS^0 CHANGE ^3A", "GOLD MEANS STRONG"); return;
            case PICKUP_APOTHECARY: lines3("VAMP HEALS ON KILLS", "RUNES RAISE MAGIC", "SURGE IS ^4TEMPORARY"); return;
            case PICKUP_CARTOGRAPHER: lines3("TOUCH TO SCOUT", "^3SELECT^0 OPENS MAP", "FOG RESETS NEXT STG"); return;
            case PICKUP_WAYKEEPER: lines3("GO NORTH TO LEAVE", "TOWN EACH 3 BOSSES", "SIDE ROADS: SHOPS"); return;
            case PICKUP_LOREKEEPER: lines3("^1SIGIL^0 OPENS GATE", "SECRET ROOMS HIDE", "TRY ORDINARY WALLS"); return;
            default: break;
        }
    }
    if (topic > FOLK_COUNT) topic = 0;
    page = page ? 1 : 0;
    lines3(folk_lines[topic][page][0], folk_lines[topic][page][1],
        folk_lines[topic][page][2]);
}
