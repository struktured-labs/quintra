#pragma bank 10

#include <gb/gb.h>

#include "core/types.h"
#include "game/procgen.h"
#include "game/enemy_ai.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/boss_rush.h"
#include "game/briar_crown.h"
#include "game/mire_roots.h"
#include "game/unnamer_sky.h"
#include "render/hud.h"
#include "render/tiles.h"
#include "content.h"

void serpent_tail_reset(u8 head_x, u8 head_y) BANKED {
    u8 i;
    serpent_tail_x[0] = head_x;
    serpent_tail_y[0] = head_y;
    // Seed a short connected neck behind the head. The trail replaces these
    // points naturally as soon as the Serpent begins hunting its first mote.
    for (i = 1; i < SERPENT_TAIL_POINTS; ++i) {
        serpent_tail_x[i] = (head_x > (u8)(i * 8))
            ? (u8)(head_x - i * 8) : 4;
        serpent_tail_y[i] = head_y;
    }
    serpent_tail_count = SERPENT_TAIL_POINTS;
    serpent_tail_visible = 2;
    serpent_tail_active = 1;
    serpent_body_reset();
    serpent_head_index = 0xFF;
    // Procgen creates the giant before applying its wide-arena fixture. Bind
    // the dedicated renderer here, after the fixture reset, so the generic
    // 4x4 Colossus path can never reclaim the Serpent head.
    for (i = 0; i < MAX_ENTITIES; ++i) {
        if ((entities[i].flags & EF_ACTIVE)
            && entities[i].type == ENT_ENEMY
            && entities[i].ai_data[0] == ENEMY_STONE_SENTINEL
            && (entities[i].ai_data[3] & 1)
            && entities[i].ai_data[2] == 1) {
            serpent_head_index = i;
            // enemy_spawn gives ordinary enemies a random heading in state.
            // For the Serpent that byte is a strict feed/AOE/contract phase;
            // random 1 or 2 would skip Snake play entirely on room entry.
            entities[i].state = 0;
            entities[i].state_timer = 0;
            entities[i].ai_data[4] = 0;
            entities[i].vx = entities[i].vy = 0;
            break;
        }
    }
}

u8 room_apply_world_arena(void) BANKED {
    u8 stage;
    u8 generated_wide = ((run_state.world_mode && !RUN_IN_RIFT_DEN())
        || procgen_current_room_is_large) ? 1 : 0;
    if (serpent_tail_active) {
        u8 oam;
        for (oam = 4; oam < 32; ++oam) move_sprite(oam, 0, 0);
    }
    if (cinder_pack_active) cinder_pack_retire();
    mire_roots_forget();    // #1499: the cells are boss_overlay bytes
    sky_room = SKY_OFF;     // #1910: The Unnamer's floor ends with its room
    serpent_tail_active = 0;
    serpent_head_index = 0xFF;
    // Generation always returns to the one-screen contract first. The pack
    // resume path skips this function, preserving a live scrolling camera.
    room_world_width = generated_wide ? ROOM_WIDE_W_PX : ROOM_VIEW_W_PX;
    room_world_height = generated_wide ? ROOM_WIDE_H_PX : ROOM_VIEW_H_PX;
    // Entering a field from its eastern/northern neighbour must reveal the
    // arrival immediately rather than parking the hero beyond the viewport.
    room_camera_x = (generated_wide && run_state.entered_from == DIR_W)
        ? (ROOM_WIDE_W_PX - ROOM_VIEW_W_PX) : 0;
    room_camera_y = (generated_wide && run_state.entered_from == DIR_N)
        ? (ROOM_WIDE_H_PX - ROOM_VIEW_H_PX) : 0;
    if (generated_wide || !procgen_current_room_is_boss) return 0xFF;

    stage = run_state.bosses_beaten;
    if (stage >= N_STAGES) stage = (u8)(stage % N_STAGES);
    // Penta Dragon's stage bosses are not only large pictures: their fights
    // occupy fields wider than the handheld viewport. Give every Colossus
    // that same arena language. The far-east chamber stays within the 32x32
    // hardware map, so this adds a genuine camera traverse without the
    // transition and ring-buffer complexity of a second dungeon district.
    room_world_width = ROOM_COLOSSUS_W_PX;
    room_camera_x = (run_state.entered_from == DIR_W)
        ? (ROOM_COLOSSUS_W_PX - ROOM_VIEW_W_PX) : 0;
    // Leaving a sanctuary west means entering the arena through its eastern
    // threshold. Procgen positions compact rooms at x=136; move that arrival
    // to the real far edge so the fight opens with a readable approach rather
    // than materialising near its centre.
    if (run_state.entered_from == DIR_W)
        player.x = (ppos_t)(ROOM_COLOSSUS_W_PX - 24);
    // A Boss Rush arena opens from the rush pages, not a doorway, so
    // entered_from stays DIR_NONE and procgen's centre arrival (72, 60) put
    // the hero inside the Colossus, which spawns on that same centre cell.
    // Arrive south of it, facing it, where fight 10 (hexa_sanctum_enter)
    // already puts the hero: clear of the giant and above the title band.
    if (rush_active) {
        player.x = 72;
        player.y = 96;
        player.facing = FACE_N;
    }
    // Column 19 was the compact room border. It is now the walkable seam into
    // the far chamber for every stage, not just Crystal's tutorial arena.
    {
        u8 y;
        for (y = 1; y < ROOM_H - 1; ++y)
            room_tilemap[y][ROOM_W - 1] = BGT_FLOOR;
    }
    if (stage == 0 || stage >= 3) return stage;
    if (stage == 1) {
        // The moving body follows this head; there is no static projection.
        serpent_tail_reset(76, 60);
        briar_reset();                  // #1467
    } else if (stage == 2) {
        // The old 112x64 background furnace plus generic moving core made
        // Ember read as Crystal with a sprite swap. Five real Kilnback bodies
        // now own this otherwise-open wide arena and later become Cinder Rex.
        cinder_pack_reset();
    }
    return stage;
}

// The compact 20x17 plane is the collision hot path. Keep that direct lookup
// always mapped, but move the less common streamed-extension address grammar
// into this file's roomy fixed bank. This recovers scarce bank-zero release
// headroom without charging ordinary dungeon movement a far call.
static u8 room_tile_at_wide(u8 tx, u8 ty) BANKED {
    if (ty >= ROOM_H) {
        if (room_world_height <= ROOM_VIEW_H_PX
            || tx >= ROOM_WIDE_W_TILES || ty >= ROOM_WIDE_H_TILES)
            return BGT_WALL;
        return (u8)(room_world_bottom[ty - ROOM_H][tx] & 0x7F);
    }
    if (room_world_width <= ROOM_VIEW_W_PX
        || tx >= ROOM_WIDE_W_TILES) return BGT_WALL;
    if (room_world_height > ROOM_VIEW_H_PX)
        return (u8)(room_world_extension[ty][tx - ROOM_W] & 0x7F);
    // The far east threshold replaces the obsolete viewport seam after
    // Crystal falls. Before then it remains a real arena wall. A Boss Rush
    // keeps its arena sealed (rush_on_boss_down never paints the door): the
    // open threshold let the hero walk through a painted wall into the
    // Riftwild during the post-kill beat.
    if (tx == ROOM_CRYSTAL_W_TILES - 1) {
        if ((ty == 8 || ty == 9) && run_state_was_cleared_boss() && !rush_active)
            return BGT_DOOR;
        return BGT_WALL;
    }
    if (ty == 0 || ty == ROOM_H - 1) return BGT_WALL;
    // Extension projection tiles are visual, walkable spirit-space.
    return BGT_FLOOR;
}

// #1075: SM83, the same answers as the C it replaces (kept in this
// comment): ~21 probes a pass in the stage-4 arena, where SDCC spilled both
// arguments to the stack (~550 clocks a probe).
//
//   if (px < 0 || py < 0) return BGT_WALL;
//   tx = (u8)(px >> 3); ty = (u8)(py >> 3);
//   if (ty >= ROOM_H || tx >= ROOM_W) {
//       // a Colossus arena's columns 20..26 are open floor away from its
//       // top and bottom walls (room_tile_at_wide's no-strip case)
//       if ((u8)(ty - 1) < ROOM_H - 2 && tx < ROOM_COLOSSUS_W_TILES - 1
//               && room_world_height <= ROOM_VIEW_H_PX
//               && room_world_width > ROOM_VIEW_W_PX)
//           return BGT_FLOOR;
//       return room_tile_at_wide(tx, ty);
//   }
//   // bit 7 is generator-only reachability scratch
//   return (u8)(room_tilemap[ty][tx] & 0x7F);
//
// sdcccall(1): px in DE, py in BC, the tile in A.
typedef char room_tile_at_px_layout[(ROOM_W == 20 && ROOM_H == 17
    && ROOM_COLOSSUS_W_TILES == 28 && ROOM_VIEW_H_PX == 136
    && ROOM_VIEW_W_PX == 160 && BGT_WALL == 2 && BGT_FLOOR == 1) ? 1 : -1];

u8 room_tile_at_px(i16 px, i16 py) NONBANKED __naked {
    (void)px; (void)py;
    __asm
        bit 7, d
        jr  nz, 41090$          ; px < 0
        bit 7, b
        jr  nz, 41090$          ; py < 0
        ld  a, e                ; tx = (u8)(px >> 3)
        srl a
        srl a
        srl a
        ld  e, a
        ld  a, d
        swap a
        add a, a
        and a, #0xE0
        or  a, e
        ld  e, a                ; e = tx
        ld  a, c                ; ty = (u8)(py >> 3)
        srl a
        srl a
        srl a
        ld  c, a
        ld  a, b
        swap a
        add a, a
        and a, #0xE0
        or  a, c
        ld  d, a                ; d = ty
        cp  a, #17
        jr  nc, 41010$
        ld  a, e
        cp  a, #20
        jr  nc, 41010$
        ld  a, d                ; hl = room_tilemap + ty * 20 + tx
        add a, a
        add a, a
        ld  l, a
        ld  h, #0
        ld  b, h
        ld  c, l
        add hl, hl
        add hl, hl
        add hl, bc
        ld  c, e
        add hl, bc
        ld  bc, #_room_tilemap
        add hl, bc
        ld  a, (hl)
        res 7, a
        ret
    41010$:                     ; off the 20x17 grid
        ld  a, d
        dec a
        cp  a, #15
        jr  nc, 41020$
        ld  a, e
        cp  a, #27
        jr  nc, 41020$
        ld  a, #136
        ld  hl, #_room_world_height
        cp  a, (hl)
        jr  c, 41020$           ; height > 136
        ld  a, #160
        ld  hl, #_room_world_width
        cp  a, (hl)
        jr  nc, 41020$          ; width <= 160
        ld  a, #1               ; BGT_FLOOR
        ret
    41020$:
        ld  b, d
        ld  c, e
        push bc                 ; room_tile_at_wide(tx, ty)
        ld  e, #b_room_tile_at_wide
        ld  hl, #_room_tile_at_wide
        call ___sdcc_bcall_ehl
        pop hl
        ret
    41090$:
        ld  a, #2               ; BGT_WALL
        ret
    __endasm;
}

u8 room_player_position_in_bounds(i16 x, i16 y) BANKED {
    return (x >= 0 && y >= 0
        && x <= (i16)(room_world_width - 16)
        && y <= (i16)(room_world_height - 16)) ? 1 : 0;
}

// Like room_tile_at_px(), this predicate is used many times per movement
// probe from several gameplay banks. Keep it always mapped so stricter
// six-point collision does not pay a ROM-bank round trip for every sample.
// One range covers the note plates, the pressed switch and a spent source.
typedef char walk_note_run[(BGT_NOTE_FLASH + 1 == BGT_SWITCH_PRESSED
    && BGT_SWITCH_PRESSED + 1 == BGT_SPAWN_DORMANT) ? 1 : -1];

u8 room_tile_walkable(u8 t) NONBANKED {
    // HUD digits 9..18 flow directly into the two floor variants at 19/20;
    // grouping that complete interval saves hot-bank comparisons while
    // retaining merchant price tags as intentional walkable terrain.
    return (t == BGT_FLOOR || t == BGT_DOOR || t == HUD_COIN
         || (t >= HUD_DIGIT_0 && t <= BGT_FLOOR3)
         || t == BGT_RUBBLE || t == BGT_SPIKES
         // A spike wheel's ball and shadow (trap_wheel.c, #1376).
         || (t >= BGT_WHEEL_BALL && t <= BGT_WHEEL_SHADOW)
         || (t >= BGT_SWITCH && t <= BGT_PATH)
         // Note plates, the pressed switch and a dormant spawn source.
         || (t >= BGT_NOTE_0 && t <= BGT_SPAWN_DORMANT)
         || (t >= HEXA_BG_TILE && t < BGT_COLOSSUS_VOID)
         || (t >= BGT_COLOSSUS_VOID && t <= BGT_COLOSSUS_HORN)
         || t == BGT_WILD_FLOWER
         || (t >= BGT_WILD_MUD && t <= BGT_WILD_SNOW));
}
