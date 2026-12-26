#ifndef QUINTRA_BRIAR_CROWN_H
#define QUINTRA_BRIAR_CROWN_H
// Briar Crown (#1467): stage 2's Colossus, the Storm Serpent rebuilt. The
// coil (render/serpent_body.c) is a living thorn hedge and the 12-OBJ head
// is a crown that stays shut, armoured on every player damage path, until
// the hedge is hurt. Design: docs/superpowers/specs/2026-12-17-briar-crown-
// overhaul.md. Code lives in bank 51.
#include <gb/gb.h>
#include "core/types.h"
#include "game/entity.h"

#define BRIAR_SKIN 1
// Every Briar hit (shots, lunge, lash) is 1, as Harkstone's (#1445).
#define BR_HIT 1
// Normal HP is the stage share in procgen.c (240 x 36% = 86). Easy, which
// shares that table, is scaled to about 63 here.
#define BR_EASY_HP_PCT 73

// Ticks the crown stays open.
#define BRIAR_ST_DASH 4           // the core's state while it lunges
extern u8 br_bloom;
// Winded (#1726): an attack that ends with the crown shut for WIND_GAP
// seconds leaves it panting in place; after a tell it hangs open by itself.
// Nonzero through the tell: br_lunge_t at which it opens.
extern u8 br_wind;
extern u8 br_shut_at, br_lunge_t;
extern u8 br_auto_open;        // tests, telemetry: this opening was its own
// 1 on the tick after a braced one (a ripe bud halves the hedge's pace).
extern u8 br_brace;

// Buds (§4): up to BR_BUDS knots ride the hedge at trail segments 24, 32
// and 40. Each swells, ripens, then closes. Three hits pop a ripe one: the
// hedge withers from that segment to the tip and the crown blooms.
#define BR_BUDS 3
#define BR_BUD_NONE  0
#define BR_BUD_SWELL 1
#define BR_BUD_RIPE  2
#define BR_BUD_CLOSE 3
extern u8 br_bud_seg[BR_BUDS];     // trail index (serpent_tail_x/y)
extern u8 br_bud_phase[BR_BUDS];
extern u8 br_bud_x[BR_BUDS];       // the cell drawn, 0xFF none
extern u8 br_bud_y[BR_BUDS];
// The first withered trail segment; 0xFF while the whole hedge lives.
// Withered segments are dry twigs on the floor: no shot block, no lash.
// They lie a second, then crumble from the tip; a meal greens them again
// (#1726, briar_snake.c). In Act IV (BR_ACT_WITHER) they stay.
extern u8 br_wither;
#define BR_ACT_WITHER 3
#define BR_LAST_EVERY 4             // every 4th Act IV unwind is a Last Bloom
extern u8 br_unwinds;

// VRAM bank-1 BG tiles (boss rooms upload their own art there, as the
// huge Golem and Harkstone do): two bud frames, three dead-twig variants.
#define BR_T_BUD    52              // 52 swelling, 53 ripe
#define BR_T_DEAD   9               // 9..11
#define BR_T_ROSE   12              // 12..13, Act III's flowering hedge
#define BR_T_POLLEN 14              // Pollen Storm's column mark
#define BR_T_WRECK  40              // 40..51, the toppled crown (#1443)
#define BR_T_CRACK  15              // 15..16, a ripe bud at 1 and 2 hits
#define BR_T_LIT    17              // the burn's fuse...
#define BR_T_LIT_HEAD 18            // ...and its front
#define BR_T_KNOT   19              // the coil a marked lunge will hit
#define BR_T_GULP   20              // a meal going down
#define BR_T_VINE   54              // the neck a burst pulls thin
#define BR_ATTR_BUD  (6 | 0x08)     // hedge palette, VRAM bank 1
#define BR_ATTR_DEAD (0 | 0x08)     // floor palette, VRAM bank 1

// serpent_body.c (bank 15) owns these: which drawn cells are live hedge,
// and cells to redraw on the next draw though their occupancy is unchanged.
extern u8 serpent_body_live[68];
extern u8 serpent_body_touch[68];
extern u8 serpent_body_rose[68];
extern u8 serpent_body_pollen[68];
// Act III's rose front: live trail segments below it are in flower (0 none).
extern u8 br_rose;

// From serpent_body_draw when the hedge art (re)loads.
void briar_upload_tiles(void) BANKED;
// From serpent_tail_blocks (bank 17): a shot on hedge cell (tx, ty). Returns
// 1 if a bud took it (counted if ripe), 0 if no bud is there.
u8 briar_bud_shot(u8 tx, u8 ty) BANKED;
// Also from serpent_tail_blocks: a shot of `element` on live hedge cell
// (tx, ty). A fire hit lights the hedge (way to win 3, §7): the burn creeps
// one segment per 8 ticks to the crown, which then blooms 40 ticks and
// catches the burn status. One front at a time, 120 ticks apart. Returns 1
// if it lit; the shot is blocked either way.
u8 briar_burn_shot(u8 tx, u8 ty, u8 element) BANKED;
extern u8 br_burn_seg;
extern u8 br_bud_hits[BR_BUDS];

// The crown's motion (enemy_boss_motion.c, bank 1 case): the Storm Serpent's
// feed, constrict and unwind (enemy_serpent.c), plus Briar's lunge, snag
// and Last Bloom (states 3..6), and the Act IV thorn ring.
void briar_motion(entity_t *e) BANKED;
// Its volley (enemy_boss_volley.c): thorns and petals, or in Act III's bloom
// a Pollen Storm every third. Returns the cadence.
u8 briar_volley(entity_t *e) BANKED;
// briar_volley.c (#1766): the act's next beat; returns its pause.
u8 briar_beat(entity_t *e) BANKED;
extern u8 br_beat;

// The wreck (#1443, design doc §8): 1 after the kill. The dead hedge stays
// where it fell as dry bramble, and the wilted crown lies where the crown
// was, in BG tiles on the floor palette. BG art only: no collision, no
// shot block, no lash.
extern u8 br_dead;
// From the kill (combat.c), before the body is retired: stand the wreck.
void briar_fall(u8 j) BANKED;
// From golem_huge_stamp, at the end of every arena draw (room entry, a Pack
// close): redraw the wreck in the arena it fell in.
void briar_wreck_stamp(void) BANKED;

// Every boss tick, from boss_phase_tick (bank 15), stagger included.
void briar_tick(entity_t *e) BANKED;
// The arena was (re)built: the next tick sets the fight up.
void briar_reset(void) BANKED;
// 1 if body j is Briar Crown's crown and it is shut.
u8 briar_shut(u8 j) BANKED;
// From the shared player damage pipeline (combat_shot_hit.c): a shut crown
// turns shot i away (clank, retired) and returns 1. Spells, the Vortex and
// Max-Will pass their carriers through the same pipeline; each re-arms a
// retired carrier on its next hit.
u8 briar_reject(u8 i, u8 j) BANKED;

#endif
