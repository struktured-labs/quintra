// HUD — bottom-row strip rendered via the GBC WINDOW layer.
// Shows: hearts (HP) | MP | depth | Will lane | coins
#ifndef QUINTRA_RENDER_HUD_H
#define QUINTRA_RENDER_HUD_H

#include <gb/gb.h>
#include "core/types.h"

// 8 hearts = 16 half-hearts. Champions start at 3-5 hearts (#207) and grow
// toward the cap: a heart from every Colossus, plus Iron Heart / Vampiric
// Sigil upgrades.
#define HUD_MAX_HEARTS 8
#define HP_CAP        16     // half-hearts; enforced on all HP gains

void hud_init(void) BANKED;          // load tiles + position window + initial draw
void hud_show(void) BANKED;          // SHOW_WIN
void hud_hide(void) BANKED;          // HIDE_WIN
// The room's HUD owns its tiles: from hud_init to hud_hide. A menu page keeps its
// font in the same ones, and a hero dealt there runs the pickup code, whose
// notices and digits wrote letters over the page's 0, 1, P and Q (#1900). Every
// HUD tile writer asks first; hud_init draws the lot again for the next room.
extern u8 hud_live;
void hud_redraw_hp(void) BANKED;     // call when player.hp / hp_max changes
void hud_redraw_mp(void) BANKED;     // call when player.mp changes (blue digits)
// hud_lent.c: palettes 5 and 6 a boss's body wears in this room. The HUD
// neither writes nor shows a lent slot again until the next room.
#define HUD_LENT_WILL 1    // palette 5: the Will lane and most notices
#define HUD_LENT_MP   2    // palette 6: the magic digits
#define HUD_LENT_BOTH 3
#define HUD_LENT_LOCK 4    // by Hexa's sanctum, whose art and floor differ
extern u8 hud_lent;
void hud_lent_check(void) BANKED;    // note them and redraw what they touch
void hud_lent_reset(void) BANKED;    // hud_init
extern u8 hud_lent_room;             // magic_room_serial they are lent in
void hud_lent_back(void) BANKED;     // the first tick in another room (#1972)
extern u8 hud_lane_palette;          // hud.c: the palette cols 12..15 are on
void hud_lent_floor(void) BANKED;    // the body's see-through colour, live
#define HUD_MP_PAL_1 BGR555(10, 14, 20)   // both magic palettes' colour 1
void hud_notice_put(u8 *row, u8 *attrs) BANKED;   // cols 10..15
void hud_notice_redraw(void) BANKED;              // hud_notice.c
void hud_redraw_coins(void) BANKED;  // call when player.coins changes
void hud_redraw_depth(void) BANKED;  // call when run_state.room_counter changes
void hud_show_offer(u8 ware, u8 price) BANKED; // icon + market price in cols 12..15
void hud_clear_offer(void) BANKED;    // clear a proximity price after leaving the stall
// Active power-up in the contextual lane: icon, zero-padded seconds,
// optional Aegis pip tile (hits 0xFF = none). blink hides the icon
// during the last seconds.
void hud_show_powerup(u8 icon, u8 secs, u8 hits, u8 blink) BANKED;
void hud_powerup_release(void) BANKED;
void hud_show_loot_timer(u8 seconds) BANKED; // secret-vault relic icon + seconds
void hud_clear_loot_timer(void) BANKED;
// Boss HP as a 4-segment bar (cols 12-15). max==0 clears the bar.
// Caches internally: cheap to call every frame.
// The Will meter: a four-cell contextual HUD lane, the stored-tier digit with
// the mastery pips (#1683) and a 21-step fill bar (#1740, hud_will.c). Runs
// every second room tick and uploads only the cells whose pixels changed.
// The caller owns priority: nearby-shop prompts supersede it. Boss HP never
// takes this lane; it reads on the overlay bar (boss_bar.h, #556).
void hud_redraw_action_charge(u8 cur, u8 max) BANKED;
// Compose the digit cell HUD_WILL_TIER: tier 0..4 or HUD_WILL_LOCKED (the
// padlock), pips 0..4, and a style.
#define HUD_WILL_LOCKED 5
#define TIER_PLAIN  0
#define TIER_HOP    1    // a pixel up, over a glowing line
#define TIER_INVERT 2    // cut out of a solid block
void hud_will_tile(u8 tier, u8 pips, u8 style) BANKED;
// Draw the bar: fill 0..HUD_BAR_STEPS pixels, a three-pixel glint from column
// `glint`, a look, and `all` to upload every cell instead of the changed ones.
#define HUD_BAR_STEPS    21
#define HUD_BAR_NO_GLINT 0xF0
#define HUD_BAR_LOCKED   1    // empty trough: the recast lock
#define HUD_BAR_SOLID    2    // one bright block: the bank strobe
void hud_will_bar(u8 fill, u8 glint, u8 look, u8 all) BANKED;
// The common step, and a third of the work: the bar on the glass has fill - 1
// pixels, no glint and look 0 or HUD_BAR_LOCKED, and gains one.
void hud_will_bar_step(u8 fill, u8 look) BANKED;
// The ready cue's ting, as the MAX recast lock ends with a tier stored
// (#2060, hud_will_ready.c; hud_will.c finds the beat).
void hud_will_ready_ting(void) BANKED;
void hud_will_reset(void) BANKED;     // hud_init
void hud_will_lane(u8 cur) BANKED;    // draw; the lane is ours this tick
// Notices borrow BG palette 5: set to NONE and the lane reloads its own.
#define HUD_WILL_PAL_NONE 0xFF
extern u8 hud_will_pal;
void hud_will_palette(u8 row) BANKED;     // tier 0..4 or HUD_WILL_LOCKED
void hud_will_palette_reset(void) BANKED;
extern u8 hud_will_rest;              // set: nothing moves but the fill
extern u8 hud_will_up, hud_will_down; // the charge at which the fill moves
extern u8 hud_will_stale;             // set: repaint every cell next tick
// Set by the bank that stores the first tier: "A MAX" waits until the gauge
// is full, so it never covers a bar that is filling (#1814).
extern u8 hud_will_hint_owed;
// Low-HP danger pulse: phase 1 flashes the heart color white-hot,
// phase 0 restores it. Cached — safe to call every frame.
void hud_low_hp_pulse(u8 phase) BANKED;
// Set before hud_low_hp_pulse(0) so a wrapped counter or a borrowed
// palette 7 cannot skip the restore to heart-red.
extern u8 hud_heart_force;
// Brief pickup/status card in cols 10..15. Multi-effect relics retain every
// meaningful stat/status card instead of silently hiding later effects.
void hud_show_stat_gain(u8 stat, u8 amount) BANKED;
void hud_show_status(u8 status) BANKED;
void hud_show_healing_blocked(void) BANKED;
void hud_show_hunger_curse(void) BANKED;
void hud_show_mp_full(void) BANKED;
void hud_show_hp_full(void) BANKED;
// Antidote cue: CURED in green.
void hud_show_cured(void) BANKED;
// #1293: hud_show_status(HUD_STATUS_TIRED) shows the TIRED card; Tired is
// not a slot kind (QSTATUS_COUNT <= it < the 0x75 special notices).
#define HUD_STATUS_TIRED 0x74
void hud_show_immune(void) BANKED;   // #1294
void hud_show_cache_guarded(void) BANKED;
// Name the capped stat when a boost cannot apply, e.g. SPDMAX.
void hud_show_stat_max(u8 stat) BANKED;
// Pickup words (six HUD cells). Keep in sync with notice_words[].
enum {
    NW_REVIVE, NW_FORK, NW_BOUNCE, NW_THORNS, NW_DRUM, NW_FLASK, NW_BLAST,
    NW_BEAM, NW_VAMP, NW_WARD, NW_CHART, NW_WEAPON, NW_HEALED, NW_SCOUT,
    NW_CLEAN, NW_BURST, NW_CHIME, NW_MIRROR, NW_CURE1, NW_HURT1,
    NW_COINMAX, NW_OWNED, NW_NOROOM, NW_KNOWN, NW_LOWHP, NW_ASWAP,
    NW_WARDED,
    // Secret merchants: bottle latch, Riftwell re-arm, charm names.
    NW_ARMED, NW_REARM, NW_LIGHT, NW_COMB, NW_CINDER, NW_SKATES, NW_MASK,
    NW_LAMP, NW_SEAL, NW_PACT, NW_LAST, NW_BELL, NW_LURE, NW_WICK,
    // Power-up cards (held HUD_NOTICE_POWERUP_FRAMES). Keep NW_AEGIS first.
    NW_AEGIS, NW_BLOCK3, NW_LIMIT, NW_FREEMP, NW_MEND, NW_REGEN, NW_ENDED,
    NW_FORM, NW_COPIES, NW_HALO, NW_RING8, NW_REACH, NW_AREA4,
    NW_ASST, NW_BLOOM, NW_WINGS, NW_MATES,
    // Will cap raised by a Waygear tool (#208). Appended: ids above are stable.
    NW_WILLUP,
    // Pushing into a closed Law gate (#271). Appended: ids above are stable.
    NW_LAW,
    NW_POUCH,   // Antidote pouch already holds its three vials (#300)
    NW_MAXA,    // a Will tier is stored: the next A is the MAX art (#208)
    NW_START,   // new B item: START opens the B ITEMS page on it (#71)
    // The hero's gear advanced: hue, markings, crest (#254). Keep in order.
    NW_GEAR1, NW_GEAR2, NW_GEAR3,
    // What raised it, shown just before the GEAR word. Keep in order.
    NW_RELIC1, NW_RELIC3, NW_RELIC6, NW_BOSS1, NW_BOSS3, NW_BOSS6,
    // The Claw Sword grew a form (#210): Rendclaw, Shardclaw, Reapclaw.
    // Keep in order (indexed by the form).
    NW_CLAW_REND, NW_CLAW_SHARD, NW_CLAW_REAP,
    // The Turret Churn's Rime Pipes pickup: PIPES, then OPTION, since the
    // pocket also opens by timing or by shooting the turret (#1265).
    NW_PIPES, NW_OPTION,
    // A Colossus's Doom Strike omen (#1577, boss_doom.c).
    NW_DOOM,
    NW_BROOD, NW_HEART,   // Hexa Dragmar: what to hit now (#1765)
    NW_CLONES, NW_HUNT,   // Hero Clones power-up (#1743)
    NW_HEAD,    // Hexa Dragmar: a head lies open (#1818)
    NW_LETHAL,  // the first pit of a run (#1929)
    NW_COUNT
};
// Pickup notice kinds (below the 0x80 status flag, above the stat ids).
#define HUD_NOTICE_WORD  0x74   // amount = NW_* word id
// Two-tone compound notice words (#740, hud_notice_tone.c). The status
// kinds below must match hud_notice.c's HUD_NOTICE_STATUS / *FULL / NOHEAL.
#define HUD_TONE_STATUS 0x80
#define HUD_TONE_HPFULL 0x78
#define HUD_TONE_MPFULL 0x79
#define HUD_TONE_NOHEAL 0x7A
void hud_notice_two_tone(u8 kind, u8 amount, u8 *attrs) BANKED;
#define HUD_NOTICE_HEAL  0x73   // HEAL+n
#define HUD_NOTICE_MANA  0x72   // MANA+n
#define HUD_NOTICE_COIN  0x71   // coin +nn
#define HUD_NOTICE_LOSS  0x70   // amount = stat << 4 | n: ATK-1, MAX heart-2
#define HUD_NOTICE_NEED  0x6F   // NEEDnn: a ware costs more than the purse
// Bank 14: queue a pickup card unless the same kind+amount is already up.
void hud_notice_pair(u8 kind, u8 amount) BANKED;
// Bank 17 (pickup_notice.c): fill six word cells, return its palette code.
u8 hud_notice_word_fill(u8 word, u8 *row) BANKED;
void hud_show_word(u8 word) BANKED;       // 0xFF / out of range: no-op
// #2077: FOESnn in HUD red, the hostiles a combat seal still waits on. It
// rides the word card: word ids from NW_FOES_BASE carry the count.
// Both live in game/seal_rouse.c (bank 17 is nearly full).
#define NW_FOES_BASE 0xC0
void hud_show_foes(u8 n) BANKED;          // n clamps to 63
u8 hud_foes_fill(u8 word, u8 *row) BANKED;   // hud_notice_word_fill's half
// Low-priority word (NW_MAXA): idle lane only, replaced by any real notice.
void hud_show_hint(u8 word) BANKED;
void hud_show_heal(u8 n) BANKED;          // HEAL+n (refill, not max HP)
void hud_show_mana(u8 n) BANKED;          // MANA+n (refill, not max MP)
void hud_show_coins(u8 n) BANKED;         // coin +nn
void hud_show_need(u8 price) BANKED;      // NEEDnn: ware too expensive
void hud_show_stat_loss(u8 stat, u8 n) BANKED; // ATK-1, MAX heart-2
void hud_show_item(u8 item_id) BANKED;    // presence relic / tool word
void hud_show_curse(u8 kind) BANKED;      // CURSE + its concrete cost
void hud_show_boomerang(void) BANKED;
void hud_show_hookshot(void) BANKED;
void hud_show_secondary(u8 bomb) BANKED;
void hud_show_boss_link(u8 mode) BANKED;
void hud_tick_notice(void) BANKED;
void hud_redraw_all(void) BANKED;

#endif
