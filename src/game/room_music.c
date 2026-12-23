#pragma bank 13

#include <gb/gb.h>

#include "audio/music.h"
#include "core/types.h"
#include "game/enemy_new_ai.h"
#include "game/run_state.h"
#include "game/procgen.h"
#include "game/dungeon_director.h"
#include "game/room.h"
#include "render/class_palettes.h"
#include "game/boss_projectile.h"
#include "game/enemy_ai.h"
#include "game/late_miniboss.h"
#include "game/cinder_big.h"
#include "render/palette.h"
#include "render/tiles.h"
#include "render/odd_art.h"
#include "content.h"
#include "game/boss_arena.h"

static u8 return_identity_loaded;
void status_effects_load(void) BANKED;
void magic_room_enter(void) BANKED;
void wolfkin_sword_load(void) BANKED;

static u8 destination_stage(void) {
    u8 s = run_state.bosses_beaten;
    if (run_state.world_mode) return (s >= 7) ? 6 : (s >= 4) ? 3 : 0;
    // Combat advances bosses_beaten as soon as the Colossus falls, while the
    // champion is still standing in the cleared arena.  Menu resume and the
    // post-fight unseal must retain that arena's art/music identity until the
    // player actually crosses its exit.
    if (run_state_was_cleared_boss()) s--;
    return (s < N_STAGES) ? s : (u8)(s % N_STAGES);
}

void room_load_stage_obj_identity(void) BANKED {
    static const u16 return_palette[4] = {
        BGR555(0, 0, 0), BGR555(9, 3, 15),
        BGR555(23, 11, 26), BGR555(31, 29, 20),
    };
    u8 stage = destination_stage();
    u8 i;
    static const u8 zero_tile[16] = {0};
    palette_obj_load(6, boss_stage_pal[stage]);
    tiles_load_miniboss(stage);
    tiles_load_boss_big(stage);
    /* Crystal, the Sun Golem, and the Void Lord write 16 tiles at
       bank-1 OBJ 128. The Serpent writes 12. The 48x32 Rex lives at
       bank-1 OBJ 64..111 instead (free outside the stage 3/7 large bosses
       and the Hexa sanctum).
       Those rooms wipe the shared window first. */
    if (stage == 0 || stage == 1 || stage == 2 || stage == 6 || stage == 8) {
        VBK_REG = 1;
        for (i = 0; i < 16; ++i) set_sprite_data((u8)(128 + i), 1, zero_tile);
        VBK_REG = 0;
    }
    if (stage == 2) cinder_big_load();   // 48x32 Rex + fire pool tiles
    if (stage == 0) crystal_pose_b_load();
    if (stage == 1) serpent_jaw_load();
    if (stage == 6) golem_pose_b_load();
    if (stage == 8) void_pose_b_load();
    if (room_return_echo_kind >= 4) {
        tiles_load_return_reaper();
        palette_obj_load(6, return_palette);
    }
    return_identity_loaded = room_return_echo_kind >= 4;
    // The Bloodmoon hydra shares bank-1 OBJ tiles with the late Warden.
    late_miniboss_art_refresh();
}

void room_load_return_identity(void) BANKED {
    if (room_return_echo_kind >= 4 || return_identity_loaded)
        room_load_stage_obj_identity();
}

void room_load_dynamic_fx_identity(void) BANKED {
    u8 stage = destination_stage();
    u8 town = RUN_ROOM_IS_TOWN(run_state.room_counter);
    room_load_return_identity();
    // Scenery + terrain; the shared look in towns and the Riftwild. An arena
    // (a Colossus, or the Hexa sanctum) gets its stage's walls but keeps its
    // quiet floor, however it is entered: by the door, back from the Pack or
    // Compass, or on CONTINUE (#1110).
    tiles_load_stage_look(stage);
    tiles_load_fx_sprites();
    status_effects_load();
    magic_room_enter();
    wolfkin_sword_load();   /* Claw Sword: reserved bank-1 OBJ 144..159 */
    if (!town) {
        switch (stage) {
            case 0: tiles_load_shard_crab_sprite(); break;
            case 1: tiles_load_vine_coil_sprite(); break;
            case 2:
                tiles_load_cinder_kite_sprite();
                tiles_load_cinder_maw_medium_sprite(); break;
            case 3: tiles_load_frost_lancer_sprite(); break;
            case 4: tiles_load_bog_toad_sprite(); break;
            case 5:
                tiles_load_bramble_sprite();
                tiles_load_bubble_sprite();
                break;
            case 6: tiles_load_sunwheel_sprite(); break;
            case 7: tiles_load_dusk_midge_sprite(); break;
            default:
                tiles_load_void_halo_sprite();
                tiles_load_bubble_sprite();
                break;
        }
        tiles_load_spear_sprite();
        if (!run_state.world_mode) odd_art_load(stage);
    }
    if (!run_state.world_mode && !town && !run_state_is_shop()) {
        tiles_load_dread_bell_sprite();
        tiles_load_rift_warden_sprite();
        tiles_load_prism_skitter_sprite();
        tiles_load_rift_cantor_sprite();
    }
    // room_counter keeps naming the cleared Colossus room for the whole
    // Riftwild, so world fields used to reload the boss shot atlas over the
    // resident tiles 208..223: the wayside trader and wayfarers drew as
    // fireballs. The open world has no Colossus; restore the residents.
    if (run_state.world_mode) tiles_load_town_big_sprites();
    else if (run_state_is_boss_room() || run_state_was_cleared_boss()) {
        boss_projectile_load_art();
        boss_arena_cue_tiles_load();     // #1301: OBJ 255 in both banks
    }
    if (serpent_tail_active) serpent_body_reset();
    {
        // A room load replaced the walk atlas, even if the tier stayed put.
        u8 previous = room_appearance_tier;
        room_refresh_player_appearance(0);
        if (previous >= 2 && previous == room_appearance_tier)
            gear_art_load(previous, 0);
    }
    // A civic atlas load since the room's spawns (this field load, or the
    // Pack screens before a resume) covered live specialists at 208..223.
    if (actor_window_stale) actor_window_reprime();
}

void play_stage_music(void) BANKED {
    u8 stage = destination_stage();
    if (run_state.world_mode) {
        // #279: a hidden den has its own hushed arrangement of the oath.
        // Every stair in or out goes through the room-entry selector, and a
        // resume re-enters the room, so the field score returns on exit.
        if (run_state.world_screen >= RIFT_DEN_SCREEN_BASE) {
            if (music_track_id != MUSIC_RIFTWILD_DEN)
                music_play_riftwild_den();
        } else if (RUN_RIFTWILD_IS_HOLLOW()) {
            if (music_track_id != MUSIC_HOLLOW_RIFTWILD)
                music_play_hollow_riftwild();
        } else if (music_track_id != MUSIC_RIFTWILD) music_play_riftwild();
        return;
    }
    if (RUN_ROOM_IS_TOWN(run_state.room_counter)) {
        if (RUN_TOWN_DUSKWILD()) {   // #1535
            if (music_track_id != MUSIC_HOLLOW_RIFTWILD)
                music_play_hollow_riftwild();
        } else if (music_track_id != MUSIC_VILLAGE) music_play_village();
        return;
    }
    if (music_track_id == stage) return;
    music_stage_number = stage;
    music_play_stage();
}

void play_boss_music(void) BANKED {
    u8 stage = (u8)(run_state.bosses_beaten % MUSIC_STAGE_COUNT);
    // #1529: Hexa Dragmar's sanctum has its own theme, not the Crystal
    // Colossus's (bosses_beaten is 9 there). This is room_enter's sanctum
    // condition, so the door, a resume and CONTINUE all pick it; a Hexa
    // clear moves bosses_beaten on and the descent's Colossi keep theirs.
    if ((run_state.dungeon_puzzles & RUN_HEXA_SANCTUM_BIT)
        && run_state.bosses_beaten == BOSSES_TO_WIN) {
        if (music_track_id != MUSIC_HEXA) music_play_hexa();
        return;
    }
    if (music_track_id == (u8)(MUSIC_BOSS_BASE + stage)) return;
    music_stage_number = stage;
    music_play_boss();
}
