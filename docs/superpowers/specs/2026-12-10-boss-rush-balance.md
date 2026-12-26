# Boss Rush balance pass (lane 13, 2026-12-10)

Proposal against `feature/design-fold`. This is a design decision for Carmelo: it should not be merged without his call.

## Method

`scripts/balance_rush.py` plays whole rushes headless in PyBoy:
- The pilot is the maintained one (`run_pyboy_checkpoints.controller_action`), run through `balance_arena.py`'s human filter at four tiers: bot, skilled, average and nonexpert.
- 25 seeds per tier. The seed is set by writing the loop frame counter on the title B press, and the run's real seed is read back from SRAM bank 3.
- The card policy is "greedy": weapons and ATK first, and an Iron Heart when the hero was healed only to the floor.

Absolute clear rates are not a useful signal here, because this pilot does not beat Colossi in the campaign either. The 2026-11-22 harness baseline is 0% wins and 7% boss damage on the stage-3 Colossus at the average tier. With `--continue` the sweep therefore measures every fight:
- A death or a 180 s timeout is recorded.
- The fight is rewound to its start.
- With `--finisher`, the boss is set to 1 HP and the hero gets i-frames until the pilot lands a real kill. The real `combat_defeat_enemy()` spoils and the 180-frame post-kill beat then decide what the hero collects.
- The hero then enters the intermission at 1 HP, so the heal floor is exercised.

The build was design-fold merged with main 2310970d (beta89), so it includes #207's heart container and #479's 3–5-heart champions. Two measurement-only workarounds were needed (#572): the bank-34 files moved to bank 36, and the stack floor was lowered to 360. Total: 1,000 fights per variant.

## Findings

1. **No run completes.** All 100 straight greedy runs, at every tier including the perfect-input bot, die on Harkstone, the first Colossus. That matches the pilot's campaign baseline, so it says more about the pilot than about the rush.

2. **The rush loses the campaign's per-Colossus HP curve.** Every Colossus drops spoils around its body: two half-hearts, coins, the class relic and the #207 heart container. The rush gives 180 frames (3 s) before the intermission. A hero on the other side of the arena loses them.
   - Measured: max HP grew only +0.3 to +1.0 per fight, from 7.9 to 13.7 over nine Colossi, mostly through Iron Heart cards.
   - For comparison, the stage-warp curve gives +2 per Colossus and reaches the 16 cap by the fourth or fifth.
   - On design-fold alone, about 1 spoil per kill is still on the floor when the intermission opens.

3. **The ATK floor swallows ATK cards.** `next_fight` raises ATK to `base_atk + k`, and `base_atk` is recorded before the kit. Picks from Powerstone, Swift Fang and Vamp Sigil therefore stop mattering after a few fights. In the baseline, ATK at fight 7 averaged 9.50 with no ATK cards and 9.62 with two or more; at fight 9, 11.75 and 11.63.
   - This is consistent with lane 15's `rush_ref.rs` design band (floor..floor+3, with the floor as a maximum, not a bonus).
   - A variant that adds +1 ATK per kill instead made ATK cards worth +2.2 to +2.8 ATK at fights 5–7. Survival and boss damage were within noise of the spoils fix, and it breaks the floor+3 band and the TTK floor. **Not proposed.** It's recorded here as a design question: should ATK cards count?

4. **The heal floor works.** From 1 HP, the 60% floor restores 4.3 HP on average at door 2, rising to 7.6 by door 9, or 5.6 to 9.0 with the spoils fix. No change proposed.

5. **Hexa Dragmar is unmeasured.** The pilot doesn't engage the limbs: one hit in three minutes. Its numbers need a human pass or a Hexa-aware pilot.

6. **Card mix.** Greedy picks over 1,000 fights:
   - Iron Heart 232, Tough Skin 108, Ward Charm 104, Rift Flail 82, Astral Spear 71.
   - Vamp Sigil 60, Swift Fang 59, Speed Ring 52, Powerstone 46.
   - The four B tools: 17 to 24 each.

   Iron Heart dominates because the hero leaves most fights near the floor.

## Proposal (this PR)

`boss_rush.c` `gather_spoils()`, called from the boss-down hook, moves every live spoils pickup onto the hero: half-heart, coin, relic or Iron Heart, and MP wisp. The normal pickup touch then collects them through the real code path, including its refusals: a half-heart at full HP and a relic at its cap stay on the floor. Wayfarers and landmarks are never moved.

The change touches no constant and no RNG draw. `rush_ref.rs` parity and the cargo power-curve tests pass unchanged, because the parity test simulates kills and no spoils spawn.

Merged build (design-fold + main), median survival in seconds and boss damage before death:

| # | Colossus | max HP in (now → spoils) | ATK in | avg heal | average tier: survival s / boss dmg (now → spoils) | nonexpert: survival s / boss dmg (now → spoils) |
|---|---|---|---|---|---|---|
| 1 | Harkstone | 7.9 → 7.9 | 3.3 | 4.3 → 5.6 | 35 / 21% → 33 / 21% | 33 / 16% → 33 / 16% |
| 2 | Serpent | 8.3 → 10.5 | 4.0 | 4.9 → 7.3 | 18 / 8% → 20 / 10% | 18 / 6% → 22 / 7% |
| 3 | Cinder Rex | 9.3 → 13.2 | 4.8 | 5.6 → 8.4 | 27 / 4% → 31 / 8% | 28 / 4% → 31 / 5% |
| 4 | Rimeweaver | 10.3 → 14.9 | 5.8 | 6.0 → 8.9 | 18 / 24% → 25 / 40% | 27 / 28% → 40 / 44% |
| 5 | Bogheart | 11.0 → 15.8 | 6.7 | 6.3 → 9.0 | 16 / 15% → 20 / 24% | 19 / 15% → 25 / 23% |
| 6 | Duskharrow | 11.6 → 16.0 | 7.5 | 6.8 → 9.0 | 16 / 14% → 21 / 22% | 16 / 11% → 21 / 17% |
| 7 | Golem | 12.3 → 16.0 | 8.5 | 7.1 → 9.0 | 13 / 15% → 18 / 25% | 14 / 12% → 20 / 21% |
| 8 | Hydra | 12.8 → 16.0 | 9.5 | 7.4 → 9.0 | 19 / 22% → 23 / 39% | 20 / 21% → 25 / 27% |
| 9 | The Unnamer | 13.3 → 16.0 | 10.5 | 7.6 → 9.0 | 52 / 17% → 64 / 25% | 47 / 14% → 54 / 15% |
| 10 | Hexa Dragmar | 13.7 → 16.0 | 11.5 | – | pilot cannot engage Hexa (unmeasured) | – |

- With the spoils fix, max HP reaches the cap by Bogheart (door 5). That's the campaign curve.
- Survival rises 15–40% on doors 2–9.
- Average-tier boss damage on Cinder Rex, the stage-3 Colossus, goes from 4% to 8%. The campaign's stage-3 baseline is 7%, so the rush lands back on the campaign's footing.

## Not changed

- Kit weapon odds (60/25/15) and the k < 3 weapon gate: pinned by `rush_ref.rs` tests, and the sweep gives no evidence either way.
- The 60% heal and the ATK floor (see finding 3).

## #757: rush opening (lane 12, 2026-12-11)

Lane 10's sweep of #719 found 15 of 20 pilot rushes dead in fight 1 and none past fight 3. Grokbot's call: most rushes should clear fight 1 and some should reach fight 4 or later, using reversible HP numbers only. Motion, patterns and contact damage stay the campaign's. Contact damage is already the minimum half-heart, so it is not a lever.

- **Kit HP floor:** `RUSH_HP_FLOOR` = 10 half-hearts (`boss_rush.c`, mirrored in `rush_ref.rs`). Vespine started on 6.
- **Colossus HP share:** `rush_colossus_hp_pct` = 70% for fight 1, 75% for fight 2, 60% for fight 3 (Cinder Rex, see below), 80% for fights 4–9, applied after the campaign HP (#661's 40/32/27% still applies first). Hexa Dragmar is not scaled.

`balance_rush.py --skills bot average --policy greedy` on design-fold 86e65773:

| | rushes | clear fight 1 | reach fight 4 | furthest |
|---|---|---|---|---|
| before (seeds 1–10) | 20 | 6 | 0 | fight 3 |
| after (seeds 1–10) | 20 | 17 | 5 | fight 5 |
| after (seeds 101–120, fresh) | 40 | 38 | 19 | fight 5 |

Fight 5 (Bogheart) still ends every rush that reaches it, with 67–180 HP left on the boss. Fight 3 (Cinder Rex) ran to the 10,800-frame cap in 10 of 32 fresh fights on design-fold. Rex is only hittable in short windows (the kiln vent for 44 of every 184 frames, then the head for 48 of every 160), so a hero with a low ATK runs out the clock.

**Rex follow-up (main, #757).** #719 folded design-fold into main nine minutes before #778 merged, so the main PR carries #778 forward and then lowers fight 3 from 80% to 60% of the campaign HP (51 → 38). The campaign's Rex (#661) and its damage windows are unchanged. On main 297a75ec + #778, seeds 101–120 (the seed-to-hero mapping changed with #770, so these rows don't compare with the design-fold table above):

| fight 3 share | rushes | reach fight 4 | fight 3: cleared / died / timeout |
|---|---|---|---|
| 80% | 39 | 18 | 18 / 12 / 4 |
| 60% | 39 | 25 | 25 / 8 / 1 |

Fights 1, 2 and 5 are unchanged. Fight 5 (Bogheart) still ends every rush that reaches it.

## Late-rush pass (2026-12-13, owner playtests)

The owner: "the boss rush is cool however I slaughtered the last 4 or 5 enemies so balancing is prob off", then "the collision damage is way too low on these bosses should hurt much more" and "I think their def or hp is too low". Two Normal rushes from the owner: Corvin (Astral Spear) cleared in 6:05, with Rimeweaver through Hexa Dragmar at 8-21 s each except Duskharrow (49 s); Wolfkin died at The Unnamer after 8-51 s fights.

**Why the late fights fall off.** A rush Colossus keeps the campaign HP × `normal_colossus_hp_pct` (procgen.c) × `rush_colossus_hp_pct` × `rush_hero_hp_pct`. Its hits keep the campaign's `colossus_hit_pct` (fight_relief.c), because the rush sets `bosses_beaten` to the fight index. The #840 shares (fight 6 at 70%, fight 7 at 45%) were set while those fights hit at 50% and 100%; the campaign relief since (#943, #1079/#1080: 42% and 68%) also runs in the rush, so fights 6 and 7 got both cuts. The ATK floor climbs one per fight and `gather_spoils()` fills the heart cap by about fight 5.

**HP, not DEF.** Colossi have no DEF stat (shot damage is weapon + ATK, no armour for giants). A new boss DEF would sit in the bank-tight shot path, and a flat cut per hit punishes fast, low-ATK heroes (Picsean) far more than heavy hitters, while HP scales every hero the same.

**The Unnamer.** Its World Collapse (enemy_boss_volley.c, skin 8) announces a safe corner pocket; a player more than 20 px from it takes damage + 1 = 8 half-hearts, ignoring DEF (only the 100% stage-8 soak applies; Corvin and Vespine 75%). With 16 max HP two missed Collapses kill; after the 60% heal floor, one miss and one hit do. That is the likely Wolfkin death. More HP there means more Collapses, so its share stays at 70%.

**Change.**
- `rush_colossus_hp_pct`: fights 4-9 go from 80/80/70/45/80/70 to 110/110/80/80/100/70. Fights 1-3 and the Hexa finale (35%) are unchanged.
- Boss contact on Normal rushes: after the campaign's halving and soak, fights 6-9 add one half-heart (`rush_body_extra`, boss_rush.c; hook in `fight_body_share`, fight_relief.c). Easy is unchanged. *Replaced on 2026-12-25 (#1828): a Colossus's touch costs the same in the rush as in a run, `2026-12-25-boss-touch.md`.*

**Pilot sweeps** (`balance_rush.py --heroes wolfkin sauran corvin picsean vespine --skills skilled average --seeds 4 --seed-base 101 --continue`, Normal, main's player start spot, not #1123). Clears of 40 per fight, median clear time in seconds in brackets:

| fight | Colossus | main | HP 110/120/180/250 on 6-9 | full body hit, floors 2-4 | body x2, floors 1-3 | HP only | shipped (HP + 1 on 6-9) |
|---|---|---|---|---|---|---|---|
| 4 | Rimeweaver | 40 (28) | 40 | 17 | 22 | 40 (38) | 38 (38) |
| 5 | Bogheart | 40 (29) | 40 | 0 | 2 | 34 (35) | 35 (36) |
| 6 | Duskharrow | 36 (33) | 28 | 5 | 12 | 34 (35) | 25 (35) |
| 7 | Golem | 40 (22) | 22 | 6 | 9 | 29 (29) | 14 (29) |
| 8 | Hydra | 30 (20) | 10 | 1 | 5 | 26 (24) | 11 (23) |
| 9 | The Unnamer | 20 (20) | 0 | 18 | 12 | 25 (23) | 18 (22) |
| 10 | Hexa Dragmar | 17 (16) | 20 | 20 | 19 | 26 (23) | 18 (16) |

The contact columns show that the pilot, which stands close, is very sensitive to the body hit: doubling it walls fight 5. In the shipped version the melee heroes pay most (Golem: Sauran 0/8, Wolfkin 1/8; Hydra: Corvin 0/8). If that reads as too much in play, zero `rush_body_extra` to get the HP-only column.

ROM cost: bank 39 grows by the two tables and `rush_body_hit`; bank 34 (fight_relief.c) by the hook. combat.c is untouched: a first version put the hook in its contact loop, and the extra work there shifted campaign timing enough to fail `test_late_minibosses` (a Warden missed its one-frame enrage switch).

### Re-run on main 9b5b9cb (2026-12-15)

Main since added the huge Golem and Hydra (#1306) and Sauran's 3/4 share at the Void Lord (#1261). Same pilot sweep, clears of 40 (median clear seconds):

| fight | Colossus | main 9b5b9cb | Dec 14 shares (Golem 80, Hydra 100) | shipped (Golem 120, Hydra 80) |
|---|---|---|---|---|
| 6 | Duskharrow | 38 (33) | 25 (28) | 25 (28) |
| 7 | Golem | 40 (14) | 39 (20) | 32 (26) |
| 8 | Hydra | 16 (36) | 7 (50) | 9 (37) |
| 9 | The Unnamer | 27 (20) | 26 (18) | 16 (21) |
| 10 | Hexa Dragmar | 19 (17) | 21 (16) | 23 (18) |

The new Golem dies fast, so its share goes from 80% to 120%. The new Hydra is already the pilot's hardest fight on main (Wolfkin 0/8, Corvin 1/8), so it keeps main's 80%. Dropping the extra touch half-heart at Hydra alone left it at 9 of 40, so the touch change stays on fights 6-9. Hydra itself may want a look once the owner has played the new version.

After the hook moved to `fight_body_share` the same sweep cleared fights 6-10 in 29/32/9/21/19 of 40, the same as the combat.c version within run-to-run noise.

## Build screen options (#1727)

The build screen changes the rush in place. Nothing leaves the page.

| Input | Effect |
|---|---|
| Up / Down | move the cursor over HERO, BOSS, MODE |
| Left / Right | change the lit row |
| SELECT | reroll: a new seed. On RANDOM that is a new hero and kit; a named hero stays |
| B | back to RANDOM, the first boss and Normal (shown once something changed) |
| A / START | fight |

- **The deal is a function of (seed, hero, mode).** The kit is drawn from the
  top of the seed's stream, after the seed's own hero draw. Going round the HERO
  row and back gives the dealt run again, byte for byte. `rush_ref.rs` models
  it; `test_rush_parity.py` pins it.
- **HERO opens on RANDOM (#1734)** and cycles RANDOM, the five heroes and, once
  unlocked, Solmar. On RANDOM the hero is the seed's own draw, one of the five:
  Solmar is never dealt. A named hero is locked through rerolls. RANDOM unlocks
  and shows the hero of the seed on the page.
- **Tags.** A named hero is PICKED (bit 7 of the record's tag), even when it is
  the one the seed dealt; RANDOM clears it. A reroll sets REROLL (bit 5) and B does not clear it. Both show on the
  results and records pages. A tagged run still ranks. A later first boss is
  practice and never touches the record.
- **MODE** is Easy's place on this page: class select, where it used to be
  toggled for a rush, is no longer part of the flow.
- **Adding a row:** an `OPT_*` index and label, and its case in `opt_value()` and
  `opt_step()` (`boss_rush.c`). The panel shows three rows and scrolls.
