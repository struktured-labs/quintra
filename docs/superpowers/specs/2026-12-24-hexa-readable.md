# Hexa Dragmar at a glance (#1765, part 1)

> **Changed Dec 25 (#1818):** the heads can be shot down once their own hatchlings are
> cleared: `2026-12-25-hexa-heads.md`. Where this file calls them armour for the whole
> fight, that one holds.

The rules of the fight are unchanged (`2026-12-15-hexa-dragmar-epic.md`): the
heads are armour, killing a phase's hatchlings ends the phase, and the heart
takes hits only once the third phase is done. A first run showed none of that.

## The bleed

It was in the art, not in OAM, tile slots or the line limit. Three causes:

1. **Palettes.** An 8x8 cell has one BG palette. The converter gave each cell
   whichever of five palettes fitted its pixels best, and merged look-alike
   tiles across palettes. 67 cells of neck and coil wore a head's colours.
2. **Tile budget.** Each head had 8 new tiles for two poses, so pose cells were
   patched with tiles from elsewhere on the beast.
3. **The swap.** Between two poses the painter put the idle head back first,
   over 2 to 4 frames, so the heads flickered through a mix of three pictures.

Now a cell takes a head's palette only where most of its art is that head's,
tiles merge only inside one head's own set, and every limb has **one** drawn
pose, mouth open from the wind-up to the end of the strike. Its neck is not
redrawn. The heart has BG palette 6 to itself; the tail's flame shares the
wolf's orange. 199 tiles; id 123 is not usable (the room's loaders write it
again after the sanctum's).

The converter is `quintra-artifacts/lane5/1765/tools/s5_art.py`, from the
approved renders. No new renders.

## What to hit (`render/hexa_tell.c`)

| When | Seen | Heard |
|---|---|---|
| The heart is shut | it is stone, like the body; each phase gives back some colour, never more than half | |
| A shot meets the shut heart or a head | a spark; the shot flies on, as before | a clink |
| A hatchling is on screen | a gold arrow bobs over it | |
| A hatchling falls | the heart flares for 12 ticks | a ping |
| The fight and each phase start | BROOD on the HUD | |
| The heart opens | its own colours, four bursts, HEART on the HUD | the roar |
| The heart is open | a white-hot lub-dub every 44 ticks, a gold arrow over it, an edge arrow when it is off screen | a low drum on each beat |

`scripts/test_hexa_readable.py` holds all of it, the art rules included.
