#pragma bank 1
// ROOM — top-down gameplay scene. Phase 5: spawns N enemies, supports
// 4-dir movement, 8-dir B-button fire, wall collision, combat resolution.
// Phase 7 wires procgen to fill from biome.room_template_pool.

#include "render/solmar_art.h"
#include "game/solmar.h"
#include <gb/gb.h>
#include <gb/cgb.h>

#include "render/obj_band.h"
#include "audio/audio.h"
#include "audio/music.h"
#include "audio/sfx.h"
#include "audio/boss_voice.h"
#include "core/types.h"
#include "core/rng.h"
#include "game/stage_pal.h"
#include "game/boss_rush.h"
#include "game/duel.h"
#include "game/rush_swap.h"
#include "game/stage_perk.h"
#include "render/lcd_veil.h"
#include "game/combat.h"
#include "game/companion.h"
#include "game/curse.h"
#include "game/dialog.h"
#include "game/lore_text.h"
#include "game/dungeon_director.h"
#include "game/dungeon_law.h"
#include "game/dungeon_tools.h"
#include "game/entity.h"
#include "game/bark.h"
#include "game/boss_bar.h"
#include "game/boss_flash.h"
#include "game/enemy_ai.h"
extern u8 pending_foyer_warp;
extern u8 vault_hand_holding;
extern u8 new_monsters_in_room;
extern u8 rime_live;
void new_monsters_foyer_warp(void) BANKED;
#include "game/hexa_boss.h"
#include "game/hexa_fall.h"
#include "game/hero_dir.h"
#include "game/loop.h"
#include "game/oam_guard.h"
#include "game/oam_cap.h"
#include "game/mire_roots.h"
#include "game/oath_arts.h"
#include "game/pickup.h"
#include "game/player.h"
#include "game/fight_relief.h"
#include "game/procgen.h"
#include "game/boss_arena.h"
#include "game/projectile.h"
#include "game/wolfkin_sword.h"
#include "game/wolfkin_max.h"
void secondary_fire(u8 dir,u8 moving,u8 damage) BANKED;
void magic_input(u8 keys, u8 pressed, u8 damage) BANKED;
void magic_convergence(u8 raw) BANKED;
void secondary_cooldown_tick(void) BANKED;
#include "game/puzzle.h"
#include "game/puzzle_spawner.h"
#include "game/bomb_wall.h"
#include "game/vignette.h"
#include "game/room.h"
#include "game/seal_rouse.h"
#include "game/boss_wreck.h"
#include "game/room_sweep.h"
#include "game/exit_confirm.h"
#include "game/warp_rift.h"
#include "game/law_lock.h"
#include "game/secret_merchant.h"
#include "game/powerup.h"
#include "game/run_state.h"
#include "game/town_layout.h"
#include "game/trap_hazards.h"
#include "game/trap_magma.h"
#include "game/trap_sink.h"
#include "game/trap_drift.h"
#include "game/trap_holes.h"
#include "game/riftwild_phase.h"
#include "game/riftwild_den.h"
#include "game/riftwild_secret.h"
#include "game/sram.h"
#include "game/stage_event.h"
#include "game/status.h"
#include "game/will.h"
#include "game/water_ride.h"
#include "game/picsean_vortex.h"
#include "game/waygear.h"
#include "render/class_palettes.h"
#include "render/hud.h"
#include "render/palette.h"
#include "render/tiles.h"
#include "render/gate_boulder.h"

void tiles_load_switch_pressed(void) BANKED;
#include "content.h"
#include "game/enemy_def.h"
#include "game/unnamer_sky.h"

BANKREF(room_enter)

static u8 room_is_outdoor(void);
void room_load_stage_obj_identity(void) BANKED;
void room_load_return_identity(void) BANKED;
void play_stage_music(void) BANKED;
void play_boss_music(void) BANKED;
void room_prepare_stage_arrival(u8 stage) BANKED;
void procgen_repair_enemy_spawns(void) BANKED;

u8 room_tilemap[ROOM_H][ROOM_W];
u8 room_world_extension[ROOM_H][ROOM_WIDE_EXT_TILES];
u8 room_world_bottom[ROOM_WIDE_BOTTOM_ROWS][ROOM_WIDE_W_TILES];
// procgen's room_apply_world_arena() sets these before gameplay begins.
u8 room_world_width;
u8 room_world_height;
u8 room_camera_x;
u8 room_camera_y;
u8 room_bg_origin_x;
u8 room_bg_origin_y;

u8 room_paused;   // also held by the Boss Rush title band (rush_card.c)
u8 room_resume_flag;   // set by room_request_resume: skip procgen next enter
// A moving champion keeps the two-axis camera on the combined banked
// follow/project path. Once both positions are stable, wide fields use the
// resident entity projector and avoid a needless far call every idle frame.
static u8 camera_player_x;
static u8 camera_player_y;
static u8 camera_follow_ticks;
// Active VBlanks below one whole second. Keep this across pack/map visits so
// menu tapping cannot erase time; g_vbl_ticks itself is cleared on re-entry so
// time spent reading those screens remains paused.
u8 room_run_clock_fraction;
// Secret door opened by shooting a cracked wall this room (0xFF = none).
// File scope so the seal renderer and the unseal pass can see the same gap.
u8 secret_door_x;
u8 secret_door_y;
u8 secret_door_x2;   // secret doors open as a 2-tile pair
u8 secret_door_y2;   // (the wide feet box needs 16px)
// Frames of the first Road Echo reveal before the greeting box opens.
static u8 companion_greeting;
// Block-push state: current lean direction + how long it's been held.
u8 room_push_dir;
u8 room_push_timer;
// Stage-entry reveal: first room of each new stage fades in from dimmed
// palettes over ~half a second. room_stage_seen tracks the last stage revealed.
// 0xFF means none. Index 0 is Crystal Caverns, so a BSS zero looked like
// "already loaded" and a cold continue past that dungeon's first room
// skipped palette 6 and the stage sprite tiles. Title CONTINUE resets it too:
// the title rewrote OBJ 6/7 and the sprite atlas, so a warm continue after a
// death in the same stage otherwise kept OBJ 6 black (#425).
u8 room_stage_seen = 0xFF;
u8 stage_fade;

// Room-clear chime: hostiles seen alive this room (reset on every room
// generation so walking into an empty room never false-fires the chime).
static u8 hostiles_prev;
static u8 hostiles_now;
static u8 door_bump_cd;
static u8 boss_threshold_warned;
static u8 shop_offer_visible;
// Set once when a room is generated.  Price proximity must never put a
// 32-entity scan on ordinary bullet-hell frames that cannot contain a ware.
static u8 room_has_shop_wares;
// The same room-role cache keeps contextual A from scanning 32 entities on
// every turbo shot in ordinary combat. Only towns, shops, and authored turn
// courts can contain a speaker.
u8 room_has_speakers;   // ferry_room.c sets it for its guide
#define OAM_MAJOR_REWARD_ICON    39
// Frames remaining in the frozen Zelda-style key-lift tableau. The dialogue
// follows only after this reaches zero, so its copy never competes with art.
u8 room_major_reward_pending;
u8 room_major_reward_icon;
u16 room_secret_loot_timer;
// These are run-scoped, not room-scoped: passive trickles should retain their
// partial progress through doors/menus, but player_clear resets them before a
// brand-new champion is initialized.
static u8 mp_regen;
static u16 hp_regen;
u8 room_combat_sealed;
u8 room_sigil_status;

// Screen shake (BG scroll wiggle; the WINDOW HUD stays put). Set by
// combat via room_shake() on boss kills / player hits.
u8 shake_timer;
u8 shake_mag;
// A contextual altar press owns A until it is physically released. The live
// room rewrite spans several VBlanks; without this latch, turbo fire resumes
// after the animation and can immediately strike the same altar a second time.
static u8 law_action_latch;
extern u8 shop_buy_a_latch;

extern u8 dungeon_law_toggle_pending;

static void room_finish_law_toggle(void) {
    dungeon_law_toggle_pending = 0;
    shake_mag = 2;
    if (shake_timer < 22) shake_timer = 22;
    sfx_play(SFX_PUZZLE);
    sram_save_run();
}

// Death sequence: frames left in the fall-down beat before GAMEOVER.
u8 death_timer;

// Dodge dash (double-tap a direction): a fast i-frame lunge on a short
// cooldown. room_tap_dir/room_tap_age detect the double-tap; room_dash_timer
// runs the lunge; room_dash_cd gates re-use. Global so player_clear_fields
// can start each champion with none of it in flight (#426).
u8 room_tap_dir;       // last freshly-pressed cardinal ('L'/'R'/'U'/'D')
u8 room_tap_age;       // frames since that press
u8 room_dash_timer;    // frames left in the current dash
u8 room_dash_cd;       // cooldown before the next dash
i8 room_dash_dx, room_dash_dy;
// HP loss owns a short authored recoil pose. Keep it separate from iframes:
// room entry, shields, and a dodge dash may all grant safety without falsely
// making the champion look injured.
u8 room_hurt_pose_ticks;
// Keep pose choice out of the four-sprite OAM hot path. Motion owns the
// cached base until a hurt/ascended pose temporarily locks it.
u8 room_player_pose_base;
u8 room_player_pose_locked;
// Room transitions grant real invulnerability so a generated arrival cannot
// immediately trade into a hostile. It is safety rather than damage, so it
// must not inherit the alternating invisible damage-flicker.
static u8 arrival_sprite_grace;
// Spirit Convergence lasts 135 eighth-second ticks (~18 seconds). Keeping the
// timer here avoids inflating suspend-save payloads; ordinary room transitions
// do not reset it.
u8 room_transform_ticks;
// Surge Spark lasts 120 eighth-second beats (about 15 seconds). It is room
// runtime state, like Spirit Convergence, rather than permanent save data.
u8 room_weapon_surge_ticks;
// #1361: the surge and transform beat, 0..59, one step per pass that reaches
// the weapons block. Both timers tick when it is a multiple of 8: 8 ticks per
// 60 passes, i.e. today's 7.5-frame tick at one frame a pass (Grand Surge 160
// = 20 s), but slowdown no longer moves them. They used to key off the run
// clock's frame fraction, so a 2-frame pass ran them twice as fast.
static u8 room_beat_pass;
// South matches the champion's room-entry facing. Hold Aim fires this after
// the D-pad is released; a later direction replaces it and then sticks.
u8 player_aim_dir = 4;
// Allow five staggered release samples (~84 ms at one pass per frame).
// The countdown ticks before the retained heading is checked.
#define AIM_RELEASE_GRACE 6
u8 aim_release_grace;
// Continue drops the player straight into the suspended room, with no
// walk-in vignette to orient them. The title arms this hold; every hostile
// stands still until it drains (#472). Hero i-frames are unchanged.
u8 room_continue_hold;

// These timers are hot only while a B effect is visibly active. Keep their
// cheap per-frame bookkeeping beside room_tick in bank 1; a far call into the
// cold Will-art bank every marked frame measurably reduced Corvin's cartridge
// action rate. Projectile creation remains banked and occurs only every 16th
// swarm beat.
static void room_update_signatures(void) {
    if (will_corvin_mark_ticks) {
        u8 slot = will_corvin_mark_slot;
        if (player.class_id != 2 || slot >= MAX_ENTITIES
            || !(entities[slot].flags & EF_ACTIVE)
            || entities[slot].type != ENT_ENEMY) {
            will_corvin_mark_ticks = 0;
            will_corvin_mark_slot = 0xFF;
        } else {
            will_corvin_mark_ticks--;
            if ((will_corvin_mark_ticks & 0x0F) == 0)
                fx_spawn(SPR_FX_IMPACT, 6,
                    (i16)FIX8_TO_INT(entities[slot].x),
                    (i16)FIX8_TO_INT(entities[slot].y), 7);
            // Two follow-up ravens dive toward the target's current position.
            // This stays a focused mark instead of B's old miniature MAX fan.
            if (will_corvin_mark_ticks == 128
                || will_corvin_mark_ticks == 64) {
                i16 dx = (i16)(FIX8_TO_INT(entities[slot].x) + 4)
                    - (i16)(player.x + 8);
                i16 dy = (i16)(FIX8_TO_INT(entities[slot].y) + 4)
                    - (i16)(player.y + 8);
                u16 ax = dx < 0 ? (u16)-dx : (u16)dx;
                u16 ay = dy < 0 ? (u16)-dy : (u16)dy;
                u8 dir;
                u8 shot;
                if (ax > (ay << 1)) dir = dx < 0 ? 6 : 2;
                else if (ay > (ax << 1)) dir = dy < 0 ? 0 : 4;
                else if (dx >= 0) dir = dy < 0 ? 1 : 3;
                else dir = dy < 0 ? 7 : 5;
                shot = projectile_spawn_player(dir8_dx[dir], dir8_dy[dir],
                    will_corvin_mark_damage, PROJ_SHURIKEN);
                if (shot != 0xFF) {
                    entities[shot].hp = 1;
                    entities[shot].hitbox = 0x99;
                }
            }
        }
    }

    if (will_vespine_swarm_ticks) {
        if (player.class_id != 4) {
            will_vespine_swarm_ticks = 0;
        } else {
            u8 shot;
            will_vespine_swarm_ticks--;
            if (will_vespine_swarm_ticks
                && (will_vespine_swarm_ticks & 0x0F) == 0) {
                shot = projectile_spawn_player(
                    dir8_dx[will_vespine_swarm_dir],
                    dir8_dy[will_vespine_swarm_dir],
                    will_vespine_swarm_damage, PROJ_SPIKE);
                if (shot != 0xFF) entities[shot].hp = 1;
                will_vespine_swarm_dir =
                    (u8)((will_vespine_swarm_dir + 3) & 7);
            }
        }
    }
}

void room_reset_passive_timers(void) BANKED {
    mp_regen = 0;
    hp_regen = 0;
}

static void room_clock_consume(void) {
    u8 elapsed = g_vbl_ticks;
    g_vbl_ticks = 0;
    room_run_clock_fraction = (u8)(room_run_clock_fraction + elapsed);
    while (room_run_clock_fraction >= 60) {
        room_run_clock_fraction = (u8)(room_run_clock_fraction - 60);
        // #1910: the win's clock stops at the kill, not when his floor is back.
        if (run_state.run_timer < 65535 && !(run_state.victory && sky_room != SKY_OFF))
            run_state.run_timer++;
    }
}

// Stage themes now live in the Rust content layer (content/src/stages.rs)
// and arrive as generated BGR555 tables: stage_pal (stage_pal.c, #1465) / boss_stage_pal /
// stage_pal_crack / stage_names (see src/generated/stages.h). Invalid
// colors or a wrong stage count fail at cargo build, never here.

static u8 room_stage(void) {
    // Endless descent (10th+ boss): the nine themes cycle again —
    // Crystal Caverns at double power, and on down. Stats stay maxed
    // (procgen clamps power separately); this drives look + music.
    u8 s = run_state.bosses_beaten;
    // A Riftwild is a regional place shared by three dungeons. Keep its
    // palette and score stable across return trips even as enemy pressure and
    // the active gate advance with the cleared-boss count.
    if (run_state.world_mode)
        return (s >= 7) ? 6 : (s >= 4) ? 3 : 0;
    // bosses_beaten is incremented on the killing blow.  The cleared arena
    // still belongs to the boss just defeated until its exit is crossed.
    if (run_state_was_cleared_boss()) s--;
    return (s < N_STAGES) ? s : (u8)(s % N_STAGES);
}

// Penta Dragon's memorable giants are arenas as much as sprites. The GBC has
// only 40 hardware sprites and the existing 32x32 weak point already uses 16,
// so all nine authored bosses project larger bodies into the BG plane.
// The body is visual/lore space—only the mobile OBJ core is vulnerable or
// collidable.
// Store availability is a room property, not an every-frame discovery job.
// This is refreshed on both full room entry and the in-place door/portal
// regeneration paths.
static u8 room_state_has_shop_wares(void) {
    return run_state_is_shop()
        // The Cartographer sells a Chart in the arrival square too. Keep all
        // town shelves on the same proximity-HUD path so no paid ware looks
        // like a mysterious loose pickup.
        || RUN_ROOM_IS_TOWN(run_state.room_counter);
}

static void room_refresh_shop_wares(void) {
    room_has_shop_wares = room_state_has_shop_wares();
    // A secret room may hold the Veil Trader, who answers A like any
    // merchant (#295). An ordinary cache has nobody near, so A still fires.
    room_has_speakers = run_state.world_mode || room_has_shop_wares
        || run_state.secret_pending || rime_live == 3
        || (!run_state.world_mode && !run_state_is_boss_room()
            && (run_state_dungeon_local() == 5
                || run_state_dungeon_local() == 11
                || run_state_dungeon_local() == 17
                || run_state_dungeon_local() == 23));
}

// Kept out of room_tick deliberately. SDCC otherwise hoists the pressed-A
// test and its temporary storage above both weapon branches, charging every
// idle/bullet-hell frame for a feature that only matters while A is down.
static u8 room_try_begin_dialog(u8 pressed) {
    u8 speaker_kind, speaker_topic;
    if (!(pressed & J_A) || !room_has_speakers) return 0;
    if (!pickup_nearby_speaker(&speaker_kind, &speaker_topic)) return 0;
    dialog_prepare(speaker_kind, speaker_topic);
    return 1;
}

// Slot 125 is intentionally multiplexed: merchant rooms need the proximity
// callout, while all other dungeon rooms may use the Dread Bell silhouette.
// Both full screen entry and in-place door/portal regeneration must come
// through this helper; otherwise a prior room's tile data can leak forward.
void room_load_dynamic_fx_identity(void) BANKED;

static void room_load_town_resident_identity(void) {
    if (!RUN_ROOM_IS_TOWN(run_state.room_counter)) return;
    // The Bellkeeper borrows the apothecary's slot on arrival. Restore the
    // ordinary resident atlas on every town screen first, then apply only
    // the screen-local identities below so a craft-quarter apothecary can
    // never inherit the bell art after a lateral transition.
    tiles_load_pickup_sprites();
    tiles_load_town_waykeeper_sprite();
    if (run_state.world_return_screen == TOWN_ARRIVAL) {
        tiles_load_town_bellkeeper_sprite();
        tiles_load_town_lorekeeper_sprite();
        tiles_load_town_lore_callout_sprite();
    }
}

// Stage-specific OBJ identity is independent of the shared enemy/player
// tiles. In-place room transitions must refresh it explicitly; otherwise the
// stage-0 Colossus art and tint remain resident for the entire run.
#if 0
static void room_load_stage_obj_identity(void) {
    u8 stage = room_stage();
    palette_obj_load(6, boss_stage_pal[stage]);
    tiles_load_miniboss(stage);
    tiles_load_boss_big(stage);
}

static void play_stage_music(void) {
    u8 stage = room_stage();
    // Riftwild is the connective world, not another room in the dungeon just
    // cleared. Its title-linked expedition score persists across every open
    // field seam and yields only at a portal, village, or Colossus boundary.
    if (run_state.world_mode) {
        if (music_track_id != MUSIC_RIFTWILD) music_play_riftwild();
        return;
    }
    // Villages are a pacing release between regions, not the foyer of the
    // next dungeon. Give them their own complete score; leaving through the
    // north gate then necessarily selects and restarts the upcoming stage.
    if (RUN_ROOM_IS_TOWN(run_state.room_counter)) {
        if (RUN_TOWN_DUSKWILD()) {
            if (music_track_id != MUSIC_HOLLOW_RIFTWILD)
                music_play_hollow_riftwild();
        } else if (music_track_id != MUSIC_VILLAGE) music_play_village();
        return;
    }
    // Doorways within a stage must not reset the exploration loop.  Besides
    // sounding repetitive, the reset made a long room-to-room trek feel like
    // a string of disconnected screens.  A real track change (boss exit,
    // world gate, new stage) still takes effect immediately below.
    if (music_track_id == stage) return;
    music_stage_number = stage;
    music_play_stage();
}

static void play_boss_music(void) {
    u8 stage = (u8)(run_state.bosses_beaten % MUSIC_STAGE_COUNT);
    if (music_track_id == (u8)(MUSIC_BOSS_BASE + stage)) return;
    music_stage_number = stage;
    music_play_boss();
}
#endif

// Crawler (enemy) palette — blue, with one accent
static const u16 crawler_palette[4] = {
    BGR555( 0,  0,  0),
    BGR555( 8, 12, 28),
    BGR555( 4,  6, 20),
    BGR555(20, 24, 31),
};

// Skeleton — bone white (OBJ palette 0)
static const u16 skeleton_palette[4] = {
    BGR555( 0,  0,  0),
    BGR555(28, 28, 26),
    BGR555(13, 13, 15),
    BGR555(30, 20, 18),
};

// Orc — moss green (OBJ palette 7)
static const u16 orc_palette[4] = {
    BGR555( 0,  0,  0),
    // Green enemies must still read over Verdant Hollow's moss floor. Keep
    // the identity, but push its lit face beyond the BG's brightest green,
    // deepen the outline, and retain a warm complementary feature colour.
    BGR555(21, 31, 10),
    BGR555( 2,  7,  3),
    BGR555(31, 22,  6),
};

// (Per-stage large-boss palettes now come from the generated stage
// tables — boss_stage_pal in stages.h.)

// Bullet palette — bright gold
static const u16 bullet_palette[4] = {
    BGR555( 0,  0,  0),
    BGR555(31, 24,  0),
    BGR555(28, 16,  0),
    BGR555(31, 31,  4),
};

// Heart pickup palette (red). Color 3 is unused by the heart sprite —
// it doubles as the Bomber's lit fuse and the weapon orb's glow core.
static const u16 heart_palette[4] = {
    BGR555( 0,  0,  0),
    BGR555(31, 12, 12),
    BGR555(16,  4,  4),
    BGR555(31, 26,  6),
};

// Coin pickup palette (gold)
static const u16 coin_palette[4] = {
    BGR555( 0,  0,  0),
    BGR555(31, 24,  4),
    BGR555(18, 12,  0),
    BGR555(31, 31, 14),
};

static u8 hidden_walk_at(u8 tx, u8 ty) {
    return room_hidden_secret_kind == HIDDEN_SECRET_WALK
        && ((tx == room_hidden_secret_x && ty == room_hidden_secret_y)
            || (tx == room_hidden_secret_x2 && ty == room_hidden_secret_y2));
}

// #1166: the step check (is_walkable_at, the full-body obstacles and the
// six-point feet/body samples) lives in room_step.c (bank 30); bank 1 had
// no room for its cell dedupe.
static u8 player_step_allowed(i16 nx, i16 y) {
    return room_player_step_allowed(nx, y);
}

// The Sword Dive (bank 32) walks the same collision contract.
u8 room_step_ok(i16 x, i16 y) BANKED {
    return player_step_allowed(x, y);
}

static u8 room_is_arena(void) {
    return !room_is_outdoor()
        && (run_state_is_boss_room() || run_state_was_cleared_boss());
}

static u8 room_is_outdoor(void) {
    return (run_state.world_mode || RUN_ROOM_IS_TOWN(run_state.room_counter)) ? 1 : 0;
}

static void room_load_environment_palettes(void) {
    if (room_is_outdoor()) {
        riftwild_load_world_palettes(0);
    } else {
        u16 sp[4][4];
        stage_pal_get(room_stage(), sp);
        palette_bg_load(BGPAL_FLOOR,
            room_is_arena() ? boss_arena_floor_palette : sp[0]);
        palette_bg_load(BGPAL_WALL, sp[1]);
        palette_bg_load(BGPAL_CRYSTAL, sp[2]);
        palette_bg_load(BGPAL_DOOR, sp[3]);
        palette_bg_load(BGPAL_CRACK, stage_pal_crack);
        puzzle_apply_note_palettes(0);
        boss_wreck_reload_palette(0);   // a dead boss's wreck owns 2 (#1443)
    }
}

// Halve each 5-bit channel: pause-dim without storing dim palettes.
static void palette_bg_load_dimmed(u8 slot, const u16 *pal) {
    u16 tmp[4];
    u8 i;
    for (i = 0; i < 4; ++i) tmp[i] = (u16)((pal[i] >> 1) & 0x3DEF);
    palette_bg_load(slot, tmp);
}

static void room_apply_pause_palettes(u8 dim) {
    u16 sp[4][4];
    if (room_is_outdoor()) {
        riftwild_load_world_palettes(dim);
        return;
    }
    stage_pal_get(room_stage(), sp);
    if (dim) {
        palette_bg_load_dimmed(BGPAL_FLOOR,
            room_is_arena() ? boss_arena_floor_palette : sp[0]);
        palette_bg_load_dimmed(BGPAL_WALL,    sp[1]);
        palette_bg_load_dimmed(BGPAL_CRYSTAL, sp[2]);
        palette_bg_load_dimmed(BGPAL_DOOR,    sp[3]);
    } else {
        palette_bg_load(BGPAL_FLOOR,
            room_is_arena() ? boss_arena_floor_palette : sp[0]);
        palette_bg_load(BGPAL_WALL,    sp[1]);
        palette_bg_load(BGPAL_CRYSTAL, sp[2]);
        palette_bg_load(BGPAL_DOOR,    sp[3]);
    }
    puzzle_apply_note_palettes(dim);
    boss_wreck_reload_palette(dim);   // a dead boss's wreck owns 2 (#1443)
}

void room_reload_crystal_palette(void) BANKED {
    u16 row[4];
    if (room_is_outdoor()) return;
    stage_pal_get_row(room_stage(), 2, row);
    palette_bg_load(BGPAL_CRYSTAL, row);
    boss_wreck_reload_palette(0);
}

void room_status_blind_visual(u8 blind) BANKED {
    // #1294: Blind no longer darkens the room; it hides enemies instead
    // (game/blind_hide.h). Callers still use this as "put the room's own
    // palettes back", which is all it does now.
    (void)blind;
    room_apply_pause_palettes(0);
}

// Single-tile rewrite (tile + attr) at the top of vblank.
static void room_set_tile_vbl(u8 tx, u8 ty, u8 t, u8 attr) {
    if (ty < ROOM_H) {
        if (tx < ROOM_W) room_tilemap[ty][tx] = t;
        else room_world_extension[ty][tx - ROOM_W] = t;
    } else {
        room_world_bottom[ty - ROOM_H][tx] = t;
    }
    wait_vbl_done();
    VBK_REG = 0;
    set_bkg_tiles(ROOM_BG_MAP_X(tx), ROOM_BG_MAP_Y(ty), 1, 1, &t);
    VBK_REG = 1;
    set_bkg_tiles(ROOM_BG_MAP_X(tx), ROOM_BG_MAP_Y(ty), 1, 1, &attr);
    VBK_REG = 0;
}

#if 0
void room_break_crystal(u8 tx, u8 ty) BANKED {
    // Shatter a crystal tile: floor it, ~25% of shards hold a +1 MP wisp
    // (crystals are the world's mana nodes).
    if (tx >= (u8)(room_world_width >> 3)
        || ty >= (u8)(room_world_height >> 3)) return;
    if (room_tile_at_px((i16)tx << 3, (i16)ty << 3)
        != BGT_CRYSTAL) return;
    room_set_tile_vbl(tx, ty, BGT_FLOOR, BGPAL_FLOOR);
    sfx_play(SFX_HIT);
    if (rng_next_u8() < 64) {
        pickup_spawn_mp(FIX8((i16)tx * 8), FIX8((i16)ty * 8));
    }
    stage_event_on_crystal_break(tx, ty);
}

void room_break_pot(u8 tx, u8 ty) BANKED {
    // Smash a pot: floor it and roll a drop (heart / coin / nothing).
    if (tx >= (u8)(room_world_width >> 3)
        || ty >= (u8)(room_world_height >> 3)) return;
    if (room_tile_at_px((i16)tx << 3, (i16)ty << 3) != BGT_POT) return;
    room_set_tile_vbl(tx, ty, BGT_FLOOR, BGPAL_FLOOR);
    sfx_play(SFX_HIT);
    {
        u8 r = rng_next_u8();
        if (r < 0x50)      pickup_spawn(PICKUP_HEART_HALF,
                               FIX8((i16)tx * 8), FIX8((i16)ty * 8));   // 31%
        else if (r < 0xC0) pickup_spawn(PICKUP_COIN_1,
                               FIX8((i16)tx * 8), FIX8((i16)ty * 8));   // 44%
        // else nothing (25%)
    }
}
#endif

u8 room_elemental_tile(u8 tx, u8 ty, u8 element) BANKED {
    u8 tile;
    u8 significant = 0;
    if (tx >= (u8)(room_world_width >> 3)
        || ty >= (u8)(room_world_height >> 3)) return 0;
    tile = room_tile_at_px((i16)tx << 3, (i16)ty << 3);
    // Fire clears solid wild growth into searchable rubble. Ice bridges a
    // spike bed. Lightning can throw an authored phase switch from range.
    if ((element & 1) && tile == BGT_TREE) {
        room_set_tile_vbl(tx, ty, BGT_RUBBLE, BGPAL_CRACK);
    } else if ((element & 2) && tile == BGT_SPIKES) {
        room_set_tile_vbl(tx, ty, BGT_FLOOR2, BGPAL_CRYSTAL);
    } else if ((element & 4) && room_puzzle_kind == PUZZLE_PHASE_SWITCH
               && RUNE_IS_PLATE_TILE(tile)) {
        significant = 1;
        // Unsolved: one plate press. After the phrase is earned, zap
        // remains the remote close/reopen tool (even if currently shut).
        puzzle_phase_switch_hit(tx, ty);
    } else if ((element & 4) && tile == BGT_SWITCH) {
        significant = 1;
        if (dungeon_law_try_toggle_at(tx, ty)) {
            // The law helper owns its full-room animation, persistence, and
            // feedback. Do not add a second shake/chime below.
            return 1;
        } else return 0;
    } else return 0;
    room_shake(1, 8);
    // Burning brush or bridging one spike cell is useful moment-to-moment
    // terrain work, not a solved-secret event. Reserve the long three-note
    // figure for an actual remote switch; repeated wall shots now get the
    // compact impact voice instead of restarting a fanfare every tile.
    sfx_play(significant ? SFX_PUZZLE : SFX_HIT);
    return 1;
}

// room_open_secret lives in secret_merchant.c (bank 24).

// CGB palette attribute per tile id
static u8 attr_for_tile(u8 t) {
    switch (t) {
        case BGT_WALL:
        case BGT_WALL_BOMB:
        case BGT_ARROW_TRAP:
        case BGT_PILLAR:
        case BGT_ROOF:
        case BGT_FENCE:
        case BGT_TREE:
        case BGT_WILD_STONE: return BGPAL_WALL;
        case BGT_WALL_CRACK:
        case BGT_SPIKES:
        case BGT_BOSS_GATE_L:
        case BGT_BOSS_GATE_R:
        case BGT_BOSS_GATE_TOP:
        case BGT_BOSS_GATE_BOTTOM:
            return BGPAL_CRACK;   // amber danger signal
        case BGT_BLOCK:
        case BGT_BLOCK_TR:
        case BGT_BLOCK_BL:
        case BGT_BLOCK_BR:
            return BGPAL_WALL;      // secret cairns blend into the landscape
        case BGT_POT:
        case BGT_SWITCH:
        case BGT_SWITCH_PRESSED: return BGPAL_DOOR; // gold-ish, reads as interactive
        // Spawn sources draw from VRAM bank 1 (#1337); slides and the crate
        // repaint read this table, not room_render's.
        case BGT_SPAWN_LIVE:    return BGA_SPAWN_LIVE;
        case BGT_SPAWN_DORMANT: return BGA_SPAWN_DORMANT;
        case BGT_CRYSTAL:
        case BGT_PORTAL:
        case BGT_WILD_FLOWER:
        case BGT_WILD_WATER: return BGPAL_CRYSTAL;
        case BGT_WILD_STUMP: return BGPAL_DOOR;
        case BGT_DOOR:    return (room_combat_sealed || room_puzzle_locked)
                                  ? BGPAL_CRACK : BGPAL_DOOR;
        case BGT_GRASS:
        case BGT_PATH:    return BGPAL_FLOOR;
        case BGT_COLOSSUS_SCALE:
        case BGT_COLOSSUS_EDGE_L:
        case BGT_COLOSSUS_EDGE_R:
        case BGT_COLOSSUS_HORN:
            return BGPAL_WALL;
        case BGT_COLOSSUS_VOID:
        case BGT_COLOSSUS_RUNE:
        case BGT_COLOSSUS_MAW:
            return BGPAL_CRYSTAL;
        case BGT_COLOSSUS_EYE:
        case BGT_COLOSSUS_FANG:
            return BGPAL_CRACK;
        default:
            // Shop price tags glow amber (crack palette) for readability
            if (t == HUD_COIN || (t >= HUD_DIGIT_0 && t <= HUD_DIGIT_0 + 9)) {
                return BGPAL_CRACK;
            }
            return BGPAL_FLOOR;
    }
}

static u8 room_door_direction(u8 x, u8 y) {
    if (y == 0) return DIR_N;
    if (x == (u8)((room_world_width >> 3) - 1)) return DIR_E;
    if (y == (u8)((room_world_height >> 3) - 1)) return DIR_S;
    if (x == 0) return DIR_W;
    return DIR_NONE;
}

static void room_hold_at_door(u8 dir, u8 sound, u8 shake_frames) {
    if (dir == DIR_N) player.y = 0;
    else if (dir == DIR_S) player.y = (ppos_t)(room_world_height - 16);
    else if (dir == DIR_W) player.x = 0;
    else player.x = (ppos_t)(room_world_width - 16);
    if (door_bump_cd == 0) {
        door_bump_cd = 20;
        sfx_play(sound);
        room_shake(1, shake_frames);
    }
}

static u8 is_forward_boss_door(u8 x, u8 y, u8 tile) {
    u8 dir;
    if (tile != BGT_DOOR || run_state.world_mode
        || RUN_ROOM_IS_TOWN(run_state.room_counter)) return 0;
    dir = room_door_direction(x, y);
    if (dir == DIR_NONE) return 0;
    return run_state_dungeon_neighbor(dir)
        == run_state_boss_room(run_state.bosses_beaten);
}

static u8 attr_for_room_tile(u8 x, u8 y, u8 tile) {
    // The paired phase gate uses ordinary pillar/floor geometry with a
    // persistent dungeon color. This keeps collision simple while making a
    // switch in one room visibly raise/lower the wall in the next.
    if (room_puzzle_kind == PUZZLE_PHASE_GATE
        && y == room_puzzle_visual_y && x >= 4 && x < ROOM_W - 4)
        return (run_state.dungeon_phase & room_puzzle_phase_bit)
            ? BGPAL_CRYSTAL : BGPAL_CRACK;
    return attr_for_tile(tile);
}

// One-shot puzzle payoff shared by hero-pressed and crate-pressed plates.
// The pressure plates are deliberately placed at x=7 or x=12 by procgen:
// opening the matching two-wide north-wall gap therefore never overlaps the
// centered progression door. The result is a real Zelda-style discovery --
// a side passage to the generated secret cache -- instead of a loose coin
// that makes the nearby cairn read as an arbitrary movable prop.
static void activate_switch(u8 tx, u8 ty) {
    // A cairn already occupies the plate when the legitimate solve arrives;
    // do not punch an invisible floor quadrant through its freshly moved art.
    if (room_tilemap[ty][tx] == BGT_SWITCH)
        room_set_tile_vbl(tx, ty, BGT_SWITCH_PRESSED, BGPAL_DOOR);
    room_open_secret(tx, 0);
    sfx_play(SFX_PUZZLE);
}

// A 20-tile room is wider than half the 32-tile BG map, so two complete
// screens cannot simply sit side by side. For an eastward slide, stage the
// first 12 destination columns at map x=20..31; once the first 8 source
// columns have scrolled offscreen, recycle x=0..7 for the remaining columns.
// This is the same streamed-map trick used by hardware-era room scrollers.
// Both axes share the same hidden destination staging. The map lines are
// offscreen (or under the HUD window) and set_bkg_tiles waits for STAT, so
// the LCD stays on (#1029).
static void room_stage_columns(u8 dst_x, u8 src_x, u8 width) {
    u8 y, x, attrs[12];
    for (y = 0; y < ROOM_H; ++y) {
        for (x = 0; x < width; ++x)
            attrs[x] = attr_for_room_tile((u8)(src_x + x), y,
                room_tilemap[y][(u8)(src_x + x)]);
        VBK_REG = 0; set_bkg_tiles(dst_x, y, width, 1, &room_tilemap[y][src_x]);
        VBK_REG = 1; set_bkg_tiles(dst_x, y, width, 1, attrs);
    }
    VBK_REG = 0;
}

static void room_stage_rows(u8 dst_y, u8 src_y, u8 height) {
    u8 row, x, attrs[ROOM_W];
    for (row = 0; row < height; ++row) {
        u8 y = (u8)(src_y + row);
        for (x = 0; x < ROOM_W; ++x)
            attrs[x] = attr_for_room_tile(x, y, room_tilemap[y][x]);
        VBK_REG = 0; set_bkg_tiles(0, (u8)(dst_y + row), ROOM_W, 1, room_tilemap[y]);
        VBK_REG = 1; set_bkg_tiles(0, (u8)(dst_y + row), ROOM_W, 1, attrs);
    }
    VBK_REG = 0;
}

// Slides are blocking room-code loops, so the outer game loop cannot reach
// audio_tick() while they run. Advance the sequencers on each real VBlank;
// otherwise CH2/CH3 sustain one stale note for the entire transition.
static void room_transition_vbl(void) {
    wait_vbl_done();
    audio_tick();
}

// Normalize the streamed map behind the veil so gameplay updates retain
// their straightforward x=0..19 coordinate system after the slide. The
// caller's tail (lcd_veil_down) shows the rebuilt room (#1029).
static void room_slide_settle(void) {
    lcd_veil_up();
    SCX_REG = room_camera_x;
    SCY_REG = room_camera_y;
    room_draw_tilemap();
}

static void room_slide_east(void) {
    u8 y, x, step;
    u8 attrs[12];
    room_stage_columns(20, 0, 12);
    for (step = 1; step <= 20; ++step) {
        if (step == 8) {
            for (y = 0; y < ROOM_H; ++y) {
                for (x = 0; x < 8; ++x)
                    attrs[x] = attr_for_room_tile((u8)(x + 12), y, room_tilemap[y][x + 12]);
                VBK_REG = 0; set_bkg_tiles(0, y, 8, 1, &room_tilemap[y][12]);
                VBK_REG = 1; set_bkg_tiles(0, y, 8, 1, attrs);
            }
            VBK_REG = 0;
        }
        room_transition_vbl();
        SCX_REG = (u8)(step << 3);
    }
    room_slide_settle();
}

// Mirrored westward streamer. Destination columns 8..19 live at x=20..31
// until the camera has moved 96px left; source x=12..19 are then safely
// behind the viewport and become destination columns 0..7.
static void room_slide_west(void) {
    u8 y, x, step;
    u8 attrs[12];
    room_stage_columns(20, 8, 12);
    for (step = 1; step <= 20; ++step) {
        if (step == 12) {
            for (y = 0; y < ROOM_H; ++y) {
                for (x = 0; x < 8; ++x)
                    attrs[x] = attr_for_room_tile(x, y, room_tilemap[y][x]);
                VBK_REG = 0; set_bkg_tiles(12, y, 8, 1, room_tilemap[y]);
                VBK_REG = 1; set_bkg_tiles(12, y, 8, 1, attrs);
            }
            VBK_REG = 0;
        }
        room_transition_vbl();
        SCX_REG = (u8)(0 - (i16)(step << 3));
    }
    room_slide_settle();
}

// Vertical rooms are 17 tiles high, leaving 15 free map rows. Stage those
// first, then recycle the two source rows once the scroll has carried them
// offscreen. The HUD is a WINDOW layer, so it remains fixed during the slide.
static void room_slide_south(void) {
    u8 y, x, step, attrs[ROOM_W];
    room_stage_rows(17, 0, 15);
    for (step = 1; step <= 17; ++step) {
        if (step == 2) {
            for (y = 15; y < 17; ++y) {
                for (x = 0; x < ROOM_W; ++x)
                    attrs[x] = attr_for_room_tile(x, y, room_tilemap[y][x]);
                VBK_REG = 0; set_bkg_tiles(0, (u8)(y - 15), ROOM_W, 1, room_tilemap[y]);
                VBK_REG = 1; set_bkg_tiles(0, (u8)(y - 15), ROOM_W, 1, attrs);
            }
            VBK_REG = 0;
        }
        room_transition_vbl();
        SCY_REG = (u8)(step << 3);
    }
    room_slide_settle();
}

static void room_slide_north(void) {
    u8 y, x, step, attrs[ROOM_W];
    room_stage_rows(17, 2, 15);
    for (step = 1; step <= 17; ++step) {
        if (step == 2) {
            for (y = 0; y < 2; ++y) {
                for (x = 0; x < ROOM_W; ++x)
                    attrs[x] = attr_for_room_tile(x, y, room_tilemap[y][x]);
                VBK_REG = 0; set_bkg_tiles(0, (u8)(y + 15), ROOM_W, 1, room_tilemap[y]);
                VBK_REG = 1; set_bkg_tiles(0, (u8)(y + 15), ROOM_W, 1, attrs);
            }
            VBK_REG = 0;
        }
        room_transition_vbl();
        SCY_REG = (u8)(0 - (i16)(step << 3));
    }
    room_slide_settle();
}

static void place_player_sprite(void) {
    // 16x16 player metasprite — 4 OAM slots, anchored at (x+8, y+16) per GBDK
    if (!room_major_reward_pending && arrival_sprite_grace == 0
        && player.iframes > fight_soak_quiet   // #1645: not a block's
        && (player.iframes & 0x04)) {
        move_sprite(0, 0, 0);
        move_sprite(1, 0, 0);
        move_sprite(2, 0, 0);
        move_sprite(3, 0, 0);
    } else {
        u8 sx = (u8)((i16)player.x - room_camera_x + 8);
        u8 sy = (u8)((i16)player.y - room_camera_y + 16);
        // Pose band + facing pick the view (hero_dir.c): the active hero's
        // down/side/up frames sit in its own and inactive heroes' slots.
        u16 pose = hero_pose(room_player_pose_base);
        u8 base = HERO_POSE_TILE(pose);
        u8 prop = 0x01;
        u8 flip = 0;
        // Conditions pulse rather than permanently erasing hero identity.
        if (player_status_kind != QSTATUS_NONE && (entity_anim_counter & 0x08))
            prop = status_player_palette_prop();
        // Side views face right: mirror them (columns swapped) facing west so
        // the snout or beak leads (#504), the Convergence walk included (#567).
        if (HERO_POSE_FLIP(pose)) {
            flip = 1;
            prop |= S_FLIPX;
        }
        set_sprite_tile(0, (u8)(base + flip));
        set_sprite_tile(1, (u8)(base + (flip ^ 1)));
        set_sprite_prop(0, prop);
        set_sprite_prop(1, prop);
        move_sprite(0, sx,         sy);
        move_sprite(1, (u8)(sx+8), sy);
        if (room_transform_ticks && (player.anim_frame & 0x80)) {
            // Spirit Convergence used to lock all five heroes to one static
            // 16x16 pose, making their powered forms glide. Animate only the
            // two feet: front and back views mirror-swap this lower strip for
            // the opposite step, side views stride then pass (#567).
            room_draw_ascended_walk_lower(
                HERO_POSE_SLOT(base, room_player_pose_base),
                player.anim_frame, prop,
                base, (u8)((u8)(pose >> 8) & 3u));
        } else {
            set_sprite_tile(2, (u8)(base + 2 + flip));
            set_sprite_tile(3, (u8)(base + 3 - flip));
            set_sprite_prop(2, prop);
            set_sprite_prop(3, prop);
        }
        move_sprite(2, sx,         (u8)(sy+8));
        move_sprite(3, (u8)(sx+8), (u8)(sy+8));
    }
    // Tide Raft under the feet, or Picsean's swim pose, while on water.
    water_ride_place();
}

// #313: hold the key over the head the player actually sees. It is anchored
// to the champion's own top-left OAM entry, not to a second camera sum, and
// placed again at the end of room_draw(): in a large room the camera keeps
// following during the ceremony and room_draw re-projects the hero after the
// tableau, which left the key behind, beside the head. It floats 3-4 px
// clear of the crown so antennae, crests and ears never seem to hold it.
static void room_place_major_reward_icon(void) {
    set_sprite_tile(OAM_MAJOR_REWARD_ICON, room_major_reward_icon);
    set_sprite_prop(OAM_MAJOR_REWARD_ICON, 0x06);
    move_sprite(OAM_MAJOR_REWARD_ICON, (u8)(shadow_OAM[0].x + 4),
        (u8)(shadow_OAM[0].y - 12
            + ((room_major_reward_pending & 0x10) ? 0 : 1)));
}

static void room_draw_major_reward_tableau(void) {
    // Freeze actors exactly where the Sigil was claimed, but retain the live
    // room as the backdrop. The current class's raised-arm atlas occupies its
    // normal four tiles until dialogue resume reloads the complete room art.
    // #1175: a VBlank can show this build (the Sigil claim's coin and spark
    // burst put 18 OBJs on a line), so it is guarded and capped as
    // room_draw's is (entity_draw_all then leaves both to us).
    oam_cap_begin();
    entity_draw_all();
    place_player_sprite();
    room_place_major_reward_icon();
    oam_cap_end();
}

static u8 room_scroll_x(void) {
    return (u8)((room_bg_origin_x << 3) + room_camera_x);
}

static u8 room_scroll_y(void) {
    return (u8)((room_bg_origin_y << 3) + room_camera_y);
}

// Cold direction decoder is shared by weapon edges only. Keeping it in the
// new feature bank recovers emergency headroom in the always-hot room bank.
u8 room_input_dir8(u8 keys, u8 facing) BANKED;
extern u8 player_penta_aim;

void room_enter(void) {
    g_vbl_ticks = 0;   // run clock: don't count time spent off-room
    // Rebuild behind a black LCD-on veil, not a white LCD-off screen (#1029).
    lcd_veil_up();
    VBK_REG = 0;
    room_paused = 0;
    // Solmar's arena wears the last stage's walls each time it is loaded.
    if (duel_on) run_state.bosses_beaten = BOSSES_TO_WIN - 1;
    if (!room_resume_flag) {
        room_bg_origin_x = room_bg_origin_y = 0;
        room_major_reward_pending = 0;
        room_secret_loot_timer = 0;
    }

    room_load_environment_palettes();
    palette_obj_load(0, skeleton_palette);
    palette_obj_load(2, bullet_palette);
    palette_obj_load(3, crawler_palette);
    palette_obj_load(4, heart_palette);
    palette_obj_load(5, coin_palette);
    palette_obj_load(7, orc_palette);

    gate_boulder_room_reset();
    tiles_load_dungeon_bg();              // authored dungeon tileset (slot 0 = void)
    tiles_apply_passable_boulder();
    tiles_load_switch_pressed();
    tiles_load_boss_cue_bg();             // unmistakable sanctuary threshold
    // District, directive, and return-echo cards share this tiny alphabet.
    // Load it on every room entry: previously a dungeon reached without an
    // outdoor atlas could draw arbitrary old BG art instead of its callout.
    tiles_load_area_labels();
    if (run_state_is_boss_room() || run_state_was_cleared_boss()) {
        tiles_load_arena_floor();          // calm plane beneath the giant
        tiles_load_colossus_bg(room_stage()); // phase-specific projection atlas
    }
    tiles_load_pickup_sprites();
    if (solmar_swap_from) solmar_swap_settle();   // #1767
    tiles_load_all_class_sprites();       // 5 × 16x16 player metasprites (slots 0..19)
    // The active hero's other two views go into the inactive heroes' slots.
    tiles_load_hero_dir_atlas(player.class_id);
    solmar_art_load();                    // Solmar's poses over his slot
    tiles_load_all_enemy_sprites();       // small, specialist, and bruiser art
    if (RUN_ROOM_IS_TOWN(run_state.room_counter)) {
        room_load_town_resident_identity();
    }

    hud_init();
    hud_show();
    shop_offer_visible = 0;
    room_has_shop_wares = 0;
    room_has_speakers = 0;
    hud_clear_offer();

    // Player metasprite — 4 tiles starting at class-specific base
    {
        u8 base = (u8)(SPR_CLASS_BASE + (u8)(player.class_id * SPR_CLASS_STRIDE));
        set_sprite_tile(0, (u8)(base + 0));    // TL
        set_sprite_tile(1, (u8)(base + 1));    // TR
        set_sprite_tile(2, (u8)(base + 2));    // BL
        set_sprite_tile(3, (u8)(base + 3));    // BR
        set_sprite_prop(0, 0x01);
        set_sprite_prop(1, 0x01);
        set_sprite_prop(2, 0x01);
        set_sprite_prop(3, 0x01);
    }
    player.facing        = FACE_S;
    aim_release_grace    = 0;
    player.fire_cooldown = 0;
    player.anim_frame    = 0;
    room_hurt_pose_ticks = 0;
    room_player_pose_locked = room_transform_ticks ? 1 : 0;
    room_player_pose_base = room_transform_ticks
        ? SPR_CLASS_ASCENDED_BASE : SPR_CLASS_BASE;

    if (room_resume_flag) {
        // Returning from the pack screen: keep the existing tilemap, entities
        // and player position — just redraw. Do NOT regenerate or restart music.
        room_resume_flag = 0;
        room_refresh_shop_wares();
        room_load_dynamic_fx_identity();
        puzzle_spawner_resume_art();
        // #1378 rails (bank-1 BG 109..110); a live fault line (#1382)
        // goes back to idle, since the redraw below wipes its warning.
        trap_set_piece_resume();
        warp_rift_resume();
        // That reload puts the odd shot art back over the bar's bank-1
        // tiles (245..250); hide the bar so the next sweep re-uploads it.
        boss_bar_on = 0;
        puzzle_load_note_palettes();
        room_draw_tilemap();
        mire_roots_redraw();
        // The resume loaders and room_draw_tilemap put bank-0 attributes and
        // the environment palettes over Hexa Dragmar's carapace (its art is
        // in bank 1): stamp the sanctum's look back, as its entry does.
        if (hexa_boss_active) hexa_refresh_attrs();
        if (duel_on) duel_stamp();
        // #1175: a VBlank can show this build before room_draw's first one,
        // so it is guarded and capped as room_draw's is.
        oam_cap_begin();
        entity_draw_all();
        place_player_sprite();
        oam_cap_end();
        SCX_REG = room_scroll_x();
        SCY_REG = room_scroll_y();
        status_player_refresh_visual();
        // Music kept running through the pack screen (room_exit no longer stops
        // it), so there's nothing to restart here — resume is seamless.
        SHOW_BKG;
        lcd_veil_down_sprites();
        // Pack tools are queued across the screen swap. Resolve the one-shot
        // action only after the restored room is visible; doing this from the
        // per-frame tick made every ordinary room frame pay a far-call tax.
        dungeon_tools_apply_pending();
        return;
    }

    // A brand-new run owns a brand-new fractional clock. Normal room changes
    // retain it so transition screens cannot shave partial seconds either.
    if (run_state.room_counter == 0 && run_state.run_timer == 0) {
        room_run_clock_fraction = 0;
        room_beat_pass = 0;          // #1361: a new run, a new beat phase
    }

    player.iframes       = 0;

    // Select audio before the banked generator. The destination counter is
    // already authoritative, while post-bcall audio calls are unreliable on
    // this SDCC build (and previously collapsed later stages to track 0).
    if (run_state_is_boss_room() || duel_on
        || ((run_state.dungeon_puzzles & RUN_HEXA_SANCTUM_BIT)
            && run_state.bosses_beaten == BOSSES_TO_WIN)) {
        play_boss_music();
    } else {
        play_stage_music();
    }

    // A previous room's root overlay is not part of the new tilemap.
    mire_roots_clear();
    // Hidden sanctum: one locked screen, no procgen, no stage advance.
    if (duel_on || ((run_state.dungeon_puzzles & RUN_HEXA_SANCTUM_BIT)
        && run_state.bosses_beaten == BOSSES_TO_WIN)) {
        tiles_load_colossus_bg(8);
        if (duel_on) room_load_stage_obj_identity();
        room_load_dynamic_fx_identity();
        if (duel_on) { hexa_boss_clear(); duel_room_enter(); }
        else hexa_sanctum_enter();
        room_draw_tilemap();
        if (duel_on) duel_stamp();
        else hexa_refresh_attrs();
        place_player_sprite();
        arrival_sprite_grace = 60;
        hostiles_prev = 0;
        hostiles_now = 0;
        boss_threshold_warned = 0;
        sram_save_run();
        status_player_refresh_visual();
        SHOW_BKG;
        lcd_veil_down_sprites();
        return;
    }

    hexa_boss_clear();
    // Procgen builds the tilemap + spawns enemies + positions player
    procgen_generate_current_room();
    arrival_sprite_grace = 60;
    room_refresh_shop_wares();
    room_load_dynamic_fx_identity();
    room_spawn_progression_fixture();
    // Drop the previous room's vault mouth before the room's own authoring
    // (a Veil host repaints its persistent mouth in puzzle preparation). A
    // stale coordinate would keep that tile looking open through a seal.
    secret_door_x = secret_door_y = 0xFF;
    secret_door_x2 = secret_door_y2 = 0xFF;
    puzzle_prepare_room_role();
    dungeon_law_apply_room(0);
    stage_event_prepare_room();
    dungeon_director_activate();
    procgen_repair_enemy_spawns();
    if (room_encounter_kind == ENCOUNTER_HUNT) play_boss_music();
    boss_threshold_warned = 0;
    room_load_environment_palettes();
    puzzle_load_note_palettes();
    room_draw_tilemap();
    place_player_sprite();
    if (procgen_current_room_is_boss) {
        boss_voice(room_stage(), BOSS_VOICE_ARRIVE);
        // Entry drama: the arena starts dark and trembling, then the
        // light pops as the fight begins.
        room_apply_pause_palettes(1);
        stage_fade = 30;
        room_shake(1, 24);
    }

    hostiles_prev = 0;   // fresh room: re-arm the clear chime
    hostiles_now = 0;
    door_bump_cd = 0;

    // Stage-entry reveal: the first room of a new stage (or of a fresh run)
    // starts dimmed and pops to full in ~0.4s. A second champion in the same
    // power cycle can also be in stage 0, so treat the seeded foyer — not
    // only cell 0 — as a new-run start and force the reveal. Cold boot uses
    // the 0xFF initializer above: a suspended run is already past the foyer,
    // so this assignment does not run.
    if (run_state.room_counter
        == (u8)(run_state_stage_start(run_state.bosses_beaten)
            + run_state_dungeon_entry_cell()))
        room_stage_seen = 0xFF;
    if (room_stage() != room_stage_seen) {
        room_stage_seen = room_stage();
        room_load_stage_obj_identity();
        // The stage upload changes several multiplexed OBJ ranges. Restore
        // the current combat identity afterward so a streamed stage boundary
        // cannot retain the previous stage's slot-79 specialist (or a town
        // callout) for the first room of the new dungeon.
        room_load_dynamic_fx_identity();
        stage_fade = 26;
        room_apply_pause_palettes(1);   // start dimmed
    }

    // Suspend save: every room entry snapshots the run (battery SRAM).
    sram_save_run();

    status_player_refresh_visual();
    SHOW_BKG;
    lcd_veil_down_sprites();
}

void room_exit(void) {
    palette_bg_lock = 0;   // the Hexa sanctum's palettes (#1300 step 4)
    OBJ_HIDE();
    boss_flash_off();      // #1738: a menu never opens on a white slot
    hud_hide();
    // Settle any in-flight shake so the next screen isn't skewed
    shake_timer = 0;
    SCX_REG = 0;
    SCY_REG = 0;
    // NOTE: do NOT wipe entities or stop music here. Opening the pack screen
    // (START) exits the room and returns via the resume path, which expects
    // the room's entities/player/music to be intact. Real room changes
    // re-init entities in procgen_generate_current_room(). Leaving music
    // running also avoids a restart blip every time the pack is toggled.
}

// dir8 index for a live step. dx, dy are -1, 0, or +1.
// A table avoids SDCC's expensive signed comparisons (was ~98 bytes).
static const u8 room_aim_step_table[9] = {7, 0, 1, 6, 4, 2, 5, 4, 3};
static void room_retain_aim(i8 dx, i8 dy) {
    u8 n = room_aim_step_table[(u8)((dy + 1) * 3 + (dx + 1))];
    // A live cardinal still steers ranged fire immediately. Delay only
    // replacing a retained diagonal with one of its own components.
    if (n & 1) {
        aim_release_grace = AIM_RELEASE_GRACE;
    } else if (aim_release_grace) {
        if (player_penta_aim
            && (n == (u8)((player_aim_dir - 1) & 7)
                || n == (u8)((player_aim_dir + 1) & 7))) return;
        aim_release_grace = 0;
    }
    player_aim_dir = n;
}


static screen_id_t room_apply_foyer_warp(void) {
    new_monsters_foyer_warp();
    lcd_veil_up();
    room_respawn_bypass = 1;
    procgen_generate_current_room();
    room_respawn_bypass = 0;
    // #1156: author the foyer's own puzzle state, as a door entry does.
    // Without this the foyer kept the room the Hand pulled the hero out of
    // (a locked Sun Lattice: amber doors, its kind blocking the foyer's
    // kill stamps in run_state until the next room load).
    secret_door_x = secret_door_y = 0xFF;
    secret_door_x2 = secret_door_y2 = 0xFF;
    puzzle_prepare_room_role();
    // #1395: the foyer build skips every hazard's prepare, so drop the state
    // of the room the Hand pulled the hero out of, every kind at once, and
    // after the build (its generator scratch shares the trap bytes). The
    // foyer lays none of its own here: a warp lands mid-fight.
    trap_reset_room();
    // #1429: and the stage event prepare_events would have cleared. The
    // foyer is the stage's entry cell, which never holds one, so this is
    // the state a door entry leaves (a stale roots room paid its surge on a
    // foyer crystal; a fading floor made foyer void a fading fall).
    room_stage_event_kind = STAGE_EVENT_NONE;
    room_stage_event_phase = 0;
    room_stage_event_remaining = 0;
    room_draw_tilemap();
    place_player_sprite();
    hud_redraw_all();
    SHOW_BKG;
    lcd_veil_down_sprites();
    sram_save_run();
    return SCREEN_SELF;
}

screen_id_t room_tick(u8 keys, u8 pressed) {
    if (new_monsters_in_room && pending_foyer_warp)
        return room_apply_foyer_warp();
    // Projectile-triggered Law altars finish on the next resident room tick;
    // contextual A finishes below immediately after the far call returns.
    if (dungeon_law_toggle_pending) room_finish_law_toggle();
    if (room_major_reward_pending) {
        // Major-item ceremony is presentation, not run time. Discard elapsed
        // VBlanks while all movement, AI, hazards, and menus are frozen.
        g_vbl_ticks = 0;
        room_major_reward_pending--;
        if (room_major_reward_pending == 0) {
            room_player_pose_locked = room_transform_ticks ? 1 : 0;
            room_player_pose_base = room_transform_ticks
                ? SPR_CLASS_ASCENDED_BASE : SPR_CLASS_BASE;
            return SCREEN_DIALOG;
        }
        room_draw_major_reward_tableau();
        return SCREEN_SELF;
    }
    if (room_secret_loot_timer && !companion_greeting)
        room_update_secret_loot_timer();
    if (companion_greeting) {
        // The vault and the spirit are on screen. Hold the champion, let
        // the reveal sound and the companion's flash play, then greet.
        if (--companion_greeting == 0) {
            dialog_prepare_reward(PICKUP_COMPANION, companion_active_kind());
            return SCREEN_DIALOG;
        }
        keys = 0;
        pressed = 0;
    }
    if (law_action_latch) {
        if (keys & J_A) {
            keys &= (u8)~J_A;
            pressed &= (u8)~J_A;
        } else law_action_latch = 0;
    }
    // A paid shop purchase already spent this A on the shelf. Keep the
    // counter-reach talk from stealing a held press after the ware despawns.
    if (shop_buy_a_latch) {
        if (keys & J_A) {
            keys &= (u8)~J_A;
            pressed &= (u8)~J_A;
        } else shop_buy_a_latch = 0;
    }
    if (door_bump_cd) door_bump_cd--;
    if (arrival_sprite_grace) arrival_sprite_grace--;
    if (room_hurt_pose_ticks && --room_hurt_pose_ticks == 0) {
        if (room_transform_ticks) {
            room_player_pose_base = SPR_CLASS_ASCENDED_BASE;
        } else {
            room_player_pose_locked = 0;
            room_player_pose_base = (player.anim_frame & 0x80)
                ? ((player.anim_frame & 0x08)
                    ? SPR_CLASS_WALK_B_BASE : SPR_CLASS_WALK_A_BASE)
                : SPR_CLASS_BASE;
        }
    }
    if (room_district_label_ticks
        && --room_district_label_ticks == 0) {
        // #1011: a Riftwild card's window strip ends with its beat, unless
        // a bark has taken the strip over.
        if (!(bark_state & 0x80)) WY_REG = 136;
        room_finish_arrival_label();
    }
    // Consume active-room wall time before any route can leave this screen.
    // This preserves the fraction earned before START/SELECT was pressed.
    room_clock_consume();
    // ---- START opens PACK; SELECT opens the generated field compass (in Boss
    // Rush it swaps the B tool).
    // Worldglass owns SELECT+B before either single-button screen action.
    // Its cold bank performs the complete frozen counterpart transition,
    // in the Riftwild and (#1535, unannounced) in a village.
    if ((run_state.world_mode || RUN_ROOM_IS_TOWN(run_state.room_counter))
        && (player.waygear_owned & WAYGEAR_BIT(WAYGEAR_WORLDGLASS))
        && (keys & J_SELECT) && (keys & J_B)
        && (pressed & (J_SELECT | J_B))
        && riftwild_shift_execute(keys, pressed))
        return vignette_after_shift();
    if (riftwild_den_armed) riftwild_den_tick();
    if (riftwild_secret_armed) riftwild_secret_tick();
    // Not in Hexa's death beat: the Pack's resume would repaint the live body.
    if ((pressed & J_START) && !hexa_fall_t) {
        return SCREEN_INVENTORY;
    }
    if ((pressed & J_SELECT) && !hexa_fall_t && !duel_on) {     // his arena has no map
        if (!rush_active) {
            if (warp_rift.x) warp_rift_read_map(hostiles_now);   // #1926
            return SCREEN_MAP;
        }
        rush_swap();   // one arena, no map: swap the B tool instead (#1758)
    }
    if (rush_swap_ticks) rush_swap_tick();
    // Slow masks movement on alternate passes. Only a real neutral pad
    // ends release grace early, so thawing a held axis cannot look like a
    // fresh press (#2012). Count masked passes too, to bound turn latency.
    if (aim_release_grace) {
        if (!(keys & (J_LEFT | J_RIGHT | J_UP | J_DOWN))) aim_release_grace = 0;
        else if (!g_hitstop) aim_release_grace--;
    }
    // Screen controls stay trustworthy; only in-world movement/actions are
    // slowed, stopped, or adaptively remapped by an active condition.
    // The filter itself ignores every status but Slow, Stop, Confusion and
    // Disarm, so one range test here is enough (and keeps bank 1's floor).
    if (player_status_kind >= QSTATUS_SLOW)
        status_player_filter_input(&keys, &pressed);
    if (new_monsters_in_room && vault_hand_holding) {
        keys &= (u8)~(J_LEFT | J_RIGHT | J_UP | J_DOWN);
        pressed &= (u8)~(J_LEFT | J_RIGHT | J_UP | J_DOWN);
    }
    // Pushing into a closed Law gate names it on the HUD (#271).
    if (law_lock_closed_dirs && (keys & (J_LEFT | J_RIGHT | J_UP | J_DOWN)))
        law_lock_bump(keys);
    // A law altar is a contextual world action. Resolve it before ordinary
    // A fire so a deliberate switch press does not also spend Will or launch
    // a stray attack into the reshaping architecture.
    if ((pressed & J_A) && dungeon_law_try_player_toggle()) {
        law_action_latch = 1;
        room_finish_law_toggle();
        return SCREEN_SELF;
    }
    // #1092: the room's law switch or altar pulses so it reads as a switch.
    if (law_switch_x != 0xFF && !(entity_anim_counter & 0x0F))
        dungeon_law_switch_pulse();
    // Entering the amber threshold's approach gives one low roar and tremor.
    // The room itself is a full-heal sanctuary, so this is a fair commitment
    // warning rather than an ambush or an extra confirmation dialog.
    if ((!boss_threshold_warned || !entity_anim_counter) && !procgen_current_room_is_boss
        && !run_state.world_mode
        && !RUN_ROOM_IS_TOWN(run_state.room_counter)) {
        u8 near = 0;
        // Use world-aware tile access. Direct indexing into the compact
        // 20x17 projection read beyond room_tilemap whenever the champion
        // approached a far edge in a 31x31 scrolling court. Keep coordinate
        // conversion lazy as well: a champion in the room interior should
        // pay only four cheap edge comparisons, not four tile queries.
        if (player.y <= 16) {
            u8 tx = (u8)((player.x + 8) >> 3);
            near = is_forward_boss_door(
                tx, 0, room_tile_at_px((i16)player.x + 8, 0));
        } else if (player.y >= (i16)room_world_height - 32) {
            u8 tx = (u8)((player.x + 8) >> 3);
            u8 south = (u8)((room_world_height >> 3) - 1);
            near = is_forward_boss_door(tx, south,
                room_tile_at_px((i16)player.x + 8,
                    (i16)room_world_height - 1));
        }
        if (!near && player.x <= 16) {
            u8 ty = (u8)((player.y + 12) >> 3);
            near = is_forward_boss_door(
                0, ty, room_tile_at_px(0, (i16)player.y + 12));
        } else if (!near
            && player.x >= (i16)room_world_width - 32) {
            u8 ty = (u8)((player.y + 12) >> 3);
            u8 east = (u8)((room_world_width >> 3) - 1);
            near = is_forward_boss_door(east, ty,
                room_tile_at_px((i16)room_world_width - 1,
                    (i16)player.y + 12));
        }
        if (near) {
            boss_threshold_warned = 1;
            room_shake(1, 12);
            // Door call + the Colossus title card (bank 39: bank 1 is full).
            if (boss_door(room_stage())) return SCREEN_DIALOG;
        }
    }
    if (room_paused) return SCREEN_SELF;
    // ---- Death beat: the world keeps animating (bullets fly, bursts
    // pop, screen shakes) but the hero is done — then GAMEOVER.
    if (death_timer) {
        if (--death_timer == 0) {
            if (duel_on) return duel_exit();
            return rush_active ? rush_on_death() : SCREEN_GAMEOVER;
        }
        if (player.iframes) player.iframes--;   // drives the flicker
        entity_update_all();
        // #1145: a VBlank can show this build, so it is guarded and capped
        // as room_draw's is (entity_draw_all then leaves both to us).
        oam_cap_begin();
        place_player_sprite();
        entity_draw_all();
        oam_cap_end();
        return SCREEN_SELF;
    }

    // ---- Stage-entry reveal: hold dimmed palettes briefly, then pop to
    // full brightness — a beat of "emerging into somewhere new".
    if (stage_fade) {
        if (--stage_fade == 0) room_apply_pause_palettes(0);
    }

    // ---- Low-HP danger: at one heart the HUD hearts pulse white-hot
    // and a soft heartbeat blip sounds in the quiet between shots.
    {
        static u8 lowhp_t;
        static u8 lowhp_active;
        if (player.hp <= 2 && player.hp > 0) {
            lowhp_active = 1;
            lowhp_t++;
            hud_low_hp_pulse((u8)((lowhp_t & 0x10) ? 1 : 0));
            // The wrap clears the counter, not the warning. Gating the
            // restore on the counter left a white HUD when that wrap and a
            // heal landed together.
            if (lowhp_t >= 96) { lowhp_t = 0; sfx_play(SFX_LOWHP); }
        } else if (lowhp_active) {
            lowhp_active = 0;
            lowhp_t = 0;
            hud_heart_force = 1;
            hud_low_hp_pulse(0);
        }
    }

    if (room_continue_hold) room_continue_hold--;

    // ---- Hit-stop: freeze the world a few frames on impact for weight,
    // but keep drawing so the flash/knockback is visible.
    if (g_hitstop) {
        g_hitstop--;
        // #1145: a VBlank can show this build, so it is guarded and capped
        // as room_draw's is (entity_draw_all then leaves both to us).
        oam_cap_begin();
        place_player_sprite();
        entity_draw_all();
        oam_cap_end();
        return SCREEN_SELF;
    }

    // ---- Movement: SPD-scaled sub-pixel accumulator.
    // acc += spd; each 5 accumulated = 1 px step. spd 5 = 1.0 px/f,
    // Sauran 4 = 0.8, Wolfkin 6 = 1.2, Vespine 7 = 1.4.
    {
        u8 moved = 0;
        u8 animate_walk = 0;
        i8 dx = 0, dy = 0;
        u8 steps;
        u8 previous_facing = player.facing;

        if (keys & J_LEFT)  { dx = -1; player.facing = FACE_W; moved = 1; }
        if (keys & J_RIGHT) { dx = +1; player.facing = FACE_E; moved = 1; }
        if (keys & J_UP)    { dy = -1; player.facing = FACE_N; moved = 1; }
        if (keys & J_DOWN)  { dy = +1; player.facing = FACE_S; moved = 1; }

        if (dx || dy) room_retain_aim(dx, dy);

        // The cardinal facing byte still prefers the previous heading when an
        // A-only diagonal includes it. Shots read player_aim_dir instead.
        if (player_penta_aim && (keys & (J_A | J_B)) == J_A && dx && dy
            && ((previous_facing == FACE_N && dy < 0)
                || (previous_facing == FACE_S && dy > 0)
                || (previous_facing == FACE_W && dx < 0)
                || (previous_facing == FACE_E && dx > 0)))
            player.facing = previous_facing;

        if (moved) {
            u8 move_stat = STATUS_PLAYER_SPD_MODIFIED()
                ? status_player_effective_stat(QSTATUS_STAT_SPD) : player.spd;
            if (STATUS_PLAYER_HASTED() && move_stat < 13)
                move_stat = (u8)(move_stat + 2);
            player.move_acc = (u8)(player.move_acc + move_stat);
            animate_walk = 1;
        }

        // ---- Dodge dash: double-tap one axis within ~12 frames to lunge.
        // Holding the perpendicular axis preserves it, so UP+RIGHT can be
        // double-tapped as a genuine diagonal instead of collapsing east.
        {
            u8 td = (pressed & J_LEFT)  ? (u8)'L'
                  : (pressed & J_RIGHT) ? (u8)'R'
                  : (pressed & J_UP)    ? (u8)'U'
                  : (pressed & J_DOWN)  ? (u8)'D' : 0;
            if (td) {
                if (td == room_tap_dir && room_tap_age <= 12
                    && room_dash_cd == 0 && room_dash_timer == 0) {
                    // Front-load the same compact travel budget into six
                    // frames. The launch reads immediately without extending
                    // the dodge far enough to trivialize room geometry.
                    room_dash_timer = 6;
                    // Cooldown and i-frames; Cinder Spur shortens (#256).
                    stage_perk_dash_start();
                    room_dash_dx = (td == 'L') ? -1 : (td == 'R') ? 1 : 0;
                    room_dash_dy = (td == 'U') ? -1 : (td == 'D') ? 1 : 0;
                    if (room_dash_dx) {
                        if (keys & J_UP) room_dash_dy = -1;
                        else if (keys & J_DOWN) room_dash_dy = 1;
                    } else {
                        if (keys & J_LEFT) room_dash_dx = -1;
                        else if (keys & J_RIGHT) room_dash_dx = 1;
                    }
                    sfx_play(SFX_DASH);
                    fx_spawn(SPR_FX_IMPACT, 6,
                        (i16)player.x + 4, (i16)player.y + 7, 5);
                    room_shake(1, 2);
                    room_tap_dir = 0;
                } else {
                    room_tap_dir = td;
                    room_tap_age = 0;
                }
            }
            if (room_tap_age < 255) room_tap_age++;
            if (room_dash_cd) room_dash_cd--;
        }

        // While dashing, override player control with a fast wall-checked
        // lunge (3 px/frame). The rest of room_tick still runs — enemies
        // and bullets keep moving so the dash actually dodges them; the
        // dash's i-frames keep you safe. Normal movement + block-push are
        // neutralized below via moved/move_acc = 0.
        if (room_dash_timer) {
            u8 s;
            u8 launch = (room_dash_timer == 6);
            // The first frame snaps five cardinal pixels (four per diagonal
            // axis), then settles to the old rate. Total reach stays near the
            // prior 20-21px dodge while its important first beat gets faster.
            u8 dash_steps = (room_dash_dx && room_dash_dy)
                ? (launch ? 4 : 2) : (launch ? 5 : 3);
            room_dash_timer--;
            animate_walk = 1;
            for (s = 0; s < dash_steps; ++s) {
                if (room_dash_dx) {
                    ppos_t nx = (ppos_t)(player.x + room_dash_dx);
                    if (player_step_allowed(nx, player.y))
                        player.x = nx;
                }
                if (room_dash_dy) {
                    ppos_t ny = (ppos_t)(player.y + room_dash_dy);
                    if (player_step_allowed(player.x, ny))
                        player.y = ny;
                }
            }
            dx = 0; dy = 0; moved = 0; player.move_acc = 0;
        }
        // Wolfkin's full-Will Sword Dive flies him itself and the
        // Whirlwind trims his pace (#438). No far call while idle.
        if (wolfkin_max_mode && wolfkin_max_tick(keys)) {
            animate_walk = 1;
            dx = 0; dy = 0; moved = 0; player.move_acc = 0;
        }

        // --- Pushable blocks: press against a block (cardinal move) and,
        //     if the tile behind it is open floor, it slides one tile.
        //     Detection probes the player's LEADING EDGE corners (not the
        //     center tile), so contact counts whenever you're actually
        //     grinding on the block, at any off-axis alignment. Input
        //     noise (a 1-frame diagonal brush) DECAYS the hold instead of
        //     restarting it — d-pads are messy. ---
        {
            u8 qualified = 0;
            u8 fx = 0, fy = 0, cur = 0;
            if (moved && ((dx != 0) != (dy != 0))) {
                // Leading-edge probes: 1px beyond the 1..6 collision box
                // on the facing side, at both cross-axis corners. When
                // flush against a block, these land inside its tile.
                i16 p1x, p1y, p2x, p2y;
                if (dx) {
                    i16 ex = (i16)(player.x + ((dx > 0) ? 14 : 1));
                    p1x = ex; p1y = (i16)(player.y + 9);
                    p2x = ex; p2y = (i16)(player.y + 14);
                } else {
                    // Crates own a full-body north face. Walls remain
                    // feet-anchored, but approaching a crate from below must
                    // probe just above the visible head rather than waiting
                    // for the feet box to overlap half its sprite.
                    i16 ey = (i16)(player.y + ((dy > 0) ? 16 : -1));
                    p1x = (i16)(player.x + 3); p1y = ey;
                    p2x = (i16)(player.x + 12); p2y = ey;
                }
                cur = (u8)((dy != 0) ? ((dy < 0) ? DIR_N : DIR_S)
                                     : ((dx < 0) ? DIR_W : DIR_E));
                {
                    u8 q1 = room_tile_at_px(p1x, p1y);
                    u8 q2 = room_tile_at_px(p2x, p2y);
                    if (q1 == BGT_BLOCK || q1 == BGT_BLOCK_TR
                        || q1 == BGT_BLOCK_BL || q1 == BGT_BLOCK_BR) {
                        fx = (u8)(p1x >> 3); fy = (u8)(p1y >> 3); qualified = 1;
                    } else if (q2 == BGT_BLOCK || q2 == BGT_BLOCK_TR
                        || q2 == BGT_BLOCK_BL || q2 == BGT_BLOCK_BR) {
                        fx = (u8)(p2x >> 3); fy = (u8)(p2y >> 3); qualified = 1;
                    }
                }
            }
            // Only the 20-wide core holds Push Seal crates; the Tone Path's
            // crate in the wide field shoves itself (#1013).
            if (fx >= ROOM_W) qualified = 0;
            if (qualified) {
                // Resolve the crate's ORIGIN (top-left) from whichever
                // quadrant the probe touched.
                u8 ox = fx, oy = fy;
                {
                    u8 q = room_tilemap[fy][fx];
                    if (q == BGT_BLOCK_TR)      { ox = (u8)(fx - 1); }
                    else if (q == BGT_BLOCK_BL) { oy = (u8)(fy - 1); }
                    else if (q == BGT_BLOCK_BR) { ox = (u8)(fx - 1); oy = (u8)(fy - 1); }
                }
                {
                // Leading edge after an 8px slide: two cells to check
                u8 t1x, t1y, t2x, t2y;
                u8 open;
                u8 nox = (u8)(ox + dx), noy = (u8)(oy + dy);
                if (dx > 0)      { t1x = (u8)(ox + 2); t1y = oy; t2x = t1x; t2y = (u8)(oy + 1); }
                else if (dx < 0) { t1x = (u8)(ox - 1); t1y = oy; t2x = t1x; t2y = (u8)(oy + 1); }
                else if (dy > 0) { t1x = ox; t1y = (u8)(oy + 2); t2x = (u8)(ox + 1); t2y = t1y; }
                else             { t1x = ox; t1y = (u8)(oy - 1); t2x = (u8)(ox + 1); t2y = t1y; }
                open = (t1x < ROOM_W && t1y < ROOM_H && t2x < ROOM_W && t2y < ROOM_H);
                if (open) {
                    u8 a = room_tilemap[t1y][t1x], b = room_tilemap[t2y][t2x];
                    open = (a == BGT_FLOOR || a == BGT_FLOOR2 || a == BGT_FLOOR3
                            || a == BGT_SWITCH || a == BGT_SWITCH_PRESSED)
                        && (b == BGT_FLOOR || b == BGT_FLOOR2 || b == BGT_FLOOR3
                            || b == BGT_SWITCH || b == BGT_SWITCH_PRESSED);
                }
                // A 2x2 cairn needs two clear body tiles between it and a
                // threshold. Otherwise a legal shove can leave the visible
                // gold frame open but reduce its approach to an impassable
                // eight-pixel slit.
                if (open
                    && ((((nox <= 3 || nox >= 15)
                            && noy <= 10 && (u8)(noy + 1) >= 7))
                        || (((noy <= 3 || noy >= 12)
                            && nox <= 12 && (u8)(nox + 1) >= 7)))) {
                    open = 0;
                }
                // The hero always fits behind a Push Seal's crate (#1770).
                if (room_puzzle_kind == PUZZLE_PUSH_SEAL
                    && (nox < PUSH_SEAL_MIN || nox > PUSH_SEAL_MAX_X
                        || noy < PUSH_SEAL_MIN || noy > PUSH_SEAL_MAX_Y))
                    open = 0;
                // Never entomb a live enemy under the sliding crate
                if (open) {
                    u8 k;
                    for (k = 0; k < MAX_ENTITIES; ++k) {
                        u8 etx, ety;
                        if (!(entities[k].flags & EF_ACTIVE)
                            || entities[k].type != ENT_ENEMY) continue;
                        etx = (u8)((FIX8_TO_INT(entities[k].x) + 4) >> 3);
                        ety = (u8)((FIX8_TO_INT(entities[k].y) + 4) >> 3);
                        if ((etx == t1x && ety == t1y) || (etx == t2x && ety == t2y)) {
                            open = 0;
                            break;
                        }
                    }
                }
                if (open) {
                    if (room_push_dir == cur) room_push_timer++;
                    else { room_push_dir = cur; room_push_timer = 1; }
                    if (room_push_timer >= 10) {
                        u8 pressed_switch = (u8)(room_tilemap[t1y][t1x] == BGT_SWITCH
                                              || room_tilemap[t2y][t2x] == BGT_SWITCH);
                        u8 switch_x = (room_tilemap[t1y][t1x] == BGT_SWITCH) ? t1x : t2x;
                        u8 switch_y = (room_tilemap[t1y][t1x] == BGT_SWITCH) ? t1y : t2y;
                        // One vblank, eight tile writes: clear the old
                        // 2x2, draw the crate at its new origin.
                        room_tilemap[oy][ox]         = BGT_FLOOR;
                        room_tilemap[oy][ox + 1]     = BGT_FLOOR;
                        room_tilemap[oy + 1][ox]     = BGT_FLOOR;
                        room_tilemap[oy + 1][ox + 1] = BGT_FLOOR;
                        room_tilemap[noy][nox]         = BGT_BLOCK;
                        room_tilemap[noy][nox + 1]     = BGT_BLOCK_TR;
                        room_tilemap[noy + 1][nox]     = BGT_BLOCK_BL;
                        room_tilemap[noy + 1][nox + 1] = BGT_BLOCK_BR;
                        wait_vbl_done();
                        {
                            u8 yy, xx;
                            u8 x0 = (dx < 0) ? nox : ox;
                            u8 y0 = (dy < 0) ? noy : oy;
                            VBK_REG = 0;
                            for (yy = 0; yy < 3; ++yy)
                                for (xx = 0; xx < 3; ++xx)
                                    set_bkg_tiles(
                                        ROOM_BG_MAP_X((u8)(x0 + xx)),
                                        ROOM_BG_MAP_Y((u8)(y0 + yy)),
                                        1, 1, &room_tilemap[y0 + yy][x0 + xx]);
                            VBK_REG = 1;
                            for (yy = 0; yy < 3; ++yy)
                                for (xx = 0; xx < 3; ++xx) {
                                    u8 at = attr_for_room_tile((u8)(x0 + xx),
                                        (u8)(y0 + yy), room_tilemap[y0 + yy][x0 + xx]);
                                    set_bkg_tiles(
                                        ROOM_BG_MAP_X((u8)(x0 + xx)),
                                        ROOM_BG_MAP_Y((u8)(y0 + yy)),
                                        1, 1, &at);
                                }
                            VBK_REG = 0;
                        }
                        sfx_play(SFX_DOOR);
                        if (pressed_switch) activate_switch(switch_x, switch_y);
                        if (puzzle_on_block_moved(ox, oy)) room_unseal_doors();
                        room_push_timer = 0;
                    }
                } else if (room_push_timer) {
                    room_push_timer--;
                }
                }
            } else if (room_push_timer) {
                room_push_timer--;              // noise decays, never hard-resets
                if (room_push_timer == 0) room_push_dir = DIR_NONE;
            }
        }

        steps = 0;
        while (player.move_acc >= 5) { player.move_acc -= 5; steps++; }

        while (steps--) {
            // Feet-anchored wall box (Zelda convention): x+2..x+13 wide,
            // y+8..y+15 — the bottom half of the 16x16 body. The head
            // overhangs walls above; the body never buries into terrain.
            if (dx) {
                ppos_t nx = (ppos_t)(player.x + dx);
                if (player_step_allowed(nx, player.y)) {
                    player.x = nx;
                } else if (!dy) {
                    room_player_corner_slide(dx, 0);
                }
            }
            if (dy) {
                ppos_t ny = (ppos_t)(player.y + dy);
                if (player_step_allowed(player.x, ny)) {
                    player.y = ny;
                } else if (!dx) {
                    room_player_corner_slide(0, dy);
                }
            }
        }

        if (animate_walk) {
            player.anim_frame = (u8)(0x80
                | (((player.anim_frame & 0x0F) + 1) & 0x0F));
            if (!room_player_pose_locked)
                room_player_pose_base = (player.anim_frame & 0x08)
                    ? SPR_CLASS_WALK_B_BASE : SPR_CLASS_WALK_A_BASE;
        } else {
            player.anim_frame = 0;
            if (!room_player_pose_locked)
                room_player_pose_base = SPR_CLASS_BASE;
        }
    }

    // ---- Weapons. Starter comes from the generated items[] entry
    // (p0=fire_rate, p1=damage, p2=projectile kind). Starter ids 0-4 map
    // to array indices 0-4 by content authoring; guarded by N_ITEMS.
    // Per-class elemental identity: Wolfkin fire, Sauran lightning,
    // Corvin shadow, Picsean ice, Vespine poison (1/4/8/2/16).
    {
        static const u8 class_element[5] = { 1, 4, 8, 2, 16 };
        const item_def_t *w =
            &items[player.starter_weapon < N_ITEMS ? player.starter_weapon : 0];
        u8 wolfkin_melee = (player.class_id == 0
            && player.starter_weapon == classes[0].starter_weapon
            && w->p2 == PROJ_SPIKE) ? 1 : 0;
        u8 max_fired = 0;
        u8 muted = STATUS_PLAYER_MUTED() ? 1 : 0;
        u8 effective_atk = STATUS_PLAYER_ATK_MODIFIED()
            ? status_player_effective_stat(QSTATUS_STAT_ATK) : player.atk;
        u8 chord = ((keys & (J_A | J_B)) == (J_A | J_B)
            && (pressed & (J_A | J_B))) ? 1 : 0;
        g_shot_element = class_element[player.class_id < 5 ? player.class_id : 0];
        // A real shield is safety, not restraint. Pausing Will during its
        // protected frames prevents Stoneskin/Undertow from purchasing a
        // nearly risk-free MAX while ordinary offensive signatures can still
        // be woven into an exposed setup.
        if (!(keys & J_A) && player.shield_timer == 0 && !muted) {
            will_charge_tick();
        }
        // A+B at full MP: SPIRIT CONVERGENCE. This is deliberately shared
        // across all five vessels—the common oath underneath their different
        // kits. Full-meter requirement prevents accidental chord activation.
        if (chord && muted) {
            // Mute preserves the physical A strike but seals every spell,
            // selected Oath, Spirit Convergence, and Will MAX expression.
            sfx_play(SFX_HURT);
        } else if (chord && player.mp == player.mp_max
            && player.active_charge == 0) {
            // The eight lanes wear the hero's B magic (#440, magic.c).
            magic_convergence((u8)(w->p1 + effective_atk + 2));
            player.mp = 0;
            mp_regen = 0;
            player.iframes = 45;
            player.active_charge = 180;
            room_transform_ticks = 135; // 135 beats of 7.5 passes: ~17 s at one frame a pass (#1361)
            room_player_pose_locked = 1;
            if (!room_hurt_pose_ticks)
                room_player_pose_base = SPR_CLASS_ASCENDED_BASE;
            room_shake(1, 18);
            sfx_play(SFX_ROAR);
            hud_redraw_mp();
        } else if (chord && player.mp < player.mp_max) {
            // Below full MP the same chord invokes the selected stage-earned
            // Oath Art. Full MP remains reserved for Spirit Convergence, so
            // the two systems form one readable resource ladder rather than
            // competing mappings.
            u8 dir = room_input_dir8(keys, player.facing);
            if (player.active_charge == 0 && player.mp >= OATH_MP_COST
                && oath_arts_fire(dir)) {
                player.mp = (u8)(player.mp - OATH_MP_COST);
                mp_regen = 0;
                player.active_charge = STAGE_PERK_OATH_CD();   // #256
                if (player.iframes < 10) player.iframes = 10;
                room_shake(1, 14);
                // Reserved: SFX_PUZZLE is the landscape-secret discovery cue.
                sfx_play(SFX_DASH);
                hud_redraw_hp();
                hud_redraw_mp();
            } else {
                sfx_play(SFX_HURT);
            }
        }

        // Talking wins over spending a banked Will attack.
        if ((pressed & J_A) && !(keys & J_B)) {
            u8 dir = room_input_dir8(keys, player.facing);
            if (room_try_begin_dialog(pressed)) return SCREEN_DIALOG;
            if (!muted && player.will_level) {
                max_fired = will_fire_max(player.starter_weapon, dir,
                    (u8)(w->p1 + effective_atk));
                if (max_fired) {
                    // Wolfkin's dive/whirlwind (wolfkin_max.c) owns his
                    // recovery and movement from here.
                    player.will_charge = 0;
                    player.will_level = 0;
                    player.fire_cooldown = player_fire_delay(w->p0);
                }
            }
        }

        // Wolfkin is a true contact kit, not the same held-A fire stream as
        // the ranged champions. A directed tap is the precise Fang Stab;
        // neutral A is a wider two-target Sweep. Holding through the tell
        // settles into a deliberately slower combo cadence so turbo/held play
        // never requires button mashing. Weapon swaps keep their authored
        // projectile behaviour.
        if (wolfkin_melee && !(keys & J_B)) {
            if ((keys & J_A) && !max_fired)
                wolfkin_sword_try_fire(keys, effective_atk, w->p1, w->p0, muted);
        } else if ((keys & J_A) && !(keys & J_B) &&
                   (!max_fired || player.class_id == 3)) {
            // The ranged path shares the same contextual TALK edge. Checking
            // it before the cooldown gate means a resident always answers,
            // even if the prior turbo shot has not cooled down yet.
            // Tide Vortex includes a regular aimed shot at every tier,
            // even on the cast frame when MAX just set the cooldown.
            if (max_fired || player.fire_cooldown == 0) {
                u8 dir = room_input_dir8(keys, player.facing);
                u8 dmg = (u8)(w->p1 + effective_atk);
                u8 cooldown = player_fire_delay(w->p0);
                if (room_weapon_surge_ticks) {
                    // Surge Spark is an earned short burst, not a permanent stat:
                    // it makes every class's actual A weapon hit harder and cycle
                    // four frames faster without changing their geometry or B kit.
                    dmg++;
                    cooldown = (cooldown > 10) ? (u8)(cooldown - 4) : 6;
                }
                {
                    u8 shot = projectile_spawn_player(dir8_dx[dir],
                        dir8_dy[dir], dmg, w->p2);
                    if (room_weapon_surge_ticks && shot != 0xFF) {
                        // Surge is one purchasable/drop-based power window, but
                        // it should amplify the shape of the vessel's actual A
                        // weapon rather than make five champions feel identical.
                        // The shared +damage/+cadence above stays deliberately
                        // modest; these are short 15-second expressions of the
                        // kits, not permanent build inflation.
                        switch (player.class_id) {
                            case 0: // Wolfkin: Razor Surge cleaves one more body.
                                entities[shot].hp++;
                                break;
                            case 1: // Sauran: Longtail Surge adds 16px of reach.
                                entities[shot].state_timer =
                                    (u8)(entities[shot].state_timer + 4);
                                break;
                            case 2: // Corvin: Gale Surge opens a second feather lane.
                                projectile_spawn_player(
                                    dir8_dx[(u8)((dir + 1) & 7)],
                                    dir8_dy[(u8)((dir + 1) & 7)],
                                    dmg, PROJ_SHURIKEN);
                                break;
                            case 3: // Picsean: Tide Surge is broader and deeper.
                                entities[shot].hp++;
                                entities[shot].hitbox = 0x99;
                                break;
                            default: // Vespine: Thorn Surge pierces a second target.
                                entities[shot].hp++;
                                break;
                        }
                    }
                    // #214 Sauran sweep; after Surge so #811's diagonal
                    // trim also covers Longtail's reach.
                    projectile_tail_fan(shot, dir, dmg);
                    if (shot != 0xFF && !muted) player.will_charge = 0;
                    powerup_echo_primary(shot, dir, dmg);
                }
                player.fire_cooldown = cooldown;
            }
        }
        if (player.fire_cooldown) {
            player.fire_cooldown--;
            if (STATUS_PLAYER_HASTED() && player.fire_cooldown)
                player.fire_cooldown--;
        }

        // B: hero magic (tap = attack spell, hold = ward) or the selected
        // tool. Runs after the A+B chord, which always wins.
        magic_input(keys, pressed, (u8)(w->p1+1+effective_atk));
        gate_boulder_tick((u8)(keys & (J_LEFT | J_RIGHT | J_UP | J_DOWN)));
        if (player.active_charge) secondary_cooldown_tick();
        if (++room_beat_pass >= 60) room_beat_pass = 0;   // #1361
        if (room_transform_ticks > 0 && (room_beat_pass & 7) == 0) {
            room_transform_ticks--;
            if (room_transform_ticks == 0 && !room_hurt_pose_ticks) {
                room_player_pose_locked = 0;
                room_player_pose_base = (player.anim_frame & 0x80)
                    ? ((player.anim_frame & 0x08)
                        ? SPR_CLASS_WALK_B_BASE : SPR_CLASS_WALK_A_BASE)
                    : SPR_CLASS_BASE;
            }
        }
        if (room_weapon_surge_ticks > 0 && (room_beat_pass & 7) == 0) {
            room_weapon_surge_ticks--;
            if ((room_weapon_surge_ticks & 0x0F) == 0)
                fx_spawn(SPR_FX_IMPACT, 0x06, (i16)player.x + 4,
                    (i16)player.y + 2, 12);
        }
        if (player.shield_timer > 0) {
            player.shield_timer--;
            if ((player.shield_timer & 7) == 0)
                room_spawn_shield_aura();
        }
        if (will_corvin_mark_ticks || will_vespine_swarm_ticks)
            room_update_signatures();

        // MP trickle: +1 every 2.4s while below max (B spells spend it);
        // Picsean's MP-attuned passive (perk 4) keeps 1 per 1.6s.
        // #1293: Tired counts every other frame, so it refills at half rate.
        if (player.mp < player.mp_max
            && (!STATUS_PLAYER_TIRED() || (entity_anim_counter & 1))) {
            u8 thresh = (player.class_id == 3) ? 96 : 144;
            if (++mp_regen >= thresh) {
                mp_regen = 0;
                player.mp++;
                hud_redraw_mp();
            }
        }

        // Sauran's scaled hide (perk 2): slow HP regen, one half-heart
        // per ~30s of active play.
        if (player.class_id == 1 && player.hp < player.hp_max
            && !STATUS_PLAYER_HEALING_BLOCKED()) {
            if (++hp_regen >= 1800) {
                hp_regen = 0;
                player.hp++;
                hud_redraw_hp();
                sfx_play(SFX_HEART);
            }
        }
    }

    // ---- Entity updates
    entity_update_all();
    if (room_puzzle_kind == PUZZLE_PRISM_TOGGLE && room_puzzle_locked)
        prism_pen_inmate();

    // Conditions advance only during live room play. Their damage lands
    // before combat's death check, so poison/burn/bleed share the same fall
    // beat as bullets and hazards instead of hard-cutting to GAME OVER.
    // Burn still stops at one half-heart; Poison and Bleed can reach 0.
    // The gate lives in bank 13 so bank 1 stays on its emergency floor.
    // Idle frames only increment the free-running clock; the 32-slot scan
    // still runs only when a status, power-up, roulette, or immunity is live.
    // #1300: statuses wait out Hexa Dragmar's death beat (a DoT must not
    // turn a won run into GAME OVER on the way to the card).
    if (!hexa_fall_t) status_tick_gate();

    // ---- Combat
    if (combat_resolve() || player.hp == 0) {
        // Solmar's duel is between equals: no gear gives a second life in it.
        if (!duel_on && pickup_try_phoenix_revive()) {
            death_timer = 0;
            return SCREEN_SELF;
        }
        room_start_death();
        return SCREEN_SELF;
    }
    if (room_major_reward_pending) {
        room_draw_major_reward_tableau();
        return SCREEN_SELF;
    }

    // ---- Boss HP bar + room-clear detection in one entity sweep.
    // boss_bar caches HP so polling re-tiles only on change.
    {
        // One far call (#1075): the SM83 sweep in bank 38 counts the
        // hostiles (an immortal Bubble never blocks unsealing or
        // rooms_cleared) and finds the (mini)boss: the first Stone Sentinel
        // or hunt target, whose ai_data[6] is its remembered max HP (0 on
        // the first frame, which latches current HP), else the first
        // Bellwarden, which latches on sight.
        u8 alive = room_enemy_sweep();
        // The overlay bar is the only enemy HP meter (#556); the WINDOW lane
        // below stays the Will meter through (mini)boss fights. Only a
        // (mini)boss or the hunt's Reaper gets it: regular monsters never
        // show a bar, Corvin's included (#569; the raven-sight reveal is
        // gone).
        boss_bar_track(room_sweep_boss_i, room_sweep_boss_max);
        // The director resolves at the hostile-count boundary: WAVE can add
        // its second formation before the ordinary zero-enemy clear path,
        // while HOLD and ELITE can release the exits with optional enemies
        // still alive. This makes the room verb mechanical, not a label over
        // another extermination encounter.
        {
            u8 raw_alive = alive;
            alive = dungeon_director_update(alive);
            // A deep (or early) Warden room that empties without the tagged
            // kill must not hold the sanctuary/progress door forever. The
            // spawn-ensure path is the real fix; this bit is the last net.
            // Warden cells already skip director verbs, but still require a
            // true empty room (pre- and post-director) and the same role
            // exclusions as procgen_ensure_required_warden.
            if (!raw_alive && !alive && !run_state.world_mode
                && !RUN_ROOM_IS_TOWN(run_state.room_counter)
                && !run_state_is_boss_room() && !run_state_is_shop()
                && !run_state_is_sanctuary()
                // #1516: a secret vault keeps its parent's cell and has no
                // hostiles, so it would mark a live Warden beaten, and a
                // beaten Warden's cell now stays empty.
                && !run_state.secret_pending
                && run_state.mission_ready == MISSION_GRAPH_READY) {
                u8 wlocal = run_state_dungeon_local();
                if (wlocal == run_state.mission_deep_warden_cell)
                    run_state.dungeon_phase |= RUN_DEEP_WARDEN_BIT;
                if (wlocal == run_state.mission_warden_cell)
                    run_state.dungeon_puzzles |= RUN_WARDEN_BOON_BIT;
            } else if (!raw_alive && !alive && run_state.world_mode
                       && hostiles_prev != 0) {
                // Require a real clear of hostiles seen this visit so a
                // poked world_screen or a first empty frame cannot wake
                // the gate. A missing Warden with leftover pack still
                // trips this after the last body falls; the ensure path
                // covers a completely empty generate.
                waygear_clear_guard_if_field_empty();
            }
        }
        if (room_encounter_complete && room_combat_sealed) {
            u8 hunt_complete = room_encounter_kind == ENCOUNTER_HUNT;
            pickup_settle_pending_boon();
            room_combat_sealed = 0;
            room_unseal_doors();
            sfx_play_reward(SFX_REWARD_UNLOCK);
            if (hunt_complete) play_stage_music();
        }
        {
            u8 ware, price;
            if (room_has_shop_wares && pickup_nearby_shop_offer(&ware, &price)) {
                hud_show_offer(ware, price);
                shop_offer_visible = 1;
            } else if (shop_offer_visible) {
                hud_clear_offer();
                shop_offer_visible = 0;
            }
            // The contextual four-slot lane is otherwise the shared Will
            // meter. Full means the next A edge becomes that weapon's MAX.
            // Shop offers outrank the power-up / Will lane; when no stall
            // is in view, show the power-up timer even in a shop room.
            if (!shop_offer_visible)
                hud_redraw_action_charge(player.will_charge, WILL_MAX);
        }

        // Last hostile down restores MP. A room that truly required the clear
        // gets the dedicated latch-release voice while its barred door visibly
        // opens; optional combat keeps the lighter completion arpeggio.
        // Boss kills retain their own fanfare.
        if (alive == 0 && hostiles_prev != 0
            && !run_state.pending_unseal && !run_state.victory) {
            if (room_combat_sealed) {
                room_combat_sealed = 0;
                room_unseal_doors();
                sfx_play_reward(SFX_REWARD_UNLOCK);
            } else if (!room_encounter_complete && !run_state.world_mode) {
                // Riftwild fights are optional field encounters. Do not spend
                // the Zelda-secret arpeggio on a screen clear there; sealed
                // dungeon rooms already use the latch-release voice instead.
                sfx_play(SFX_CLEAR);
            }
            if (run_state.rooms_cleared < 255) run_state.rooms_cleared++;
            run_state_record_room_clear();
            stage_perk_room_clear();   // +1 MP; Farfold relics (#256)
        }
        // #1926: a rift's dial does nothing while enemies live, and a full room
        // has no time to ask (test_fold_star_bloom).
        if (!alive && warp_rift.x) warp_rift_tick();
        hostiles_now = alive;
        hostiles_prev = alive;
    }
    if (room_secret_loot_timer)
        hud_show_loot_timer((u8)((room_secret_loot_timer + 59u) / 60u));
    // Pickup feedback owns the contextual HUD cells for its brief lifetime;
    // tick it after boss/shop/loot polling so those writers cannot cover it.
    hud_tick_notice();

    // ---- Boss beaten (non-final): lift the door seal, run continues,
    // and the fight music resolves into the victory theme.  Exploration does
    // not resume until the player crosses into Riftwild.
    if (run_state.pending_unseal) {
        run_state.pending_unseal = 0;
        // Boss Rush keeps the arena sealed; a short beat lets the hero
        // grab the Colossus drops before the intermission page.
        if (rush_active) rush_on_boss_down();
        // The sanctum has no doors to open (the card follows its beat), and
        // a door cell would show a head's art once the beat reuses its id.
        else if (!hexa_boss_active) room_unseal_doors();
        music_play_victory();
    }
    // #1300: Hexa Dragmar's death beat holds the card (Boss Rush's 180-frame
    // countdown outlasts it); its last frame hands the sanctum back.
    if (hexa_fall_t) hexa_fall_tick();
    if (rush_active) {
        if (rush_state > RUSH_LIVE && --rush_state == RUSH_LIVE)
            return SCREEN_BOSS;
    } else
    // ---- Final victory: all bosses down
    if (run_state.victory && !hexa_fall_t) {
        // #1910: his floor comes back first. The doors are open by now: no
        // walking out of the ending.
        return unnamer_sky_returning() ? SCREEN_SELF : SCREEN_VICTORY;
    }

    // Puzzle rooms replace the ordinary extermination seal. Ordered runes
    // and paired dungeon switches react to feet contact; a completed seal
    // releases every forward threshold immediately.
    if (room_puzzle_kind != PUZZLE_NONE && puzzle_update_player())
        room_unseal_doors();

    // ---- Rubble poking: walking over rubble kicks it apart (Zelda bush-cut).
    // Pressure plates deliberately do not activate under the hero: their
    // oversized cairn and clear push lane communicate the actual solution.
    {
        u8 rtx = (u8)((player.x + 8) >> 3);
        u8 rty = (u8)((player.y + 12) >> 3);
        // Compact rooms own the overwhelmingly common hot path. Only call
        // across to streamed world storage when the feet are actually beyond
        // that core; doing two banked lookups every idle frame cost video
        // rate even though almost every room uses room_tilemap directly.
        u8 feet_tile = (rtx < ROOM_W && rty < ROOM_H)
            ? room_tilemap[rty][rtx]
            : room_tile_at_px((i16)player.x + 8, (i16)player.y + 12);
        // Room traps (trap_hazards.c): one cheap test in trap-free rooms.
        // A boss room never has traps, and its arena and Colossus share the
        // trap scratch bytes, so they are never read there.
        if (!procgen_current_room_is_boss
            && (u8)(trap_pit_count | trap_wall_count | trap_sentry_count)
            && trap_room_tick(feet_tile)) {
            room_start_death();
            return SCREEN_SELF;
        }
        // Magma swells (trap_magma.c, #1374): the same one-byte test.
        if (!procgen_current_room_is_boss && magma_count
            && trap_magma_tick(feet_tile)) {
            room_start_death();
            return SCREEN_SELF;
        }
        // The Rift Sink (trap_sink.c, #1380): its own WRAM byte, cleared
        // on every room build, so one test covers every room.
        if (trap_sink.x && trap_sink_tick()) {
            room_start_death();
            return SCREEN_SELF;
        }
        // Drift lanes (trap_drift.c, #1381): bit 7 of one byte, which only
        // a room with lanes sets (trap_drift.h).
        if (drift_state & DRIFT_LIVE) trap_drift_tick(feet_tile);
        if (feet_tile == BGT_RUBBLE) {
            room_set_tile_vbl(rtx, rty, BGT_FLOOR, BGPAL_FLOOR);
            sfx_play(SFX_HIT);
            if (rng_next_u8() < 100) {   // ~40%: hidden coin
                pickup_spawn(PICKUP_COIN_1,
                    FIX8((i16)rtx * 8), FIX8((i16)rty * 8));
            }
        }
        else if (feet_tile == BGT_PORTAL) {
            u8 portal_from_world = run_state.world_mode;
            if (run_state.world_mode) {
                // Arches, cave/vault stairs, and den stairs (cold bank).
                // #282: a stage gate may hold on its confirm prompt.
                if (riftwild_take_portal(rtx, rty)) return SCREEN_SELF;
            } else if (warp_rift.x) {
                if (warp_rift_take()) return SCREEN_SELF;
                portal_from_world = 1;   // arrives as from a Riftwild gate
            } else {
                u8 base = run_state_stage_start(run_state.bosses_beaten);
                u8 local = run_state_dungeon_local();
                run_state.room_counter = (u8)(base + ((local == 2) ? 8 : 2));
            }
            // A rift/stair is not a cardinal doorway. Pretending it came
            // through a random edge can spawn the hero on a destination's
            // non-existent east/south exit (notably vault 30), where the
            // sprite appears to vanish into the tree line. DIR_NONE makes
            // procgen use its safe center arrival, clear of the portal tile
            // and valid regardless of the destination's authored edges.
            run_state.entered_from = DIR_NONE;
            curse_advance_room();
            sfx_play(SFX_PORTAL);
            // Select before the banked generator. On hardware/SDCC the
            // post-bcall path could skip the later selector, leaving every
            // Riftwild dungeon entrance on stage 0 music.
            play_stage_music();
            // Generation only fills WRAM, so the arrival frame stays on screen
            // while it runs; the veil covers the VRAM and palette work (#1071).
            procgen_generate_current_room();
            arrival_sprite_grace = 60;
            room_refresh_shop_wares();
            lcd_veil_up();
            room_load_dynamic_fx_identity();
            // A post-region Riftwild gate can land directly in a village.
            // Cardinal town transitions already restore resident-only OBJ
            // slots; the portal path must do the same or the Waykeeper and
            // Bellkeeper inherit stale combat sprites.
            room_load_town_resident_identity();
            room_spawn_progression_fixture();
            puzzle_prepare_room_role();
            dungeon_law_apply_room(0);
            stage_event_prepare_room();
            dungeon_director_activate();
            procgen_repair_enemy_spawns();
            boss_threshold_warned = 0;
            room_load_environment_palettes();
            // Rune plates share VRAM 111..121 with Compass art; upload them
            // on every entry path, not only fresh builds and pack resumes.
            puzzle_load_note_palettes();
            // Riftwild into a dungeon: vignette_arrival always shows the
            // stage card or a vignette next, and room_enter rebuilds the room
            // after it. Drawing it here too only held the screen black ~54
            // frames (#1071), so the card paints straight over the veil.
            if (!portal_from_world || run_state.world_mode
                || RUN_ROOM_IS_TOWN(run_state.room_counter)) {
                room_draw_tilemap();
                place_player_sprite();
                hud_redraw_all();
                status_player_refresh_visual();
                lcd_veil_down();
            }
            hostiles_prev = 0;
            sram_save_run();
            // First Riftwild / dungeon entry: vignette, else stage card.
            return vignette_arrival(portal_from_world, room_stage());
        }
        else if (feet_tile == BGT_SPIKES
            && !(feet_tile == BGT_SPIKES
                && player.class_id == 3 && room_stage() == 4)
            && player.iframes == 0) {
            if (player.hp > 1) {
                player.hp--;
                player.iframes = 40;
                room_stumble_off_hazard();
                g_hitstop = 2;
                room_shake(1, 6);
                sfx_play(SFX_HURT);
                hud_redraw_hp();
            } else {
                player.hp = 0;
                if (!duel_on && pickup_try_phoenix_revive()) {
                    death_timer = 0;
                    room_stumble_off_hazard();
                } else {
                    room_start_death();
                    return SCREEN_SELF;
                }
            }
        }
    }

    // ---- Door detection. Near (N/W) boundaries cannot be reached by the
    // feet-box CENTER without putting part of the body outside the map, so
    // detect all four sides symmetrically from the body's leading edge.
    {
        u8 tx = 0xFF, ty = 0xFF;
        u8 dir = DIR_NONE;
        u8 source_was_wide = (room_world_width > ROOM_VIEW_W_PX
            || room_world_height > ROOM_VIEW_H_PX);
        u8 source_world_mode = run_state.world_mode;
        u8 seamless_wide = 0;
        u8 slide = 0;
        u8 from_boss_world = 0;
        if (player.y <= 0) {
            dir = DIR_N; tx = (u8)((player.x + 8) >> 3); ty = 0;
        } else if (player.y >= (ppos_t)(room_world_height - 16)) {
            dir = DIR_S; tx = (u8)((player.x + 8) >> 3);
            ty = (u8)((room_world_height >> 3) - 1);
        } else if (player.x <= 0) {
            dir = DIR_W; tx = 0; ty = (u8)((player.y + 12) >> 3);
        } else if (player.x >= (ppos_t)(room_world_width - 16)) {
            dir = DIR_E; tx = (u8)((room_world_width >> 3) - 1);
            ty = (u8)((player.y + 12) >> 3);
        }

        if (dir != DIR_NONE && ty < (u8)(room_world_height >> 3)
            && (room_tile_at_px((i16)tx << 3, (i16)ty << 3) == BGT_DOOR
                || (run_state.world_mode
                    && room_tile_at_px((i16)tx << 3,
                        (i16)ty << 3) == BGT_PATH
                    && (zelda_overworlds[0]
                        .screen_grid[run_state.world_screen].edges
                        & (u8)(1u << dir)))
                || hidden_walk_at(tx, ty))) {
            u8 back_dir = (u8)((run_state.entered_from + 2) & 3);
            u8 return_door = (run_state.entered_from != DIR_NONE
                && dir == back_dir) ? 1 : 0;
            u8 companion_intro = 0;
            // A blasted vault mouth is an overlay hole, not a graph exit.
            // Combat and puzzle seals still hold the ordinary doors.
            u8 opened_secret = (secret_door_x != 0xFF
                && ((tx == secret_door_x && ty == secret_door_y)
                    || (tx == secret_door_x2 && ty == secret_door_y2)))
                ? 1 : 0;
            // A nonlinear Rift, suspend/resume, or streamed transition can
            // arrive without a trustworthy cardinal entered_from direction.
            // The first hardening only recognized numerically lower cells;
            // Stage 3's folded graph can enter its sealed deep Warden at local
            // 16 from the already-visited local 17 (and other seeds reverse
            // different arms). Treat any *seen* graph neighbour as proven
            // backtracking.
            // It cannot skip an objective because the player has physically
            // visited that cell already.
            if (!return_door && !run_state.world_mode
                && !RUN_ROOM_IS_TOWN(run_state.room_counter)
                && !run_state.secret_pending) {
                u8 retreat = run_state_dungeon_neighbor(dir);
                if (retreat != 0xFF) {
                    u8 local = (u8)(retreat
                        - run_state_stage_start(run_state.bosses_beaten));
                    if (run_state_dungeon_cell_seen(local)) return_door = 1;
                }
            }
                // The sanctuary's forward threshold rejects the hero until
                // this dungeon's route fixtures are recovered. Twelve-cell
                // stages add the local-room-7 Waystone; fourteen-cell stages
                // also require the existing local-room-9 deep Warden. The
                // return door remains open, guaranteeing a route back to
                // every visible objective.
                // A cache overlays its parent graph cell. If that parent is
                // the sanctuary, the cache's sole return threshold can face
                // the same cardinal direction as the Colossus. It is still a
                // return from optional treasure—not an attempt to enter the
                // boss—so never apply mission prerequisites while state 2
                // proves that the hero is inside the overlay.
                if (!opened_secret && run_state.secret_pending != 2
                    && is_forward_boss_door(tx, ty, BGT_DOOR)
                    && (!(run_state.dungeon_puzzles & RUN_TRIAL_BIT)
                        || !(run_state.rift_sigils
                            & RUN_STAGE_SIGIL_BIT(run_state.bosses_beaten))
                        || !(run_state.dungeon_puzzles
                            & RUN_WARDEN_BOON_BIT)
                        || !(run_state.dungeon_puzzles & RUN_WAYSTONE_BIT)
                        || !(run_state.dungeon_phase & RUN_DEEP_WARDEN_BIT)
                        || !(run_state.dungeon_phase
                            & RUN_DEEP_PHASE_OPEN_BIT)
                        || !(run_state.dungeon_puzzles
                            & RUN_DEEP_GATE_BIT))) {
                    room_hold_at_door(dir, SFX_HURT, 6);
                    return SCREEN_SELF;
                }
                // A discovered cache is an overlay attached to its parent
                // graph cell, not another campaign node. Its only exit is the
                // threshold back to that parent.
                if (!opened_secret && run_state.secret_pending == 2
                    && !(run_state.entered_from != DIR_NONE && dir == back_dir)) {
                    room_hold_at_door(dir, SFX_TICK, 4);
                    return SCREEN_SELF;
                }
                // Push and rune rooms preserve the return route but hold every
                // unexplored exit until their landscape interaction is solved.
                // Paired phase rooms instead author a physical remote wall;
                // they must never globally seal doors because procedural fold
                // edges can approach either side before the switch is found.
                if (!opened_secret && room_puzzle_locked
                    && !return_door) {
                    room_hold_at_door(dir, SFX_TICK, 4);
                    return SCREEN_SELF;
                }
                // Dungeon combat rooms gate unexplored exits. Riftwild is an
                // overworld, not a chain of arenas: its fights are optional
                // and every authored graph exit remains fleeable.
                if (!opened_secret && room_combat_sealed && hostiles_now != 0
                    && (!return_door
                        || room_encounter_kind == ENCOUNTER_HUNT)) {
                    // A locked doorway is still walkable terrain so the hero
                    // can cross it after a clear. Hold the signed position at
                    // the legal room edge while combat keeps it locked;
                    // otherwise repeated input can drift to -8/152 offscreen
                    // and leave every remaining enemy impossible to hit.
                    // #2077: say how many are left, and bring out the ones
                    // frozen out of sight in a scrolling room.
                    seal_door_bump(hostiles_now);
                    room_hold_at_door(dir, SFX_HIT, 4);
                    return SCREEN_SELF;
                }
                // Leaving through a shot-open secret door → treasure room
                if ((tx == secret_door_x && ty == secret_door_y)
                    || (tx == secret_door_x2 && ty == secret_door_y2)
                    || (room_hidden_secret_kind == HIDDEN_SECRET_WALK
                        && ((tx == room_hidden_secret_x
                                && ty == room_hidden_secret_y)
                            || (tx == room_hidden_secret_x2
                                && ty == room_hidden_secret_y2)))) {
                    run_state.secret_pending = 1;
                    // The first true disguised cache is where this run's
                    // Road Echo is found. The following procgen transaction
                    // stages it inside that vault; later rooms merely respawn
                    // the same seed-stable travelling spirit.
                    companion_intro = companion_discovered() ? 0 : 1;
                    // Arm before the next banked call. SDCC does not keep
                    // this local alive across the seam's far calls.
                    if (companion_intro) companion_greeting = 36;
                    companion_discover();
                    // #443: remember which hidden vault this is, so its
                    // hoard stays until a piece is actually picked up.
                    puzzle_arm_secret_vault(tx, ty);
                    if (room_hidden_secret_kind == HIDDEN_SECRET_WALK)
                        run_state.dungeon_phase |= room_hidden_secret_bit;
                }
                secret_door_x = secret_door_y = 0xFF;
                secret_door_x2 = secret_door_y2 = 0xFF;
                // Sticky dungeon: room layout is a pure function of room_counter,
                // so treat the counter as a position on a corridor. Leaving
                // through the door we came in (opposite of entered_from) walks
                // BACK to the previous room — regenerating its identical layout;
                // any other door advances. entered_from = exit dir works for
                // both (the player spawns at the opposite door either way).
                {
                    if (run_state.world_mode) {
                        if (dir == DIR_N) run_state.world_screen -= ZELDA_WORLD_W;
                        else if (dir == DIR_E) run_state.world_screen++;
                        else if (dir == DIR_S) run_state.world_screen += ZELDA_WORLD_W;
                        else run_state.world_screen--;
                    } else if (RUN_ROOM_IS_TOWN(run_state.room_counter)) {
                        // #1533: a street door moves to its neighbour
                        // screen. The arrival's north gate is a genuine
                        // dungeon transition (#282: unless the two-A
                        // prompt holds).
                        if (!town_step(dir) && run_state_leave_town())
                            return SCREEN_SELF;
                    } else if (run_state_was_cleared_boss()) {
                        // A defeated dungeon opens into a nonlinear overworld;
                        // locate its authored dungeon gate to begin the next.
                        // entered_from must not keep the dungeon door: that
                        // would place the hero on a field edge (DIR_W lands
                        // at (224, 60) on a wide screen) instead of the
                        // carved center apron (#236).
                        run_state_begin_world();
                        from_boss_world = 1;
                    } else if (run_state.secret_pending == 1) {
                        // Generate the cache over the current graph cell.
                        // procgen promotes state 1 to persistent state 2.
                    } else if (run_state.secret_pending == 2) {
                        // Return from that overlay to the same stable cell.
                        run_state.secret_pending = 0;
                        run_state.secret_vault_looted &= RUN_VAULT_LOOTED_MASK;
                    } else {
                        u8 neighbor = run_state_dungeon_neighbor(dir);
                        if (neighbor != 0xFF)
                            run_state.room_counter = neighbor;
                    }
                }
                run_state.entered_from = from_boss_world ? DIR_NONE : dir;
                curse_advance_room();
                if (!source_world_mode) sfx_play(SFX_DOOR);
                if (run_state_is_boss_room()) {
                    play_boss_music();
                } else {
                    play_stage_music();
                }
                // Regenerate room in-place (skip full screen exit/enter).
                // Any same-stage outdoor or dungeon seam gets the streamed
                // Zelda-like slide. Palette-changing boss/world/town
                // boundaries retain the safe blanked rebuild path.
                procgen_generate_current_room();
                seamless_wide = (source_was_wide
                    && (room_world_width > ROOM_VIEW_W_PX
                        || room_world_height > ROOM_VIEW_H_PX)
                    && source_world_mode == run_state.world_mode
                    && !RUN_ROOM_IS_TOWN(run_state.room_counter)
                    && !procgen_current_room_is_boss) ? 1 : 0;
                if (!seamless_wide) {
                    room_bg_origin_x = room_bg_origin_y = 0;
                }
                // A compact step within one stage slides; a wide-to-wide
                // seam streams. Anything else is rebuilt behind the veil:
                // raise it now, so the hazards' placement and the rest of
                // the build run behind black, not under the frozen room
                // the hero just left (#1438).
                slide = (!seamless_wide && !source_was_wide
                    && room_world_width <= ROOM_VIEW_W_PX
                    && room_world_height <= ROOM_VIEW_H_PX
                    && !RUN_ROOM_IS_TOWN(run_state.room_counter)
                    && !procgen_current_room_is_boss
                    && room_stage() == room_stage_seen
                    && (dir == DIR_E || dir == DIR_W
                        || dir == DIR_S || dir == DIR_N)) ? 1 : 0;
                if (!seamless_wide && !slide) lcd_veil_up();
                boss_threshold_warned = 0;
                arrival_sprite_grace = 60;
                bark_room_change();
                room_refresh_shop_wares();
                // Town arrivals own two resident-only OBJ tiles. Unlike a
                // streamed dungeon step, blank briefly before changing them.
                // A step out to the Riftwild (a cleared arena's exit) puts
                // the shared terrain back below: blank first, or the arena
                // shows brick walls for a frame (#1110).
                if (RUN_ROOM_IS_TOWN(run_state.room_counter)
                    || (run_state.world_mode && !source_world_mode))
                    lcd_veil_up();
                // draw_room_tilemap and the compass use CGB VRAM bank 1 for
                // attributes. Sprite uploads always belong in bank 0; without
                // this reset a streamed town entry can create its residents
                // correctly while leaving their visible OBJ tile unchanged.
                VBK_REG = 0;
                room_load_dynamic_fx_identity();
                room_load_town_resident_identity();
                room_spawn_progression_fixture();
                puzzle_prepare_room_role();
                dungeon_law_apply_room(0);
                stage_event_prepare_room();
                dungeon_director_activate();
                procgen_repair_enemy_spawns();
                // Upload this room's pitch-plate tiles before any slide,
                // seam stream or blanked rebuild paints them. Door entries
                // used to skip this, leaving the plates on stale Compass art
                // (or blank VRAM) until a pack resume reloaded them.
                // The plates borrow the crystal and door palette slots,
                // and a slide shows both rooms at once. Give the slots
                // back to the stage for the slide so neither room's
                // crystals, doors or pots flash in note colours (#252);
                // room_load_environment_palettes() below lights the plates.
                if (puzzle_note_slide_handoff() && !room_is_outdoor()
                    && room_stage() == room_stage_seen) {
                    u16 row[4];
                    stage_pal_get_row(room_stage_seen, 2, row);
                    palette_bg_load(BGPAL_CRYSTAL, row);
                    stage_pal_get_row(room_stage_seen, 3, row);
                    palette_bg_load(BGPAL_DOOR, row);
                }
                if (room_encounter_kind == ENCOUNTER_HUNT)
                    play_boss_music();
                // A wide-to-wide edge is a continuous district seam. Rotate
                // the 32x32 hardware map and stream destination lines behind
                // the camera while the champion stays on-screen. Compact
                // rooms retain the classic Zelda slide; palette/role changes
                // retain the safe blanked rebuild.
                if (seamless_wide) {
                    room_stream_wide_seam(dir);
                } else if (slide && dir == DIR_E) {
                    OBJ_HIDE();
                    room_slide_east();
                } else if (slide && dir == DIR_W) {
                    OBJ_HIDE();
                    room_slide_west();
                } else if (slide && dir == DIR_S) {
                    OBJ_HIDE();
                    room_slide_south();
                } else if (slide && dir == DIR_N) {
                    OBJ_HIDE();
                    room_slide_north();
                } else {
                    lcd_veil_up();
                    // Reuse this path's existing blanking window for the tiny
                    // outdoor atlas. Boss projections loaded below reclaim the
                    // same combat-unused slots; Riftwild/towns retain them.
                    tiles_load_area_labels();
                    if (procgen_current_room_is_boss) {
                        tiles_load_arena_floor();
                        tiles_load_colossus_bg(room_stage());
                    } else {
                        // A boss entry replaces the three ordinary floor
                        // graphics in VRAM. Restore them on the direct door
                        // path out so the next dungeon does not inherit the
                        // deliberately flat arena treatment.
                        tiles_load_stage_floor();
                    }
                    room_draw_tilemap();
                }
                room_load_environment_palettes();
                place_player_sprite();
                hud_redraw_all();
                status_player_refresh_visual();
                // The Zelda-style slide hides OBJ for the scroll so neither
                // room's actors float across the seam. Restore it before the
                // rebuilt room is shown; otherwise the player state is live
                // but the entire sprite layer remains disabled after a door.
                lcd_veil_down_sprites();
                if (procgen_current_room_is_boss) {
                    sfx_play(SFX_ROAR);
                    // Entry drama: dark, trembling, then the light pops
                    room_apply_pause_palettes(1);
                    stage_fade = 30;
                    room_shake(1, 24);
                }
                hostiles_prev = 0;   // fresh room: re-arm the clear chime
                // Stage-entry reveal (door path — stage changes land here
                // after a boss kill, not via room_enter)
                if (room_stage() != room_stage_seen) {
                    room_stage_seen = room_stage();
                    room_load_stage_obj_identity();
                    // Stage art is uploaded after the ordinary room refresh
                    // on this path. Reapply the phase-safe enemy/callout
                    // identity so it always wins the final OBJ write.
                    room_load_dynamic_fx_identity();
                    stage_fade = 26;
                    room_apply_pause_palettes(1);
                }
                // Start the snapshot at a frame boundary so a host tick
                // cannot return mid-write after this already-long seam path.
                wait_vbl_done();
                sram_save_run();   // suspend save on every room entry
                // SDCC can expose the pre-seam payload to the first home-bank
                // call after this long banked streaming path. An immediate
                // idempotent commit makes the fully settled run/player state
                // authoritative on both emulator and battery-backed carts.
                sram_save_run();
                if (companion_greeting) {
                    // The vault is on screen now. Play the reveal, then let
                    // room_tick hold the beat before the greeting box.
                    sfx_play(SFX_CLEAR);
                }
                return vignette_arrival(source_world_mode, room_stage());
        }
    }

    return SCREEN_SELF;
}

void room_draw(void) {
    // While this builds shadow OAM, a VBlank shows the last finished build,
    // never a half-written one (no torn metasprites, #512; oam_guard.c).
    oam_cap_begin();     // + un-hide what the last cap pass hid (#1028)
    if (room_world_width > ROOM_VIEW_W_PX
        || room_world_height > ROOM_VIEW_H_PX) {
        if (room_seam_tail) room_seam_tail_tick();   // #755
        if ((u8)player.x != camera_player_x
            || (u8)player.y != camera_player_y) {
            camera_player_x = (u8)player.x;
            camera_player_y = (u8)player.y;
            // The maximum 112px vertical correction needs 56 two-pixel
            // steps after a checkpoint warp or fast dash.
            camera_follow_ticks = 64;
        }
        if (procgen_current_room_is_boss && ARENA_ON) {
            // A scrolling boss arena (#1301) steers the camera by its
            // phase table; entities are then projected with it as placed.
            boss_arena_camera_tick();
            entity_draw_all();
        } else if (camera_follow_ticks) {
            // One banked call follows both camera axes and projects every
            // entity. The former split paid three cross-bank calls.
            entity_draw_all_world();
            camera_follow_ticks--;
        } else {
            entity_draw_all();
        }
        // The stone guardians (#1377), after every entity from entity_oam_high
        // up, either renderer. A boss room never has traps (its arena shares
        // the trap bytes); sentries only live in these wide fields.
        if (!procgen_current_room_is_boss && trap_sentry_count)
            trap_sentry_draw();
        place_player_sprite();
    } else {
        room_camera_x = room_camera_y = 0;
        camera_player_x = (u8)player.x;
        camera_player_y = (u8)player.y;
        camera_follow_ticks = 0;
        // Entities first, as in scrolling rooms, so the Tide Raft drawn with
        // the champion keeps OAM 36..38 even in a crowded compact room.
        entity_draw_all();
        place_player_sprite();
    }
    // The pendulum (34..39) inside the build, so the cap counts it (#1631).
    if (trap_pend_live) trap_pendulum_draw();
    // Serpent, Cinder pack and Tide Vortex art (one banked call keeps
    // bank 1 above its emergency floor).
    room_draw_overlays();
    if (room_major_reward_pending) room_place_major_reward_icon();
    oam_cap_end();       // at most 10 OBJs on any scanline (#1028, #1145)

    if (procgen_current_room_is_boss) VBK_REG = 0;

    // Impact shake is added to the real camera rather than replacing it.
    if (shake_timer) {
        shake_timer--;
        if (shake_timer == 0) {
            SCX_REG = room_scroll_x();
            SCY_REG = room_scroll_y();
        } else {
            if (shake_timer & 2) {
                u8 max_camera = (u8)(room_world_width - ROOM_VIEW_W_PX);
                u8 shake_x = (room_camera_x + shake_mag > max_camera)
                    ? max_camera : (u8)(room_camera_x + shake_mag);
                SCX_REG = (u8)((room_bg_origin_x << 3) + shake_x);
            } else {
                u8 shake_x = (room_camera_x > shake_mag)
                    ? (u8)(room_camera_x - shake_mag) : 0;
                SCX_REG = (u8)((room_bg_origin_x << 3) + shake_x);
            }
            if (room_world_height > ROOM_VIEW_H_PX) {
                u8 max_camera_y = (u8)(room_world_height - ROOM_VIEW_H_PX);
                u8 shake_y;
                if (shake_timer & 4) {
                    shake_y = (room_camera_y + shake_mag > max_camera_y)
                        ? max_camera_y : (u8)(room_camera_y + shake_mag);
                } else {
                    shake_y = (room_camera_y > shake_mag)
                        ? (u8)(room_camera_y - shake_mag) : 0;
                }
                SCY_REG = (u8)((room_bg_origin_y << 3) + shake_y);
            } else {
                SCY_REG = (room_world_width > ROOM_VIEW_W_PX)
                    ? 0 : ((shake_timer & 4) ? 1 : 0xFF);
            }
        }
    } else if (room_world_width > ROOM_VIEW_W_PX
        || room_world_height > ROOM_VIEW_H_PX) {
        // Crystal and every Riftwild cell share the real world camera.
        // This is the ordinary every-frame wide-field path. Keep the
        // additions inline: removing helper calls here recovers a measurable
        // stress frame while retaining the bank headroom floor.
        SCX_REG = (u8)((room_bg_origin_x << 3) + room_camera_x);
        SCY_REG = (u8)((room_bg_origin_y << 3) + room_camera_y);
    } else if (procgen_current_room_is_boss && room_stage() == 1) {
        // Preserve Verdant's original inline timing: a banked call here costs
        // enough cycles to perturb fixed controller replays in dense fights.
        u8 phase = (u8)((loop_frame_counter >> 3) & 7);
        SCX_REG = (phase < 4) ? phase : (u8)(7 - phase);
        SCY_REG = (phase & 2) ? 1 : 0;
    } else if (procgen_current_room_is_boss && room_stage() == 4) {
        // Mire Heart is an expanding organism, so let its whole arena breathe
        // on a slower eight-beat loop. This is the Penta-style camera language
        // of Ted/Cameo rather than extra collision: the WINDOW HUD and the
        // mobile OBJ heart stay authoritative while the huge BG body shifts
        // by at most three horizontal pixels.
        u8 phase = (u8)((loop_frame_counter >> 4) & 7);
        SCX_REG = (phase < 4) ? phase : (u8)(7 - phase);
        SCY_REG = 0;
    } else if (procgen_current_room_is_boss && room_stage() == 7) {
        // Blood Hydra is the late Faze-like moving arena: its three-head coil
        // drifts around the independently weaving weak point. The second half
        // of the 16-beat loop mirrors the vertical phase so this does not read
        // as a copy of Verdant's faster eight-beat Serpent sway.
        u8 phase = (u8)((loop_frame_counter >> 3) & 15);
        u8 arc = (u8)(phase & 7);
        SCX_REG = (arc < 4) ? arc : (u8)(7 - arc);
        SCY_REG = 0;
    } else if (procgen_current_room_is_boss && room_stage() == 8) {
        u8 phase = (u8)((loop_frame_counter >> 4) & 7);
        SCX_REG = (phase < 4) ? phase : (u8)(7 - phase);
        SCY_REG = 0;
    } else {
        SCX_REG = 0;
        SCY_REG = 0;
    }
}
