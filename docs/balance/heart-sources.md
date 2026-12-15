# Max-HP sources (#1276)

Heart containers come from secrets. A hero who explores grows sturdier; a hero
who only clears rooms keeps close to the starting hearts. HP is in half-hearts:
heroes start at 6-10 (Corvin 6, Sauran 10, the rest 8), and the cap is 16
(`HP_CAP`). One heart container is an Iron Heart: +2 max HP and +2 HP, or +2 HP
at the cap.

## Sources

| Source | Before #1276 | Now | Secret? |
|---|---|---|---|
| Colossus spoils (`treasure_guard.c`) | Iron Heart, every boss | none | no |
| Colossus relic pools (also the dungeon merchant's relic, Farfold caches) | Wolfkin and Sauran could get an Iron Heart | Tough Skin instead | no |
| Village market shelf (`procgen.c`) | Iron Heart, 35 coins | Phoenix Thread, 35 coins | no |
| Stat-relic roll: enemy drops, dungeon vault hoards (`pickup_stat_relic.c`) | Iron Heart 1 in 10 | weight 0 (Boss Rush drafts unchanged) | no |
| Director boons (`boon_pool`) | Iron Heart 1 in 5 | 4-entry pool, no Iron Heart | no |
| Blood Sigil (`content/src/items.rs`) | +1 ATK, +1 max HP | +1 ATK | no |
| Riftwild regional vault (`procgen.c`, cell 30 below cell 5's stairs) | random stat relic | Iron Heart, once a region; it waits until taken (`rift_sigils` bits 10-12) | yes |
| Crux room reward (`crux_tick.c`) | seed relic, Iron Heart 1 in 10 | Tough Skin on those seeds | no |
| Boss Rush Colossus spoils | Iron Heart | unchanged: a rush has no secrets | n/a |
| Fairy-ring mini dungeon (#1274, `riftwild_hidden.c`) | not built | Iron Heart, once a region; laid out until taken (`stage_perks` bits 10-12) | yes |
| Secret rock A mini dungeon (#1278, `riftwild_hidden.c`) | not built | Iron Heart, once a region; laid out until taken (`stage_perks` bits 13-15). The Scar den keeps its relic choice | yes |
| Secret rock B mini dungeon (#1278) | not built | no heart: Wild Chart or a dungeon tool, coins, full heal | yes |
| Dungeon hidden vaults (cracked walls, walk and push secrets) | random stat relic | the region's first: Iron Heart in place of the relic, until taken (`rift_sigils` bits 13-15); later ones: stat relic, never an Iron Heart | yes |
| Glass Fang pact | -2 max HP | unchanged | no |

The content test `only_the_heart_container_raises_max_hp` (content/src/lib.rs)
fails if any item other than the Iron Heart gains a max-HP effect.
`scripts/test_heart_sources.py` checks the cart: no Colossus heart, the boon
pool, and the regional vault heart. `scripts/test_town.py` checks the market
shelf and the Blood Sigil, and `scripts/test_stat_drop_curve.py` checks the
relic roll.

## Budget

A region is three dungeons plus their village and Riftwild (stages 1-3, 4-6
and 7-9). Each region has up to four secret hearts:
- the first dungeon hidden vault (grokbot's call on #1276);
- the Riftwild regional vault;
- the #1278 secret rock A (rock B pays no heart);
- the #1274 fairy-ring mini dungeon.

Each is +2, from a start of 8, and the cap is 16, so four hearts in a whole
run reach the cap.

| After stage | Clears only | Typical (1 a region, the model) | Explorer (hidden + regional vault a region) |
|---|---|---|---|
| 2 | 8 (50%) | 10 (62%) | 12 (75%) |
| 5 | 8 (50%) | 12 (75%) | 16 (100%) |
| 8-9 | 8 (50%) | 14 (88%) | 16 (100%) |

A cracked wall hides in about half of all rooms, so an explorer who shoots
walls finds region 1's hidden-vault heart in the first dungeon. Add the
regional vault after it, and the explorer column runs ahead of #1268's
region-1 target (about 62% by stage 3). That is grokbot's call (option B),
taken knowingly; #1268 (lane1) keeps the shared HP-by-stage table.

The stage warp (`run_init.c`) and the external checkpoints
(`scripts/make_stage_states.py`) model the typical column: one heart a
region, after stages 2, 5 and 8 (8 → 10 → 12 → 14).
