# Mid-sized litter in the late dungeons

Date: 2026-12-14. Lane: `lane-mid/mid-sized-litter`.

## Ask

The user likes the 16x16 ("mid-sized") monsters that the Rift Wild scatters
through its fields and wants more of them in the dungeons. They also noted
that Stage 2 already has plenty, so the work starts with an audit. In the
same pass, Bomber death explosions should hurt more, scaled by stage.

## Audit (main a6f5669, Normal, 16 ordinary rooms per stage)

"Mid-sized" is every id that `enemy_is_big16()` draws as a 16x16 body.

| Stage | Mid-sized share | Rooms with none | Notes |
|---|---|---|---|
| 1 Crystal | 4% | 10/16 | Facet Ram only |
| 2 Verdant | 30% | 4/16 | Orc broods up to 14 in a room |
| 3 Ember | 49% | 4/16 | up to 17 in a room |
| 4 Frost | 18% | 10/16 | |
| 5 Mire | 29% | 8/16 | Bomber broods |
| 6 Shadow | 6% | 9/16 | |
| 7 Golden | 30% | 8/16 | Orc broods |
| 8 Bloodmoon | 6% | 11/16 | |
| 9 Void | 3% | 12/16 | |

The Rift Wild looks "littered" because its fields roll bodies one at a time
from the next dungeon's pool (no roster grammar), so 16x16 bodies arrive
singly and spread out. Dungeon rooms use MIXED, BROOD, PAIR and COMMAND
rosters, so a stage either floods a room with one bruiser species or has none.

## Rule

`mid_litter_post_spawn()` (bank 61; banks 50 and 56 filled up on Dec 22-23) runs once per generated dungeon room,
after `odd_monsters_post_spawn()` has applied the specialist caps.

- Quota per stage: 0 0 0 1 1 2 1 2 2 (stages 1-3 untouched; 2 and 3 are full).
- Only ordinary rooms: not the Rift Wild, a town, a boss, mini-boss, shop or
  entry cell, not a mission cell, and only SKIRMISH or WAVE encounters.
- If the room already holds as many mid-sized bodies as the quota, nothing
  changes.
- Themed rooms keep their roster contract (`test_procgen_variety`: broods own
  one species, pairs alternate two, command rooms are one leader plus one
  minion species), plus up to the quota of bruisers (see "Broods" below):
  - Mixed room: up to the quota of small bodies become bruisers, if it has at
    least three convertible bodies. Picks are spread out: the middle
    candidate first, then the one farthest in y from the last pick.
  - Command room: a small plain captain becomes the stage's first bruiser,
    and `room_roster_secondary` follows it. Specialist leaders stay.
  - Pair room: when neither half is 16x16 and the smaller half is three
    plain bodies or fewer, that whole half becomes the bruiser and the
    roster follows it.
  - Brood, or a pair or command room that could not promote: up to the
    quota of its convertible bodies become bruisers as extra bodies, picked
    as in a mixed room, always leaving at least two convertible bodies of
    its own species. The roster keeps its species, so wave bodies that
    arrive later are the room's own.
- Convertible: an active, non-elite, non-alpha ordinary enemy that is not the
  encounter target and not a stage hazard species (Mire Spore, Rift Cantor,
  Dread Bell, Rift Warden, Rune Lantern, Echo Guard, Gloam Leech). An alpha
  command captain keeps its alpha colour.
- No RNG is drawn, so seeds, rosters and head counts do not move. A converted
  body takes the new species' def stats plus the HP and damage bonus the old
  body had over its own def.

Species per stage use Orc, Bomber and Warlock only, whose art is resident in
every dungeon (`tiles_load_all_enemy_sprites`), so no tile or VRAM slot is
added. Warlock shares OBJ 64 with Cinder Maw, which only Ember rolls.

| Stage | Litter species |
|---|---|
| 4 Frost | Warlock, Orc |
| 5 Mire | Orc, Warlock |
| 6 Shadow | Warlock, Orc |
| 7 Golden | Warlock, Bomber |
| 8 Bloodmoon | Orc, Bomber |
| 9 Void | Warlock, Bomber |

## Result (same 16 seeds per stage, re-measured on main 9b5b9cb)

| Stage | Mid-sized bodies | Rooms with none |
|---|---|---|
| 4 Frost | 33 to 34 | 10 to 9 |
| 5 Mire | 59 to 61 | 8 to 6 |
| 6 Shadow | 12 to 18 | 9 to 7 |
| 7 Golden | 67 to 67 | 8 to 8 |
| 8 Bloodmoon | 14 to 14 | 11 to 11 |
| 9 Void | 5 to 10 | 12 to 9 |

Stages 1-3 and every room's head count are unchanged. Most of the late rooms
that still have none are broods (one small species) or pairs with large
halves, which the roster contract keeps as they are.

## Broods (owner's call, Dec 22, 2026)

The first version left broods as one species, which kept most late rooms
bare. The owner chose that single-species rooms get a bruiser or two as
well. This changes Grok Bot's themed-room rule on purpose: a brood is now
"one species plus up to the stage quota of its bruisers", and the same
allowance covers a pair or command room that could not promote its half or
captain. `test_procgen_variety` checks it (`strip_litter`): any body outside
the room's family must be one of that stage's bruiser species, at most the
quota of them, and the rest of the room still meets the old contract.

Measured on main 7d3e579 (16 ordinary rooms per stage, same seeds as the
result table above), before and after the brood change:

| Stage | Mid-sized bodies | Rooms with none |
|---|---|---|
| 4 Frost | 34 to 39 | 9 to 4 |
| 5 Mire | 61 to 64 | 6 to 3 |
| 6 Shadow | 18 to 27 | 7 to 3 |
| 7 Golden | 67 to 72 | 8 to 3 |
| 8 Bloodmoon | 14 to 32 | 11 to 3 |
| 9 Void | 10 to 18 | 9 to 5 |

Head counts and stages 1-3 are unchanged.

## Bomber burst

Each of the four death sparks carried the Bomber's contact damage (2, or 3
when elite), and starting DEF 1-2 soaked that to one half-heart. Each spark
now carries `damage + 1 + min(bosses_beaten, 8) / 2`:

| Stage | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
|---|---|---|---|---|---|---|---|---|---|
| Before | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |
| After | 3 | 3 | 4 | 4 | 5 | 5 | 6 | 6 | 7 |

Elite Bombers add 1 on top. #1268 later raised the floor a hit costs after DEF in stages 6-9 (`enemy_curve_hit_bonus`); the spark scaling sits above that floor. A converted body's HP goes through `enemy_curve_retheme_hp`, the same rule as `become_themed`. DEF still soaks it as usual and Easy still takes a
single half-heart from any hit. The burst moved from bank 3 to bank 50
(`bomber_burst.c`), so bank 3 gains a few bytes.

## Art follow-up (quintra-art)

The litter reuses three resident bodies. A per-dungeon recolour of Orc and
Warlock, or one new 16x16 body per late dungeon in the unused bank-1 slot B
(OBJ 120..127), would make the late stages read as their own place.

## Tests

`scripts/test_mid_litter.py` (in `make test`) generates six sampled rooms per
stage against the pre-litter census and checks unchanged stages 1-3,
unchanged head counts, that only litter species are added and no mid-sized
body is removed, the pinned per-stage totals, at most 10 sprites a line, and
the Bomber spark damage by stage. The Rift Wild is outside the pass
(`run_state.world_mode` returns early).
