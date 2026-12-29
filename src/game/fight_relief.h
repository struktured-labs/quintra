#ifndef QUINTRA_GAME_FIGHT_RELIEF_H
#define QUINTRA_GAME_FIGHT_RELIEF_H
// #579/#661 fight relief, kept in a roomy bank (34) so the hot combat and
// status banks, and the full Game Over bank, only pay for a far call.
#include <gb/gb.h>
#include "core/types.h"

// i-frames granted when Stop ends (runs out or a hit shatters it).
#define STOP_END_IFRAMES 150
// Bit 7 of fight_gameover_record(): the fall kept the Colossus checkpoint.
#define FIGHT_CHECKPOINT 0x80
// colossus_soak_carry value that turns the damage cut off.
#define FIGHT_SOAK_OFF 0xFF
extern u8 colossus_soak_carry;      // Solmar's duel turns it off, the title on (#1915)

// #1645: a hit the soak (or the room share) cut to 0 is a block. It keeps
// the i-frames a hit grants, so the hit cadence and balance are unchanged,
// but it reads as a block: SFX_BLOCK, no HP redraw, no shake, no hitstop,
// and no flicker for the block's own i-frames: this holds what is left of
// them, and the hero flickers only while player.iframes is above it, so a
// later grant (a real hit, a Will art, a Stop thaw) still shows.
extern u8 fight_soak_quiet;
// SFX_BLOCK at most once every this many frames (a no-i-frame reflect can
// be struck by a whole volley).
#define FIGHT_BLOCK_SFX_GAP 8
// The block voice alone, with that gap (boss_link's reflect).
void fight_block_sfx(void) BANKED;
// The feedback for a hurt that has already set its HP and i-frames. A real
// hit (taken > 0) redraws the hearts and plays `hurt_sfx`, and returns 1
// (the caller adds its shake or hitstop). A block plays SFX_BLOCK and
// returns 0.
u8 fight_hurt_feedback(u8 taken, u8 hurt_sfx) BANKED;
// A thawing hero gets STOP_END_IFRAMES to move before the next hit.
void fight_stop_thaw(void) BANKED;
// Damage the hero takes in a campaign Colossus fight (stages 1-9), scaled
// by colossus_hit_pct[stage] with a carried remainder (so 1-damage hits are
// cut too, on average); in the post-win descent, by
// content's descent_hit_pct for its silhouette (#1545). Everything else
// is unchanged.
u8 fight_colossus_soak(u8 taken) BANKED;
// #710: a Fold Star's touch grants at least this many i-frames (a normal
// contact grants 30) and shoves the star 8 px off the hero, so it cannot pin
// a melee hero against it for hit after hit. All difficulties.
#define FOLD_STAR_CONTACT_IFRAMES 90
// #710: on Normal, a dungeon enemy body's touch (not a shot, not a giant)
// costs this percent of its hit, per class (class_id order), with a carried
// remainder like fight_colossus_soak (outside boss rooms).
// Sauran 50, Vespine 25. Enemy shots (ENT_PROJECTILE) use a second per-class
// table, Vespine 50. Sauran and Vespine are the short-reach melee heroes who
// trade contact every fight. 100 leaves a class unchanged.
u8 fight_body_share(u8 idx, u8 taken) BANKED;
// After a contact hit has set the hero's recovery: the Fold Star rule above.
void fight_contact_recover(u8 idx) BANKED;
// Game Over bookkeeping. A fall in a live Colossus fight or in Hexa
// Dragmar's sanctum keeps the arena-door (or sanctum-entry) suspend save and
// records nothing: returns FIGHT_CHECKPOINT.
// Otherwise the suspend save is cleared and the run recorded: returns
// sram_meta_record()'s new-best flags.
u8 fight_gameover_record(void) BANKED;
#endif
