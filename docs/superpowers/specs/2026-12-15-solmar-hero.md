# Solmar, the sixth hero (#1302)

Carmelo approved Solmar on Dec 15 for live playtesting. The defaults are in the
[issue comment](https://github.com/struktured-labs/quintra/issues/1302#issuecomment-7751333571);
every choice here is reversible, and his playtest decides.

## What the player sees

**Class select.** A sixth row, SOLMAR, sits on the empty row above Wolfkin.
UP from Wolfkin and DOWN from Vespine both land on him.

**Picking his kit.**
- Press A on Solmar, then LEFT/RIGHT to pick the hero whose **attack** he
  carries.
- Press A again, then LEFT/RIGHT to pick the hero whose **magic** he casts.
- Press A a third time to start the run.
- UP/DOWN switches between the two rows, and B steps back.
- The A, B and TRAIT rows show the picks. The prompt reads `LR HERO    A NEXT`.
- SELECT still toggles Easy on the kit rows.

**His class-select page:**
- **Role:** ANY HERO KIT.
- **Stats:** HP 8, MP 6, AT 2, DF 1, SP 5, plus Wolfkin's +1 SP trait when he
  carries Wolfkin's attack. These are the five heroes' average
  stats. None is the best, and only DF ties the lowest, with four heroes.
- **Immunity:** IMMUNE STUN. Stun is the status the game calls STOP. He has no
  identity resist.
- **Epithet:** SPARK OF DAWN. **Vow:** SPARK WAKES DAWN.

**Unlock:**
- **Normal:** a Normal win with each of the five heroes, read from the hero
  trophies (all five tiers at `CROWN_TIER_NORMAL`).
- **Title:** on the main title, hold UP, A and B for ten seconds (#1930; it was
  a SELECT code on class select, which no thumb could hold).
  - Four low, soft notes play, the page warms to amber for a moment, and it says
    SOLMAR WAKES.
  - It lasts for this power-on only, so the real unlock stays meaningful.
  - Letting any of the three go before that does nothing, and nothing starts
    until A and B are both up. UP and B without A still open the Rift Index.
  - `solmar_unlocked()` is the one place that says whether he is unlocked.
- **Boss Rush:** the build screen's HERO row offers him once he is unlocked
  (#1727). His attack and magic heroes come from the rush's seed there.

## How a run carries him

`player_state_t` gains one byte at its end, `solmar`:
- Bit 7 is set while he is the hero.
- The low bits hold the hero whose magic he casts.
- `class_id` stays the hero whose **attack** he carries. So his primary weapon,
  Will, Oath, Spirit Convergence and traits (Wolfkin speed, Sauran regen and so
  on) are that hero's, unchanged.

Only these places read the byte:

| What | Where |
| --- | --- |
| Magic: the B spell, its element and palette, and the class-power B item | `magic.c` (`PLAYER_MAGIC_CLASS`), `inventory_aim.c`, `active_item = 10 + mag` |
| Stats | `player_init_solmar` (solmar.c), after `player_init_from_class(atk)` |
| Immunity | `status_resist.c`: STOP, and no identity resist |
| Art | `solmar_art_load` / `solmar_claim_load` (render/solmar_art.c, bank 43) |
| Pose | `hero_pose` (hero_dir.c): front-first like Wolfkin; side view east (mirrored west), back view north; Convergence, hurt and claim keep his front view, unflipped |
| Colours | `class_palette_load_hero` / `_load_obj`; `_cache_obj(slot, SOLMAR_LOOK)` on class select; gear tiers 1-3 from `SOLMAR_OBJ_TIER_PALETTES` |
| Trophies | `victory.c`: his win is his own crown (`SOLMAR_TROPHY`), not his attack hero's |
| Names | Pack header (`inventory.c`), Waygear page, Boss Rush reveal, results and best-rush record (`boss_rush.c`, hero 5) |

**Saves.** Suspend records written before this change were 52 bytes. They load
with the byte at 0, which means one of the five heroes. `sram_write.c` accepts
the old size and refuses a byte with stray bits or a magic hero above 4.

## Swapping mid-run (#1767)

The Pack's KIT page (`solmar_kit.c`, after B ITEMS, Solmar only) changes either
hero. Class select's picks are only the start.

- **Magic** changes at once: the byte's low bits, and `active_item` unless a B
  tool is in hand. Live wards and spells carry their own kind.
- **Attack** changes `class_id`, his weapon (a found one stays) and Wolfkin's
  +1 SPD at once. `solmar_swap_settle` runs as the room redraws: it plays the
  old hero for one call so that hero's own code ends a live MAX, then drops his
  shots. Each MAX art cleans up only for its own hero, so this cannot wait.
- **SPD:** bit 3 of the byte (`SOLMAR_SPD_CAPPED`) says the +1 found SPD at its
  cap, so there is none to take off. Records written before this have it 0,
  which is what they mean. `sram_run_fields_ok` refuses bits 4 to 6 as before.
- **Footing:** a hero who could not stand on a tile Solmar is standing on is
  skipped (Corvin over a pit, Picsean in water).
- **Farfold cache:** its relic was rolled from `class_id`. Solmar rolls as
  himself, or a swap and a re-entry would re-roll it.
- The swap is saved like everything else, at the next room entry.

## Art

The Spark A 7-pose set (`assets/solmar/spark_a_frames.json`, from
`art/solmar-drafts` 3bf76e91) was made with sprite-eval and
gpt-image-2.6-sunburst. `scripts/gen_solmar_art.py` turns it into
`src/render/solmar_art.{c,h}`; `make verify` checks it with `--check`.

His front idle and both front strides were redrawn by hand from that idle
(#1768). The generated strides reshaped his whole body, and one lost its eyes.
Now one head and face hold still through the walk while feet, wings and tail
move, as in his back view. `test_solmar_views` reads the face off the ROM.

OBJ VRAM has no free hero slot: each band is followed by other art. Solmar
plays with one hero's attack, and that hero's slot in every band holds nothing
else during the run, so his poses are written over it after the shared hero
loads. That covers rooms, the foyer vignette, the Pack, Boss Rush gifts and the
claim pose. Class select shows his preview in OBJ 24–27, which nothing on that
screen uses.

His side and back walk views (idle and both stride beats, from
`assets/solmar/views.json`) go where the attack hero's own extra views go:
the slots `hero_dir_slot(class, 1)` and `hero_dir_slot(class, 2)` of the
idle and stride bands, written by `solmar_art_load` after
`tiles_load_hero_dir_atlas`.

## Budget

- **Bank 3:** class select's ROLE, A, B and TRAIT tips moved to
  `class_select_rows.c` (bank 43), which also draws his rows. The five heroes'
  text and its order are unchanged. Bank 3 went from 306 free to 679.
- **Bank 27:** the stat-row colours for him reuse Wolfkin's, since the digit
  counts are the same (`test_solmar` pins this).
- **WRAM:** 7 bytes: the player byte, the session unlock, kit focus, two picks,
  the code step and `solmar_visible`. The stack reserve goes from 514 to 507;
  the floor is 384.

## Not covered yet (follow-ups after the playtest)

- His Convergence form has only its front view: no powered-up side or back
  art passed the sprite-eval dragon gate (`docs/art-drafts/solmar/views/` on
  `art/solmar-drafts`), so it is a re-roll for later.
- The ending's five champions, the Compass map icon (his attack hero's shape in
  his colours) and the attract demos are unchanged.

## His crown

His crown lives in its own block in SRAM bank 1, after the five heroes'
(`sram_meta.c`). Neither checksum covers the other, and older firmware, which
stops at byte 22, never sees it:

`[23] 'S' | [24] ver 1 | [25] wins | [26] tier | [27] sum([23..26])`

- A win as Solmar counts there with the heroes' rule: Easy gives the Easy
  crown, and Normal (or harder) the jewelled one.
- A cart without the block, or with a bad sum, reads as no wins. It is not
  corruption, and his next win writes a fresh block.
- Class select's crown arrays have a sixth entry (`CROWN_SLOTS`, +2 WRAM
  bytes). His row shows his count, gold or royal, from a row built in Game
  Over's borrowed scratch (`SCRATCH_CS_SOLMAR`; the two screens never
  overlap). His preview wears the head crown at the heroes' offsets.
- The five-hero unlock still reads only the five heroes.

The Boss Rush record keeps its hero in 3 bits, so Solmar is hero 5 there. Old
records never hold 5. `scripts/test_solmar_crown.py` covers the crown, the
names and CONTINUE.

## Tests

`scripts/test_solmar.py` (pyboy_suite) covers:
- the unlock (the title's hold has its own test, `test_solmar_title.py`);
- the wrap onto and off his row, and the kit picks;
- in the run: his stats, his poses in all six bands, his colours, his
  unflipped front view facing east, Stun immunity and no Blind immunity, and a
  B tap casting the magic hero's spell;
- his byte surviving the suspend save;
- the five-hero Normal unlock, and no unlock with one Easy win.
