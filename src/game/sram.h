// Battery-backed suspend save (SRAM bank 0). One slot: the current run.
// Saved on every room entry, cleared on death/victory/new-run — so quitting
// mid-run resumes at the current room, but permadeath still means death.
#ifndef QUINTRA_GAME_SRAM_H
#define QUINTRA_GAME_SRAM_H

#include <gb/gb.h>
#include "core/types.h"

u8   sram_run_valid(void) BANKED;   // 1 = a resumable run is stored
void sram_save_run(void) BANKED;    // snapshot run_state + player
u8   sram_load_run(void) BANKED;    // restore; 1 = ok, 0 = invalid/corrupt
void sram_clear_run(void) BANKED;   // invalidate (death / victory / new run)
// After sram_load_run copies a record into WRAM: 0 if a table-indexing or
// world-choosing field is out of range (#540), and wipes the record so the
// title stops offering CONTINUE; clamps HP to the cap.
u8   sram_run_fields_ok(void) BANKED;

// Meta-progress (SRAM bank 1) — survives across runs. "Only knowledge
// persists" stays true for the RUN; these are the pilot's trophies.
u16  sram_meta_best(void) BANKED;      // best score ever (0 on fresh cart)
u16  sram_meta_wins(void) BANKED;      // total victorious runs
u16  sram_meta_runs(void) BANKED;      // total runs ended (win or death)
u16  sram_meta_best_time(void) BANKED; // fastest WIN in seconds (0xFFFF = none)
// Record a run's end. Returns flag bits: 1 = new best score,
// 2 = new fastest win (only possible when won).
u8   sram_meta_record(u16 score, u8 won, u16 time_s) BANKED;
// meta_flags bits. Checksum moved to the following byte; legacy v2
// records migrate in place instead of being wiped.
#define META_FLAG_VOID_LORD_CLEARED 0x01
#define META_FLAG_HEXA_BEATEN       0x02
// Player option, not a trophy: CUTSCENES OFF (clear = ONCE per run).
#define META_FLAG_CUTSCENES_OFF     0x04
// Trophy: a run ended holding all nine Farfold relics (#256 tier III).
#define META_FLAG_FARFOLD_CROWN     0x08
u8   sram_meta_flags(void) BANKED;
// Badge + optional best score. Does not change runs or wins.
u8   sram_meta_note_hexa(u16 score) BANKED;
// Set or clear one meta_flags bit (option bits such as CUTSCENES OFF).
void sram_meta_set_flag(u8 bit, u8 on) BANKED;

// Per-hero campaign trophies (#243). Five vessels, same order as class_id.
// Counts saturate at 255. Tier is the best difficulty that hero has won.
#define HERO_TROPHY_SLOTS   5
// Solmar's crown (#1302) is a sixth slot in its own SRAM block (sram_meta.c)
// and the sixth entry of class select's crown arrays. The five-hero unlock
// still reads only HERO_TROPHY_SLOTS.
#define SOLMAR_TROPHY       5
#define CROWN_SLOTS         6
#define CROWN_TIER_NONE     0
#define CROWN_TIER_EASY     1
#define CROWN_TIER_NORMAL   2  /* Normal, and any future harder mode */
// Fills CROWN_SLOTS entries: the five heroes, then Solmar.
void sram_meta_hero_trophies(u8 *wins, u8 *tiers) BANKED;
// Increment that hero's win count once and raise their tier if needed.
// class_id SOLMAR_TROPHY records Solmar's crown.
// difficulty is a DIFFICULTY_* value from the run that just won.
void sram_meta_record_hero_win(u8 class_id, u8 difficulty) BANKED;
// The Solmar duel (#1915): 0 never beaten, else the best win's CROWN_TIER_*, and
// that tier's best time in seconds (`best` may be 0).
u8   sram_meta_duel(u16 *best) BANKED;
void sram_meta_note_duel(u8 easy, u16 seconds) BANKED;

#endif
