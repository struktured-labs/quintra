# Weapon-orb glyphs (#507)

These are the 8x8 glyphs for the seven weapon orbs (`PICKUP_WEAPON`). They are quantised to OBJ palette 4: light red fill, dark red accents, gold edge.

`scripts/gen_weapon_glyphs.py` turns them into `src/render/weapon_glyphs_art.h`. `scripts/test_weapon_glyphs.py` checks that header is current and runs the ROM check.

## Source

Each glyph is GPT Image 2 (`gpt-image-2.6-sunburst`) art. The renders went through sprite-eval v0.3.2 with the config `tools/sprite_eval/quintra-pickup-glyphs.yaml`, judged by Claude and OpenAI; Gemini was skipped because there is no key on the build box.

| Glyph | sprite-eval pass | Candidate |
|---|---|---|
| claw-sword | red pass 2 | J (refine 1) |
| tail-spike | red pass 2 | B |
| featherbarb | red pass 2 | G |
| bubblebolt | red pass 2 | L (refine 1) |
| stinger | red pass 1 | K |
| rift-flail | red pass 2 | E |
| astral-spear | red pass 2 | B |

## Cleanup

The red passes painted the background as a solid dark-red square. The cause was the anchor reference, which had an opaque non-black background, so it quantised to dark red. One mechanical cleanup was applied to every glyph: dark red that touches the border was flood-filled to transparent. Interior dark red was kept, and no other pixel was changed. The config's references now sit on black.

The picks were made by eye from the cleaned candidates, at 1x on the floor colour. Each glyph was chosen for a silhouette distinct from the other six, from the Morningstar (a spiked ball), and from the relic icons.
