# Solmar v2 drafts (#1302): read as a cute dragon, not a bear

Drafts only. Nothing here is in the ROM or on main.

![v2 sheet](solmar_v2_sheet.png)

**Pipeline:** sprite-eval 0.5.0 (branch `reads-as-gate`) with `gpt-image-2.6-sunburst` and a
Claude Opus + GPT-5.5 judge panel. Config: `solmar_v2.yaml`; every candidate: `candidates_v2.tsv`.

**New gates**
- **reads_as** (judge gate, min 3.5 of 5): each judge looks only at the 1x tile, scores "a cute dragon, not a
  bear, teddy bear, cat, fox, dog or hamster", and names what it sees. Below the minimum never reaches the
  tournament. v1 Spark Q scores 1.5 ("bear", "bear cub").
- **busy**: at most 20 outline pixels inside the silhouette (the heroes have 8-18, the v1 picks 22-36), because
  the v1 judges flagged busy faces and frills.
- **unlike**: silhouette IoU at most 0.86 against each of the five v1 picks.

**Result: 1 pick passes the dragon gate, 3 are near misses.** 4 runs, 164 renders (incl. 4 refines), $14.21:

| run | change | pass gates | read as dragon |
|---|---|---|---|
| 1 | v2 prompt | 0/32 | – |
| 2 | strict front pose, round horn knobs | 0/32 | – |
| 3 | 1-px horn bumps, busy 20, n 40 | 10/80 | 1 (spark A, 3.5) |
| 4 | Sauran as the image model's frame-1 reference | 4/48 | 0 |

The judges mostly see cat, fox, hamster or bear. The **raw GPT renders** (third column) read more as dragons than
the 16x16 sprites made from them: the wing membranes and the tail are lost at 16x16.
