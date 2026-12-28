# The Frost Wyrm: the stage-4 Colossus, rebuilt (#1505)

Status: **built** (as-built notes below supersede the first design where they differ). Parent #1444. Related: #1443 (tile bodies after defeat),
#579 (arena-door CONTINUE), #1481 (the ranged-hero spread), #1095 / #1030
(the Frost Vault's per-hero shares).

The stage-4 Colossus (Frost Vault) is **Rimeweaver**, in code still the
"Frost Spider": a 48x32 OBJ sprite on the generic boss path. It blinks
next to the hero every 92 ticks, fires 4-shot webs, summons Hornets, and
has one signature, the Web Crucifix. It has no module, no arena of its own,
no wreck, and no frost in the fight.

This overhaul replaces it with **the Frost Wyrm**: a great ice serpent
coiled in the vault, its head and coil drawn in BG tiles. The card keeps
the stage's name (RIMEWEAVER), and its epithet becomes "THE FROST WYRM".

As with the Kiln King, every act has **a close route and a ranged route**
from day one, and the pilots' view of both is part of the build (§11).

---

## 1. The bar

Duskharrow's lessons are in the Harkstone doc (§1). This design leans on:

- **Every picture is a timer.** The wyrm's head poses (sway, rear, inhale,
  bite, stuck, submerged) are each one countdown in the fight.
- **The gimmick turns the player's verb.** The frost breath freezes the
  floor; but a shot down its throat *while it inhales* chokes the breath
  back into it.
- **One special projectile:** the icicle (§4), dodge-only, marked by its
  shadow.
- **Phase changes are events:** a freeze, shots cleared, a voice cue.

From the Kiln King:
- Give the ranged heroes their own window, not a share of the melee one.
- A window that opens far from the hero needs about 3 s.
- Pool-style floor marks rebuild the floor from `room_floor_cell`, never
  from a VRAM copy (the stack is at its floor).

## 2. Today's fight, and what stays

Today (survey, main b30c7bfb5):
- `procgen.c` skin 3, HP share 75 (112 HP), hitbox 0xDD.
- `enemy_boss_motion.c` case 3: the 92-tick blink.
- `enemy_boss_volley.c`: alternating 4-shot webs.
- `boss_phase.c` `summon()`: Hornets.
- `colossus_signature.c`: the Web Crucifix at ½ and ¼.
- `large_boss.c`: the 6x4 OBJ spider and its pose toggle.
- `fight_relief.c`: hit share 60; Picsean 85, Corvin 95, Vespine 85.

What stays:
- The 28-tile wide arena and the arena-door CONTINUE save.
- The card name RIMEWEAVER, and Boss Rush slot 4.
- The Frost Vault's hero cuts (Picsean, Corvin, Vespine) as a starting
  point. They are retuned in playtest.

What goes:
- The blink, the webs, the Hornet summons and the Web Crucifix (the
  wyrm opts out of the signature and of `area_tick`, as Briar does).
- The OBJ spider art; `large_boss.c` stops drawing skin 3.

## 3. The Frost Wyrm

- **Body:** 80x48 px of BG tiles (10x6) on the arena's north half: a head
  (32x32) on a neck, with the coil behind it. Bank-1 tiles, palettes 5 and
  6, uploaded per fight like the kiln's.
- **The body slides between three posts** (west, centre, east) and
  lunges south to bite, always in whole tiles.
- **Weak points:** the **head**, and only while it is stuck or choking.
  The coil is armour (shots clink, as on the kiln).
- **Contact:** the body is a wall. Only a lunge hurts: the jaws bite and
  the coils beside them chill (§4); either pushes the hero clear.
- **Anchor:** the Colossus entity sits on the head and stays
  `EF_ON_SCREEN`; `wyrm_shut` turns every damage path away (shots, blades,
  splash, magic, the vortex, Will MAX, the hookshot) while the head is shut.

## 4. Acts

### Act I: the vault wakes (full to ¾)
- **Sway:** the head moves post to post (a 16-tick lean tell).
- **Icicle rain:** shadows mark the floor, then icicles land (40-tick
  warning, 60 on Easy; 2 damage, 1 on Easy). One mark is on the hero;
  from Act II two share the hero's row, and in Act IV all three do, so a
  row is escaped up or down. A drop every 90 ticks, 60 in Act IV.
- **Bite:** the head rears (a 32-tick tell: its eyes flash), then strikes
  south toward the hero's column, down to row 9. The fangs reach the
  hero's whole sprite, so the south wall is no refuge.
  - The jaws (the middle 32 px) bite for 3, and on Normal the lunge's bite
    always costs at least 4 half-hearts (#1756, `2026-12-25-boss-touch.md`).
    The coils beside them shove and chill for 2. Out of the whole 80 px
    column is no damage.
  - A bite that does not land buries its fangs in the ice: the head is
    **stuck** for 32 ticks (48 on Easy). This is the **close route**.

### Act II: frost breath (¾ to ½)
- **Inhale:** the head rears and glows; its throat opens for 72 ticks
  (108 on Easy). Frost particles stream toward it, which is the tell.
  - A shot into the open throat **chokes** it: the breath fizzles, the
    head slumps for 32 ticks (48 on Easy), and the whole head is open. This is the
    **ranged route**. The throat sits at the head's front, so it is
    reachable from anywhere in the head's column, near or far.
- **Breath:** an unchoked inhale ends in a fan of frost shots from the
  head, 5 on Normal (3 on Easy), each carrying SLOW (QSTATUS_SLOW). The
  first design's rime-patch pools were not built.
- Bites and icicles continue.

### Act III: whiteout (½ to ¼): the visual-stunner moment
- The vault goes white: the BG palettes fade to a blizzard, and the wyrm
  **submerges**. Its head and coil vanish under the ice (the floor redraws
  over them) and only its **two eyes** show, gliding under the floor as a
  pair of sprites.
- **Surfacing bite:** a crack line runs across the ice toward the hero
  (40-tick tell), then the head bursts up there and bites. It stays up,
  stuck, for 72 ticks.
  - Close route: hit the head while it is stuck.
  - Ranged route: shoot the **eyes** while they glide. Three eye hits
    force it to surface early, stunned (72 ticks, the head open).
- Icicles keep falling; breath pauses.
- The act ends when its HP crosses ¼: the wyrm rises back into its coil.
  The palette restores at once. Icicles fall every 120 ticks while it is
  sunk.
- As built (#1720): the floor bleaches three quarters of the way to white,
  the walls and doors half, so the room never reads as a blank screen. The
  thaw reloads the room's own palettes, never a copy of the live ones (a Will
  wash could be on them).

### Act IV: the thaw (¼ to 0)
- The **cracked** set: the coil splits, meltwater shows through.
- Everything from Acts I and II, faster: inhale and bite cycles alternate,
  the inhale is cut to 40 ticks, and icicles fall in rows. No Easy breath.
  (The first design's shatter-bite rime ring was not built.)

## 5. Ways to win

1. **Close (Wolfkin, Sauran):** bait a bite, step aside, punish the stuck
   head. The breath's SLOW shots catch a close hero who stays in its fan.
2. **Ranged (Corvin, Picsean, Vespine):** stand in the head's column at
   range and choke every inhale. In the whiteout, shoot the gliding eyes.
3. **Caster (all):** magic and Will reach the head only while it is open.
   Spells on the coil clink like shots.

Every armour hole is checked on every direct-hit path (Harkstone's lesson):
the shot pipeline, `magic.c` hit_body, the Picsean vortex, Will MAX FX,
the hookshot, status DoT, splash shots.

## 6. Telegraphs

| attack | tell | length (Easy) |
|---|---|---|
| sway | head leans | 16 |
| icicle | floor shadow | 40 (60) |
| bite | head rears, eyes flash | 32 (48) |
| inhale | throat glows, frost streams in | 72 (108); Act IV 40 |
| breath | the cone row flashes | 16 |
| surfacing bite | crack line | 40 (60) |

No attack is unavoidable. A bite never reaches the bottom 2 rows (row 15,
the south door's, stays free). Icicle marks never cover a whole column, so
a step up or down always clears them.

## 7. The visual-stunner moment

Act III's whiteout. The palette fades to white, the coil sinks out of
sight a row at a time, and the screen is empty ice with two eyes moving
under it. It is the only time a Colossus leaves the screen.

## 8. The body: BG tiles

- 10x6 cells, drawn straight to VRAM (never into `room_tilemap`), as the
  kiln is. Transparent cells show `room_floor_cell`.
- Head poses are tile swaps inside the head's 4x4 block: idle, rear,
  inhale, bite, stuck, choke.
- The neck reaches south by stamping 2x1 neck cells under the head. When
  it retracts, those cells take the floor back from `room_floor_cell`.
- The submerge (Act III) redraws the body's cells as floor a row at a time.
- WRAM: under 64 bytes of state. No floor copies.
- Bank: a new `src/game/frost_wyrm.c` in bank 53 (the Kiln has 52).

## 9. The wreck

The wyrm freezes solid and shatters: the coil becomes a broken ring of ice
blocks with the head lying on its side, cracked, eyes dark. It is its own
tile set (not a palette swap, not cleared to floor). It survives the Pack
and a room redraw. It is cleared when a new live fight starts (the Kiln's
review fix).

## 10. HP, soak and Easy

- **HP:** 255 on Normal (set by `wyrm_spawn`, outside Boss Rush). The
  old 112 lasted about a minute once the pilot read the fight.
- **Phase HP:** 255 is a u8's cap, so each new act the vault refreezes
  the wyrm: it regains `WY_PHASE_HP` (45) when Acts II, III and IV begin
  (Normal only; the act is latched, so it never goes back one).
- **Soak:** stage index 3's share is 15 (the share of a hit the hero
  takes; 19 before the phase HP). Corvin keeps 70% of it at Frost (was 95), Picsean and Vespine
  their 85%. The share is a cliff: 10 gave 98% average-tier wins, 22 gave
  6%, 45 gave none.
- **A window after every bite** (update): the jaws pull clear of the south
  wall and the head stands open, gold: 120 ticks after a miss, 105 after a
  hit, 105 after a choke, 96 on surfacing. From the south wall, reacting 20
  ticks after the cue, the first hit lands after 63 (Wolfkin) to 97 (Corvin)
  ticks when bitten and 65 to 101 after a dodge, so 48/64-tick windows, which
  the arena liked, showed a head most heroes could not reach.
- **Its numbers:** the wyrm attacks less for that, and at the 15 share the
  average tier won 60 of 60 at every window length tried. Phase HP is now 80
  and the share 32 (Corvin 62% of his, Picsean and Vespine 85% of theirs).
  12 seeds a hero: average tier 27/60 (Wolfkin 4, Sauran 8, Corvin 5, Picsean
  7, Vespine 3), median win 3.1 min; skilled 49/60. Before: 22/60, 5.0 min,
  Corvin and Vespine 0; skilled 38/60.
- **#1823, Dec 27:** with a pilot that reacts like a person he was too easy
  and too short (main: average 58 of 80, median win 3.0 min). `WY_PHASE_HP` is
  192 now, a full bar at every act, and Vespine keeps 60% of her share, not 85:
  she deals the least here, so the longer fight cost her most. Seeds 401-416:
  average 39 of 80 (3.4 min), skilled 77 of 80 (3.8 min).
- **Easy:** 30% of the HP, applied at spawn (the Harkstone and Kiln
  precedent: the mGBA pilot crosses this fight). All tells 1.5× longer,
  no Act IV breath.
- **Boss Rush** keeps its own scaling (80%).

## 11. The bot, and playtest

- PyBoy pilot (`quintra_pyboy_env.py` observe): expose `wyrm_open` (head
  open), the head's post and column, the throat (inhale), and the eyes'
  position in the whiteout. Precedent: `kiln_target`.
- Lua bot: dodge the head's column during the breath; shoot the throat
  from range during the inhale; treat the coil as a wall.
- Targets: 0–10% average-tier first-try wins; one winning attempt 3–8
  min showing all four acts; no unavoidable damage.
- Result at #1524 (share 19, no phase HP), 200 average-tier fights (40
  seeds): 14 wins (7%), **median win 2.31 min**, under the 3–8 target.
- Length follow-up (phase HP 45, share 15): 200 average-tier fights,
  9 wins (4.5%), **median win 3.79 min** (3.3–5.2); skilled 9/50, every
  hero wins; nonexpert 0/50; Easy 30/30 (median 0.8 min, unchanged:
  Easy has no phase HP).
- Pilots: `wyrm_action` (PyBoy) and `wyrm_combat_keys` (Lua) wait below
  the head, hold still during the tell when clear of the jaws (else step
  out of them), step off icicle marks up or down first, and shoot the
  open head, the throat, or the eyes.
- Gates: the mGBA contracts, Easy included.

## 12. Art (budget $2.50–3.50, GPT Image 2 only, no Gemini)

- The sprite-eval pipeline with gpt-image-2.6-sunburst: one sheet for the
  standing wyrm (head poses on the coil), one for the cracked set and
  wreck.
- Cute over accurate: a round-headed ice wyrm with big eyes, icy blue and
  white, a deep-blue throat glow.
- Quantised to 2 CGB palettes of 4 colours by `gen_*_tiles.py`, as the
  Kiln's were.
- Stop and ask grokbot before passing $4.

## 13. Build order

1. Module skeleton: spawn, reset, tick, fall, repaint, opt out of the
   signature and of `area_tick`; join FOUR_ACTS. The OBJ spider no longer
   draws.
2. Art and the tile generator.
3. Body drawing, head posts, bite and stuck, contact.
4. Armour on every hit path; the throat choke.
5. Acts II–IV: breath, whiteout, thaw.
6. Wreck.
7. Pilots, tests (`test_frost_wyrm.py`), retired spider tests re-pinned.
8. Balance (PyBoy, rbm-train-2), contracts, review, PR.

## Act III is deep ice, not a blizzard (#1902)

The whiteout above bleached the floor to 23..31 of 31 for the whole act (66 to
85 seconds measured), with the body gone under the ice. Two playtests took it
for a broken screen: "the whole background turns white except a few sprites".
The floor now goes half way to a deep-ice blue (6, 14, 25), the walls and doors
half way to a paler rim (16, 24, 31). The act still changes the whole room and
the wyrm is still only his eyes; his white bullets now stand out.

White flashes also run on frames, not on ticks of the boss or of combat: a
hit-stop, a kill, a death or a reward's ceremony stops those and held the white
as long. The Doom Strike's floor lasts `DOOM_FLASH_FRAMES` (6, `boss_doom.c`),
the two near-white Will MAX washes at most `WILL_FLASH_FRAMES` (24), the
coloured ones `WILL_WASH_FRAMES` (90, `will_maxfx.h`).
`scripts/test_white_screen.py` pins all of it; `scripts/white_watch.py` is the
detector, and reads the picture as a CGB draws it.
