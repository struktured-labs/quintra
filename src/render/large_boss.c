#pragma bank 48   /* #1445: moved from 37 (full) for Harkstone's dispatch */
#include "render/oam_grid.h"
#include "game/golem_cells.h"
#include <gb/gb.h>
#include "render/large_boss.h"
#include "game/boss_touch.h"
#include "game/enemy_ai.h"
#include "game/room.h"
#include "game/player.h"
#include "game/mire_roots.h"
#include "game/golem_huge.h"
#include "game/golem_fuse.h"
#include "game/boss_arena.h"
#include "game/hydra_huge.h"
#include "game/harkstone.h"
#include "game/frost_wyrm.h"
#include "game/bogheart.h"
#include "game/boss_wreck.h"
#include "game/boss_flash.h"
#include "game/duel.h"

u8 large_boss_index = 255;
u8 large_boss_oam_base, large_boss_oam_y, large_boss_oam_rows;

u8 large_boss_shot_overlap(const entity_t *shot, const entity_t *boss) BANKED {
    i16 x=boss->x, y=boss->y;
    u8 w=40,h=24;
    // #1583: the torso walks in Act IV; gh_box_x is where it stands.
    if(boss->ai_data[2]==GOLEM_SKIN) {
        x=(i16)gh_box_x*8;
        // #1742: the giant fist stuck in the wall counts as the heart.
        if(sg_fuse==FU_STUCK && golem_fuse_shot(shot)) return 1;
        return shot->x+(shot->hitbox>>4)>x && shot->x<x+GH_PX_W
            && shot->y+(shot->hitbox&15)>GH_PX_Y && shot->y<GH_PX_Y+GH_PX_H;
    }
    if(boss->ai_data[2]==HYDRA_SKIN) return hydra_huge_shot(shot);
    if(boss->ai_data[2]==HARK_SKIN) {
        // combat.c sends skin 0 here (HUGE_BG_SKIN): a part body's shots
        // pass, as boss_box_overlap's (#1301); else the stone, or the box.
        if (ARENA_BODY) return 1;
        if (HK_LIVE()) return harkstone_shot(shot);
    }
    if(boss->ai_data[2]==WYRM_SKIN) {
        // #1505: the wyrm's coil, head, throat and eyes (frost_wyrm.c).
        if (ARENA_BODY) return 1;
        if (WYRM_LIVE()) return wyrm_shot(shot);
    }
    if(boss->ai_data[2]==BOG_SKIN) {
        // #1575: the heart's bark, valve and bladders (bogheart.c).
        if (ARENA_BODY) return 1;
        if (BOG_LIVE()) return bog_shot(shot);
    }
    if(boss->ai_data[2]==4) {x+=4;y-=4;w=24;h=40;}
    else {x-=4;y+=4;}
    return shot->x+(shot->hitbox>>4)>x && shot->x<x+w
        && shot->y+(shot->hitbox&15)>y && shot->y<y+h;
}

// The Golem's, the Hydra's and Harkstone's shot test from combat.c (#1352):
// 1 a hit to apply, 0 a miss. The Hydra's coil and Harkstone's shut stone
// (HH_SHOT_COIL == HK_SHOT_ARMOUR) are armour: the shot is spent here
// (hydra_huge_coil_hit), 2 if that took it, else 0.
u8 large_boss_shot_hit(entity_t *shot, u8 i, u8 j) BANKED {
    u8 o;
    if (entities[j].ai_data[2] == DUEL_SKIN) return duel_shot(shot, i);      // #1915
    o = large_boss_shot_overlap(shot, &entities[j]);
    if (o != HH_SHOT_COIL) return o;
    return hydra_huge_coil_hit(shot, i, j) ? 2 : 0;
}

// The hero's feet are not below the solid body's box: worth the far call
// (#1075's frame time; a fight is mostly spent below it).
#define SOLID_NEAR() ((u8)(player.y + 7) < (u8)((gh_box_y + gh_box_h) << 3))

u8 large_boss_contact(const entity_t *boss) BANKED {
    i16 x=boss->x+4,y=boss->y+4;
    u8 w=24,h=24;
    // A part body (#1301): its own world boxes. Dispatched here, not in
    // the contact walk, so that walk keeps main's code.
    if (ARENA_BODY) return boss_arena_touches_player();
    if (boss->ai_data[2] == DUEL_SKIN) return TOUCH_NONE;      // only his blade hurts
    if(boss->ai_data[2]==GOLEM_SKIN) {
        if(golem_huge_contact()) return TOUCH_BODY;
        // His shut body grazes (half a touch, one heart), his fists the full
        // price (#1823). At the full price an average strong build won 1 of 10
        // where it had won 7 (#1997).
        return SOLID_NEAR() && boss_touch_solid(GOLEM_SKIN) ? TOUCH_GRAZE : TOUCH_NONE;
    }
    if(boss->ai_data[2]==HYDRA_SKIN) return hydra_huge_contact();
    if(boss->ai_data[2]==HARK_SKIN && HK_LIVE()) return harkstone_contact();
    if((boss->ai_data[2]==WYRM_SKIN && WYRM_LIVE())
        || (boss->ai_data[2]==BOG_SKIN && BOG_LIVE()))
        return SOLID_NEAR() ? boss_touch_solid(boss->ai_data[2]) : TOUCH_NONE;
    if(boss->ai_data[2]==4) {y-=6;h=36;}
    else {x-=6;w=36;}
    return player.x+11>x && player.x+5<x+w
        && player.y+15>y && player.y+9<y+h;
}

void large_boss_reset(void) BANKED { large_boss_index=254; }

u8 large_boss_draw(u8 oam) BANKED {
    entity_t *e;
    u8 i, width, height, tile=40, pal;
    i16 x,y;
    // A part body (#1301) draws its own parts. Dispatched here, not in the
    // entity draw pass, so that pass keeps main's code.
    if (ARENA_BODY) return boss_arena_body_draw(oam);
    if (large_boss_index==254) {
        large_boss_index=255;
        for(i=0;i<MAX_ENTITIES;++i) {
            e=&entities[i];
            if (e->type==ENT_ENEMY && (e->flags&EF_ACTIVE)
                && e->ai_data[0]==ENEMY_STONE_SENTINEL && (e->ai_data[3]&1)
                && (e->ai_data[2]==3 || e->ai_data[2]==4 || e->ai_data[2]==6
                    || e->ai_data[2]==7
                    || (e->ai_data[2]==HARK_SKIN && HK_LIVE()))) {
                large_boss_index=i; break;
            }
        }
    }
    if (large_boss_index>=MAX_ENTITIES) return oam;
    e=&entities[large_boss_index];
    // #1298: re-check the cached slot by the enemy kind, not ai_data[3] & 1:
    // a reused slot holds another kind, and an ordinary body's bit is AI
    // state. One compare, as before (this runs every frame).
    if(e->type!=ENT_ENEMY || !(e->flags&EF_ACTIVE) || e->ai_data[0]!=ENEMY_STONE_SENTINEL) {
        large_boss_index=255;
        // #1443: a huge Golem or Hydra just fell; its BG body collapses
        // into its wreck (boss_wreck.c, ticked by room_draw_overlays).
        if (GOLEM_STATUE_FLAG()) { boss_wreck_step=1; boss_wreck_wait=0; }
        return oam;
    }
    // Off screen nothing is drawn, so no grid is left for oam_cap to keep:
    // FX fill these cells, and a grid kept for them held 11 on a line
    // (stage-5 Hydra off the left edge, lane1 QA sweep, room 110).
    if (e->ai_data[2]==DUEL_SKIN) return duel_draw(oam);
    if (e->ai_data[2]==GOLEM_SKIN) return golem_huge_draw(golem_cells_first(oam));   /* #1991 */
    if (e->ai_data[2]==HYDRA_SKIN) return hydra_huge_draw(boss_cells_first(oam));   /* #1880 */
    if (e->ai_data[2]==HARK_SKIN && HK_LIVE()) return harkstone_draw(oam);
    if (e->ai_data[2]==WYRM_SKIN && WYRM_LIVE()) return wyrm_draw(oam);
    if (e->ai_data[2]==BOG_SKIN && BOG_LIVE()) return bog_draw(oam);
    if (!(e->flags&EF_ON_SCREEN)) { large_boss_oam_base=255; return oam; }
    width=e->ai_data[2]==4 ? 4:6;
    height=e->ai_data[2]==4 ? 6:4;
    // Mire's test is the original lub-dub. Spider and Hydra only pay the
    // final else, one bit of the anim counter, so the root redraw still fits.
    if (height==6 && mire_root_windup) {
        if ((mire_root_u & 7) < 4) tile=64;
    } else if (height==6) {
        u8 beat=entity_anim_counter&63;
        if (beat<6 || (beat>=12 && beat<18)) tile=64;
    } else if (entity_anim_counter & 16) {
        tile = 64;
    }
    x=e->x-room_camera_x+8-(width==6 ? 8:0);
    // Art top in world pixels. Movement only clears the hitbox, so the
    // Hydra can stand low enough for its legs to draw over the south wall
    // row and 1 px into the HUD (#741). Lift the art, never the entity:
    // its bottom row ends where the wall row begins. Damage boxes stay put.
    y=e->y-(height==6 ? 8:0);
    {
        i16 floor_top=(i16)room_world_height-8-(i16)(height<<3);
        if (y>floor_top) y=floor_top;
    }
    y=y-room_camera_y+16;
    pal=e->palette|8;
    if(e->ai_data[7]) {--e->ai_data[7]; if((e->ai_data[7]&1) && !boss_flash_t) pal=8;}
    // Batched grid write (render/oam_grid.c); same cells as the old
    // per-cell set_sprite_tile/prop/move_sprite loop.
    og_ptr = (u8 *)&shadow_OAM[oam];
    og_y = (u8)y; og_x = (u8)x; og_dx = og_dy = 8;
    og_w = width; og_h = height; og_tile = tile; og_prop = pal;
    __critical { oam_grid(); }
    large_boss_oam_base = oam;
    large_boss_oam_y = (u8)y;
    large_boss_oam_rows = height;
    return (u8)(oam + 24);              /* 6x4 or 4x6 */
}
