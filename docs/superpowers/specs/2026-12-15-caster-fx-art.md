# Caster FX art (#1304)

The wizrobe casters from #1279 launched on placeholder FX tiles that
other effects share: the fat beam head (158), the beam tail (159) and the
muzzle flash (32). This spec gives the casters their own art.

## Tiles

Four 8x8 OBJ tiles in VRAM bank 1, drawn in the hostile palette 3, at the
same size as the placeholders:

| Tile | Art | Used by |
|---|---|---|
| 26 | wave head: a round orb with a bright cross core, the same in all eight lanes | Hex Walker wave (`caster_hex_tick`) |
| 27 | trail: a smaller, softer orb | `hex_wave_trail`, one step behind the head |
| 28 | aim spark: a four-pointed star | the Hex Walker tell, on the locked lane |
| 29 | ring bead: a soft round bead with a highlight | `ring_tick`, Hex Walker and Veil Magus |

The ring keeps four beads. Two rings in one row already reach the OAM line
cap with four sprites each (`test_oam_line_cap_all`), so eight beads would
not fit.

## Slots

Tiles 26-39 belong to the Basilisk blast, which the Fuse Hurler also
loads (`bas_art_need`). Room entry calls `caster_fx_room_enter(bas_art_have)`
after `eshot_room_enter`, and it loads the four tiles when no Basilisk or
blast art is loaded.

- `cfx_loaded` is 1 while the tiles hold this art. It is derived, not
  stored, because WRAM is at the stack floor: it is `bas_art_have == 0`.
  Room entry zeroes `bas_art_have` and loads the art when it is still 0, and
  every Basilisk or blast load sets it nonzero. `bas_art_have` stops being
  `static` for this.
- When a Basilisk or blast load arrives mid-room, `bas_art_need` calls
  `caster_fx_off()` (bank 43) before it changes `bas_art_have`.
- `caster_ai.c` picks its tiles from `cfx_pick[cfx_loaded][...]`. The palette
  is 3, with bit 3 set (0x0B) while the art is loaded.
- The wave head is a hostile shot. It ORs in the bank bit so a confused
  caster's recolour to palette 6 survives. `eshot_sync` only rewrites the
  capsule and shape tiles, so it leaves the head alone, and Oath Arts
  recolours keep the bank bit.
- `caster_fx_off()` also puts every caster wave and FX entity already out
  back on its shared tile in bank 0, in the same frame. That includes a wave
  whose walker has died.

## Art (2026-12-15)

The tiles came from the sprite-eval pipeline with `gpt-image-2.6-sunburst`
and Claude judging; nothing is hand-drawn.
- Config: `fx.yaml`, 8x8, three colours, appeal weight 3.
- Picks by judge score: head C 3.78, trail A 3.38, spark H 3.75, bead F 2.88.
- The pairwise winners were skipped where the judge's own note ruled them
  out: the head G read "like a cup or face", and the trail D as "a hazard
  sign".
- The palette gate was raised from 45 to 70. The model draws lighter blues on
  a white field, and the quantizer maps every pixel to palette 3 anyway.

The PNGs are in `assets/caster_fx/`. `scripts/gen_caster_fx_art.py` writes
`src/render/caster_fx_art.{c,h}`, and `--check` gates drift in `make verify`
(the CI step is #1351).

## Cost

- Bank 12 (caster_ai.c) keeps 293 bytes free (the floor is 256).
- The art, the loader and `caster_fx_off` live in bank 43.
- No WRAM. Main's stack reserve already sits at the 384-byte floor.

## Evidence

![The four tiles, 8x: head, trail, spark, bead](assets/caster-fx-tiles.png)

![In game, stage 1, from scripts/test_caster_fx_art.py: the tell's spark, the wave and its trail, the ring, then the fallback's tell and wave in a Basilisk room](assets/caster-fx-ingame.png)
