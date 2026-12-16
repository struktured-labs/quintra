# Solmar: side and back walk views, gear tiers (#1302 follow-up)

`contact_sheet.png` shows the shipped picks. `views.json` is exactly what
`assets/solmar/views.json` holds on main.

## Base views
These come from sprite-eval 0.5.0 with `gpt-image-2.6-sunburst`, using `views.yaml` (built by `tools/mk_views_yaml.py`). Spark A's idle frame is the identity reference, and the five heroes' same view is the style and gate reference. The judges are Claude Opus and GPT-5.5, with cute appeal weighted 3x, `same_character` 2x, and a reads-as "cute dragon" gate with a minimum of 3.5.

| View | Run | Winner | Judges' score | Reads as dragon |
|---|---|---|---|---|
| Side | `runs/solmar_side` | L | 3.41 | 3.5 |
| Back | `runs/solmar_up_r2` | G | 3.65 | 3.65 |

- **Side:** the right-facing profile. On cart, west mirrors it.
- **Back, round 1 (`runs/solmar_up`):** no candidate passed. The wing nubs fail the style fill floor, so it was relaxed to 0.78 (Spark A needed the same). After that, judges read the round-1 backs as a cat or imp.
- **Back, round 2:** the prompt asks for dragon cues from behind: a spine ridge, a thick tail, and wings past both shoulders.
- **Walk beats:** sprite-eval derives the two beats of each view.

## Not shipped: powered-up side and back
No powered-up (Convergence) side or back reached the dragon gate:
- the side in three rounds (`runs/solmar_asc_side*`): best 3.25;
- the back in two rounds plus a re-judge (`runs/solmar_asc_up*`): one candidate passed once at 3.75, then re-judged at 3.0 and 2.5.

So his Convergence form keeps its one front view in every direction, as before (`hero_dir.c`). This is a follow-up re-roll.

## Gear tiers
- **Renders:** `tools/tiers.py`, three `gpt-image-2.6-sunburst` renders of Spark A recoloured into the three tiers, with the five heroes' tier sprites as the reference.
- **Colour extraction:** each third of a render is lined up with Spark A's grid, and the median colour is taken at his body, outline and accent pixels.
- **Judging:** `tools/judge_tiers.py` (Claude Opus + GPT-5.5) shows each candidate on his front, side and back at 1x and 4x next to the five heroes' same tier.

| Tier | Pick | Score |
|---|---|---|
| I, blue | `tiers_1` | 4.75 |
| II, red | `tiers_0` | 4.06 |
| III, pearl-gold | `tiers_0` | 4.25 |

Spend: $7.30 in the shared ledger.
