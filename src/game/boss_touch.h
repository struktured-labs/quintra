#ifndef QUINTRA_GAME_BOSS_TOUCH_H
#define QUINTRA_GAME_BOSS_TOUCH_H

// What touching a boss's body costs, and how it throws the hero clear
// (#1828). One table for all ten: turn it up or down in boss_touch.c.

#include <gb/gb.h>
#include "core/types.h"
#include "game/boss_touch.h"
#include "game/entity.h"

// What a body's contact test answers (large_boss_contact, hexa_touches_player),
// and what the bodies that deal their own touch pass on.
#define TOUCH_NONE      0
#define TOUCH_BODY      1         // ran into it
#define TOUCH_FLOOR     2         // not the body: Hexa's lit coil. An ordinary hit
#define TOUCH_STRIKE    3         // a heavy strike: worse than a touch
#define TOUCH_GRAZE     4         // the Kilnbacks, Harkstone's landing: one half-heart
#define TOUCH_SIGNATURE 5         // the boss's own great blow

// Half-hearts a touch costs in this fight. DEF, the stage's share and the
// hero's share never take it lower.
u8 boss_touch_cost(u8 touch) BANKED;
// combat.c's contact walk: `taken` is the hit as computed there; the cost is
// at least the table's.
u8 boss_touch_taken(u8 taken, u8 touch) BANKED;
// Safety time after a touch, in passes.
u8 boss_touch_iframes(void) BANKED;
// Off the body, from the middle (cx, cy) outward, onto clear ground.
void boss_touch_throw(i16 cx, i16 cy) BANKED;
// The same for the contact walk: from entity e's body.
void boss_touch_throw_from(const entity_t *e) BANKED;
// Is the pad pushing the hero toward (cx, cy)? A body that moves onto a hero
// who is not walking into it moves them clear for nothing (Briar's
// hedge).
u8 boss_touch_walks_into(i16 cx, i16 cy) BANKED;
// A body with its own contact test (the Kiln King, Briar's hedge): cost,
// safety time, sound and shake. 0 when the hero is safe already. The caller
// throws the hero.
u8 boss_touch_hurt(u8 touch) BANKED;
// A boss's body has hit the hero (#1998): its sound and shake. Both contact
// paths call it, combat.c's walk and boss_touch_hurt.
void boss_touch_felt(void) BANKED;
// The Kiln's pack and the fusing husks: the first `count` of them.
void boss_touch_pack(u8 count) BANKED;
// boss_touch_hurt, then the throw off (cx, cy). A graze throws nobody.
u8 boss_touch_at(i16 cx, i16 cy, u8 touch) BANKED;
// The clock when a body last lay open to be hit. Each boss's own tick stamps
// it (BOSS_LIES_OPEN), not the contact test: that does not run while the hero
// is safe, and missed a window that shut in the meantime.
extern u16 boss_open_at;
#define BOSS_LIES_OPEN(open) do { if (open) boss_open_at = sys_time; } while (0)
// A contact test's own look at it: 0 while the body lies open and for
// BOSS_TOUCH_ARM ticks after.
u8 boss_touch_armed(u8 open) BANKED;
// The bosses drawn as sprites (Duskharrow, The Unnamer, Briar's crown): does
// the hero stand in the drawing? combat.c's own box is 13 px in the top-left
// corner of a body up to 40 px tall.
u8 boss_touch_sprite(const entity_t *e) BANKED;
// The slot the last Colossus spawned in (procgen.c). It goes stale when the
// fight ends: combat.c still checks the giant flag. It is there so that a
// bullet costs the contact walk one compare (#1075's frame time).
extern u8 boss_sprite_slot;
// enemy_serpent_tail.c: the hero's feet are on Briar's hedge or on live thorn.
u8 serpent_bad_landing(void) BANKED;
// A sprite boss landed from a jump: a hero it came down on is thrown clear
// for nothing, with 30 ticks of safety to walk on.
void boss_touch_landed(const entity_t *e) BANKED;
// The solid bodies (Rimeweaver, Bogheart, the Sun Golem): is the hero up
// against the drawn part of it? Not while it lies open to be hit, nor for
// BOSS_TOUCH_ARM ticks after, nor in a Doom Strike.
u8 boss_touch_solid(u8 skin) BANKED;
// A solid body has glided or walked a step. A hero it came up against is
// thrown clear for nothing: they did not run into it.
void boss_touch_arrived(u8 skin) BANKED;

#endif
