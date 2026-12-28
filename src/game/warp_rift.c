#pragma bank 70   /* pinned: banks 1-63 are full or nearly so (#1899) */
// The rift in its room (#1926). See warp_rift.h.
#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/exit_confirm.h"
#include "game/index_gear.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/spawn_reach.h"
#include "game/warp_plan.h"
#include "game/warp_rift.h"
#include "render/tiles.h"
#include "game/warp_dial_gen.h"

extern u8 attract_demo;
extern u8 procgen_current_room_is_large;

warp_rift_t warp_rift;

// Each rift works once. Which pair this dungeon is of: warp_plan.c.
static u8 warp_used_bit(void) {
    return run_state.bosses_beaten >= 4 ? WARP_USED_SECOND : WARP_USED_FIRST;
}

static void upload(void) {
    u8 at = (u8)(warp_rift.timer >> 5);
    if (!warp_zone.clockwise_ahead ^ !!(warp_rift.state & WARP_RIFT_BACK)) at = (u8)((8u - at) & 7u);
    VBK_REG = 1;
    set_bkg_data(BGT_DIAL, 4, warp_dial_art[at]);
    VBK_REG = 0;
}

static void upload_y(void) {
    static const u8 y[16] = {
        0x42, 0x42, 0x42, 0x42, 0x24, 0x24, 0x18, 0x18,
        0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x00, 0x00,
    };
    VBK_REG = 1;
    set_bkg_data(BGT_RIFT_Y, 1, y);
    VBK_REG = 0;
}

static void lay(u8 first, u8 step) {
    u8 *p = &room_tilemap[warp_rift.y][(u8)(warp_rift.x - 1u)];
    p[0] = first;
    p[1] = first = (u8)(first + step);
    p[ROOM_W] = first = (u8)(first + step);
    p[ROOM_W + 1] = (u8)(first + step);
}

static u8 bare(u8 t) {
    return t == BGT_FLOOR || t == BGT_FLOOR2 || t == BGT_FLOOR3 || t == BGT_RUBBLE;
}

// Reach is searched from the hero. A wide court always has an open cross through
// the middle of its first 20 by 17 tiles; its inner walls' gaps are too tight for
// the search's headroom, so there it starts from the cross.
static u8 reach_near(i16 *px, i16 *py) {
    ppos_t x = player.x, y = player.y;
    u8 ok;
    if (procgen_current_room_is_large) {
        player.x = 72;
        player.y = 60;
    }
    ok = snap_reward_to_reachable(px, py);
    player.x = x;
    player.y = y;
    return ok;
}

// The seed's own spot, moved to the nearest one the hero's whole body reaches.
void warp_rift_prepare(void) BANKED {
    u8 tries, r, here, back;
    i16 px, py;
    const u8 *p;
    warp_rift.x = 0;
    if (!warp_zones_on || attract_demo || run_state.world_mode
        || RUN_ROOM_IS_TOWN(run_state.room_counter)
        || warp_zone.ahead == WARP_NONE) return;
    here = run_state_dungeon_local();
    if (here == warp_zone.ahead) back = 0;
    else if (here == warp_zone.back) back = WARP_RIFT_BACK;
    else return;
    if (run_state.warp.solved & (back ? WARP_USED_BACK : warp_used_bit())) return;
    r = (u8)(run_state.run_seed >> 8) ^ (u8)run_state.run_seed;
    for (tries = 0; tries < 6; ++tries) {
        px = (i16)(4u + (r & 7u)) << 3;
        py = (i16)(4u + ((u8)(r >> 3) & 7u)) << 3;
        r = (u8)(r + 0x5Du);
        if (!reach_near(&px, &py)) return;
        warp_rift.y = (u8)(py >> 3);
        // The Law's switch, laid later, has this corner of some wide courts
        // (dungeon_law.c, tile 3, 8).
        if (procgen_current_room_is_large && px <= 32
            && warp_rift.y >= 6u && warp_rift.y <= 9u) continue;
        p = &room_tilemap[warp_rift.y][(u8)(px >> 3)];
        if (!bare(p[0]) || !bare(p[1]) || !bare(p[ROOM_W]) || !bare(p[ROOM_W + 1])) continue;
        warp_rift.x = (u8)((u8)(px >> 3) + 1u);
        warp_rift.state = back;
        warp_rift.timer = 0;
        lay(BGT_DIAL, 1);
        upload();
        return;
    }
}

// The hero's feet, as room.c reads them.
static u8 on_it(void) {
    u8 x = (u8)((u8)((player.x + 8) >> 3) - (u8)(warp_rift.x - 1u));
    u8 y = (u8)((u8)((player.y + 12) >> 3) - warp_rift.y);
    return x < 2 && y < 2;
}

void warp_rift_tick(u8 enemies) BANKED {
    if (warp_rift.state & WARP_RIFT_OPEN) {
        if (!on_it()) warp_rift.state &= (u8)~WARP_RIFT_DECLINED;
        return;
    }
    if (enemies) {
        warp_rift.state &= (u8)~WARP_RIFT_QUIET;
        return;
    }
    warp_rift.state |= WARP_RIFT_QUIET;
    if (!((u8)(++warp_rift.timer) & 31u)) upload();
}

void warp_rift_read_map(void) BANKED {
    if ((warp_rift.state & (u8)~WARP_RIFT_BACK) == WARP_RIFT_QUIET && on_it()) warp_rift.state |= WARP_RIFT_READ;
}

void warp_rift_resume(void) BANKED {
    if (!warp_rift.x) return;
    if (warp_rift.state & WARP_RIFT_READ) ;
    else if (warp_rift.state & WARP_RIFT_OPEN) { upload_y(); return; }
    else { upload(); return; }   // the pages share these tiles
    upload_y();
    warp_rift.state = WARP_RIFT_OPEN | (warp_rift.state & WARP_RIFT_BACK);
    lay(BGT_PORTAL, 0);
    sfx_play(SFX_PORTAL);
}

// The hero keeps everything and gets nothing. The dungeons from `to` on are to be
// played again: their keys are gone, so each begins as at first. Relics, hearts
// and finds that have a mark of their own stay taken; warp.paid is the Colossi's.
static void travel_back(u8 to) {
    if (run_state.bosses_beaten > run_state.warp.paid)
        run_state.warp.paid = run_state.bosses_beaten;
    run_state.rift_sigils &= (u16)(0xFE00u | (u16)(((u16)1u << to) - 1u));
    run_state.bosses_beaten = to;
    run_state_begin_dungeon();
    run_state.room_counter = (u8)(run_state_stage_start(to) + run_state_dungeon_entry_cell());
    run_state_reveal_dungeon_cell(run_state_dungeon_entry_cell());
    warp_rift.x = 0;
}

// Near the way back's dial he stands and waits.
u8 warp_rift_echo_stays(void) BANKED {
    u8 x, y;
    if (!(warp_rift.state & WARP_RIFT_BACK)) return 0;
    x = (u8)((u8)((player.x + 8) >> 3) - (u8)(warp_rift.x - 5u));
    y = (u8)((u8)((player.y + 12) >> 3) - (u8)(warp_rift.y - 4u));
    return x < 10 && y < 10;
}

u8 warp_rift_take(void) BANKED {
    u8 back = warp_rift.state & WARP_RIFT_BACK;
    if (warp_rift.state & WARP_RIFT_DECLINED) return 1;
    if (exit_confirm_rift(back ? warp_zone.back_target : warp_zone.target, back)) {
        if (EXIT_CONFIRM_PHASE() == EXIT_CONFIRM_IDLE) warp_rift.state |= WARP_RIFT_DECLINED;
        return 1;
    }
    if (back) {
        run_state.warp.solved |= WARP_USED_BACK;
        travel_back(warp_zone.back_target);
        return 0;
    }
    run_state.warp.solved |= warp_used_bit();
    warp_travel(warp_zone.target);
    return 0;
}
