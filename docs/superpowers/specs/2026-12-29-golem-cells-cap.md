# The Sun Golem's fists share the line cap (#1991)

## Fault
Lane 1's QA pass on main 424a911be (#1991) saw 11 OBJs on one line in 7 Easy
Sun Golem fights, 4 to 6 frames each, and in one Normal fight. Replayed on main
69532cd78 (Easy, the pilot, 12,000 frames a hero): Corvin 5 frames, Picsean 9,
Wolfkin, Sauran and Vespine none. Every time the line was screen line 37 to 40:

| OAM | what | cells on the line |
|---|---|---|
| 0..3 | the hero | 2 |
| 4..11 | two resting fists (#1742's low rest row) | 4 |
| 12..17 | the bear (#1908), 24x16 | 3 |
| 18..21 | the fourth fist, in its swing | 2 |

All of them were in the finished, capped build. They sit before
`oam_cap_gen_lo`, and `golem_huge_draw` sets `large_boss_oam_base = 255`, so no
tier of oam_cap covers them: the cap counted them and could hide none. The
hardware dropped cell 19.

#1742 placed the resting fists so that no line passes 10, but the bear and a
fist in its swing can be on any row. No layout keeps every line at 10.

## Fix
`golem_cells_first` (bank 68), called by `large_boss_draw` before
`golem_huge_draw` while the fists are apart (`sg_fuse < FU_AIM`), draws the
boss bar first and sets `oam_cap_gen_lo` after it. `entity_draw_core.h` zeroes
`oam_cap_gen_lo` before the large boss and draws the bar itself only when it
is still 0. So the fists, the bear and the idols join enemies and shots in the
cap's mid tier and flicker round robin on a crowded line. The hero and the bar
are never hidden. The fused giant stays before the generic range as a body.

## Test
`scripts/test_golem_lines.py` (PyBoy suite): the Easy Picsean fight, 2,600
frames. Capped: no line over 10, the cap hid cells, and `_oam_cap_hid_y` is
never set for the hero or the bar. Control: `_oam_cap_lines_off = 1` must put
more than 10 on a line. Without the `large_boss.c` call the test fails with
5 frames of 11.
