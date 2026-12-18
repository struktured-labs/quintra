#pragma bank 2
#include <gb/gb.h>

#include "core/types.h"
#include "render/tiles.h"
#include "game/run_state.h"
#include "render/sprites_gen.h"

#include "render/large_boss.h"
#include "stages.h"
#include "content.h"

// All tiles are 2bpp 8x8 (16 bytes). For each row: byte_low, byte_high.
// color = (high_bit, low_bit) per pixel.

// Void — color 0 (black); tile slot 0, loaded by tiles_load_dungeon_bg.
const u8 bg_tile_void[16] = {
    0,0, 0,0, 0,0, 0,0, 0,0, 0,0, 0,0, 0,0,
};

// Heart pickup (small heart icon for floor drops)
const u8 sprite_tile_heart[16] = {
    0x00, 0x00,
    0x66, 0x00,
    0xFF, 0x00,
    0xFF, 0x00,
    0x7E, 0x00,
    0x3C, 0x00,
    0x18, 0x00,
    0x00, 0x00,
};

// Coin pickup
const u8 sprite_tile_coin[16] = {
    0x00, 0x00,
    0x3C, 0x00,
    0x7E, 0x18,
    0x7E, 0x18,
    0x7E, 0x18,
    0x7E, 0x18,
    0x3C, 0x00,
    0x00, 0x00,
};

// A hooded chartwright with a pale map held open. Kept at one tile so the
// village gains a distinct resident without evicting any combat OBJ art.
static const u8 sprite_fx_cartographer[16] = {
    0x18, 0x18, 0x3C, 0x24, 0x7E, 0x42, 0x5A, 0x66,
    0x7E, 0x42, 0x3C, 0x3C, 0x24, 0x3C, 0x42, 0x42,
};

// Village Waykeeper: peaked hood, bright lantern, and a long gate staff.
// It occupies the Rune Lantern slot only in a town; room_enter reloads every
// enemy atlas before a combat room can render that slot again.
static const u8 sprite_fx_waykeeper[16] = {
    0x18, 0x18, 0x3C, 0x24, 0x5A, 0x66, 0x5A, 0x7E,
    0x3C, 0x7E, 0x24, 0x3C, 0x24, 0x3C, 0x42, 0x42,
};

// Arrival-square Bellkeeper: hooded silhouette, hand rope, and a broad bronze
// bell. It deliberately uses the apothecary slot only on this town screen;
// the loader restores the normal resident atlas before the craft quarter.
static const u8 sprite_fx_bellkeeper[16] = {
    0x18, 0x18, 0x3C, 0x24, 0x5A, 0x66, 0x3C, 0x7E,
    0x18, 0x7E, 0x3C, 0x7E, 0x24, 0x7E, 0x3C, 0x3C,
};

// Town Lorekeeper: hood, raised quill, and a bright open scroll. The arrival
// square has no active Surge pickup, so its temporary-orb slot becomes a
// distinct civic resident without growing the CGB's full OBJ atlas.
static const u8 sprite_fx_lorekeeper[16] = {
    0x10, 0x10, 0x38, 0x28, 0x7C, 0x44, 0x5A, 0x66,
    0x3C, 0x7E, 0x2C, 0x3C, 0x52, 0x52, 0x42, 0x42,
};

// Arrival-only proximity cue for the Lorekeeper: an open scroll with a
// bright rune, deliberately unlike the merchant's coin thought bubble. It
// reuses that otherwise-idle OBJ slot and is replaced by trade art in market
// rooms, so the village gains a readable lore interaction at no atlas cost.
static const u8 sprite_fx_lore_callout[16] = {
    0x3C, 0x00, 0x7E, 0x18, 0xC3, 0x24, 0xBD, 0x42,
    0xBD, 0x42, 0xC3, 0x24, 0x7E, 0x18, 0x3C, 0x00,
};

// A long horizontal shaft with a broad head. Wall traps mirror this one
// authored direction in OAM, keeping it distinct from round enemy bullets.
static const u8 sprite_fx_arrow[16] = {
    0x00,0x00, 0x02,0x02, 0x01,0x01, 0xFF,0xFF,
    0xFF,0xFF, 0x01,0x01, 0x02,0x02, 0x00,0x00,
};

void tiles_load_pickup_sprites(void) BANKED {
    set_sprite_data(SPR_HEART, 1, sprite_tile_heart);
    set_sprite_data(SPR_COIN,  1, sprite_tile_coin);
    set_sprite_data(SPR_VILLAGER, 1, sprite_fx_villager);
    set_sprite_data(SPR_MERCHANT, 1, sprite_fx_merchant);
    set_sprite_data(SPR_SMITH, 1, sprite_fx_smith);
    set_sprite_data(SPR_APOTHECARY, 1, sprite_fx_apothecary);
    set_sprite_data(SPR_CARTOGRAPHER, 1, sprite_fx_cartographer);
    tiles_load_town_big_sprites();
    tiles_load_item_sprites();
}

void tiles_load_town_waykeeper_sprite(void) BANKED {
    set_sprite_data(SPR_TOWN_WAYKEEPER, 1, sprite_fx_waykeeper);
}

void tiles_load_town_bellkeeper_sprite(void) BANKED {
    set_sprite_data(SPR_TOWN_BELLKEEPER, 1, sprite_fx_bellkeeper);
}

void tiles_load_town_lorekeeper_sprite(void) BANKED {
    set_sprite_data(SPR_TOWN_LOREKEEPER, 1, sprite_fx_lorekeeper);
}

void tiles_load_town_lore_callout_sprite(void) BANKED {
    set_sprite_data(SPR_MERCHANT_CALLOUT, 1, sprite_fx_lore_callout);
}

void tiles_load_all_class_sprites(void) BANKED {
    // Each class metasprite = 4 tiles (64 bytes). Load all 5 contiguously
    // at SPR_CLASS_BASE so class N's first tile is SPR_CLASS_BASE + N*4.
    set_sprite_data((u8)(SPR_CLASS_BASE + 0 * SPR_CLASS_STRIDE), 4, sprite_class_wolfkin);
    set_sprite_data((u8)(SPR_CLASS_BASE + 1 * SPR_CLASS_STRIDE), 4, sprite_class_sauran);
    set_sprite_data((u8)(SPR_CLASS_BASE + 2 * SPR_CLASS_STRIDE), 4, sprite_class_corvin);
    set_sprite_data((u8)(SPR_CLASS_BASE + 3 * SPR_CLASS_STRIDE), 4, sprite_class_picsean);
    set_sprite_data((u8)(SPR_CLASS_BASE + 4 * SPR_CLASS_STRIDE), 4, sprite_class_vespine);
    set_sprite_data((u8)(SPR_CLASS_WALK_A_BASE + 0 * SPR_CLASS_STRIDE), 4, sprite_class_wolfkin_walk_a);
    set_sprite_data((u8)(SPR_CLASS_WALK_A_BASE + 1 * SPR_CLASS_STRIDE), 4, sprite_class_sauran_walk_a);
    set_sprite_data((u8)(SPR_CLASS_WALK_A_BASE + 2 * SPR_CLASS_STRIDE), 4, sprite_class_corvin_walk_a);
    set_sprite_data((u8)(SPR_CLASS_WALK_A_BASE + 3 * SPR_CLASS_STRIDE), 4, sprite_class_picsean_walk_a);
    set_sprite_data((u8)(SPR_CLASS_WALK_A_BASE + 4 * SPR_CLASS_STRIDE), 4, sprite_class_vespine_walk_a);
    // The second stride and hurt atlas live in bank 4: keeping another ten
    // 16x16 poses out of this art-heavy bank preserves cartridge headroom.
    tiles_load_motion_sprites();
    // The ascended atlas resides in bank 3, so its own banked loader performs
    // the VRAM copies. Direct pointers here would read whatever bank 2 has at
    // the same address rather than the transformed forms.
    tiles_load_ascended_sprites();
    // Only the animated lower halves live in bank 4; the neutral ascended
    // forms above remain the source for each hero's head and torso.
    tiles_load_ascended_motion_sprites();
}

void tiles_load_all_enemy_sprites(void) BANKED {
    // The Road Echo exists in combat, Riftwild, and towns, so its two stride
    // beats belong to the shared room upload rather than a civic-only path.
    tiles_load_companion_sprite();
    // High OBJ slots are reserved for the Facet Ram, the once-per-stage
    // Reaper, and its mortal scythe tell/attack.
    tiles_load_high_enemy_sprites();
    set_sprite_data(SPR_ENEMY_CRAWLER,  1, sprite_enemy_crawler);
    set_sprite_data(SPR_ENEMY_HORNET,   1, sprite_enemy_hornet);
    set_sprite_data(SPR_ENEMY_SKELETON, 1, sprite_enemy_skeleton);
    set_sprite_data(SPR_ENEMY_ORC,      1, sprite_enemy_orc);
    set_sprite_data(SPR_ENEMY_BOMBER,   1, sprite_enemy_bomber);
    set_sprite_data(SPR_ENEMY_SHADE,    1, sprite_enemy_shade);
    set_sprite_data(SPR_ENEMY_WARLOCK,  1, sprite_enemy_warlock);
    set_sprite_data(SPR_ENEMY_ROPE,     1, sprite_enemy_rope);
    set_sprite_data(SPR_ENEMY_SENTRY,   1, sprite_enemy_sentry);
    set_sprite_data(SPR_ENEMY_FOLD_STAR, 1, sprite_enemy_fold_star);
    set_sprite_data(SPR_ENEMY_FLUTTERBAT, 1, sprite_enemy_flutterbat);
    set_sprite_data(SPR_ENEMY_GLOAM_LEECH, 1, sprite_enemy_gloam_leech);
    set_sprite_data(SPR_ENEMY_CINDER_MAW, 1, sprite_enemy_cinder_maw);
    set_sprite_data(SPR_ENEMY_RIFT_OOZE, 1, sprite_enemy_rift_ooze);
    set_sprite_data(SPR_ENEMY_MIRROR_MOTH, 1, sprite_enemy_mirror_moth);
    set_sprite_data(SPR_ENEMY_MIRE_SPORE, 1, sprite_enemy_mire_spore);
    set_sprite_data(SPR_ENEMY_ECHO_GUARD, 1, sprite_enemy_echo_guard);
    set_sprite_data(SPR_ENEMY_RUNE_LANTERN, 1, sprite_enemy_rune_lantern);
    // Bruiser tier: 16x16 (4 tiles each) for the heavy enemies
    set_sprite_data(SPR_BRUISER_ORC,     4, sprite_bruiser_orc);
    set_sprite_data(SPR_BRUISER_BOMBER,  4, sprite_bruiser_bomber);
    set_sprite_data(SPR_BRUISER_WARLOCK, 4, sprite_bruiser_warlock);
}

void tiles_load_cinder_maw_medium_sprite(void) BANKED {
    // Ember's pool never contains Warlocks, so their four-tile block can
    // become this narrow middle-scale body without expanding OBJ VRAM.
    set_sprite_data(SPR_MEDIUM_CINDER_MAW, 4, sprite_medium_cinder_maw);
}

void tiles_load_dread_bell_sprite(void) BANKED {
    // OBJ VRAM is full. Normal dungeon combat never contains a merchant,
    // so it may safely repurpose the merchant-callout tile. Shop and town
    // rooms deliberately do not call this loader and keep their speech cue.
    set_sprite_data(SPR_ENEMY_DREAD_BELL, 1, sprite_enemy_dread_bell);
}

void tiles_load_rift_warden_sprite(void) BANKED {
    // The for-sale tag exists only in merchant/town rooms, which never
    // contain combat hostiles. Reclaim its slot in dungeon combat so this
    // additional enemy costs no permanent OBJ VRAM.
    set_sprite_data(SPR_ENEMY_RIFT_WARDEN, 1, sprite_enemy_rift_warden);
}

void tiles_load_prism_skitter_sprite(void) BANKED {
    // The elder/sanctuary tile exists only in peaceful rooms. A combat room
    // can reclaim it for the Skitter without evicting a live NPC or growing
    // the fixed OBJ atlas.
    set_sprite_data(SPR_ENEMY_PRISM_SKITTER, 1, sprite_enemy_prism_skitter);
}

void tiles_load_rift_cantor_sprite(void) BANKED {
    // Dungeon combat cannot contain a merchant. Reclaim that NPC tile for a
    // distinct reinforcement-caller silhouette; shops retain merchant art.
    set_sprite_data(SPR_ENEMY_RIFT_CANTOR, 1, sprite_enemy_rift_cantor);
}

void tiles_load_dusk_midge_sprite(void) BANKED {
    // Apothecary art is resident only in a town. Dungeon rooms cannot contain
    // that NPC, so reclaim its slot for the Midge without increasing OBJ VRAM.
    set_sprite_data(SPR_ENEMY_DUSK_MIDGE, 1, sprite_enemy_dusk_midge);
}

void tiles_load_sunwheel_sprite(void) BANKED {
    // Dusk Midges are only in Bloodmoon/Void. Golden Temple can therefore
    // reclaim this town-only apothecary slot for a new silhouette without
    // growing the full 128-tile OBJ atlas.
    set_sprite_data(SPR_ENEMY_SUNWHEEL, 1, sprite_enemy_sunwheel);
}

void tiles_load_cinder_kite_sprite(void) BANKED {
    // Ember comes long before Bloodmoon and never hosts a Sunwheel. Reclaim
    // the same town-only apothecary slot for its mobile harrier instead of
    // spending another permanently resident OBJ tile.
    set_sprite_data(SPR_ENEMY_CINDER_KITE, 1, sprite_enemy_cinder_kite);
}

// The Kite Kennel (#995) flies a penned Cinder Kite on the Jagger's unused
// bank-1 OBJ tile. The art lives in this bank, so the copy does too.
void tiles_load_kite_tool(u8 slot) BANKED {
    VBK_REG = 1;
    set_sprite_data(slot, 1, sprite_enemy_cinder_kite);
    VBK_REG = 0;
}

void tiles_load_bog_toad_sprite(void) BANKED {
    // Toxic Mire cannot contain any other slot-79 specialist, so keep the
    // new pounce silhouette out of the permanently resident CGB OBJ atlas.
    set_sprite_data(SPR_ENEMY_BOG_TOAD, 1, sprite_enemy_bog_toad);
}

void tiles_load_bramble_sprite(void) BANKED {
    // Shadow Keep cannot contain the other phase-safe slot-79 specialists.
    // Reuse this town-only tile so the new procedural enemy costs no OBJ VRAM.
    set_sprite_data(SPR_ENEMY_BRAMBLE_SPRITE, 1, sprite_enemy_bramble_sprite);
}

void tiles_load_frost_lancer_sprite(void) BANKED {
    // Frost Vault cannot contain any other slot-79 specialist. Reuse the
    // phase-safe town slot so this new silhouette has no permanent OBJ cost.
    set_sprite_data(SPR_ENEMY_FROST_LANCER, 1, sprite_enemy_frost_lancer);
}

void tiles_load_vine_coil_sprite(void) BANKED {
    // Verdant Hollow is the only stage that carries the Vine Coil, so its
    // living-seed silhouette can reclaim the town-only apothecary tile.
    set_sprite_data(SPR_ENEMY_VINE_COIL, 1, sprite_enemy_vine_coil);
}

void tiles_load_shard_crab_sprite(void) BANKED {
    // Crystal Caverns has no other stage-specific slot-79 enemy, so the
    // Shard Crab's shell silhouette reclaims the town-only tile for combat.
    set_sprite_data(SPR_ENEMY_SHARD_CRAB, 1, sprite_enemy_shard_crab);
}

void tiles_load_void_halo_sprite(void) BANKED {
    // Void Sanctum cannot host any other stage-local slot-79 specialist, so
    // its wide orbit silhouette reuses the same phase-safe town tile.
    set_sprite_data(SPR_ENEMY_VOID_HALO, 1, sprite_enemy_void_halo);
}

void tiles_load_merchant_callout_sprite(void) BANKED {
    set_sprite_data(SPR_MERCHANT_CALLOUT, 1, sprite_fx_merchant_callout);
}

void tiles_load_spear_sprite(void) BANKED {
    // In dungeon rooms slot 123 has no resident NPC. Reclaim it for a real
    // long-shaft silhouette instead of making Astral Spear look like a claw.
    set_sprite_data(SPR_FX_SPEAR, 1, sprite_fx_spear);
}

void tiles_load_miniboss(u8 stage) BANKED {
    // Load this stage's 16x16 mini-boss into the shared SPR_BOSS slot so each
    // stage's mini-boss looks distinct. Variant must match the palette table
    // in procgen.c (miniboss spawn): 0=sentinel,1=orc,2=skeleton,3=bomber,
    // 4=warlock. Pose 0 is resident until miniboss_anim_tick streams the
    // step and telegraph poses into the same four tiles.
    miniboss_pose_load((u8)(stage_mb_variant[stage < 9 ? stage : 8] * 3u));
}

void reaper_pose_load(u8 pose) BANKED;

void tiles_load_boss_big(u8 stage) BANKED {
    // Load the current stage's distinct 32x32 boss into the fixed 16-tile
    // slot range (SPR_BOSS_BIG). Only the active stage's art is resident.
    stage = (stage < 9) ? stage : 8;
    large_boss_reset();
    // #1505: stage 4's Colossus is the BG-tile Frost Wyrm (frost_wyrm.c),
    // whose body uses bank-1 tiles 72..: the old Spider's OBJ art is gone.
    if (stage==4 || stage==7) large_boss_load(stage);
    if (stage == 5) { reaper_pose_load(255); return; }
    // Cast before shifting: SDCC otherwise keeps the u8 arithmetic and a
    // 256-byte row stride wraps to zero, selecting stage 0 every time.
    set_sprite_data(SPR_BOSS_BIG, 16,
        sprite_boss_stages + (((u16)stage) << 8));
}

void tiles_load_fx_sprites(void) BANKED {
    set_sprite_data(SPR_BULLET,     1, sprite_fx_bullet_a);
    set_sprite_data(SPR_BULLET_B,   1, sprite_fx_bullet_b);
    set_sprite_data(SPR_FX_MUZZLE,  1, sprite_fx_muzzle);
    set_sprite_data(SPR_FX_IMPACT,  1, sprite_fx_impact);
    set_sprite_data(SPR_ENEMY_WISP, 1, sprite_fx_wisp);
    set_sprite_data(SPR_ITEM_ORB,   1, sprite_fx_item_orb);
    set_sprite_data(SPR_SHOP_TAG,   1, sprite_fx_shop_tag);
    tiles_load_merchant_callout_sprite();
    set_sprite_data(SPR_SURGE_ORB,  1, sprite_fx_surge_orb);
    set_sprite_data(SPR_SHIELD_AURA, 1, sprite_fx_shield_aura);
    set_sprite_data(SPR_FX_BEAM_HEAD, 1, sprite_fx_beam_head);
    set_sprite_data(SPR_FX_BEAM_TAIL, 1, sprite_fx_beam_tail);
    set_sprite_data(SPR_FX_ARROW, 1, sprite_fx_arrow);
    // Wolfkin's physical attack is a readable steel sword, with a distinct
    // point, blade, crossguard, and hilt—not a bullet or a tiny bare fist.
    set_sprite_data(SPR_FX_SWING, 1, sprite_fx_sword);
}

void tiles_load_weapon_sprite(u8 weapon_index) BANKED {
    u16 id = (weapon_index < N_ITEMS) ? items[weapon_index].id : 0;
    // SPR_FX_SWING is deliberately multiplexed: only one primary weapon is
    // equipped at a time, so the current run can carry materially different
    // silhouettes without expanding the 128-tile OBJ atlas.
    if (id == 30u) {
        set_sprite_data(SPR_FX_SWING, 1, sprite_fx_flail);
    } else if (id == 1u) {
        set_sprite_data(SPR_FX_SWING, 1, sprite_fx_spike);
    } else if (id == 4u) {
        // Vespine's Stinger: its own banded needle (#508), not Sauran's wedge.
        set_sprite_data(SPR_FX_SWING, 1, sprite_fx_stinger);
    } else {
        // Claw Sword and Spirit Convergence retain authored steel.
        set_sprite_data(SPR_FX_SWING, 1, sprite_fx_sword);
    }
}

void tiles_load_shield_sprite(u8 class_id) BANKED {
    // Picsean's Tidal Guard is broader, softer water art. Sauran and the
    // short activation wards keep the compact faceted Stoneskin shard.
    set_sprite_data(SPR_SHIELD_AURA, 1,
        class_id == 3 ? sprite_fx_water_aura : sprite_fx_shield_aura);
}

// Compact hand-authored outdoor vocabulary. These are deliberately runtime
// tiles rather than font glyphs: villages and Riftwild must read as a world,
// not recolored dungeon masonry.
static const u8 bgt_grass[16] = {
    0x00,0x00, 0x10,0x00, 0x00,0x00, 0x02,0x00,
    0x00,0x00, 0x40,0x00, 0x00,0x00, 0x08,0x00
};
static const u8 bgt_path[16] = {
    0x55,0x00, 0x00,0x22, 0x11,0x00, 0x00,0x88,
    0x44,0x00, 0x00,0x11, 0x22,0x00, 0x00,0x44
};
static const u8 bgt_roof[16] = {
    0xFF,0x00, 0x81,0x7E, 0xFF,0x00, 0x18,0xE7,
    0xFF,0x00, 0x81,0x7E, 0xFF,0x00, 0x18,0xE7
};
static const u8 bgt_fence[16] = {
    0x24,0x24, 0x24,0x24, 0xFF,0xDB, 0xFF,0xDB,
    0x24,0x24, 0x24,0x24, 0xFF,0xDB, 0xFF,0xDB
};
static const u8 bgt_tree[16] = {
    0x18,0x18, 0x7E,0x66, 0xFF,0xBD, 0xDB,0xFF,
    0x7E,0x66, 0x3C,0x24, 0x18,0x18, 0x18,0x00
};
// Riftwild-only. Colour 0 is the shared outdoor ground (every Riftwild BG
// slot carries the field's ground colour 0), so the water body never uses
// it and a flower clump sits directly on the earth (tiles pass 2026-11-17).
static const u8 bgt_wild_flower[16] = {
    0x00,0x00, 0x20,0x20, 0x50,0x70, 0x24,0x04,
    0x0A,0x0E, 0x04,0x00, 0x00,0x00, 0x00,0x00
};
static const u8 bgt_wild_water[16] = {
    0xFF,0x00, 0xFF,0x00, 0xE7,0x18, 0xFF,0x00,
    0xFF,0x00, 0xFF,0x00, 0x7E,0x81, 0xFF,0x00
};
static const u8 bgt_wild_stone[16] = {
    0x18,0x18, 0x3C,0x24, 0x7E,0x42, 0x7E,0x5A,
    0x7E,0x42, 0x7E,0x66, 0x3C,0x24, 0x18,0x18
};
static const u8 bgt_wild_stump[16] = {
    0x00,0x00, 0x3C,0x3C, 0x7E,0x42, 0xFF,0xA5,
    0x7E,0x5A, 0x3C,0x24, 0x3C,0x24, 0x7E,0x42
};
static const u8 bgt_wild_climate[6][16] = {
    // Climate grounds repeat on every cell, so they are flat: one speck at
    // a fixed spot formed a visible dot lattice across the whole field. The
    // seeded bank-1 variants (about 1 cell in 8) add all the detail.
    // Mud.
    {0},
    // Sand.
    {0},
    // Snow.
    {0},
    // Hole body: plain void; the bank-1 lip tiles draw every edge.
    {0xFF,0x00, 0xFF,0x00, 0xFF,0x00, 0xFF,0x00,
     0xFF,0x00, 0xFF,0x00, 0xFF,0x00, 0xFF,0x00},
    // Mountain: stepped peak, snow/shine cap, and a dense rock foot.
    {0x18,0x18, 0x3C,0x24, 0x7E,0x42, 0xFF,0x81,
     0xFF,0x99, 0xFF,0xA5, 0xFF,0xC3, 0xFF,0xFF},
    // Reeds: three tall wetland stalks with hooked seed heads.
    {0x24,0x24, 0x6C,0x48, 0x24,0x24, 0x25,0x24,
     0x24,0x24, 0xA4,0x24, 0x24,0x24, 0x7E,0x24},
};
// A square gargoyle/vent face with a bright horizontal firing slit. It reads
// as wall machinery before its palette flashes amber for the launch warning.
static const u8 bgt_arrow_trap[16] = {
    0xFF,0xFF, 0x81,0xFF, 0xA5,0xDB, 0xBD,0xC3,
    0x81,0xFF, 0xBD,0xC3, 0x81,0xFF, 0xFF,0xFF,
};
static const u8 bgt_gate_tiles[5][16] = {
    // Titan boulder: dense stone bearing a square strength rune.
    {0x3C,0x3C, 0x7E,0x42, 0xFF,0x81, 0xE7,0x99,
     0xE7,0x99, 0xFF,0x81, 0x7E,0x42, 0x3C,0x3C},
    // Deep water: three heavy currents, distinct from harmless pond trim.
    {0x00,0x3C, 0x7E,0xC3, 0x00,0x00, 0x3C,0x7E,
     0xC3,0x00, 0x00,0x3C, 0x7E,0xC3, 0x00,0x00},
    // Chasm: broken pale ledges around a visibly empty center.
    {0xFF,0x81, 0x81,0x81, 0x81,0x81, 0x81,0x81,
     0x81,0x81, 0x81,0x81, 0x81,0x81, 0xFF,0x81},
    // Thorn lattice: crossed hooked vines, not generic spikes.
    {0x81,0x81, 0x42,0xC3, 0xA5,0x66, 0x5A,0x3C,
     0x5A,0x3C, 0xA5,0x66, 0x42,0xC3, 0x81,0x81},
    // Hive vent: narrow breathing slits only Vespine can enter.
    {0xDB,0xDB, 0xDB,0xDB, 0xDB,0xDB, 0xDB,0xDB,
     0xDB,0xDB, 0xDB,0xDB, 0xDB,0xDB, 0xDB,0xDB},
};

// Pit quarter (top-left of a 2x2 hole; the other three are its flips).
// Amber danger palette (BGPAL_CRACK, as spikes): a striped yellow and amber
// warning rim (3/2), a dark orange inner edge (1) and a near-black bottom
// (0), so a deadly pit reads apart from a Riftwild hook gap.
static const u8 bgt_pit_quarter[16] = {
    0xCC,0xFF, 0xFF,0x80, 0x40,0x80, 0x40,0x80,
    0xC0,0x80, 0xC0,0x80, 0x40,0x80, 0x40,0x80,
};

void tiles_load_dungeon_bg(void) BANKED {
    // Authored dungeon tileset (slot 0 = void/black; the rest overwrite the
    // former flat placeholders).
    set_bkg_data(BGT_VOID,    1, bg_tile_void);
    set_bkg_data(BGT_FLOOR,   1, bgt_floor_plain);
    set_bkg_data(BGT_WALL,    1, bgt_wall_brick);
    set_bkg_data(BGT_DOOR,    1, bgt_door_frame);
    set_bkg_data(BGT_DOOR_LOCKED, 1, bgt_door_locked);
    set_bkg_data(BGT_ARROW_TRAP, 1, bgt_arrow_trap);
    set_bkg_data(BGT_FLOOR2,  1, bgt_floor_crack);
    set_bkg_data(BGT_FLOOR3,  1, bgt_floor_pebble);
    set_bkg_data(BGT_PILLAR,  1, bgt_pillar);
    set_bkg_data(BGT_CRYSTAL, 1, bgt_crystal);
    set_bkg_data(BGT_RUBBLE,  1, bgt_rubble);
    set_bkg_data(BGT_WALL_CRACK, 1, bgt_wall_crack);
    set_bkg_data(BGT_WALL_BOMB, 1, bgt_wall_bomb);
    set_bkg_data(BGT_BLOCK,    1, bgt_block16_tl);
    set_bkg_data(BGT_BLOCK_TR, 1, bgt_block16_tr);
    set_bkg_data(BGT_BLOCK_BL, 1, bgt_block16_bl);
    set_bkg_data(BGT_BLOCK_BR, 1, bgt_block16_br);
    set_bkg_data(BGT_SPIKES,   1, bgt_spikes);
    set_bkg_data(BGT_POT,      1, bgt_pot);
    set_bkg_data(BGT_SWITCH,   1, bgt_switch);
    set_bkg_data(BGT_PORTAL,   1, bgt_portal);
    set_bkg_data(BGT_GRASS,    1, bgt_grass);
    set_bkg_data(BGT_PATH,     1, bgt_path);
    set_bkg_data(BGT_ROOF,     1, bgt_roof);
    set_bkg_data(BGT_FENCE,    1, bgt_fence);
    set_bkg_data(BGT_TREE,     1, bgt_tree);
    set_bkg_data(BGT_WILD_FLOWER, 1, bgt_wild_flower);
    set_bkg_data(BGT_WILD_WATER,  1, bgt_wild_water);
    set_bkg_data(BGT_WILD_STONE,  1, bgt_wild_stone);
    set_bkg_data(BGT_WILD_STUMP,  1, bgt_wild_stump);
    set_bkg_data(BGT_GATE_BOULDER, 5, bgt_gate_tiles[0]);
    set_bkg_data(BGT_WILD_MUD, 6, bgt_wild_climate[0]);
    // The pit quarter lives in VRAM bank 1 (BGT_PIT), whose tile 5 the
    // Riftwild atlas owns outdoors; every dungeon room entry restores it.
    if (!run_state.world_mode) {
        VBK_REG = 1;
        set_bkg_data(BGT_PIT, 1, bgt_pit_quarter);
        VBK_REG = 0;
    }
}

// Colossus rooms need a different texture hierarchy from ordinary dungeon
// exploration. A repeated crack/pebble field competes with the giant BG body,
// its moving weak point, and dense projectile tells. Keep the broad plane one
// quiet colour, then let procgen place only a few low-contrast border inlays.
// All three slots retain the floor palette, so none of this can masquerade as
// a hazard or interactive object.
static const u8 bgt_arena_quiet[16] = {
    0x00,0xFF, 0x00,0xFF, 0x00,0xFF, 0x00,0xFF,
    0x00,0xFF, 0x00,0xFF, 0x00,0xFF, 0x00,0xFF
};
static const u8 bgt_arena_inlay[16] = {
    0xFF,0xFF, 0x81,0xFF, 0x81,0xFF, 0x81,0xFF,
    0x81,0xFF, 0x81,0xFF, 0x81,0xFF, 0xFF,0xFF
};
static const u8 bgt_arena_seal[16] = {
    0x00,0xFF, 0x18,0xFF, 0x24,0xFF, 0x42,0xFF,
    0x42,0xFF, 0x24,0xFF, 0x18,0xFF, 0x00,0xFF
};

void tiles_load_arena_floor(void) BANKED {
    set_bkg_data(BGT_FLOOR,  1, bgt_arena_quiet);
    set_bkg_data(BGT_FLOOR2, 1, bgt_arena_inlay);
    set_bkg_data(BGT_FLOOR3, 1, bgt_arena_seal);
}

void tiles_load_standard_floor(void) BANKED {
    set_bkg_data(BGT_FLOOR,  1, bgt_floor_plain);
    set_bkg_data(BGT_FLOOR2, 1, bgt_floor_crack);
    set_bkg_data(BGT_FLOOR3, 1, bgt_floor_pebble);
}
