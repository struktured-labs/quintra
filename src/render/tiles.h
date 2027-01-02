// Runtime tile slots and generated sprite-loading contracts.
#ifndef QUINTRA_RENDER_TILES_H
#define QUINTRA_RENDER_TILES_H


#include <gb/gb.h>
#include "core/types.h"

// BG tile slots
#define BGT_VOID   0
#define BGT_FLOOR  1     // plain stone (bright)
#define BGT_WALL   2     // brick face
#define BGT_DOOR   3     // gold door frame

// HUD tile slots (BG tile data, rendered via WINDOW layer)
#define HUD_HEART_FULL  4
#define HUD_HEART_HALF  5
#define HUD_HEART_EMPTY 6
#define HUD_COIN        7
#define HUD_BLANK       8
#define HUD_DIGIT_0     9    // ...9..18 = digits 0..9
// The Will bar's three cells, composed by hud_will.c as the fill moves
// (#1740). The right cell takes the Aegis pips' slot (HUD_AEGIS_PIPS): the
// two never share the lane.
#define HUD_WILL_BAR_L 26
#define HUD_WILL_BAR_M 27
#define HUD_WILL_BAR_R 124
// Merchant proximity offer icons. These live only on the WINDOW HUD, so the
// dungeon tilemap never interprets them as terrain.
// Will tier digit plus the 4 mastery pips (#1683), composed by hud_will.c and
// rewritten only when either changes. Bank 0. SELECT overwrites the slot with
// BGT_MAP_BIG_CACHE; hud_init drops the cache, so play uploads it again.
#define HUD_WILL_TIER   123
#define HUD_AEGIS_PIPS  HUD_WILL_BAR_R // window-only 1/2/3 charge pips; rewritten on change
// Equipped-B HUD box. These two tiles live in VRAM bank 1, so the window
// cells that show them carry HUD_B_ATTR. Bank 0 has no free pair: BG tiles
// 128..255 are the same VRAM as OBJ tiles 128..255, and the old 0xF0/0xF1
// slots were Vespine's powered-up stride strip (OBJ 240/241), so every HUD
// redraw drew a gold "B" on her legs (#253). Bank 1 BG tiles below 128 are
// used by Riftwild art, Hexa, Sun Lattice, Leybeam and Cinder fire; the free
// runs and the spawn source tiles are listed at BGT_SPAWN_DORMANT.
#define HUD_B_LETTER    126
#define HUD_B_ICON      127
#define HUD_B_ATTR      0x0F // HUD palette 7 | VRAM bank 1
// The two magic digits while a boss wears palette 6 (hud_lent.c): the
// Compass's first two glyphs, bank 0, which it loads each time it opens.
// In Hexa's sanctum, which has art there, BGT_FLOOR and BGT_WALL instead.
#define HUD_MP_LENT     49   // BGT_MAP_ROOM, BGT_MAP_HERE
#define HUD_OFFER_HEAL   40
#define HUD_OFFER_RELIC  41
#define HUD_OFFER_VITAL  42
#define HUD_OFFER_FORGE  43
#define HUD_OFFER_RUNE   44
#define HUD_OFFER_SURGE  45
#define HUD_OFFER_VAMP   46
#define HUD_OFFER_CHART  47
#define HUD_OFFER_WEAPON 48
#define HUD_OFFER_BOUNCE 127
#define HUD_OFFER_THORN  128
#define HUD_OFFER_DRUM   129
#define HUD_OFFER_FLASK  130

// Dungeon tile slots (after HUD block)
#define BGT_FLOOR2  19   // cracked floor variant
#define BGT_FLOOR3  20   // pebbled floor variant
#define BGT_PILLAR  21   // solid obstacle
#define BGT_CRYSTAL 22   // solid glowing obstacle
#define BGT_RUBBLE  23   // walkable decoration
#define BGT_WALL_CRACK 24  // secret wall: solid until shot, then becomes a door
#define BGT_BLOCK      25  // pushable crate TL quadrant (16x16 crate = 4 tiles)
#define BGT_BLOCK_TR   28  // crate top-right
#define BGT_BLOCK_BL   29  // crate bottom-left
#define BGT_BLOCK_BR   30  // crate bottom-right
#define BGT_SPIKES     31  // floor hazard: walkable but damages on contact
#define BGT_POT        32  // breakable clay pot: solid, shoot for loot
#define BGT_SWITCH     33  // one-shot pressure plate: player or block activates it
// In-play sunken plate. SELECT overwrites VRAM 122 with BGT_MAP_CACHE;
// tiles_load_switch_pressed, called from room_enter, restores it.
#define BGT_PORTAL     34  // nonlinear intra-stage rift well
#define BGT_GRASS      35  // outdoor ground: Riftwild + villages
#define BGT_PATH       36  // worn civic/wilderness trail
#define BGT_ROOF       37  // village shingle roof
#define BGT_FENCE      38  // solid timber boundary
#define BGT_TREE       39  // solid outdoor canopy/trunk silhouette

// Spirit Compass-only glyphs. Dedicated symbols keep the SELECT screen an
// abstract map instead of making it look like a tiny dungeon screenshot.
#define BGT_MAP_ROOM    49
#define BGT_MAP_HERE    50
#define BGT_MAP_BOSS    51
#define BGT_MAP_SIGIL   52
#define BGT_MAP_PATH_H  53
#define BGT_MAP_PATH_V  54

// Void Sanctum's final Colossus uses the BG plane for a screen-scale astral
// body while its 32x32 OBJ remains the vulnerable moving core. These tiles
// are walkable projection art, not invisible collision walls.
#define BGT_COLOSSUS_VOID   55
#define BGT_COLOSSUS_SCALE  56
#define BGT_COLOSSUS_EDGE_L 57
#define BGT_COLOSSUS_EDGE_R 58
#define BGT_COLOSSUS_EYE    59
#define BGT_COLOSSUS_FANG   60
#define BGT_COLOSSUS_RUNE   61
#define BGT_COLOSSUS_MAW    62
#define BGT_COLOSSUS_HORN   63
/* Hexa Dragmar's 16 body patterns. Indices 148..163 are not usable: GBDK
   writes BG data at 0x9000, so tile 128+ spills into the tilemap, and those
   indices also alias OBJ slots (items, beams, walk cycle). 40..54 are the
   shop-offer and compass glyphs, which are never placed in a room tilemap.
   55 is the already-walkable colossus/root slot. The patterns themselves are
   stored in VRAM bank 1 at 0x9000, clear of bank-1 OBJ 64..87, 88..127, and
   208..213. Mire roots keep bank-0 tiles 55..63. */
#define HEXA_BG_TILE    40
#define HEXA_BG_COUNT   16
#define HEXA_BG_SL      51
#define HEXA_BG_CC      52
#define HEXA_BG_CO      53
#define HEXA_BG_CP      54
#define HEXA_BG_TR      55
/* Sun Lattice light-puzzle fixtures and beams (VRAM bank 1, BG 56..62):
   Brazier, Helio Vane (hflip = '\\'), Bifrost Wedge, Solar Obelisk, beam
   horizontal, vertical, crossing. Clear of Hexa 40..55 and bank-1 OBJ. */
#define SUN_LATTICE_TILE       56
#define SUN_LATTICE_TILE_COUNT 7
/* Sun Lattice flat panes '-' and '|' (issue #324), VRAM bank 1 BG 112..113:
   past the Riftwild pieces (64..99) and clear of HUD_B_LETTER (126). Like
   the slots above they are reloaded whenever a lattice room is painted. */
#define SUN_LATTICE_FLAT_TILE       112
#define SUN_LATTICE_FLAT_TILE_COUNT 2

// Compass-only 8px legend letters. Keeping these as authored BG tiles avoids
// invoking the console/font system or turning the map back into a text page.
#define BGT_MAP_LABEL_Y 64
#define BGT_MAP_LABEL_O 65
#define BGT_MAP_LABEL_U 66
#define BGT_MAP_LABEL_S 67
#define BGT_MAP_LABEL_I 68
#define BGT_MAP_LABEL_G 69
#define BGT_MAP_LABEL_L 70
#define BGT_MAP_LABEL_B 71
// Dungeon-only subtle bomb-only crack (#173). SELECT overwrites this slot
// with the Compass legend letter B (BGT_MAP_LABEL_B). tiles_load_dungeon_bg
// restores the bomb-wall pattern when play resumes. Solid by default
// (outside room_tile_walkable ranges). Distinct from boulder gate slots
// 100-104 reserved for #172.
#define BGT_WALL_BOMB   71   // solid until blasted open

// Combat-time HUD alphabet extensions temporarily reuse map-only slots. The
// Compass reloads its own glyph atlas; returning to play reloads these.
#define HUD_STATUS_B 64
#define HUD_STATUS_U 65
// X is only needed by compact HUD notices (SPDMAX). Slot 66 is the
// Compass letter U; hud_init reloads this glyph when play resumes.
#define HUD_STATUS_X 66
// Minus for pickup costs (MAX heart-2, ATK-1). Slot 67 is the Compass letter
// S; like X above, hud_init reloads it when play resumes.
#define HUD_STATUS_MINUS 67

// Sanctuary-only boss threshold art. The room tilemap retains BGT_DOOR for
// collision/progression; rendering substitutes these unmistakable gate tiles.
#define BGT_BOSS_GATE_L      72
#define BGT_BOSS_GATE_R      73
#define BGT_BOSS_GATE_TOP    74
#define BGT_BOSS_GATE_BOTTOM 75

// In-play area labels. These are tile-native landmarks rather than a modal
// font screen: Riftwild and each village quarter identify themselves while
// the hero keeps moving. Room collision continues to use the underlying
// grass/path tile; draw_room_tilemap substitutes these only for display.
#define BGT_AREA_R 76
#define BGT_AREA_I 77
#define BGT_AREA_F 78
#define BGT_AREA_T 79
#define BGT_AREA_W 80
#define BGT_AREA_L 81
#define BGT_AREA_D 82
#define BGT_AREA_V 83
#define BGT_AREA_A 84
#define BGT_AREA_G 85
#define BGT_AREA_E 86
#define BGT_AREA_M 87
#define BGT_AREA_K 88
#define BGT_AREA_O 89
// Dungeon-only district signage reuses three Compass slots while the room
// atlas is resident. Opening SELECT reloads the map glyphs into the same
// addresses; returning to play reloads these letters with the area atlas.
#define BGT_AREA_P 90
#define BGT_AREA_N 91
#define BGT_AREA_H 92
// Three room-safe alphabet extensions let the bottom HUD spell compact
// pickup results (ATK+1, SPD+1, LCK+2) without loading the modal font.
#define HUD_STATUS_S    93
#define HUD_STATUS_C    94
#define HUD_STATUS_PLUS 95

// Compass-only nonlinear edge. Rooms 2 and 8 in later dungeons are joined by
// a rift well in addition to the ordinary walking route; the map draws this
// violet diagonal only as each endpoint is discovered.
#define BGT_MAP_RIFT    90
#define BGT_MAP_LABEL_R 91
#define BGT_MAP_LABEL_F 92
#define BGT_MAP_LABEL_T 93
#define BGT_MAP_LABEL_P 94
#define BGT_MAP_UNKNOWN 95 // dim slot; reveals grid shape, never room identity/link

// Riftwild-only geographic vocabulary. A run rotates four landmark families
// across the authored 6x6 graph, making a cell recognizable without replacing
// procgen or exposing its Compass identity through fog of war.
#define BGT_WILD_FLOWER  96 // walkable meadow color
#define BGT_WILD_WATER   97 // solid pond edge / streamlet
#define BGT_WILD_STONE   98 // solid weathered standing stone
#define BGT_WILD_STUMP   99 // solid old-growth stump

// Riftwild capability thresholds deliberately reuse Compass-only slots. The
// room atlas is restored after closing SELECT, so five visually explicit
// Zelda-like barriers cost no additional BG tile address space.
#define BGT_GATE_BOULDER 100 // Sauran or Titan Glove
// Open art identity. Gameplay keeps slot 100 and swaps VRAM when the
// hero can pass. Reserved so #173 (bomb-only wall) does not claim it.
// Never written into room_tilemap.
#define BGT_GATE_BOULDER_OPEN 133
#define BGT_GATE_WATER   101 // Picsean or Tide Raft
#define BGT_GATE_CHASM   102 // Corvin or Rift Hook
#define BGT_GATE_THORNS  103 // Wolfkin only
#define BGT_GATE_VENT    104 // Vespine only

// Riftwild climate terrain. These intentionally share the map-only 105..110
// slots: closing the Compass reloads the room atlas before play resumes.
#define BGT_WILD_MUD      105 // walkable marsh ground
#define BGT_WILD_SAND     106 // walkable desert ground
#define BGT_WILD_SNOW     107 // walkable frost ground
#define BGT_WILD_HOLE     108 // solid sinkhole / broken earth
#define BGT_WILD_MOUNTAIN 109 // solid high ridge
#define BGT_WILD_REEDS    110 // solid wetland growth
// Pivot-floor rails (#1378): the same ids in dungeon rooms, drawn from VRAM
// bank 1 (no room uploads bank-1 BG 100..111 there, see BGT_SPAWN_*), so
// they stay solid without a new collision case. trap_pivot.c uploads them.
#define BGT_PIVOT_RAIL_H  BGT_WILD_MOUNTAIN
#define BGT_PIVOT_RAIL_V  BGT_WILD_REEDS

// Rune-sequence pitch plates. SELECT overwrites 110..121 with Compass
// node art; puzzle_load_note_palettes restores these when play resumes.
// Each pitch owns a unique idle and lit tile id so render attrs can be
// derived from the tile itself without a per-coordinate lookup.
#define BGT_NOTE_0      111  // fill colour 1, packed in BGPAL_CRYSTAL
#define BGT_NOTE_1      112  // fill colour 2, packed in BGPAL_CRYSTAL
#define BGT_NOTE_2      113  // fill colour 3, packed in BGPAL_CRYSTAL
#define BGT_NOTE_3      114  // fill colour 1, packed in BGPAL_DOOR
#define BGT_NOTE_4      115  // fill colour 2, packed in BGPAL_DOOR
#define BGT_NOTE_LIT_0  116
#define BGT_NOTE_LIT_1  117
#define BGT_NOTE_LIT_2  118
#define BGT_NOTE_LIT_3  119
#define BGT_NOTE_LIT_4  120
#define BGT_NOTE_FLASH  121  // fill colour 3 of BGPAL_DOOR (near-white)
#define BGT_NOTE_A      BGT_NOTE_0
#define BGT_NOTE_B      BGT_NOTE_1
#define BGT_NOTE_C      BGT_NOTE_2
#define BGT_NOTE_LIT_A  BGT_NOTE_LIT_0
#define BGT_NOTE_LIT_B  BGT_NOTE_LIT_1
#define BGT_NOTE_LIT_C  BGT_NOTE_LIT_2

// Compass-only dim connections. These expose the active dungeon lattice from
// the first visit while discovered routes overwrite them with the bright
// path tiles above. Slots 100–101 are otherwise unused by every map atlas.
#define BGT_MAP_PATH_H_DIM 100
// Slot 101 was the unused dim vertical path. The SHOP legend letter H
// reclaims it; unvisited rooms stay blank instead of using dim corridors.
#define BGT_MAP_LABEL_H      101

// Full-size dungeon Compass nodes. Each identity occupies a 2x2 tile
// metasquare in TL/TR/BL/BR order, turning the 6x5 pocket graph into the
// dominant screen element instead of a tiny diagram beside a tall legend.
#define BGT_MAP_BIG_ROOM     102 // 102..105
#define BGT_MAP_BIG_SHOP     106 // 106..109 gold coin, only after a real visit
#define BGT_MAP_BIG_UNKNOWN  106 // retired alias; unvisited rooms stay blank
#define BGT_MAP_BIG_HERE     110 // 110..113
#define BGT_MAP_BIG_GOAL     114 // 114..117
#define BGT_MAP_BIG_BOSS     118 // 118..121
#define BGT_SWITCH_PRESSED  122 // in-play sunken door-switch (BGPAL_DOOR)
#define BGT_MAP_CACHE        122 // single chest glyph for the LOOT legend
#define BGT_MAP_BIG_CACHE    123 // 123..126 optional Farfold Cache node
// Compass-only gold coin. SELECT overwrites in-play HUD_OFFER_BOUNCE at 127;
// returning to play reloads the offer atlas. Used on Riftwild, town, legend.
#define BGT_MAP_SHOP         127
// Dungeon-only barred threshold. SELECT overwrites slot 126 with the final
// Farfold-cache quadrant; returning to play reloads this portcullis tile.
#define BGT_DOOR_LOCKED      126
// Dungeon-only wall launcher. SELECT temporarily reclaims this address for a
// Farfold-cache quadrant; room resume restores the trap face with the atlas.
#define BGT_ARROW_TRAP       125
// Puzzle-room spawn sources (#1337). Room terrain ids, drawn from VRAM BANK 1
// (their attribute carries BKGF_BANK1), so the bank-0 tiles above that share
// these numbers (a Compass glyph, the window-only Aegis pips) are untouched.
// No room uploads bank-1 BG tiles 99..111 or 114..125 (Riftwild 0-39 and
// 64-99, Hexa and the huge bosses 9-20 and 40-55, Sun Lattice 56-62 and
// 112-113, Leybeam 62-63, Cinder 64-71; the death and game-over screens
// overwrite everything, then the room is rebuilt). puzzle_spawner.c uploads
// the pair when it places sources and again on a resume.
// DORMANT must follow BGT_SWITCH_PRESSED: room_tile_walkable tests the run
// BGT_NOTE_0..BGT_SPAWN_DORMANT as one range.
#define BGT_SPAWN_DORMANT    123
#define BGT_SPAWN_LIVE       124   // solid while the source is active
#define BGA_SPAWN_DORMANT    (BGPAL_FLOOR | 0x08)   // BKGF_BANK1
#define BGA_SPAWN_LIVE       (BGPAL_DOOR | 0x08)
// Dungeon-only pit (trap_hazards.c), drawn from VRAM bank 1 like the spawn
// sources. Logical 5 is the half heart in bank 0, which only the HUD and
// notices draw, never room terrain; bank-1 tile 5 belongs to the Riftwild
// atlas alone, so tiles_load_dungeon_bg puts the hole back on every dungeon
// room entry. Outside room_tile_walkable, so
// enemies, pickups and spawns treat it as solid; only the hero's own
// collision lets the feet step onto it.
#define BGT_PIT              HUD_HEART_HALF
// #1929: what the map shows for it (trap_fall.c): tile 5 is the dark inside,
// and these seven, bank 1 too, its edges: top, top-left, left, bottom-left,
// bottom, then a collapsed plate and one about to go. On the HUD's palette,
// the only true black: what kills looks like nothing else, in any stage.
#define PIT_ART              14    // 14..20: free in every dungeon room
#define PIT_ART_TILES        7
#define PIT_ART_PLATE        (PIT_ART + 5)
#define PIT_ART_WARN         (PIT_ART + 6)
#define BGA_PIT              (7u | 0x08u)
// Magma swells (trap_magma.c, #1374), drawn from VRAM bank 1 like the pit,
// in the amber crack palette. Logical 4 and 6 are the full and empty
// hearts in bank 0, which only the HUD and notices draw; bank-1 tiles 4 and
// 6 belong to the Riftwild atlas alone, and trap_magma.c uploads the art on
// entry to a room with swells and every 12 passes. 4..6 is one range with
// the pit: only the hero may step there (room_step.c, room_collision.c),
// and ids under BGT_FLOOR3 let shots fly over (projectile.c). A swell's
// crust is the stage's own cracked floor, BGT_FLOOR2.
#define BGT_MAGMA_GLOW       HUD_HEART_FULL
#define BGT_MAGMA_MOLTEN     HUD_HEART_EMPTY
#define BGA_MAGMA            (BGPAL_CRACK | 0x08)
#if BGT_MAGMA_GLOW + 1 != BGT_PIT || BGT_PIT + 1 != BGT_MAGMA_MOLTEN
#error "the hero-only floor hazards must stay one range (4..6)"
#endif
// Drift lanes (trap_drift.c, #1381): a horizontal and a vertical chevron
// floor. In dungeon rooms they reuse the Riftwild's mud and sand ids, which
// room_tile_walkable already passes for the hero and for enemies, and draw
// from VRAM bank 1 in the crystal palette (no room uploads bank-1 BG
// 99..111, see BGT_SPAWN_*; the Riftwild draws its mud and sand from bank 0
// and never hosts a lane). trap_drift.c uploads the scrolling art. Shots
// fly over them. Not in the spawn flood's table: a reward never snaps onto
// a lane.
#define BGT_DRIFT_H          BGT_WILD_MUD
#define BGT_DRIFT_V          BGT_WILD_SAND
#define BGA_DRIFT            (BGPAL_CRYSTAL | 0x08)
#if BGT_DRIFT_H + 1 != BGT_DRIFT_V
#error "the drift lane tiles must stay one range"
#endif
// Spike wheels (trap_wheel.c, #1376): an arm's spiked ball and the shadow
// of where it lands next. Logical 26 and 27 are the Will bar's tiles in
// bank 0, which only the window draws; their bank-1 slots belong to the
// Riftwild atlas alone. Both are floor to everyone (room_tile_walkable), so
// a turning arm never walls an enemy in; only the hero's feet on a ball
// hurt. Ids above BGT_FLOOR3 still let shots fly over (projectile.c lists
// what stops a shot).
#define BGT_WHEEL_BALL       HUD_WILL_BAR_L
#define BGT_WHEEL_SHADOW     HUD_WILL_BAR_M
#define BGA_WHEEL            (BGPAL_CRACK | 0x08)
#if BGT_WHEEL_BALL + 1 != BGT_WHEEL_SHADOW
#error "the spike wheel's tiles must stay one range (26..27)"
#endif
// Thorn bloom (trap_thorn.c, #1383): the pod and the thorns borrow two
// Riftwild ids that no dungeon room draws. The pod is a stump (solid to
// everyone; no Waygear passes it) and the thorns are snow (floor to
// everyone, so a ring hurts but never walls anyone in). Their art lives at
// bank-1 tiles 99 and 107 in the amber crack palette, which the Riftwild
// reloads on entry.
#define BGT_THORN_POD        BGT_WILD_STUMP
#define BGT_THORN            BGT_WILD_SNOW
#define BGA_THORN            (BGPAL_CRACK | 0x08)

// The Rift Sink seal (trap_sink.c, #1380): a 2x2 piece of four tiles, TL TR
// BL BR, drawn from VRAM bank 1 in the stage's crystal palette. Logical
// 45..48 are HUD offer icons in bank 0, which only the window draws; bank-1
// 45..48 belong to the Hexa and huge-Colossus arenas, boss rooms that
// upload their own art on entry, and the Rift Sink never sits in a boss
// room. 40..54 is walkable terrain for everyone (room_tile_walkable), shots
// fly over it (projectile.c lists no stop for it), and spawn_reach does not
// list it as walkable, so nothing spawns on a seal. Only trap_sink_attrs
// (tiles_area.c, while a seal is live) gives these ids their bank-1
// attribute, so no other room's attributes change.
#define BGT_SINK             HUD_OFFER_SURGE
#define BGT_SINK_COUNT       4
#define BGA_SINK             (BGPAL_CRYSTAL | 0x08)
#if BGT_SINK < 40 || BGT_SINK + BGT_SINK_COUNT > 55
#error "the Rift Sink seal must stay in the walkable 40..54 range"
#endif

// A rift room's stone dial (warp_rift.c, #1926): TL TR BL BR, drawn from VRAM
// bank 1 in the floor palette. Logical 50..53 are Compass glyphs in bank 0,
// which no room draws; bank-1 50..53 belong to boss arenas, which have no
// rift. In the walkable 40..54 range; nothing spawns there.
#define BGT_DIAL             BGT_MAP_HERE
#define BGA_DIAL             (BGPAL_FLOOR | 0x08)
// The area letters have no Y. Once a rift is open its dial is gone, and the
// prompt's Y (CRYSTAL CAVERNS) has this place.
#define BGT_RIFT_Y           BGT_DIAL

// Floors with holes (#1379, trap_holes.c): the crumble, cracking, hatch
// and hatch-warning quarters, each a 2x2 cell drawn from one quarter with the
// pit's X/Y flips (TRAP_HOLE_ATTR), from VRAM bank 1 in the floor palette.
// Logical 41..44 are HUD offer icons in bank 0, which only the window draws;
// bank-1 41..44 belong to the Hexa and huge-Colossus arenas, boss rooms that
// upload their own art, and a boss room never has holes. 40..54 is walkable
// for everyone (room_tile_walkable), so a shut cell is floor to enemies too;
// a cell never opens while an enemy stands on it. An open cell is a plain
// BGT_PIT.
#define BGT_CRUMBLE          HUD_OFFER_RELIC
#define BGT_CRACKING         (BGT_CRUMBLE + 1)
#define BGT_HATCH            (BGT_CRUMBLE + 2)
#define BGT_HATCH_WARN       (BGT_CRUMBLE + 3)
#if BGT_CRUMBLE < 40 || BGT_HATCH_WARN > 54
#error "the hole quarters must stay in the walkable 40..54 range"
#endif

// CGB BG palette slot per tile kind (written to VRAM bank 1 attributes)
#define BGPAL_FLOOR   0
#define BGPAL_WALL    1
#define BGPAL_CRYSTAL 2
#define BGPAL_DOOR    3
#define BGPAL_CRACK   4     // glowing amber so secret walls stand out

// OBJ tile slots — 5 classes × 4 tiles each (metasprite) + 4 enemies + 4 boss tiles + pickups + bullet
#define SPR_CLASS_BASE     0     // 5 classes × 4 tiles = 0..19
#define SPR_CLASS_STRIDE   4
// Classes whose body art is a right-facing profile (Sauran 1, Corvin 2):
// X-flipped with swapped columns while facing west.
#define HERO_PROFILE_MASK  0x06
#define SPR_CLASS_WALK_A_BASE 82 // first authored stride beat: 82..101
#define SPR_CLASS_WALK_BASE SPR_CLASS_WALK_A_BASE // legacy/test alias
#define SPR_CLASS_ASCENDED_BASE 102 // 5 Spirit Convergence forms: 102..121
#define SPR_ENEMY_CRAWLER  20
#define SPR_ENEMY_HORNET   21
#define SPR_ENEMY_SKELETON 22
#define SPR_ENEMY_ORC      23
#define SPR_BOSS           24    // 4 tiles: 24..27
#define SPR_BULLET         28    // 2-frame anim: SPR_BULLET + SPR_BULLET_B
#define SPR_BULLET_B       29
#define SPR_HEART          30
#define SPR_COIN           31
#define SPR_FX_MUZZLE      32
#define SPR_FX_IMPACT      33
#define SPR_ENEMY_WISP     34
#define SPR_ITEM_ORB       35
#define SPR_ENEMY_BOMBER   36
#define SPR_ENEMY_SHADE    37
#define SPR_ENEMY_WARLOCK  38
#define SPR_ENEMY_ROPE     39
#define SPR_ENEMY_SENTRY   68  // stationary turret (after bruiser blocks)
#define SPR_VILLAGER       69  // town elder / sanctuary keeper
#define SPR_ENEMY_PRISM_SKITTER SPR_VILLAGER // dungeon-only orbiting caster
#define SPR_MERCHANT       70  // town/dungeon shopkeeper
#define SPR_ENEMY_RIFT_CANTOR SPR_MERCHANT // combat-only reinforcement caller
#define SPR_SMITH          71  // village forge keeper
#define SPR_ENEMY_FOLD_STAR 72 // contracted/expanded diagonal replicator
#define SPR_ENEMY_FLUTTERBAT 73 // Keese-like flyer
#define SPR_ENEMY_GLOAM_LEECH 74 // attaching life-drain creature
#define SPR_ENEMY_CINDER_MAW 75 // Ember area-denial caster
#define SPR_ENEMY_RIFT_OOZE  76 // splitting late-stage blob
#define SPR_ENEMY_MIRROR_MOTH 77 // Frost Vault movement-reflecting flyer
#define SPR_ENEMY_MIRE_SPORE  78 // Toxic Mire proximity-armed radial mine
#define SPR_ENEMY_BUBBLE      SPR_ENEMY_MIRE_SPORE // Shadow/Void only; Mire never shares those rooms
#define SPR_APOTHECARY        79 // village rune keeper
#define SPR_ENEMY_DUSK_MIDGE  SPR_APOTHECARY // combat-only fast fan harrier
#define SPR_ENEMY_SUNWHEEL    SPR_APOTHECARY // Golden Temple-only orbiting lane shaper
#define SPR_ENEMY_CINDER_KITE SPR_APOTHECARY // Ember-only fast fan harrier
#define SPR_ENEMY_BOG_TOAD    SPR_APOTHECARY // Toxic Mire-only pounce bruiser
#define SPR_ENEMY_BRAMBLE_SPRITE SPR_APOTHECARY // Shadow-only thorn orbit pair
#define SPR_ENEMY_FROST_LANCER SPR_APOTHECARY // Frost-only telegraphed charge
#define SPR_ENEMY_VINE_COIL    SPR_APOTHECARY // Verdant-only orbiting seed-pair caster
#define SPR_ENEMY_SHARD_CRAB   SPR_APOTHECARY // Crystal-only shell-counter skirmisher
#define SPR_ENEMY_VOID_HALO    SPR_APOTHECARY // Void-only wide orbit lane shaper
#define SPR_ENEMY_BANE_BRUTE  208 // 208..211 dungeon-only 16x16 bruiser
#define SPR_ENEMY_VAULT_HAND  212 // 212..215 dungeon-only 16x16 grabber
/* 16x16 specialists (#502) share the bruiser/grabber windows with species
   that never share a stage pool; see content/src/ids.rs. */
#define SPR_ENEMY_HEX_WALKER  SPR_ENEMY_BANE_BRUTE  // 208..211
#define SPR_ENEMY_ZAG_DART    SPR_ENEMY_VAULT_HAND  // 212..215
#define SPR_ENEMY_LEYBEAM     219 /* blank basilisk core; body is bank-1 OBJ */
#define SPR_ENEMY_VEIL_MAGUS  220 // 220..223
#define SPR_ENEMY_FUSE_HURLER 220 // 220..223
/* Leybeam shaft art is uploaded to VRAM bank 1 at this index (after
   Sun Lattice 56..62, before compass letters 64). Never written into
   room_tilemap, so collision stays the RAM floor. */
#define LEYBEAM_BG_TILE       63
/* The laser's outer-lane tile (#322). Shares the Sun Lattice crossing slot:
   a Basilisk never spawns in a lattice room, and the lattice re-uploads
   56..62 on every room render. */
#define LEYBEAM_BG_EDGE       62
// Arrival-square only reuse: the Bellkeeper is a civic landmark, while the
// apothecary owns this tile in the craft quarter. Those residents never share
// a town screen, and dungeon entry reloads the stage specialist before combat.
#define SPR_TOWN_BELLKEEPER    SPR_APOTHECARY
#define SPR_ENEMY_ECHO_GUARD  80 // Golden Temple shield-counter duelist
#define SPR_SHOP_TAG         81 // animated for-sale marker; never loose currency
#define SPR_ENEMY_RIFT_WARDEN SPR_SHOP_TAG // combat-only late five-way caster
#define SPR_FX_SWING        122 // Wolfkin's physical sword strike
#define SPR_CARTOGRAPHER    123 // village chartwright; reveals the next route
// Slot 123 is Chartwright art in towns and the Astral Spear only in combat
// rooms; those populations never coexist, preserving the OBJ VRAM budget.
#define SPR_FX_SPEAR        SPR_CARTOGRAPHER
#define SPR_ENEMY_RUNE_LANTERN 124 // late drifting four-lane ring caster
// Town-only reuse: villages never spawn Rune Lanterns, and each dungeon room
// reloads the normal lantern art before enemies exist.
#define SPR_TOWN_WAYKEEPER   SPR_ENEMY_RUNE_LANTERN
#define SPR_MERCHANT_CALLOUT 125 // town-local proximity bubble (trade or lore)
#define SPR_ENEMY_DREAD_BELL SPR_MERCHANT_CALLOUT // combat-only late eight-way caster
#define SPR_SURGE_ORB        126 // temporary weapon-speed/damage pickup
#define SPR_TOWN_LOREKEEPER  SPR_SURGE_ORB // town-arrival storyteller; no active Surge there
#define SPR_SHIELD_AURA      127 // Sauran Stoneskin orbiting ward shard
#define SPR_ITEM_BOOMERANG   128 // merchant tool and its returning projectile
// Readable world-item silhouettes. Gameplay never loads the text font while
// sprites are visible, so the otherwise-free upper tile range can carry real
// equipment art instead of tinting one generic oval seventeen different ways.
// Inventory/title screens may overwrite these slots only after hiding OAM;
// room_enter restores the full pickup atlas before play resumes.
#define SPR_ITEM_IRON_HEART  131
#define SPR_ITEM_SPEED_RING  132
#define SPR_ITEM_POWER_STONE 133
#define SPR_ITEM_TOUGH_SKIN  134
#define SPR_ITEM_LUCKY_COIN  135
#define SPR_ITEM_MANA_GEM    136
#define SPR_ITEM_WARD_CHARM  137
#define SPR_ITEM_SWIFT_FANG  138
#define SPR_ITEM_HUNTER_EYE  139
#define SPR_ITEM_BLOOD_SIGIL 140
#define SPR_ITEM_WEAPON      141
#define SPR_ITEM_CHART       142
#define SPR_ITEM_SURGE       143
#define SPR_ITEM_PHOENIX     144
#define SPR_ITEM_ECHO        145
#define SPR_ITEM_RICOCHET    146
#define SPR_ITEM_THORN       147
#define SPR_ITEM_DRUM        148
#define SPR_ITEM_FLASK       149
// Antidote vial lives in OBJ VRAM bank 1 (status-glyph bank, tiles 224-237
// are the 14 status glyphs). Draw it with ANTIDOTE_ICON_PROP (bank bit set).
#define SPR_ITEM_ANTIDOTE    238
#define ANTIDOTE_ICON_PROP   0x0F // OBJ palette 7 (green/amber) | VRAM bank 1
// Dedicated B-weapon tiles in bank 1, after the antidote. Palette props
// already carried the bank bit (13 = pal 5, 11 = pal 3); only the tile
// index was still colliding with status glyph 13 at 237.
#define SPR_ITEM_MORNINGSTAR 239
#define SPR_ITEM_BOMB_BAG    240 // distinct from relic SPR_ITEM_RIFT_BOMB
#define SPR_ITEM_MORNINGSTAR_BIG 241 // 16x16 head, tiles 241-244 bank 1
// Player-bomb Will FX live in bank 1 at 188-191, in the gap after magic
// tiles (160-175, bank 1) and before WILL_MAXFX (200-203, bank 1).
// Bank 0 at 180-199 is class hurt; Facet Ram occupies 242-249 in bank 0
// only, but these effects stay off that index range so a leftover VBK=1
// cannot clobber them. 188 is a vertical `)` arc (E/W), 189 a horizontal
// cap (N/S), 190 a NE corner; X/Y flips close a ring. 191 is a fragment.
// SPR_BOMB_FX_* already include S_BANK; fx_spawn and the 8x8 draw path
// write that prop byte straight into shadow OAM.
#define SPR_BOMB_WAVE          188
#define SPR_BOMB_WAVE_H        189
#define SPR_BOMB_WAVE_CORNER   190
#define SPR_BOMB_FRAG          191
// Roulette capsule FX and four replacement faces. Bank 1 only, in the
// gap after bomb-wave 188-191 and before WILL_MAXFX 200-203.
#define SPR_ROULETTE_FRAME       192
#define SPR_ROULETTE_SMEAR       193
#define SPR_ROULETTE_SPARK_A     194
#define SPR_ROULETTE_SPARK_B     195
#define SPR_ROULETTE_FACE_FORM   196
#define SPR_ROULETTE_FACE_HALO   197
#define SPR_ROULETTE_FACE_REACH  198
#define SPR_ROULETTE_FACE_WING   199
#define SPR_ROULETTE_PROP        0x0D // coin gold (pal 5) | VRAM bank 1
#define SPR_BOMB_FX_PROP       12  // heart red  | VRAM bank 1
#define SPR_BOMB_FX_GOLD       13  // coin gold  | VRAM bank 1 (max Will)
#define SPR_MORNINGSTAR_PROP 13  // coin gold | VRAM bank 1
#define SPR_BOMB_BAG_PROP    12  // heart red  | VRAM bank 1
#define SPR_BOMB_BAG_FLASH   13  // coin gold  | VRAM bank 1 (fuse warning)
#define SPR_ITEM_ASCEND      150
#define SPR_ITEM_RIFT_SIGIL  151
#define SPR_ITEM_RIFT_BOMB   152
#define SPR_ITEM_ECHO_CHIME  153
#define SPR_ITEM_MIRROR_SHARD 154
#define SPR_ITEM_BLAST_SEED   155 // radial impact-splash relic
#define SPR_ITEM_RIFT_LENS    156 // every-third-shot heavy beam relic
#define SPR_WAYGEAR_GLOVE     204 // permanent traversal loadout
#define SPR_WAYGEAR_RAFT      205
#define SPR_WAYGEAR_HOOK      206
#define SPR_WAYGEAR_WORLDGLASS 207 // Waking/Hollow Riftwild world verb
// Weapon-orb glyphs (#507) live in OBJ VRAM bank 1, so draw them with the
// palette's bank bit (0x08). 204..207: Claw Sword, Tail Spike, Featherbarb,
// BubbleBolt. 252..254: Stinger, Rift Flail, Astral Spear. 204..207 are
// shared: a Basilisk's walk pose (bank-1 192..207, uploaded post-spawn, so
// an idle fixture census misses it) overwrites them while one lives, and
// tiles_reload_item_fx_bank1 restores them, the bomb blast and the roulette
// capsule once the room's last Basilisk is gone (#1003). The bank-0 tiles
// at the same numbers are waygear and the Reaper's scythe.
#define SPR_WEAPON_GLYPH_A   204
#define SPR_WEAPON_GLYPH_B   252
#define SPR_WEAPON_GLYPH_BANK 0x08
// Peaceful residents are full champion-scale 16x16 metasprites. These high
// OBJ slots are town/dungeon-shop fixtures. Dungeon combat lends 208..223 to
// the 16x16 specialists (SPR_ENEMY_BANE_BRUTE etc. above), so the turn-court
// wayfarer, which draws 208..211, keeps that window free of Hex Walkers and
// Bane Brutes and re-uploads its art (new_monsters_post_spawn).
#define SPR_TOWN_RESIDENT_BIG 208 // 208..211: elder / ordinary wayfarer
#define SPR_TOWN_MERCHANT_BIG 212 // 212..215: broad hat, pack, coin satchel
#define SPR_TOWN_ARTISAN_BIG  216 // 216..219: smith / gate and bell keepers
#define SPR_TOWN_SAGE_BIG     220 // 220..223: apothecary / chart / lore
#define SPR_TOWN_BIG_END      224
// The 16x16 Road Echo, a helper hero (render/hero_helper.c), follows through
// combat and peaceful fields. It steps in place: its lower tiles are swapped.
// Upper OBJ slots are safe: text screens hide sprites before loading fonts.
#define SPR_COMPANION_WALK_A  224 // 224..227
// 16x16 pickups (the residents and the Road Echo) end here: the clones icon
// after them is one 8x8 tile, and a roulette showing it drew 228..231 as a
// garbled hero (#2080). entity_draw_run.c's pickup path compares the same
// range in assembly.
#define SPR_BIG_ACTOR_END     228
#define SPR_HERO_CLONES_ICON  228 // 8x8, the hero in play; 229..231 are free
// High OBJ range used only while the room renderer is active. Text screens
// hide OAM before replacing this VRAM, and room_enter restores it afterward.
// Convergence needs only a two-tile lower-half strip per class: the opposite
// stride mirrors/swaps that strip while the powered upper body stays stable.
#define SPR_CLASS_ASCENDED_STEP_BASE 232 // 5 classes x 2 tiles: 232..241
#define SPR_MEDIUM_FACET_RAM_H       242 // horizontal E-facing pose: 242..245
#define SPR_MEDIUM_FACET_RAM_V       246 // vertical S-facing pose: 246..249
#define SPR_MEDIUM_STAGE_REAPER      250 // narrow 16x16 Reaper: 250..253
#define SPR_FX_MORTAL_SCYTHE         254 // Reaper's warned nonlethal strike
#define SPR_FX_BEAM_HEAD      158 // two-sprite fat beam head
#define SPR_FX_BEAM_TAIL      159 // trailing beam body
#define SPR_FX_ARROW          157 // Frost wall-launcher bolt
#define SPR_CLASS_WALK_B_BASE 160 // opposite stride beat: 160..179
#define SPR_CLASS_HURT_BASE   180 // five actual-damage recoil poses: 180..199
#define SPR_BOSS_BIG       40    // 16 tiles: 40..55 (32x32 final boss)
#define SPR_SERPENT_BODY_A (SPR_BOSS_BIG + 12) // stage-2 atlas tail frames
#define SPR_SERPENT_BODY_B (SPR_BOSS_BIG + 13)
// Ember's stage-3 atlas deliberately multiplexes the same sixteen slots:
// four 16x8 Kilnback poses in the top half and one 32x16 Cinder Rex below.
// Stage-local loading means these never coexist with the Serpent meanings.
// 16x16 Kilnback poses are atlas quadrants (tiles t, t+1, t+4, t+5).
// Cinder Rex is 48x32 in VRAM bank-1 OBJ 64..111 (game/cinder_big.h).
#define SPR_KILNBACK_WALK_A (SPR_BOSS_BIG + 0)
#define SPR_KILNBACK_WALK_B (SPR_BOSS_BIG + 2)
#define SPR_KILNBACK_VENT   (SPR_BOSS_BIG + 8)
#define SPR_KILNBACK_HUSK   (SPR_BOSS_BIG + 10)
// Bruiser tier: heavy enemies rendered player-sized (16x16 = 4 tiles each)
#define SPR_BRUISER_ORC     56   // 56..59
#define SPR_BRUISER_BOMBER  60   // 60..63
#define SPR_BRUISER_WARLOCK 64   // 64..67
#define SPR_MEDIUM_CINDER_MAW SPR_BRUISER_WARLOCK // Ember-only 10x15 silhouette
// Legacy aliases (kept for back-compat with existing code):
#define SPR_PLAYER         SPR_CLASS_BASE
#define SPR_ENEMY          SPR_ENEMY_CRAWLER

// Tile blobs
extern const u8 bg_tile_void[16];
extern const u8 sprite_tile_heart[16];
extern const u8 sprite_tile_coin[16];

extern const u8 hud_tiles[][16];
#define HUD_TILE_COUNT 15

void tiles_load_pickup_sprites(void) BANKED;
void tiles_load_item_sprites(void) BANKED;
void tiles_copy_gift_icon(u8 id, u8 *dst) BANKED;
void tiles_load_roulette_fx(void) BANKED;
void tiles_reload_item_fx_bank1(void) BANKED;
void tiles_load_town_big_sprites(void) BANKED;
extern u8 actor_window_stale;
void tiles_load_town_resident_big_sprite(void) BANKED;
void tiles_load_companion_sprite(void) BANKED;
void tiles_load_town_waykeeper_sprite(void) BANKED;
void tiles_load_town_bellkeeper_sprite(void) BANKED;
void tiles_load_town_lorekeeper_sprite(void) BANKED;
void tiles_load_town_lore_callout_sprite(void) BANKED;
void tiles_load_hud(void) BANKED;

// Phase 12 metasprite loaders
void tiles_load_all_class_sprites(void) BANKED;   // loads 5 classes × 4 tiles = 20 OBJ tiles
void tiles_load_ascended_sprites(void) BANKED;    // transform atlas -> fixed OBJ slots
void tiles_load_ascended_motion_sprites(void) BANKED; // transformed lower-half stride
void tiles_load_motion_sprites(void) BANKED;      // bank-4 walk-B + damage-recoil atlas
void tiles_load_all_enemy_sprites(void) BANKED;   // 4 enemy tiles
void tiles_load_high_enemy_sprites(void) BANKED;  // Facet Ram + Reaper + scythe
void tiles_load_dread_bell_sprite(void) BANKED;   // combat-only reuse of callout slot
void tiles_load_rift_warden_sprite(void) BANKED;  // combat-only reuse of sale-tag slot
void tiles_load_prism_skitter_sprite(void) BANKED; // combat-only reuse of elder slot
void tiles_load_rift_cantor_sprite(void) BANKED; // combat-only reuse of merchant slot
void tiles_load_dusk_midge_sprite(void) BANKED;    // combat-only reuse of apothecary slot
void tiles_load_cinder_kite_sprite(void) BANKED;   // Ember-only reuse of apothecary slot
void tiles_load_kite_tool(u8 slot) BANKED;         // Kite Kennel: bank-1 OBJ copy (#995)
void tiles_load_bog_toad_sprite(void) BANKED;      // Toxic Mire reuse of apothecary slot
void tiles_load_bramble_sprite(void) BANKED;       // Shadow Keep reuse of that slot
void tiles_load_frost_lancer_sprite(void) BANKED;  // Frost Vault reuse of that slot
void tiles_load_vine_coil_sprite(void) BANKED;     // Verdant Hollow reuse of that slot
void tiles_load_shard_crab_sprite(void) BANKED;    // Crystal Caverns reuse of that slot
void tiles_load_void_halo_sprite(void) BANKED;     // Void Sanctum reuse of that slot
void tiles_load_bubble_sprite(void) BANKED;       // Shadow Keep / Void reuse of slot 78
void tiles_load_sunwheel_sprite(void) BANKED;      // Golden Temple reuse of that slot
void tiles_load_merchant_callout_sprite(void) BANKED;
void tiles_load_spear_sprite(void) BANKED;
// Reload the shared physical-attack slot for the equipped generated item
// index, and the defensive slot for the active champion's shield identity.
void tiles_load_weapon_sprite(u8 weapon_index) BANKED;
void tiles_load_shield_sprite(u8 class_id) BANKED;
void tiles_load_miniboss(u8 stage) BANKED;
void miniboss_pose_load(u8 pose_key) BANKED;  // variant * 3 + pose into SPR_BOSS        // stage's distinct 16x16 mini-boss into SPR_BOSS
void tiles_load_boss_big(u8 stage) BANKED;        // load stage's 32x32 boss (16 tiles at SPR_BOSS_BIG)
void crystal_pose_b_load(void) BANKED;
void golem_pose_b_load(void) BANKED;
void void_pose_b_load(void) BANKED;
void serpent_jaw_load(void) BANKED;
void tiles_load_return_reaper(void) BANKED;
void tiles_load_fx_sprites(void) BANKED;          // bullet (2 frames), muzzle, impact
void tiles_load_dungeon_bg(void) BANKED;          // dungeon tileset (replaces flat placeholders)
void tiles_load_arena_floor(void) BANKED;         // calm Colossus plane + sparse inlays
void tiles_load_stage_scenery(u8 stage) BANKED;   // stage-local pillar/crystal/debris silhouettes
void tiles_load_stage_look(u8 stage) BANKED;       // per-stage floor/wall/door/pot/block art (bank 44)
void tiles_load_stage_floor(void) BANKED;         // restore this stage's floors after a boss arena
void tiles_load_cinder_maw_medium_sprite(void) BANKED;
void tiles_load_map_bg(void) BANKED;              // dungeon set + Compass glyphs
void tiles_load_colossus_bg(u8 stage) BANKED;     // nine shared BG tiles, not a mural
void tiles_prepare_colossal_edges(void) BANKED; // safe 0..3px camera overscan
void tiles_prepare_crystal_wide_arena(void) BANKED; // BG cols 20..28 for 224px arena
void tiles_prepare_wide_field(void) BANKED; // generated BG cols/rows through 31x31
// Stream one logical destination line into a rotated physical BG map. These
// are used by wide-to-wide continuous seams; logical index 31 is the
// deterministic wall/tree overscan line.
void tiles_stream_wide_column(u8 logical_x, u8 physical_x) BANKED;
void tiles_stream_wide_row(u8 logical_y, u8 physical_y) BANKED;
void tiles_open_crystal_far_exit(void) BANKED;
void tiles_load_boss_cue_bg(void) BANKED;         // sanctuary skull/barred threshold
void tiles_draw_boss_cue(u8 entered_from) BANKED; // project its 16x16 edge seal
void tiles_load_area_labels(void) BANKED;          // RIFTWILD + village quarter landmarks
void tiles_load_hud_b_icon(u8 item_id) BANKED;     // window tiles for the equipped-B box
void tiles_draw_area_label(u8 kind) BANKED;        // 1 Riftwild, 2 Village, 3 Market, 4 Forge; the village streets draw their own (town_layout.c)
#endif
