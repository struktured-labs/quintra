# Per-dungeon enemy looks: in-game captures

`enemy-looks-ingame.png` holds headless PyBoy 2.7.0 captures, from ROMs built
with GBDK 4.5.0: main at 0d507e4 on the left of each pair, this branch on the
right. Each enemy is placed in a generated room of the dungeon (seed
0xCAFE1234, `test_stage_archetypes.generated_room`), and the capture is taken
40 frames later, so the animation tick has streamed the dungeon's frames.
Frame A or B may show, depending on the beat.

An earlier mock-up drew the Fold Star in the wrong colours (its in-game
palette has colour 1 as the light cream, not the dark rim), so it was
replaced by these captures.
