#pragma bank 16
#include <gb/gb.h>
#include "audio/sfx.h"
#include "enemies.h"
#include "game/entity.h"
#include "game/enemy_def.h"
#include "game/boss_phase.h"
#include "game/player.h"
#include "game/pickup.h"
#include "game/projectile.h"
#include "game/puzzle.h"
#include "game/rare_enemy.h"
#include "game/room.h"
#include "game/harkstone.h"
#include "game/frost_wyrm.h"
#include "game/bogheart.h"
#include "game/hydra_huge.h"
#include "game/status.h"
#include "game/briar_crown.h"
#include "game/kiln.h"
#include "game/sun_lattice.h"
#include "game/will.h"
#include "render/tiles.h"
#include "game/tool_fx.h"
#include "game/tool_rider.h"

void secondary_fire(u8 dir,u8 moving,u8 damage) BANKED {
    u8 used=0;
    if (player.active_item==ITEM_ID_HOOKSHOT) used=projectile_throw_hookshot(dir);
    else if (player.active_item==ITEM_ID_BOOMERANG) used=projectile_throw_boomerang(dir);
    else if (player.active_item==ITEM_ID_MORNINGSTAR || player.active_item==ITEM_ID_BOMBS)
        used=secondary_heavy_fire(dir,moving);
    else {
        /* Legacy (#481): magic_input only calls secondary_fire for the four
         * tools above, so this branch is unreachable from B. The class B
         * signatures were replaced by the hero spells (spec
         * 2026-11-17-elemental-hero-magic.md); MAX's Raven Mark target
         * falls back to the nearest body when no mark is live. */
        if (!STATUS_PLAYER_MUTED() && !player.active_charge && will_fire_signature(dir,damage)) {
            will_begin_signature(); used=1;
        }
        if (!used) used=projectile_throw_boomerang(dir);
    }
    if (!used && (STATUS_PLAYER_MUTED() || !player.active_charge)) sfx_play(SFX_HURT);
}

void secondary_cooldown_tick(void) BANKED {
    // Re-check here: room_tick tests the charge before this far call, and a
    // debugger or test harness write between the two (a PyBoy frame can end
    // mid-loop when a frame overruns) wrapped 0 to a 255-tick lockout.
    if (!player.active_charge) return;
    if (--player.active_charge==0)
        fx_spawn(SPR_FX_IMPACT,6,player.x+4,player.y+2,6);
}

// Outbound life (4 px/tick): 96 / 112 / 128 / 144 px for will_b_tier 0..3.
static const u8 hook_life[4]  = {24, 28, 32, 36};
static const u8 hook_box[4]   = {0x66, 0x77, 0x88, 0x99};
static const u8 hook_pull[4]  = {18, 22, 26, 30};
static const u8 hook_yank[4]  = {3, 4, 5, 6};
static const u8 hook_chain[4] = {4, 5, 6, 8};
// #1266 (Carmelo's beta115 playtest: "not useful enough"): the latch hits for
// 2 / 3 / 4 / 5 and stops an ordinary monster 30 / 40 / 50 / 60 frames. A
// boss, Colossus, mini-boss or elite takes half and only the old 4-frame
// stop (status_enemy_apply cuts that to a short stagger).
static const u8 hook_damage[4] = {2, 3, 4, 5};
static const u8 hook_stun[4]   = {30, 40, 50, 60};

u8 combat_apply_player_shot_hit(entity_t *shot, u8 i, entity_t *ej,
                                u8 j, u8 *giant_hits) BANKED;

static u8 hook_tough(const entity_t *t) {
    u8 eid = t->ai_data[0];
    // #1298: no ai_data[3] & 1 here: ENEMY_STONE_SENTINEL already covers the
    // Colossus and the mini-bosses, and on any other body the bit is AI state.
    return (t->flags & (EF_ELITE | EF_ALPHA | EF_RARE))
        || eid == ENEMY_STONE_SENTINEL || eid == ENEMY_STAGE_REAPER
        || t->ai_data[2] == ENEMY_AUX_BELLWARDEN;
}

// A body that turns a shot away (combat_apply_player_shot_hit retires it):
// armor, a counter guard, an immortal Bubble, a linked boss's reflect. The
// hook keeps its old latch there (a 4-frame stop and the pull), never lost.
static u8 hook_turned(const entity_t *t) {
    u8 eid = t->ai_data[0];
    enemy_def_t def;
    if (boss_link_active || ENEMY_IS_CLEAR_HAZARD(t)) return 1;
    if (briar_shut((u8)(t - entities))) return 1;      // #1467: the shut crown
    if (kiln_shut((u8)(t - entities))) return 1;       // #1480: the shut kiln
    if (eid == ENEMY_FACET_RAM || eid == ENEMY_FOLD_STAR || eid == ENEMY_HUE_MIMIC) return 1;
    if (eid >= N_ENEMIES) return 0;
    enemy_load_def(eid, &def);
    return def.ai_kind == AI_COUNTER_GUARD;
}

// The latch hit, through the shared pipeline (weakness off: ai_data[1] is
// the tier here, not an element), then the stop on a survivor. Returns 0 if
// there is nothing left to pull to: the hit killed the body (a Rift Ooze's
// fragment can take its slot at once) or a filter spent the hook.
static u8 hook_strike(entity_t *e, u8 idx, u8 i) {
    entity_t *t = &entities[i];
    u8 tier = e->ai_data[1] & 3, tough = hook_tough(t), giant = 0, hp = t->hp;
    // #1445: Harkstone's shut stone turns the hook like armour.
    if (hook_turned(t) || (harkstone_shut(i) || wyrm_shut(i) || bog_shut(i) || hydra_shut(i))) {
        status_enemy_apply(i, QSTATUS_STOP, 4);
        return 1;
    }
    e->damage = tough ? (u8)(hook_damage[tier] >> 1) : hook_damage[tier];
    e->ai_data[1] = 0;
    e->ai_data[4] = HOOK_STRIKE;
    t->ai_data[7] = 0;    // a hit survivor flashes 4 or 7; a new spawn is 0
    combat_apply_player_shot_hit(e, idx, t, i, &giant);
    e->ai_data[4] = 0;
    e->ai_data[1] = tier;
    if (!(e->flags & EF_ACTIVE)) return 0;
    if (!(t->flags & EF_ACTIVE) || t->type != ENT_ENEMY) return 0;
    if (t->ai_data[7] != 4 && t->ai_data[7] != 7
        && !(tough && t->hp == hp)) return 0;    // a Colossus guard: no damage
    tool_stun(i, tough ? 4 : hook_stun[tier]);    // #2052: and its rider
    return 1;
}

u8 projectile_throw_hookshot(u8 dir) BANKED {
    u8 i, tier;
    entity_t *e;
    if (!PLAYER_HAS_KEY(ITEM_ID_HOOKSHOT)) return 0;
    for (i=0; i<MAX_ENTITIES; ++i)
        if (entities[i].type==ENT_PROJECTILE && (entities[i].flags&EF_ACTIVE)
            && entities[i].ai_data[6]==PROJ_AUX_HOOKSHOT) {
            entity_kill(i);
            return 1;
        }
    i=entity_spawn(ENT_PROJECTILE);
    if (i==0xFF) return 0;
    e=&entities[i];
    tier=will_b_tier();
    e->flags |= EF_PLAYER_PROJ;
    e->x=player.x+4; e->y=player.y+4;
    e->vx=dir8_dx[dir&7]; e->vy=dir8_dy[dir&7];
    e->sprite_tile=SPR_WAYGEAR_HOOK;
    e->palette=TOOL_HERO_PROP; e->hitbox=hook_box[tier]; e->hp=255;
    e->state_timer=hook_life[tier];
    e->ai_data[1]=tier;
    e->ai_data[6]=PROJ_AUX_HOOKSHOT;
    if (tier >= 3) {
        player.will_charge = 0;
        player.will_level = 0;
    }
    sfx_play_boomerang(0);
    return 1;
}

static i16 magnitude(i16 n) { return n<0 ? -n : n; }

void projectile_update_hookshot(entity_t *e, u8 idx) BANKED {
    u8 i, step, tile;
    i16 dx,dy,nx,ny;
    if (!e->state_timer--) { entity_kill(idx); return; }
    tool_fx_trail(e);   // #2059: the hero's element
    if (e->ai_data[1] && (e->state_timer & 1)==0)
        fx_spawn(SPR_FX_IMPACT, 6, e->x, e->y, (u8)(3 + e->ai_data[1]));
    if (!e->state) {
        for (step=0; step<4; ++step) {
            e->x+=e->vx; e->y+=e->vy;
            if (e->x<0 || e->y<0 || e->x+7>=room_world_width
                || e->y+7>=room_world_height) { e->state=2; break; }
            tile=room_tile_at_px(e->x+3,e->y+3);
            // Sun Lattice snag-and-spin (spec Q3): a rotatable Helio Vane
            // turns 45 degrees and the hook retracts without pulling.
            if (tile==BGT_PILLAR && room_puzzle_kind==PUZZLE_SUN_LATTICE
                && sun_lattice_hook((u8)((e->x+3)>>3),(u8)((e->y+3)>>3))) {
                e->state=2; break;
            }
            // A Prism Toggle orb flips the chamber and the hook retracts.
            if (tile==BGT_CRYSTAL && room_puzzle_kind==PUZZLE_PRISM_TOGGLE
                && prism_strike((u8)((e->x+3)>>3),(u8)((e->y+3)>>3))) {
                e->state=2; break;
            }
            if (tile==BGT_WALL || tile==BGT_PILLAR || tile==BGT_TREE
                || tile==BGT_CRYSTAL || tile==BGT_WALL_CRACK
                || tile==BGT_WALL_BOMB) {
                e->state=1; break;
            }
            for (i=0; i<MAX_ENTITIES; ++i)
                if (entities[i].type==ENT_ENEMY && (entities[i].flags&EF_ACTIVE)
                    && !ENEMY_IS_NOTE_CRAWLER(&entities[i])
                    && aabb_overlap_ee(e,&entities[i])) {
                    e->state=1; e->ai_data[5]=i+1;
                    if (!hook_strike(e,idx,i)) { e->ai_data[5]=0; e->state=2; }
                    break;
                }
            if (!(e->flags&EF_ACTIVE)) return;
            if (e->state) break;
        }
        if (!e->state && e->state_timer) return;
        if (!e->state) e->state=2;
        e->state_timer=48;
        if (e->state==1) sfx_play(SFX_HIT);
    }
    if (e->state==1) {
        if (e->ai_data[5]) {
            entity_t *target=&entities[e->ai_data[5]-1];
            if (target->type!=ENT_ENEMY || !(target->flags&EF_ACTIVE)) e->state=2;
            else { e->x=target->x+4; e->y=target->y+4; }
        }
        for (step=0; step<hook_yank[e->ai_data[1] & 3] && e->state==1; ++step) {
            dx=e->x-player.x-4; dy=e->y-player.y-4;
            {
                u8 reach=hook_pull[e->ai_data[1] & 3];
                if (magnitude(dx)<reach && magnitude(dy)<reach) { e->state=2; break; }
            }
            nx=player.x+(dx>0 ? 1 : dx<0 ? -1 : 0);
            ny=player.y+(dy>0 ? 1 : dy<0 ? -1 : 0);
            if (!room_player_position_clear(nx,ny)) { e->state=2; break; }
            player.x=nx; player.y=ny;
        }
    }
    if (e->state==2) {
        dx=player.x+4-e->x; dy=player.y+4-e->y;
        if (magnitude(dx)<=6 && magnitude(dy)<=6) {
            entity_kill(idx); sfx_play_boomerang(1); return;
        }
        e->x+=dx>6 ? 6 : dx<-6 ? -6 : dx;
        e->y+=dy>6 ? 6 : dy<-6 ? -6 : dy;
    }
}

u8 hookshot_draw(entity_t *e,u8 oam,u8 x,u8 y) BANKED {
    u8 n, links;
    i16 dx=(player.x+4-e->x)/4, dy=(player.y+4-e->y)/4;
    i16 sx,sy;
    x; y;
    links=hook_chain[e->ai_data[1] & 3];
    for (n=0; n<links && oam<entity_shot_cap; ++n) {
        sx=e->x-room_camera_x+8+dx*n;
        sy=e->y-room_camera_y+16+dy*n;
        set_sprite_tile(oam,n ? SPR_BULLET : e->sprite_tile);
        set_sprite_prop(oam,n ? 6 : e->palette);
        if (sx>0 && sx<168 && sy>0 && sy<152) move_sprite(oam,(u8)sx,(u8)sy);
        else move_sprite(oam,0,0);
        oam++;
    }
    return oam;
}
