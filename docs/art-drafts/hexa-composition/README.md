# Hexa Dragmar whole-beast compositions (#1300 step 2): drafts only, not for main

These are candidates for Carmelo's pick. They are not game assets: no tiles or maps are generated, and there are no limb frames.

- `contact_sheet.png`: the top 6, each quantized to the step-0 budget with a 16x16 hero at true scale. The budget is 248x248, 5 BG art palettes of 4 colours (one palette per tile), and 128 unique tiles after flip-dedup, which leaves 52 of the 180 for poses.
- `contact_sources.png`: the same six as gpt-image-2.6-sunburst drew them, before the budget.
- `candidates/`: each candidate at 1x (GBC-legal), with its palettes, tile counts and merge error.
- `tools/`: `compose_run.py` (generation, ledger and judges via sprite-eval) and `gbc_compose.py` (the budget quantizer).
