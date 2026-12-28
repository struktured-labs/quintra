#pragma bank 15
#include "game/fight_relief.h"
#include "game/boss_phase.h"
#include "game/boss_doom.h"
#include "game/unnamer_bar.h"
#include "game/harkstone.h"
#include "game/frost_wyrm.h"
#include "game/duskharrow.h"
#include "game/golem_huge.h"
#include "game/sun_golem.h"
#include "game/briar_crown.h"
#include "game/mire_roots.h"
#include "game/bogheart.h"
#include "game/boss_projectile.h"
#include "game/enemy_ai.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "audio/boss_voice.h"
#include "audio/sfx.h"
#include "audio/floor_sfx.h"
#include "render/hud.h"
#include "render/tiles.h"
#include "render/reaper_anim.h"
#include "content.h"

u8 boss_phase, boss_phase_clock, boss_link_active;
u8 boss_act;
u8 boss_link_pending;
// The struck spot, read by the test pilot too: a player sees the ring.
u8 boss_area_x, boss_area_y;
static u8 summon_sites;
u8 boss_area_armed;

#define FINALE_STAGE(e) ((u8)((e)->ai_data[2] - 7) < 2)
// Harkstone (#1445, stage 1, skin 0), Briar Crown (#1467), the Kiln King
// (#1480, skin 2: the Kilnback pack, then the kiln's three), the Frost
// Wyrm (#1505, skin 3), Bogheart (#1575, skin 4), Duskharrow (#1582,
// skin 5) and the Sun Golem (#1583, skin 6) have the finale's four acts
// too, at 75 / 50 / 25%.
#define FOUR_ACTS(e) (FINALE_STAGE(e) || !(e)->ai_data[2] \
    || (e)->ai_data[2] == BRIAR_SKIN || (e)->ai_data[2] == 2 \
    || (e)->ai_data[2] == WYRM_SKIN || (e)->ai_data[2] == BOG_SKIN \
    || (e)->ai_data[2] == DUSK_SKIN || (e)->ai_data[2] == GOLEM_SKIN)

static i16 magnitude(i16 n) { return n < 0 ? -n : n; }

static void hurt(u8 damage) {
    if (player.iframes || player.shield_timer) return;
    if (RUN_IS_EASY()) damage = 1;
    damage = fight_colossus_soak(damage);   // #661: Normal stages 1-3
    player.hp = player.hp > damage ? player.hp - damage : 0;
    player.iframes = 45;
    fight_hurt_feedback(damage, SFX_HURT);   // #1645: 0 is a block
}

static u8 summon_clear(u8 x, u8 y) {
    u8 i;
    if (magnitude((i16)x-player.x)<32 && magnitude((i16)y-player.y)<32) return 0;
    if (!room_tile_walkable(room_tile_at_px(x,y))
        || !room_tile_walkable(room_tile_at_px(x+15,y))
        || !room_tile_walkable(room_tile_at_px(x,y+15))
        || !room_tile_walkable(room_tile_at_px(x+15,y+15))) return 0;
    for (i=0;i<MAX_ENTITIES;++i)
        if (entities[i].type == ENT_ENEMY && (entities[i].flags & EF_ACTIVE)
            && magnitude(entities[i].x-x)<24 && magnitude(entities[i].y-y)<24) return 0;
    return 1;
}

static void summon(entity_t *boss) {
    u8 i, count = 0, made = 0;
    if (boss_phase_clock == 160) summon_sites = 0;
    for (i = 0; i < MAX_ENTITIES; ++i)
        if (entities[i].type == ENT_ENEMY && (entities[i].flags & EF_ACTIVE)
            && &entities[i] != boss) count++;
    for (i = 0; i < 4 && count < 2 && made < 2; ++i) {
        u8 x = (i & 1) ? room_world_width - 40 : 24;
        u8 y = (i & 2) ? room_world_height - 40 : 24;
        u8 idx;
        if (!summon_clear(x,y)) continue;
        if (boss_phase_clock == 160) {
            if (x < room_camera_x+8 || (i16)x+16 > (i16)room_camera_x+160
                || y < room_camera_y+8 || (i16)y+16 > (i16)room_camera_y+136) continue;
            if (fx_spawn(SPR_SHIELD_AURA,5,x,y,34) != 0xFF) {
                summon_sites |= 1 << i;
                made++;
            }
            continue;
        }
        if (!(summon_sites & (1 << i))) continue;
        idx = enemy_spawn(boss->ai_data[2] == 3 ? ENEMY_HORNET : ENEMY_BLUE_CRAWLER,x>>3,y>>3);
        if (idx == 0xFF) return;
        entities[idx].hp = 6 + boss_phase * 2;
        entities[idx].damage = 1;
        if (boss->ai_data[2] != 3) {
            entities[idx].ai_data[4] = boss->ai_data[2] == 4 ? 2 : 3;
            entities[idx].ai_data[3] = 0;
        }
        fx_spawn(SPR_SHIELD_AURA,5,x,y,24);
        count++; made++;
    }
    if (boss_phase_clock == 160 && made) boss_voice(boss->ai_data[2],BOSS_VOICE_ATTACK);
    if (boss_phase_clock == 192) summon_sites = 0;
}

static void area_tick(entity_t *e) {
    static const i8 dx[4] = { -16,16,0,0 };
    static const i8 dy[4] = { 0,0,-16,16 };
    u8 i, stage = e->ai_data[2], from = 64;
    i16 x, y;
#ifndef HY_KEEP_PRESSURE
    // #1659: the Blood Hydra's pools, vents and Bloodtide (hydra_bar.c)
    // replace the shared area strike, whose burst spawned on the hero. The
    // test lives here, not on boss_phase_tick's path: one compare there on
    // every boss tick cost Briar Crown's room frames (boss_frantic_music).
    if (stage == HYDRA_SKIN) return;
#endif
    // A Doom Strike's omen is the only thing to read (#1577). Bogheart's
    // stage-4 roots and bog stay below (#1607 replaced the mire ring).
    if (boss_doom_live()) { boss_area_armed = 0; return; }
    // #1872: The Unnamer's ring stands 48 ticks, not 32: a player needs about
    // 21 to see it and 14 to walk off it.
    if (stage == 8) from = 48;
    if (boss_phase_clock == from) {
        // #1583: the Sun Golem's meteors and grid replace the strike. The
        // test sits on the arming tick, not every tick: Briar Crown's room
        // is at its frame floor (test_boss_frantic_music, stage 2).
        if (stage == GOLEM_SKIN) return;
        boss_area_x = player.x + 8;
        boss_area_y = player.y + 12;
        boss_area_armed = 1;
        sfx_floor_wind();
        boss_voice(stage,BOSS_VOICE_ATTACK);
    }
    if (boss_area_armed && boss_phase_clock >= from && boss_phase_clock < 96 && !(boss_phase_clock & 7)) {
        for (i=0;i<4;++i)
            if (fx_spawn(SPR_SHIELD_AURA,5,(i16)boss_area_x+dx[i]-4,(i16)boss_area_y+dy[i]-4,9) == 0xFF)
                boss_area_armed = 0;
    }
    if (boss_phase_clock != 96 || !boss_area_armed) return;
    boss_area_armed = 0;
    sfx_floor_strike();
    x = magnitude(player.x + 8 - boss_area_x);
    y = magnitude(player.y + 12 - boss_area_y);
    for (i=0;i<4;++i)
        fx_spawn(SPR_FX_IMPACT,4,(i16)boss_area_x+dx[i]-4,(i16)boss_area_y+dy[i]-4,16);
    if (x < 18 && y < 18 && x*x+y*y < 18*18) hurt(2);
    for (i=0;i<4;++i)
        boss_projectile_spawn(boss_area_x,boss_area_y,i*8,BOSS_SHOT_ARC,0,1);
}

// #1582: a Harvest returns before the link code below, but its omen holds
// the Soul Link (duskharrow.c sets boss_link_active). Show it the same way:
// the HUD icon, the linked palette, and hero shots already flying are
// PRELINK on the tick it comes on, as they are at a clock link.
static void dusk_link_show(entity_t *e) {
    u8 i;
    if (boss_link_active) {
        if (e->palette != 3)
            for (i = 0; i < MAX_ENTITIES; ++i)
                if (entities[i].type == ENT_PROJECTILE && (entities[i].flags & EF_PLAYER_PROJ))
                    entities[i].ai_data[4] |= PROJ_PRELINK;
        hud_show_boss_link(1);
        e->palette = 3;
    } else {
        hud_show_boss_link(2);
        e->palette = 6;
    }
}

u8 boss_phase_tick(entity_t *e) BANKED {
    u8 phase = 0, i, linked;
    if (!(e->ai_data[3] & 1)) return 0;
    if (e->hp <= (e->ai_data[6] >> 1)) phase = 1;
    if (e->hp <= (e->ai_data[6] >> 2)) phase = 2;
    // Blood Hydra, Void Lord and Harkstone add an act at 3/4 health (#318). x_frac
    // holds act + 1; boss_phase keeps the shared half/quarter meaning.
    // Kept off the common path: room tests are sensitive to its cost.
    if (FOUR_ACTS(e)) {
        if (phase) phase++;
        else if (e->hp <= (u8)(e->ai_data[6] - (e->ai_data[6] >> 2))) phase = 1;
    }
    if (!e->x_frac) {
        e->x_frac = 1;
        e->y_frac = e->x_pad = 0;
        boss_link_active = 0;
        boss_link_pending = 0;
        summon_sites = 0;
        boss_area_armed = 0;
    }
    if (phase + 1 > e->x_frac) {
        if (e->ai_data[2] == 4) mire_roots_clear();
        e->x_frac = phase + 1;
        e->x_pad = 40;
        e->y_frac = 0;
        e->ai_data[7] = 16;
        boss_link_active = 0;
        summon_sites = 0;
        boss_area_armed = 0;
        for (i=0;i<MAX_ENTITIES;++i)
            if (entities[i].type == ENT_PROJECTILE && !(entities[i].flags & EF_PLAYER_PROJ)) entity_kill(i);
        boss_voice(e->ai_data[2],BOSS_VOICE_PHASE);
        if (e->ai_data[2] == 5) hud_show_boss_link(2);
        // The shake grows with each act (1, 2, 3).
        if (FOUR_ACTS(e)) room_shake(phase,24);
    }
    boss_phase = boss_act = e->x_frac - 1;
    if (boss_phase && FOUR_ACTS(e)) boss_phase--;
    boss_phase_clock = e->y_frac;
    // #1467: Briar Crown's armour and bloom run every tick, stagger included.
    // #1583: the Sun Golem's temple (sun_golem.c): a Solar Judgment holds
    // the statue (no volley, no Sunfall), the fists answer to it. It is the
    // else of Briar's test so Briar Crown, whose room is at its frame floor,
    // pays no compare for it (test_boss_frantic_music, stage 2).
    if (e->ai_data[2] == BRIAR_SKIN) briar_tick(e);
    else if (e->ai_data[2] == GOLEM_SKIN && sun_tick(e)) return 1;

    // The Reaper's picture follows its timers on every tick, including the
    // stagger and Death Sweep ticks that return before its motion runs.
    // #1582: Duskharrow's Harvest holds it (no motion, volley or sweep).
    if (e->ai_data[2] == 5) {
        reaper_anim_tick(e);
        if (dusk_tick(e)) {
            dusk_link_show(e);
            return 1;
        }
    }
    // #1445: Harkstone's stone (harkstone.c) runs every tick, the stagger
    // included. boss_tick's bank is full, so it is called from here, before
    // the jump: a landing is seen the tick after it.
    else if (e->ai_data[2] == HARK_SKIN) harkstone_tick(e, e->x_pad);
    // #1585: the Unnamer's doom, Falling Stars, Void Rifts and Halos, every
    // tick (enemy_ai.c's bank is full).
    else if (e->ai_data[2] == 8 && (e->ai_data[3] & 1)) unnamer_bar_tick(e);
    // #1505: the Frost Wyrm (frost_wyrm.c) owns its attacks: no area
    // strike, no Hornet summons.
    else if (e->ai_data[2] == WYRM_SKIN) {
        wyrm_tick(e, e->x_pad);
        if (e->x_pad) { e->x_pad--; return 1; }
        boss_phase_clock = ++e->y_frac;
        return 0;
    }
    // #1575: Bogheart (bogheart.c) beats on its own clock: no root cast,
    // no area strike, no summons.
    else if (e->ai_data[2] == BOG_SKIN && BOG_LIVE()) {
        bog_tick(e, e->x_pad);
        if (e->x_pad) { e->x_pad--; return 1; }
        boss_phase_clock = ++e->y_frac;
        return 0;
    }
    if (e->x_pad) { e->x_pad--; return 1; }
    boss_phase_clock = ++e->y_frac;
    if (e->ai_data[2] == 4 && mire_roots_service(e)) hurt(2);
    // #1582: the Soul Link from Act II (four acts: boss_act, not the
    // shared half-health phase).
    if (e->ai_data[2] == 5 && boss_act) {
        linked = boss_phase_clock >= 128 && boss_phase_clock < 224;
        if (linked && !boss_link_active) {
            for (i=0;i<MAX_ENTITIES;++i)
                if (entities[i].type == ENT_PROJECTILE && (entities[i].flags & EF_PLAYER_PROJ))
                    entities[i].ai_data[4] |= PROJ_PRELINK;
            boss_voice(5,BOSS_VOICE_PHASE);
        }
        boss_link_active = linked;
        if (linked) hud_show_boss_link(1);
        else if (boss_phase_clock >= 96 && boss_phase_clock < 128) hud_show_boss_link(0);
        else hud_show_boss_link(2);
        e->palette = linked ? 3 : 6;
        if (boss_phase_clock >= 96 && boss_phase_clock < 224 && !(boss_phase_clock & 7)) {
            i16 dx = (player.x-e->x)/4, dy = (player.y-e->y)/4;
            // One dot, halfway, while the last build filled the 40 OBJ: a
            // bullet without one is unseen and still hits (#1883). The HUD's
            // LINK sign, his colour and his pose show the link as well.
            u8 full = entity_oam_high >= 40;
            for (i=1;i<4;++i)
                if (i == 2 || !full) fx_spawn(SPR_SHIELD_AURA, linked ? 3 : 5,e->x+8+dx*i,e->y+8+dy*i,9);
        }
        return 0;
    }
    boss_link_active = 0;
    // The Kiln King's own attacks replace the area blast (#1480).
    // The Sun Golem's meteors and grid replace it too (#1583, in area_tick).
    if (boss_phase && e->ai_data[2] != 1 && e->ai_data[2] != 2) area_tick(e);
    if (boss_phase && (boss_phase_clock == 160 || boss_phase_clock == 192)
        && (e->ai_data[2] == 3 || e->ai_data[2] == 4 || e->ai_data[2] == 8)) summon(e);
    return 0;
}

u8 boss_phase_motion(entity_t *e) BANKED {
    u8 stage = e->ai_data[2];
    if (!boss_phase || stage == 1 || stage == 2 || stage == 5) return 0;
    // Crystal wells, Spider blinks, Mire pulses, Hydra bounces, and Void
    // anchors stay active below half health. The shared east/west stepper
    // took 32 east steps and, because ticks 64..111 are a cast pause, only
    // 8 west steps per 128, so Spider and Hydra pinned on the east wall.
    // Mire still holds still for its root cast and the hollow ring after it.
    // Hexa Dragmar (stage 9) is not this stepper either.
    if (stage == 4 && (mire_root_active
        || (boss_phase_clock >= 112 && boss_phase_clock < 148))) return 1;
    // The Golem's charge lived here until #1306 made it a fixed statue
    // whose fists do the moving (golem_huge.c); no other stage steps here.
    return 0;
}
