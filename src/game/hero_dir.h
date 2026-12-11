#ifndef QUINTRA_HERO_DIR_H
#define QUINTRA_HERO_DIR_H
#include <gb/gb.h>
#include "core/types.h"

// Hero walk views. Every hero has a native view (front for Wolfkin, Picsean
// and Vespine; right profile for Sauran and Corvin) plus two extra views
// from the hero-dir atlas. The three are ranked 0 (native), 1, 2; in rooms
// the active class's rank-r view lives in class slot (class + r) % 5 of the
// idle, stride, and Convergence bands, i.e. in inactive heroes' slots.
#define HERO_VIEW_DOWN 0
#define HERO_VIEW_SIDE 1
#define HERO_VIEW_UP   2

// Classes whose side view is real right-facing art, so it is mirrored for
// west: all five walk views and all five Convergence (powered-up) views
// (GPT Image 2 via sprite-eval, the cute pass of #567).
#define HERO_SIDE_ART_MASK      0x1F
#define HERO_ASC_SIDE_ART_MASK  0x1F

// Slot (0..4) holding the rank-r view of class_id: (class_id + rank) mod 5.
// Constant-folded when both arguments are literals (the generated atlas
// loader). class_id < 5 and rank <= 2, so one conditional subtract is exact;
// a `% 5u` here was a 16-bit software modulo on every room frame (hero_pose),
// which tipped the Hexa sanctum under its draw budget (#369).
#define hero_dir_slot(class_id, rank) \
    ((u8)((u8)((u8)(class_id) + (u8)(rank)) >= 5u \
        ? (u8)((u8)(class_id) + (u8)(rank) - 5u) \
        : (u8)((u8)(class_id) + (u8)(rank))))

// Pose for the active hero in band `band` (SPR_CLASS_BASE,
// SPR_CLASS_WALK_A_BASE, ...) and player.facing. Low byte: first of its
// four tiles. Bit 8: mirror it (OAM X-flip, columns swapped). Bit 9: it is
// a side view (the Convergence stride passes instead of mirroring). Bands with a
// single view (hurt, the claim pose) use the native slot. No WRAM: the
// room is at its stack floor.
u16 hero_pose(u8 band) BANKED;
#define HERO_POSE_TILE(p)  ((u8)(p))
#define HERO_POSE_FLIP(p)  ((u8)((p) >> 8) & 1u)
#define HERO_POSE_SIDE(p)  ((u8)((p) >> 9) & 1u)
// Slot of a pose tile within its band (indexes the Convergence lower strip).
#define HERO_POSE_SLOT(tile, band) ((u8)((u8)((tile) - (band)) >> 2))

// Copy the active class's two extra views into the inactive slots. Call
// after tiles_load_all_class_sprites() whenever a room is (re)entered.
void tiles_load_hero_dir_atlas(u8 class_id) BANKED;

#endif
