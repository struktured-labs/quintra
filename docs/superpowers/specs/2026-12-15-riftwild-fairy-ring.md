# Riftwild fairy ring: a Morningstar secret and its mini dungeon (#1274)

Playtest request (Carmelo, 2026-12-14): "make a secret for rift wild where
something like that if u swing morning star unlocks a hidden mini dungeon",
with a photo of a ring of stumps round a meadow. That is set piece 9, the
fairy ring.

## The tell

- One ordinary field per region is the **ring field**
  (`riftwild_ring_field()`, `src/game/riftwild_hidden.c`). The seed is
  hashed with the region to a starting field, then the first field from
  there is taken that is not a fixture, a den field or a secret-cave field.
- In the ring field, the set-piece pass (`riftwild_setpiece_apply`) places
  only the fairy ring. It uses an exhaustive 2-tile lattice of anchors, and
  no other large piece or marker goes in that field.
- A field too tight for any anchor gets none from that pass. The field
  post-pass (`riftwild_ring_stamp_field`, after `riftwild_den_stamp_field`)
  then carves a 9x9 meadow at (11..19, 11..19) and plants the ring at
  (12, 12):
  - this is south-east of the trail cross and clear of every edge mouth;
  - it is clear of all four field-secret anchors (x 2..8 or 21..27).
- No other field holds a fairy ring (#2089). Fairy rings in other fields
  used to be decoration. Carmelo (beta261) found that a ring that never
  opens punishes the right idea, and he took set piece 4, then a ring of
  standing stones, for the fairy ring. Set piece 4 is now a stone avenue:
  two files of stones up to the obelisk. So a ring of stumps around a meadow
  always means the secret. Nothing is signposted.
- **The Hollow.** The ring works there too (#2089). The Hollow pass turns
  every meadow flower into a solid sinkhole, except the flowers inside the
  ring. So the 5x5 inside stays standable, and the ring's flowers are the
  only ones left in the Hollow. A ring carved by `force_ring()` is stamped
  after that pass, so it was never eroded.
- **Hint:** the Echo Chime makes the ring's heart glint and shows SCOUT,
  as field secrets do. The flag is noted in the Pack (bit 0x08 of
  `riftwild_den_armed`) and shown on the next field frame.

## The trigger

- A Morningstar swing opens the ring only if it starts while the hero's feet
  stand inside it (the 5x5 meadow within the stumps). The check is
  `secondary_heavy_fire` calling `riftwild_ring_swing`, which costs nothing
  outside the ring field: it is gated on `RIFT_HIDDEN_ARMED`.
- The heart becomes a stair (`BGT_PORTAL`, as the dens use), with
  `SFX_PUZZLE`, a small shake and an impact glint.
  - A hero standing on the heart is first stepped one tile south, so the
    stair is seen before it is used.
- Bombs, Rift Bombs, the Titan Glove, the primary weapon, the Boomerang, the
  Hookshot, and a Morningstar swing from outside the ring do nothing to it.
- A hero without the Morningstar finds a ring that just waits.

## The mini dungeon

world_screen 51..53, three compact rooms built like the den rooms:

| Room | Screen | Content |
|---|---|---|
| Entry | 51 | stair back up (3, 3); east door open |
| Trial | 52 | 3 foes, plus 1 in region 1 and 2 in region 2, from the stage director, hardened by `riftwild_harden_enemy`; the east door is a pillar until the room is clear |
| Reward | 53 | Iron Heart (+2 max HP), two 5-coin pickups, a full HP/MP heal; stair back up (16, 13) |

- Each room has a ring of eight crystal lamps round its heart, kept open at
  the centre for procgen's safe arrival.
- Every room after the entry keeps its west door, and the stairs climb back
  to the parent field (`world_return_screen` low 6 bits), so there is no
  soft-lock.
- The rooms use the den music (#279).

**Reward rule.**
- The coins and the heal come once. Bit 12 is set as they appear (the den
  rule), so re-entering never refills them.
- The Iron Heart is laid out again on every entry until it is picked up, so
  leaving never loses it. The pickup itself sets the claim bit
  (`riftwild_hidden_tick`), and the heart never comes back after that.
- A hero already at `HP_CAP` would be refused the pickup, so that hero's ring
  is claimed on entry, with no heart laid out.
- The pickups are marked persistent (#1264).
- Until the claim, the trial fight also returns on re-entry.
- This is the first secret to hide a heart container, per Carmelo's
  direction in #1276.

## State: zero new save bytes

`stage_perks` bits 10..15 were spare (bit 9 is the Crown revive). This
secret uses:

| Bit | Meaning |
|---|---|
| 10 | `RIFT_HIDDEN_RING_OPEN_BIT`: the stair is open |
| 11 | `RIFT_HIDDEN_RING_CLAIM_BIT`: the Iron Heart was taken |
| 12 | `RIFT_HIDDEN_RING_GIVEN_BIT`: the coins and heal were laid out |
| 13..15 | secret rock A: opened, claimed, given (#1278, `2026-12-15-riftwild-secret-rocks.md`) |

- `run_state_begin_world` clears `RIFT_HIDDEN_MASK` with the region, so
  every region brings a fresh ring. A dungeon trip inside a region keeps it.
- Per-room state is WRAM-free, because the stack floor is at its limit:
  - the trial gate is read from its door tile;
  - the throttle uses `loop_frame_counter` (per loop pass, as the den tick
    counts).

## Plumbing

- `SRAM_MAX_WORLD_SCREEN` is now `RIFT_HIDDEN_SCREEN_END` (54). Compile-time
  checks keep dens, caves and ring rooms from overlapping.
- `RUN_IN_RIFT_DEN()` (screen >= 36) already covers these rooms. That gives
  compact rendering, den music, no field streaming, and the Compass on the
  parent field through `riftwild_field_screen()`.
- `riftwild_take_portal` and `procgen_generate_current_room` moved from
  bank 18 to bank 41 (`riftwild_hidden.c`), unchanged apart from the ring
  routing. That frees bank 18 for the tick dispatch.
- `secret_merchant_room_ready` now clears only its own `riftwild_den_armed` bit.

## Test

`scripts/test_riftwild_ring_interior.py` (#2089) covers the following:
- no ordinary field but the ring field holds the ring, over two seeds;
- piece 4's stones stand in two files;
- with a ring stamped by the set-piece pass and one carved by `force_ring()`,
  in the Waking and in the Hollow, every non-stump tile of the inside 5x5 is
  standable, and a Morningstar swing from each one opens the ring.


`scripts/test_riftwild_fairy_ring.py` (PyBoy suite) checks, over four seeds
and two regions:
- the ring is present and its heart is reachable on foot;
- the chime makes it glint;
- each wrong verb leaves it sealed;
- the Morningstar inside opens it;
- the dungeon is walked, with the trial gate and the reward;
- the reward is kept across a suspend/cold boot and a leave;
- it is claimed once and never refills;
- the stair survives a field change and a dungeon trip;
- a new region clears the bits.

A mutation that drops the inside-the-ring check fails it on the outside swing.
