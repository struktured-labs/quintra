# Note crawlers (#316)

**Status:** shipped on `lane6/316-note-crawlers`. Ruling by struktured
(relayed by grokbot), 2026-12-07: ship the proposed numbers as-is.

## Problem

A music puzzle (rune phrase on Stages 1-2, Aether Lattice switch row from
Stage 3) is played in a quiet room: nothing contests the plates, so a phrase
is a memory check with no pressure.

## Rule

An unsolved note room from Stage 3 on gets roaming hazards ("note crawlers").

| | Ruling |
|---|---|
| Count | 1 on Stages 3, 4, 6; 2 on Stage 7+ and in the post-win descent; 0 on Stage 5 |
| Speed | half the champion's walk: 1 px every other frame |
| Contact | one heart (2 half-hearts), DEF does not soak it; Easy still caps at 1 |
| A-lock | DISARM for 6 status ticks (~45 frames; ticks fall every 8 frames) |
| Shots | pass through (no hit, no deflect, shot keeps flying) |
| Kill | impossible; not counted for room clear / unseal / rooms_cleared |
| Plates | never steps on (or spawns beside) a note plate |
| Solve | the crawlers puff away once the phrase is played |

Stage 5 (Toxic Mire) has none: its Mire Spore and the Bubble share OBJ tile
slot 78, and the spore is live in that stage's pool. The descent wraps stages
by `bosses_beaten % 9`, so the Mire skip follows the stage index.

The existing DISARM rules hold: a DISARM already running is not refreshed, and
the 120-frame `disarm_immune` window after one also covers crawler touches.

## Movement

- Crawl in a straight line. When blocked, turn clockwise and follow that wall
  on the left; where the wall ends, turn left round the corner (two corners
  with no wall between means the wall was lost, so roam straight again).
- Every 4th frame, look along the crawler's row and column: a champion within
  6 px of the line, at most 96 px away, with only walkable tiles between,
  starts a charge along that line. A charge runs until something blocks it.
- Note plates count as walls.

## Implementation

- Body: an `ENEMY_BUBBLE` with `ai_data[2] = ENEMY_AUX_BUBBLE_IMMORTAL`
  (so every clear/unseal/kill path already treats it as a hazard) and
  `ai_data[5] = ENEMY_AUX_NOTE_CRAWLER` (`ENEMY_IS_NOTE_CRAWLER`). `state`
  holds heading (bits 0-1) and charge (bit 2); `ai_data[4]` is the wall hug.
- `src/game/note_crawler.c` (bank 33): `note_crawler_room_prepare` runs at the
  end of `puzzle_prepare_room_role` (both room-entry paths), and
  `note_crawler_tick` replaces `bubble_tick` for tagged Bubbles.
- Spawns: floor cells in a ring 3-6 cells from the plates' centre, inside the
  20x17 core tilemap, as far from the champion as the ring allows (at least 7
  cells Manhattan), two crawlers at least 4 cells apart. Large rooms only
  animate bodies inside the camera, so spawning near the plates keeps them
  in play where the phrase is performed; a crawler that wanders out of view
  freezes until it is seen again, like any other enemy (and if the phrase was
  solved meanwhile, it puffs away on its first visible frame).
- Not a target (review follow-up): `combat_apply_player_shot_hit` returns 0
  for a crawler before any shot kind (boomerang STOP included);
  `status_enemy_apply` refuses it, so no spell, Will blast or hookshot can
  STOP, slow or confuse it; spell/Will targeting (`is_body` in `magic.c` and
  `will_maxfx.c`) skips it; the hookshot does not latch onto it.
- Plates are walls unless the crawler already stands on one (a Will pylon or
  spawn repair shoved it there); then any step is allowed so it walks off.
- Damage: `status_hostile_damage_taken` returns `NOTE_CRAWLER_DAMAGE` (2).
- DISARM: `status_try_hostile_hit` applies `NOTE_CRAWLER_DISARM_TICKS` (6)
  instead of the chance roll.
- Bank headroom: `status_hostile_kind_for_enemy` moved from `status.c` to
  `status_kind.c`; `render/status_effects.c` (bank 16) and
  `sun_lattice_art.c` (bank 30) moved whole. All three now live in bank 33.

## Test

`scripts/test_note_crawlers.py` (Makefile and CI) enters each stage's deep
switch room on Stages 3-7 and checks count and tags, half-speed roaming off
the plates (600 frames, at least 8 cells visited), a charge on sight along a
clear lane, one heart + 6 DISARM ticks lasting ~45 frames even at DEF 9, a
live player shot passing through a 1-HP crawler, and dismissal on solve.
