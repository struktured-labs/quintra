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
| Riftwild regional vault (`procgen.c`, cell 30 below cell 5's stairs) | random stat relic | Iron Heart, once a region; it waits until taken (`stage_perks` bits 10-13) | yes |
| Crux room reward (`crux_tick.c`) | seed relic, Iron Heart 1 in 10 | Tough Skin on those seeds | no |
| Boss Rush Colossus spoils | Iron Heart | unchanged: a rush has no secrets | n/a |
| Mini dungeon (#1274, lane6) | not built yet | Iron Heart | yes |
| Rock A / Scar den region heart (#1278) | not built yet | Iron Heart, once a region | yes |
| Dungeon hidden vaults (cracked walls) | random stat relic | random stat relic, no Iron Heart; see the open call below | yes |
| Glass Fang pact | -2 max HP | unchanged | no |

The content test `only_the_heart_container_raises_max_hp` (content/src/lib.rs)
fails if any item other than the Iron Heart gains a max-HP effect.
`scripts/test_heart_sources.py` checks the cart: no Colossus heart, the boon
pool, and the regional vault heart. `scripts/test_town.py` checks the market
shelf and the Blood Sigil, and `scripts/test_stat_drop_curve.py` checks the
relic roll.

## Budget

There are three secret hearts a region: the regional vault, #1278's rock, and
the #1274 mini dungeon. With +2 each, from a start of 8:

| After stage | Found (of 3 a region) | Max HP | % of cap |
|---|---|---|---|
| 2 | 1 | 10 | 62% |
| 5 | 2-3 | 12-14 | 75-88% |
| 8-9 | 4-6 | 16 (cap) | 100% |

A hero who finds none stays at the start (50% for 8). The stage warp
(`run_init.c`) and the external checkpoints (`scripts/make_stage_states.py`)
model a typical explorer: one heart a region, after stages 2, 5 and 8 (8 →
10 → 12 → 14). #1268 (lane1) keeps the other columns of the shared HP-by-stage
table.

## Open call

Dungeon hidden vaults: about half of all rooms hide a cracked wall, so a
guaranteed heart in each one would hand out far more than the budget. The
proposal keeps their stat relic and puts the guaranteed hearts in the three
once-a-region secrets above. The alternative is a heart in the first hidden
vault found in each region.
