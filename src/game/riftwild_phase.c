#pragma bank 14

#include <gb/gb.h>
#include "render/lcd_veil.h"
#include "game/riftwild_setpiece.h"
#include <gb/cgb.h>

#include "audio/audio.h"
#include "audio/music.h"
#include "audio/sfx.h"
#include "core/types.h"
#include "game/dungeon_director.h"
#include "game/entity.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/procgen.h"
#include "game/procgen_spawn.h"
#include "game/projectile.h"
#include "game/hero_dir.h"
#include "game/riftwild_phase.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/sram.h"
#include "game/status.h"
#include "game/waygear.h"
#include "render/hud.h"
#include "render/palette.h"
#include "render/tiles.h"
#include "content.h"

static const u16 waking_palettes[5][4] = {
    { BGR555(2,5,2), BGR555(6,15,6), BGR555(12,23,9), BGR555(22,29,16) },
    { BGR555(1,4,2), BGR555(4,10,4), BGR555(8,18,7), BGR555(18,25,11) },
    { BGR555(1,5,6), BGR555(4,14,18), BGR555(10,24,29), BGR555(27,31,31) },
    { BGR555(4,2,1), BGR555(11,6,2), BGR555(21,13,5), BGR555(31,24,12) },
    { BGR555(4,2,0), BGR555(14,7,1), BGR555(27,16,3), BGR555(31,29,14) },
};

// Hollow is absence, not a blue night filter: bruised soil, bone-white
// growth, poisonous magenta crystal and cold void-cyan landmarks make the
// counterpart readable even on a non-backlit original display.
static const u16 hollow_palettes[5][4] = {
    { BGR555(1,1,3), BGR555(5,4,9), BGR555(13,8,17), BGR555(23,18,25) },
    { BGR555(0,1,2), BGR555(3,3,6), BGR555(9,8,12), BGR555(21,20,19) },
    { BGR555(2,0,4), BGR555(10,2,14), BGR555(23,7,25), BGR555(31,23,31) },
    { BGR555(0,3,4), BGR555(1,11,14), BGR555(5,23,25), BGR555(22,31,31) },
    { BGR555(4,0,1), BGR555(13,1,4), BGR555(28,5,9), BGR555(31,22,19) },
};

// Riftwild ground slot per climate row (riftwild_terrain.c climate_floor):
// frost = CRYSTAL, mire/meadow = FLOOR, sunscar = DOOR. Every outdoor slot
// shares that ground's colour 0, so a stump, pond rim, flower or shard sits
// on the same earth as the field instead of inside a dark 8px box (tiles
// audit 2026-11-17). Towns keep the authored per-slot backgrounds.
static const u8 zone_ground_slot[6] = { 2, 0, 0, 0, 0, 3 };

static void load_palette_set(const u16 palettes[5][4], u8 dim) {
    u8 slot, color;
    u16 tmp[4];
    u16 ground = palettes[0][0];
    if (run_state.world_mode) {
        u8 zone = (u8)(run_state.world_screen / 6);
        ground = palettes[zone < 6 ? zone_ground_slot[zone] : 0][0];
    }
    for (slot = 0; slot < 5; ++slot) {
        for (color = 0; color < 4; ++color) {
            u16 c = palettes[slot][color];
            if (!color && run_state.world_mode) c = ground;
            tmp[color] = dim ? (u16)((c >> 1) & 0x3DEF) : c;
        }
        palette_bg_load(slot, tmp);
    }
}

void riftwild_load_world_palettes(u8 dim) BANKED {
    // Duskwild (#1535) wears the Hollow's colours; the village keeps its
    // authored per-slot backgrounds (load_palette_set's town path).
    load_palette_set((run_state.world_mode && RUN_RIFTWILD_IS_HOLLOW())
            || RUN_TOWN_DUSKWILD()
        ? hollow_palettes : waking_palettes, dim);
}

static void load_shear_palette(u8 phase) {
    static const u16 shear[4][4] = {
        { BGR555(1,2,4), BGR555(3,12,17), BGR555(11,28,29), BGR555(29,31,31) },
        { BGR555(3,0,5), BGR555(12,2,18), BGR555(27,7,29), BGR555(31,25,31) },
        { BGR555(5,1,2), BGR555(18,4,10), BGR555(31,11,19), BGR555(31,30,25) },
        { BGR555(2,2,2), BGR555(10,10,15), BGR555(25,25,29), BGR555(31,31,31) },
    };
    u8 slot;
    phase &= 3;
    for (slot = 0; slot < 5; ++slot) palette_bg_load(slot, shear[phase]);
}

static void draw_shift_hero(i8 echo) {
    u8 i;
    u16 pose = hero_pose(room_player_pose_base);
    u8 base = HERO_POSE_TILE(pose);
    // Mirror west like place_player_sprite (every side view is real
    // right-facing art, the Convergence ones included since #567).
    u8 flip = HERO_POSE_FLIP(pose);
    u8 prop = flip ? (u8)(0x01 | S_FLIPX) : 0x01;
    u8 sx = (u8)((i16)player.x - room_camera_x + 8);
    u8 sy = (u8)((i16)player.y - room_camera_y + 16);
    for (i = 0; i < 4; ++i) {
        u8 dx = (i & 1) ? 8 : 0;
        u8 dy = (i & 2) ? 8 : 0;
        set_sprite_tile(i, (u8)(base + (i ^ flip)));
        set_sprite_prop(i, prop);
        move_sprite(i, (u8)(sx + dx), (u8)(sy + dy));
        set_sprite_tile((u8)(36 + i), (u8)(base + (i ^ flip)));
        set_sprite_prop((u8)(36 + i), flip ? (u8)(0x06 | S_FLIPX) : 0x06);
        move_sprite((u8)(36 + i), (u8)(sx + dx + echo),
            (u8)(sy + dy - echo));
    }
}

static void hide_shift_echo(void) {
    u8 i;
    for (i = 36; i < 40; ++i) move_sprite(i, 0, 0);
}

static void animate_shear(u8 opening, u8 base_x, u8 base_y) {
    u8 frame;
    for (frame = 0; frame < 28; ++frame) {
        u8 p = opening ? frame : (u8)(27 - frame);
        u8 tooth = (u8)(p & 7);
        i8 wave = (i8)(tooth < 4 ? tooth : (u8)(7 - tooth));
        i8 direction = (p & 8) ? -1 : 1;
        i8 reach = (i8)(1 + (p >> 3));
        wait_vbl_done();
        audio_tick();
        load_shear_palette((u8)((p >> 1) + (p >> 3)));
        SCX_REG = (u8)(base_x + direction * wave * reach);
        SCY_REG = (u8)(base_y + ((p & 4) ? reach : -reach));
        draw_shift_hero((i8)(direction * (2 + reach)));
    }
}

static void restore_nearest_position(i16 old_x, i16 old_y) {
    i8 radius, dx, dy;
    if (room_player_position_clear(old_x, old_y)) {
        player.x = old_x; player.y = old_y; return;
    }
    for (radius = 1; radius <= 8; ++radius) {
        for (dy = -radius; dy <= radius; ++dy) {
            for (dx = -radius; dx <= radius; ++dx) {
                i8 ax = dx < 0 ? -dx : dx;
                i8 ay = dy < 0 ? -dy : dy;
                i16 x, y;
                if ((i8)(ax + ay) != radius) continue;
                x = old_x + (i16)dx * 8;
                y = old_y + (i16)dy * 8;
                if (room_player_position_in_bounds(x, y)
                    && room_player_position_clear(x, y)) {
                    player.x = x; player.y = y; return;
                }
            }
        }
    }
    // Both realities retain the central path cross by construction.
    player.x = 72; player.y = 60;
}

u8 riftwild_shift_execute(u8 keys, u8 pressed) BANKED {
    i16 old_x, old_y;
    u8 camera_x, camera_y, scroll_x, scroll_y;
    u8 town = RUN_ROOM_IS_TOWN(run_state.room_counter);
    // Dens are caves under one reality; the Worldglass sleeps inside. A
    // village has a counterpart too (Duskwild, #1535), told to no one.
    if ((!run_state.world_mode && !town) || RUN_IN_RIFT_DEN()
        || !(player.waygear_owned & WAYGEAR_BIT(WAYGEAR_WORLDGLASS))
        || !((keys & J_SELECT) && (keys & J_B))
        || !(pressed & (J_SELECT | J_B))) return 0;

    old_x = player.x; old_y = player.y;
    camera_x = room_camera_x; camera_y = room_camera_y;
    scroll_x = (u8)((room_bg_origin_x << 3) + camera_x);
    scroll_y = (u8)((room_bg_origin_y << 3) + camera_y);
    HIDE_WIN;
    sfx_play_reward(SFX_REWARD_MAGIC);
    animate_shear(1, scroll_x, scroll_y);

    lcd_veil_up();   // black LCD-on rebuild, not white (#1029)
    if (town) run_state.village_dusk ^= VILLAGE_DUSK_ACTIVE;
    else run_state.riftwild_shadow ^= RIFT_SHADOW_HOLLOW_BIT;
    // Keep same cell/direction, but rebuild every terrain, encounter, and
    // reward fixture from the counterpart's deterministic contract.
    procgen_generate_current_room();
    room_apply_world_arena();
    restore_nearest_position(old_x, old_y);
    room_camera_x = camera_x;
    room_camera_y = camera_y;
    dungeon_director_activate();
    procgen_repair_enemy_spawns();
    room_draw_tilemap();
    riftwild_load_world_palettes(0);
    hud_redraw_all();
    entity_draw_all();
    status_player_refresh_visual();
    if (town) {
        if (RUN_TOWN_DUSKWILD()) music_play_hollow_riftwild();
        else music_play_village();
    } else if (RUN_RIFTWILD_IS_HOLLOW()) music_play_hollow_riftwild();
    else music_play_riftwild();
    SHOW_BKG;
    lcd_veil_down_sprites();

    animate_shear(0, scroll_x, scroll_y);
    // The closing shear ends on its own palette. Without this the whole
    // field stayed in that one cyan ramp until something else reloaded the
    // room's colours, such as a max-Will wash ending (#304).
    riftwild_load_world_palettes(0);
    hide_shift_echo();
    SCX_REG = scroll_x;
    SCY_REG = scroll_y;
    SHOW_WIN;
    player.iframes = 90;
    sram_save_run();
    return 1;
}

static u8 hollow_step(void) {
    u8 cleared = run_state.bosses_beaten;
    if (cleared) cleared--;
    while (cleared >= DUNGEONS_PER_REGION)
        cleared = (u8)(cleared - DUNGEONS_PER_REGION);
    return cleared;
}

void riftwild_prepare_hollow_field(void) BANKED {
    static const u8 screen[3] = { 5, 22, 35 };
    static const u8 item[3] = {
        ITEM_ID_BLAST_SEED, ITEM_ID_RIFT_LENS, ITEM_ID_MIRROR_SHARD
    };
    static const u8 bit[3] = {
        RIFT_SHADOW_RELIC_1_BIT,
        RIFT_SHADOW_RELIC_2_BIT,
        RIFT_SHADOW_RELIC_3_BIT,
    };
    u8 step;
    u8 idx;
    // Set-piece caches share this post-entity_init_room() hook.
    riftwild_setpiece_spawn();
    if (!run_state.world_mode || !RUN_RIFTWILD_IS_HOLLOW()) return;
    step = hollow_step();
    if (run_state.world_screen != screen[step]
        || (run_state.riftwild_shadow & bit[step])) return;
    idx = pickup_spawn(PICKUP_HOLLOW_RELIC, FIX8(208), FIX8(200));
    if (idx == 0xFF) return;
    entities[idx].ai_data[1] = item[step];
    entities[idx].ai_data[2] = bit[step];
    entities[idx].sprite_tile = item[step] == ITEM_ID_BLAST_SEED
        ? SPR_ITEM_BLAST_SEED : item[step] == ITEM_ID_RIFT_LENS
        ? SPR_ITEM_RIFT_LENS : SPR_ITEM_MIRROR_SHARD;
    entities[idx].palette = 0x06;
    entities[idx].hitbox = 0x88;
    entities[idx].state_timer = 0;
}

void riftwild_harden_enemy(u8 idx, u8 spawn_ordinal) BANKED {
    u8 bonus;
    if (!run_state.world_mode || !RUN_RIFTWILD_IS_HOLLOW()
        || idx == 0xFF) return;
    // +50% HP and +1 contact makes the counterpart meaningfully later-game
    // without accelerating its readable slow-projectile vocabulary.
    bonus = (u8)((entities[idx].hp + 1) >> 1);
    entities[idx].hp = entities[idx].hp > (u8)(255 - bonus) ? 255
        : (u8)(entities[idx].hp + bonus);
    entities[idx].damage++;
    if (spawn_ordinal & 1) entities[idx].palette = 0x06;
}

// claim_bit 0 is Duskwild's relic (#1535), claimed in village_dusk so the
// Riftwild's regional relic bits stay untouched.
u8 riftwild_claim_hollow_relic(u8 item_id, u8 claim_bit) BANKED {
    u8 i;
    u8 free = 0xFF;
    u8 *claims = claim_bit ? &run_state.riftwild_shadow
        : &run_state.village_dusk;
    if (!claim_bit) claim_bit = VILLAGE_DUSK_RELIC;
    if (*claims & claim_bit) return 0;
    for (i = 0; i < INVENTORY_SLOTS; ++i) {
        if (player.inventory[i] == item_id
            && item_id != ITEM_ID_MIRROR_SHARD) {
            *claims |= claim_bit;
            return 1;
        }
        if (free == 0xFF && player.inventory[i] == 0xFF) free = i;
    }
    if (free == 0xFF) return 0;
    player.inventory[free] = item_id;
    *claims |= claim_bit;
    projectile_sync_player_relics();
    room_refresh_player_appearance(1);
    return 1;
}

void room_player_nudge_to_clear(void) BANKED {
    i16 old_x = player.x, old_y = player.y;
    i16 base_x, base_y;
    i8 radius, dx, dy;
    if (room_player_position_clear(old_x, old_y)) return;
    // Snap the search to the 8px grid. A pose such as y=60 (60%8==4) has a
    // 16px body that straddles three tile rows; stepping in 8px from there
    // never tests a 2-row trail at y=64.
    base_x = (i16)((old_x + 4) & (i16)~7);
    base_y = (i16)((old_y + 4) & (i16)~7);
    if (room_player_position_clear(base_x, base_y)) {
        player.x = (ppos_t)base_x;
        player.y = (ppos_t)base_y;
        return;
    }
    for (radius = 1; radius <= 12; ++radius) {
        for (dy = (i8)-radius; dy <= radius; ++dy) {
            for (dx = (i8)-radius; dx <= radius; ++dx) {
                i8 ax = dx < 0 ? (i8)-dx : dx;
                i8 ay = dy < 0 ? (i8)-dy : dy;
                i16 x, y;
                if ((i8)(ax + ay) != radius) continue;
                x = base_x + (i16)dx * 8;
                y = base_y + (i16)dy * 8;
                if (room_player_position_in_bounds(x, y)
                    && room_player_position_clear(x, y)) {
                    player.x = (ppos_t)x;
                    player.y = (ppos_t)y;
                    return;
                }
            }
        }
    }
    if (room_player_position_clear(72, 60)) {
        player.x = 72;
        player.y = 60;
        return;
    }
    if (room_player_position_clear(72, 64)) {
        player.x = 72;
        player.y = 64;
    }
}
