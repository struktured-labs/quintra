# Hexa Dragmar pre-fight scenes and farewell (#1300 step 6): drafts only, not for main

These are candidates for Carmelo's pick. They are not game assets yet: nothing is wired in.

- **`contact_sheet.png`:** the top 3 of each scene, quantized to the stage vignettes' budget (`scripts/gen_vignettes.py`):
  - a 112x96 picture;
  - 6 BG palettes of 4 colours, one palette per 8x8 tile;
  - at most 128 unique tiles after flip-dedup.
- **`contact_sources.png`:** the same pictures as gpt-image-2.6-sunburst drew them, before the budget.
- **`candidates/`:** each pick at 1x (GBC-legal), with its palettes, tile counts and merge error.
- **`tools/`:**
  - `scene_run.py` (adapted from lane 3's step-2 `compose_run.py`) does generation, the spend ledger and the Claude and OpenAI judges through sprite-eval.
  - `scene_quant.py` is the budget quantizer, adapted from `gbc_compose.py`.

The four scenes:
- `stir`: it awakens.
- `scale`: a close-up of its scales as one eye opens.
- `face`: the hero, seen from behind, faces it.
- `farewell`: the picture shown while it speaks its dying wisdom.
