# Colossus relief, Stop and Cinder Rex tuning (#579, #202, #661)

CPO amendment of 2026-12-10, owned by one lane, then grokbot's calls of
2026-12-11 on PR #661: trim Rex HP and contact damage until the pilot clears
20-50%; shorten Stop or lengthen its thaw grace until another status beats it;
stages 1-3 Colossi at least 3/15 wins each on Normal. Normal and Easy only;
there is no Hard mode in the cartridge (`DIFFICULTY_NORMAL`/`DIFFICULTY_EASY`).

## Changes

| Change | Normal | Easy | Where |
|---|---|---|---|
| Stop lasts 5 status beats (40 frames), was 14 (112) | yes | yes (Easy still halves it) | `status.c` `status_duration` |
| Stop lands on 21% of ordinary carrier hits, was 42% (Easy 8%, was 16%) | yes | yes | `status_resist.c` `status_hostile_proc_chance` |
| When Stop ends (runs out, or a hit shatters it) the hero gets 150 i-frames (2.5 s) | yes | yes | `fight_relief.c` `fight_stop_thaw` |
| Stage 1-3 Colossus HP 40/32/27% of authored: 220/240/240 -> 88/76/64 | yes | yes | `procgen.c` `normal_colossus_hp_pct` |
| Stage 1-3 Colossus fights cost 50/50/25% of every hit (body, projectiles, phase blasts, Serpent bite and tail, Kilnbacks, Rex, floor brands), carried as a remainder | yes | no (Easy already caps every hit at 1) | `fight_relief.c` `fight_colossus_soak` |
| Cinder Rex's late fire split comes at a sixth of the latched max HP (40 of an authored 240), so a trimmed Rex still fights as Rex first | yes | yes | `enemy_cinder.c` |
| Colossus checkpoint: a fall in a live Colossus fight keeps the arena-door suspend save; Game Over reads CONTINUE AT GATE and nothing is recorded; the title's CONTINUE retries the fight | yes | yes | `fight_relief.c` `fight_gameover_record` |

The checkpoint needs no new save data. Every room entry writes the suspend
save, nothing saves during a fight (the Pack screen resume does not), and
the death beat never leaves the room, so `run_state_is_boss_room()` at Game
Over still says where the hero fell. It turns false once the Colossus is
beaten. Deaths anywhere else still wipe the run (`test_gameover.py`);
`test_colossus_checkpoint.py` covers the retry.

The helpers live in bank 34 (1481 bytes free after this change); the hot
combat, status and Game Over banks only pay for far calls, and every bank
keeps at least 256 bytes free.

Mechanics tests that drive the authored fights (`test_cinder_*`,
`test_boss_bar`, `test_kiln_floor`, `test_boss_movement`, `test_serpent_body`,
`test_boss_area_warning`, `measure_boss_hits.py` for `test_boss_guard`) call
`authored_fight()` in `test_boss_identity.py`: it writes `FIGHT_SOAK_OFF`
(0xFF, never a real carry) to `colossus_soak_carry`, which turns the damage
cut off, and restores the authored HP. `test_boss_identity.py` pins the
trimmed HP.

## Gates (average-tier PyBoy pilot, `balance_arena.py` + `balance_rooms.py`)

Rex clear rate 20-50%; Normal Colossus stages 1-3 at least 3/15 wins each;
Stop not the top status killer; stage-3 death rate 45-60%; Easy clearly
easier than Normal; Burn still kills an average Normal player at least once
a run (the `status_involved_per_run_min_normal` floor); Poison and Bleed stay
lethal (untouched).

## Measured (main 8bd8e962 before; this change rebased on 2a7765ac)

Average tier, 3 seeds, 5 heroes: arena stages 1-3 (boss + entry room) and
stage-3 courts incl. Cinder rooms (`balance_rooms.py`, 2 rooms + 2 Cinder).
"Status before a death" uses the rooms report rule: a landing 4 frames to
10 s before the death (a proc on the killing blow itself does not count).

| Gate | Normal before | Normal after | Easy after | Target |
|---|---|---|---|---|
| Colossus 1 / 2 / 3 (Rex) wins | 0/15 / 0/15 / 0/15 | 6/15 / 5/15 / 5/15 | 15/15 / 12/15 / 12/15 | >= 3/15 each; Rex 20-50% |
| Deaths after Burn / Stop (rooms report) | 4/39 / 9/39 | 4/38 / 2/38 | - | Stop not top |
| Stop lands; lift of its 10 s window | 40; 1.82 | 14; 1.37 (Burn 4.70) | - | - |
| Stage-3 room death rate | 71% | 72% (before the rebase: 62%, and 69% over 9 more seeds) | 25% | 45-60% |
| Status-involved deaths per Normal run (floor 1) | 1.70 | 1.93 | - | >= 1 |

Four gates pass: every Colossus clears at least 5/15 (Rex 33%), Burn is now
the top status before a death, Easy stays far easier, and the Burn floor
holds.

The stage-3 room gate does not pass, and none of these levers reaches it.
Its deaths are the two short-reach melee heroes, Sauran (31/35) and Vespine
(34/36), trading contact hits with Orcs (in 86 of 169 rooms, 70 deaths); the
other three heroes die in 45-61% (9-seed run before the rebase). The Orc is
authored for Crystal Caverns and carries into later stages, so changing it
is a balance call beyond this lane's brief; it is asked of grokbot on #661.

## Stages 4-6 (#202, lane 4)

Lane 7's #764 made both tables nine slots wide (100 = untuned). Lane 4
fills stages 4-6; lane 7 owns stages 7-9.

| Stage | Colossus | HP kept (Normal and Easy) | Normal damage share |
|---|---|---|---|
| 4 | Frost Spider | 75% (150 -> 112) | 60% |
| 5 | Mire Heart | 45% (255 -> 114) | 50% |
| 6 | Shadow Reaper | 40% (255 -> 102) | 50% |

Average-tier pilot, `balance_arena.py --kinds boss`. "Before" is main
03bc6722; "after" is this change on ccbcf95d, which includes the #745 pilot
fix and the #719 Design fold (under #745, stage 6 moved from 19/45 to 28/45
at a 45% damage share, hence 50%).

| Stage | Normal before (3 seeds x 5) | Normal after (9 seeds x 5) | Easy after (3 x 5) |
|---|---|---|---|
| 4 Spider | 1/15 (pilot dealt 50% of its HP) | 18/45 | 15/15 |
| 5 Mire | 0/15 (27%) | 19/45 | 15/15 |
| 6 Reaper | 0/15 (19%) | 16/45 | 14/15 |

Each stage lands at 36-42%, near where #661 left stages 1-3. Vespine wins
0-1 fights per stage: its short-reach melee is the problem tracked in #710,
not something these levers fix.

Mechanics tests that pin the Reaper's authored link damage
(`test_boss_phases.py`, `test_reaper_link.py`) turn the cut off with
`FIGHT_SOAK_OFF`, as `authored_fight()` does. `test_boss_identity.py` now
expects Frost HP 112.
