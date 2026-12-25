# Splash wordmark (#1286, a #1277 follow-up)

Status: shipped by lane 5. The power-on splash's console-font
`STRUKTURED LABS` is replaced by pipeline art: the struktured labs SL
monogram over chunky STRUKTURED LABS lettering.

## What the cart does

- **Art:** `assets/splash/mark.png` (32x32) and `assets/splash/words.png`
  (128x16). Both are 4-colour indexed PNGs: index 0 is the ground, 1..3 are
  `splash_full[1..3]`.
- **Generator:** `scripts/gen_splash_wordmark.py` lays them out as a
  128x48 lockup. The mark is centred on rows 0..31 and the words fill rows
  32..47. Composing the two halves is layout only. The generator dedups the
  8x8 cells and writes `src/game/splash_wordmark_gen.{c,h}`: 44 tiles,
  704 B, plus a 16x6 map.
- **Bank:** the arrays are in bank 42, next to `splash.c`, which reads them
  directly. Nothing goes in bank 0 (its reserve is 386 B against a 384 B
  floor).
- **Upload:** `splash_begin()` uploads the tiles to BG ids 0..43 in VRAM
  bank 0 (tile 0 is the blank ground), clears the map and writes the
  lockup at `SPLASH_WM_X/Y` (2, 6).
- **Sound (#1762):** the splash was silent. `audio/splash_sting.c` (bank 63)
  now plays an original bass drop on all four channels: a riser over the
  fade-in, a one-frame gap, the drop on splash frame 16 (full brightness), a
  wobble, and silence by frame 90. `splash_step()` drives it from `splash_t`;
  every way out calls `splash_sting(0)`. `test_splash_sting.py` pins it.
- **Unchanged:** the one palette (`splash_full`, faded by `splash_level`),
  `SPLASH_FRAMES`, the fade, the A/B/START handling and the muted-boot
  path.
- **Gates:**
  - `gen_splash_wordmark.py --check` (Makefile and CI) fails if the C
    drifts from the PNGs.
  - `test_splash_credits.py` compares the BG map, the tile data and the
    attributes with the generated arrays at splash frame 60. Leaving out
    the map write gives 43 faults; leaving out the last tile gives 1.

## Provenance

The art comes from the sprite-eval pipeline:
- renders by gpt-image-2.6-sunburst, 8 candidates per subject;
- deterministic gates;
- a Claude (opus) judge panel, with appeal weighted 2x;
- a pairwise tournament and one refine pass.

The configs, renders, sheets and scores are in
`~/projects/quintra-artifacts/lane5/1286/`: `mark.yaml`, `words.yaml`,
`run_mark/`, `run_words/` and `refs/`. The anchors were built in code
(`tools/make_refs.py`) from `struktured-labs-monogram.png` and a headless
capture of the old console-font splash. They are a layout guide and never
ship.

- **Mark:** the winner is I, a refine of the "chunky" variant: "bold, clean
  and readable logo". Panel 3.12; it won its refine duel.
- **Words:** the winner is F, the "friendly" variant: "bold, crisp logo
  that reads STRUKTURED LABS". Panel 3.88, 2/2 wins.
- **Spend:** $3.04 in all, from the ledger, across 14 calls, including a
  first single-subject attempt that no candidate passed.

That first attempt, one 128x48 lockup subject, found two quantizer limits.
Both are now options in sprite-eval PR #2 (branch `lane5/body-all`,
12c5a44), which made this art:
- `generate.body: all`. The crop kept only the largest connected body,
  which dropped the words.
- `generate.pitch_max`. The image model draws the mark and the letters at
  different pixel pitches, about 10 and about 5.3 render px. The
  quantizer's largest-multiple preference read the lettering at 9.12,
  which halved it. So the mark and the words became two subjects, each
  quantized at its own pitch.
