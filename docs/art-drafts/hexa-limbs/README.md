# Hexa Dragmar limb poses (#1300 step 3): draft, not wired in

`contact_sheet.png` is the review sheet. The 2x2 F body is the approved base and is unchanged. Each of the five heads and the tail has three poses: IDLE (the base art), TELEGRAPH (the wind-up) and ATTACK. The poses were rendered with gpt-image-2.6-sunburst through sprite-eval. Each render was quantized onto the base's own five BG palettes and 8x8 tile grid inside the limb's box (`tools/boxes.py`), then judged by Claude Opus and GPT-5.5. There were three rounds, and the picks are in `picks.json`.

- `poses/<limb>_<pose>.png`: the whole 320x288 arena with that one pose in place.
- `poses/arena_telegraph.png` and `poses/arena_attack.png`: every head in that pose at once.
- `poses/budget.json`: new tiles and map cells changed per pose. This was recounted from the saved cells, separately from the build step.
- Tile budget: all 12 poses together add 236 unique tiles, deduplicated across limbs, on top of the body's 447. The brief allows about 320, which leaves about 84 for the floor and HUD. Each limb's two poses share one cap of 40 new tiles; the crow needs only 36.
- `arrow/`: the off-screen warning arrow, a 16x16 OBJ in 3 colours plus transparent. Three directions are drawn, and OBJ flips give all eight. `grids.json` holds the indices: 1 is the outline, 2 the body, 3 the highlight.
- Sound cue (a note, nothing built): a short rising 3-note chirp on the telegraph of an off-screen head, pitched per head, with a low whoosh for the tail. It gives at least ARENA_CUE_MIN_WARN = 30 ticks of warning.
- Spend: $5.34, of which $3.77 was images and $1.57 judges.
