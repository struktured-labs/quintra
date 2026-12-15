# OBJ tile-slot audit (2026-12-11, #508)

Question from #508: can new player-shot and enemy-shot shapes get their own
8x8 OBJ tiles without new VRAM? Answer: **no OBJ tile is free in every
context, in either VRAM bank.** Every slot is either always loaded or
borrowed by a conditional loader (a boss, a MAX art, a vignette). New shapes
need a slot-sharing scheme or consolidated art, not a free slot.

Read from main `500b4c87` (after #713).

## Method

1. **Runtime.** `scripts/audit_obj_slots.py` replays all 230 normal-mode
   PyBoy stage states (`make build` writes them to `tmp/stage-states`: stage
   entry, court, sanctuary, live boss, Riftwild and village, every class and
   stage). Each runs 900 frames of a fixed input loop (walk, A, B tap, B
   hold, A+B, held A). Every frame records the tiles in visible OAM entries
   (8x16 counts both halves). Samples record BG and window map cells that
   reach the OBJ range, and which tiles hold non-zero bytes. The run takes
   about 75 s.
2. **Static.** Every `set_sprite_data` / `set_bkg_data` call in `src/` with
   a resolvable start and count was checked against the tiles the runtime
   pass called free. The runtime pass cannot see loads that its states never
   trigger: Basilisk and Hexa fights, the MAX arts (the loop never banks a
   full Will gauge), and vignettes (muted by `quintra_sitecustomize`).

## Runtime result (230 states x 900 frames)

| | Bank 0 | Bank 1 |
|---|---|---|
| Drawn by OAM | 190 tiles | 129 tiles |
| Never drawn, mapped or loaded | 200-203, 255 | 10-39, 120-127, 158, 176-187, 200-203, 214-216, 255 |
| Loaded but never drawn or mapped | 61 tiles | 68 tiles |

## Owners of the runtime-free tiles

| Tiles | Owner | Where |
|---|---|---|
| bank 1 10-25 | Basilisk fire pose (`BAS_TILE_FIRE`) | `basilisk_art.c:192` |
| bank 1 26-39 | Basilisk blast | `basilisk_art.c:194` |
| bank 1 176-191, 192-207, 214-216 | Basilisk idle, walk, blast end and debris | `basilisk_art.c:190-196` |
| bank 1 176-194 | Rime Jagger | `rime_art.c:32` |
| bank 1 120-127 | Hexa limbs (88-127) | `enemy_hexa.c:243` |
| bank 1 158 | Wolfkin sword frames (144-159) | `wolfkin_sword_art.c:33` |
| bank 0 200-203 | MAX-art effects: Wolfkin wave, Picsean vortex, `will_maxfx` | `wolfkin_wave.c:72`, `picsean_vortex.c:349`, `will_maxfx.c:777` |
| bank 0 255, bank 1 255 | Claimed 2026-12-15 by the boss arena's off-screen cue arrows (#1301): down at bank 0, right at bank 1, uploaded on every boss-room entry and resume. The death screen, title, intro and vignettes also write 255, but none of them runs in a boss room | `boss_arena.c` (`boss_arena_cue_tiles_load`), `room_music.c` |
| both banks 255 | Vignette borrowed BG slot, blanked on vignette exit | `vignette.c:129`, `vignette_data.h:15` |

So no tile is free everywhere.

## Options for #508

1. **Context-swapped slots (recommended).** Bank 1 10-39 belong to the
   Basilisk alone, which is 30 tiles. Ordinary rooms could load shot shapes
   there, and the Basilisk loader already overwrites them on its own entry.
   Two costs:
   - The room loader must reload the shot tiles when a room is entered after
     a Basilisk fight.
   - During that fight, shots must fall back to today's shared tiles.

   Hexa's 120-127 work the same way for a smaller set.
2. **Consolidate art.** The 61 + 68 tiles that are loaded but never drawn in
   any sampled state are mostly conditional enemy and effect art. Each needs
   its owner read before reuse; none is proven dead by this audit.
3. **Colour only.** #689 already gave each class's starter shot its own
   OBJ palette row, with no new tiles. Shape stays shared.

## Built: option 1 for enemy shots

Enemy shots now borrow bank 1 tiles 10-18 (`src/render/enemy_shot_art.c`):
one shape per dungeon theme. They are reloaded on every room entry that has
no Basilisk pose loaded, and Basilisk rooms fall back to the shared capsule
(`SPR_BULLET_B`). Shots still spawn as the capsule; the per-frame hostile
update (`projectile_hostile.c`) swaps in the room's shape and keeps the
palette's VRAM-bank bit in step with the tile, so callers that recolour a
shot (Hornet volleys, Oath Arts) cannot strand a shape in bank 0, and a
Basilisk arriving mid-room turns shots in flight back into capsules.
`ESHOT_SHAPES` in `enemy_shot_art.h` is the off switch.
`scripts/test_enemy_shot_shapes.py` checks all nine stages and the
fallback. Tiles 19-22 now hold the hero shot shapes and 23-25 the Rime art.

Tiles 26-29 of the blast (shared with the Fuse Hurler) now hold the casters'
FX art (#1304): the Hex Walker's wave head, its trail, the aim spark and the
ring bead (`src/render/caster_fx_art.c`, generated from `assets/caster_fx/`).
Room entry loads them when no Basilisk or blast art is loaded, and
`bas_art_need` clears `cfx_loaded` when it takes the tiles. Casters fall back
to the shared tiles 158, 159 and 32 without them.
`scripts/test_caster_fx_art.py` checks both cases. Tiles 30-39 stay unused
outside those fights.

## Reproduce

```bash
make build    # also writes tmp/stage-states
uv run --with pyboy==2.7.0 python scripts/audit_obj_slots.py --frames 900
```

The tool writes `tmp/obj-slot-audit/audit.json` (per-tile counts) and
`audit.md`.
