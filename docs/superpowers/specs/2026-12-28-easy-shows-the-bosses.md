# Easy shows the bosses

Status: **proposed**, waits for Carmelo. Replaces the Easy health shares in the
older boss specs.

On Easy eight Colossi fell in 19 to 53 seconds, before most of their acts were
seen. They get more health in the Easy campaign, and nothing else changes: no
damage, no warnings, no Normal, no Boss Rush.

| Boss | Easy health was | now | Median win, average player |
|---|---|---|---|
| Harkstone | 36 (19%) | 136 (72%) | 19 s -> 70 s |
| Kiln King | 47 (30%) | 66 (42%) | 53 s -> 54 to 68 s |
| Rimeweaver | 76 (30%) | 204 (80%) | 24 s -> 71 s |
| Bogheart | 76 (30%) | 165 (65%) | 35 s -> 75 s |
| Duskharrow | 102 | 142 (x 1.4) | 48 s -> 75 s |
| Sun Golem | 92 | 133 (x 1.45) | 52 s -> 68 s |
| Blood Hydra | 76 (30%) | 216 (85%) | 24 s -> 61 s |
| The Unnamer | 66 | 99 (x 1.5) | 41 s -> 53 s |

Briar Crown (92 s) and Hexa Dragmar (4 min) stay as they are.

Five of them (Harkstone, Kiln King, Rimeweaver, Bogheart, the Hydra) are one
number in the boss's own header. Duskharrow, the Sun Golem and The Unnamer get
theirs in `colossus_spawn_hp` (`boss_rush.c`), because procgen's bank is full;
Easy's Boss Rush keeps the old health.

A player on Easy may be weaker than "average", so the arena's `nonexpert` tier
is measured too. The rule: an average player loses none of 20 fights a boss, a
weaker one at most 1.
