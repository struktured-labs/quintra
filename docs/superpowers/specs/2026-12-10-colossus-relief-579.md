# Colossus relief, Stop and Cinder Rex tuning (#579, #202)

CPO amendment of 2026-12-10, owned by one lane. Normal and Easy only; there is
no Hard mode in the cartridge (`DIFFICULTY_NORMAL`/`DIFFICULTY_EASY`).

## Changes

| Change | Normal | Easy | Where |
|---|---|---|---|
| Stop lasts 10 status beats (80 frames), was 14 (112): about 30% shorter | yes | yes (Easy still halves it) | `status.c` `status_duration` |
| When Stop ends (runs out, or a hit shatters it) the hero gets 60 i-frames | yes | yes | `fight_relief.c` `fight_stop_thaw` |
| Cinder Rex fight (every phase) costs 85% of its raw hits, carried as a remainder | yes | no (Easy already caps every hit at 1) | `fight_relief.c` `fight_rex_soak` |
| Stage 1-3 Colossus HP x0.9: 220/240/240 -> 198/216/216 | yes | no | `procgen.c` boss spawn |
| Colossus checkpoint: a fall in a live Colossus fight keeps the arena-door suspend save; Game Over reads CONTINUE AT GATE and nothing is recorded; the title's CONTINUE retries the fight | yes | yes | `gameover.c` |

The checkpoint needs no new save data. Every room entry writes the suspend
save, nothing saves during a fight (the Pack screen resume does not), and
the death beat never leaves the room, so `run_state_is_boss_room()` in
`gameover_enter` still says where the hero fell. It turns false once the
Colossus is beaten. Deaths anywhere else still wipe the run
(`test_gameover.py`); `test_colossus_checkpoint.py` covers the retry.

The new helpers live in bank 34: bank 13 (`status.c`) had 291 bytes free
and the inline Stop grace alone took 70.

## Gates (average-tier PyBoy pilot, `balance_arena.py` + `balance_rooms.py`)

Rex clear rate 20-50%; Stop not the top status killer; stage-3 death rate
45-60%; Easy clearly easier than Normal; Burn still kills an average Normal
player at least once a run (the `status_involved_per_run_min_normal` floor);
Poison and Bleed stay lethal (untouched).

## Measured (2026-12-10, main 8bd8e962 vs this change)

Average tier, 3 seeds, 5 heroes: arena stages 1-3 (boss + entry room) and
stage-3 courts incl. Cinder rooms (`balance_rooms.py`, 2 rooms + 2 Cinder).

| Gate | Normal before | Normal after | Easy before | Easy after | Target |
|---|---|---|---|---|---|
| Rex (stage 3 Colossus) clear rate | 0/15 (15% HP removed) | 0/15 (21%) | 1/15 | 1/15 | 20-50% Normal |
| Colossus wins, stages 1-3 | 0/45 | 0/45 | 6/45 | 5/45 | pilot >= 3/15 |
| Stage-3 room death rate | 71% | 58% | 21% | 25% | 45-60% Normal |
| Deaths <= 10 s after Stop / Burn (rooms report) | 9/39 / 4/39 | 4/32 / 1/32 | - | - | Stop not top |
| Status-involved deaths per Normal run (floor 1) | 1.70 | 1.83 | - | - | >= 1 |

The Rex gate is not met: the pilot removes about a fifth of the Rex's HP
before it dies, so a clear rate of 20% needs far more than the authorised
~15% damage and ~10% HP cuts. Stop falls from 9 to 4 deaths but is still the
most frequent status before a death (its lift, 1.82x, is now below Burn's
2.33x). The changes stay unmerged until the gates are re-decided.
