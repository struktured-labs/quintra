# Late-game mini-boss framework (Gloam Reaver)

Status: draft, placeholder art, proposed balance. Not approved by the owner.

## Why

Every Warden mini-boss through Shadow Keep was the 16x16 Stone Sentinel
with one shot pattern, so stages 6-9 did not ramp. This adds larger
(32x32) Warden bodies whose attacks are table rows, starting with one new
type for Shadow Keep.

## Shape

- `src/game/late_miniboss.c` (bank 32) holds two tables and one shared
  state machine. `late_mb_types[]` gives each type its HP, contact and shot
  damage, palette, pose tiles and up to three pattern rows.
  `late_mb_stage_type[9]` maps `bosses_beaten` to a type, or `0xFF` to keep
  that stage's existing Warden.
- A pattern row is `{ kind, windup, active, cooldown, shots, speed,
  tell_pal }`. `kind` picks an executor: `DASH` (charge down a cardinal
  lane), `RING` (`shots` projectiles over 360 degrees) or `FAN` (`shots`
  projectiles around the aim). Rows run in order and loop.
- Phases: rest (the Sentinel's own pursuit walk, `cooldown` frames),
  wind-up (stands still for `windup` frames, shows the tell), active
  (`active` frames). Nothing moves or fires before the wind-up timer ends.
- Tells: the wind-up pose, a body strobe in `tell_pal`, a click every 16
  frames, and floor markers that differ by pattern (a runway down the dash
  lane, sparks all round for the ring, three sparks on the fan headings).

## What a converted Warden is

It stays an `ENEMY_STONE_SENTINEL` entity with the giant flag clear, so
the HUD boss bar, mini-boss music, contact damage, the Warden Boon and
deep-Warden bits and the weapon-orb reward are the Sentinel's own code.
`late_miniboss_convert()` runs at the end of `procgen_repair_enemy_spawns`
and retags the Sentinel in a Warden cell (`run_state_is_miniboss()`), only
when the stage has a type. Riftwild dens and world guards are not touched.

Entity bytes: `ai_data[1]` timer, `[2]` `LATE_MB_TAG | type`, `[4]` phase
and pattern index, `[5]` aimed direction (0..15), `[6]` max HP, `[7]` hit
flash. New WRAM: 3 bytes.

## Drawing

The entity's ordinary 16x16 draw shows the centre four tiles of the pose
(its `sprite_tile` points at them, palette has the bank-1 bit). The twelve
ring tiles and the markers are appended OAM written by
`late_miniboss_draw()` from `room_draw_overlays`, after the entity range
and after the bank-25 extras, below slot 35. The hitbox is the 15x15 core,
as for the Basilisk and the colossi.

Pose tiles are VRAM bank-1 OBJ 88..103 (idle), 64..79 (tell), 40..55
(strike) and 120..127 (the idle wingbeat's eight outer ring tiles).
Those ranges belong to the Hexa limbs / Cinder Rex and the stage-3/7 large
boss bodies; none exists in a Shadow Keep Warden room and each owner
reloads its art on its own spawn. The tell is not at 104..119: the odd
bodies' slot A (112..119, `odd_art_load`) is reloaded on every dungeon room
entry and Pack resume, and Shadow Keep's Hollow Censer shares the Warden
room with the Reaver.

## Gloam Reaver (proposed numbers)

| | Normal | Easy |
|---|---|---|
| HP | 190 | 95 |
| Contact damage | 3 | 3 |
| Shot damage | 3 | 3 |

| Pattern | Wind-up | Active | Cooldown | Shots | Speed |
|---|---|---|---|---|---|
| Dash | 36 | 28 | 70 | - | 3 px/frame |
| Ring | 40 | 14 | 80 | 8 | 2 px/frame |
| Fan | 32 | 14 | 60 | 3 | 2 px/frame |

The Sentinel it replaces has 145 HP and deals 3 in Shadow Keep.

## ROM size

Banks 1-31 are full, so the new code and art sit in bank 32 and the
autobanked ROM becomes 64 banks (1 MiB, header size code 0x05). MBC5
needs no change. `scripts/check_cartridge.py` expects the new size.

## Art

`scripts/gen_gloam_art.py` turns the ASCII half-grids in
`scripts/gloam_reaver_grids.json` into `src/render/late_miniboss_art.{c,h}`
(`--png OUT.png` writes a preview sheet in Shadow Keep's OBJ palette). The
art is hand-drawn: a horned, bat-winged shadow wraith with a glowing chest
core, sickle claws and a smoke tail, so it never reads as the hooded,
scythe-carrying Reaper Colossus that rules the same stage.

- **Idle**: wings spread at 45 degrees, V-shaped glare. Two-frame wingbeat:
  on alternate 16-frame beats while resting, `late_miniboss_draw()` swaps
  the eight outer ring tiles for a downstroke frame at bank-1 OBJ 120..127
  (also Hexa/Cinder Rex space, absent here). The centre 2x2 never changes.
- **Wind-up tell**: wings wrapped tight round the body, wrist hooks up,
  eyes and core blazing through the gap. The silhouette shrinks from 32 to
  about 22 px wide, on top of the tell-palette strobe and the markers.
- **Strike**: wings flung flat to the full 32 px, jaw open, both claws
  slashing out and down as bright blades.

## Test

`scripts/test_late_minibosses.py` (in CI).
