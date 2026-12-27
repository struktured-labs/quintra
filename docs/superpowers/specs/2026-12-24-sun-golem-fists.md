# Sun Golem: more fists, then one (#1742)

Builds on `2026-12-19-sun-golem-overhaul.md` (#1583). The four acts are the
ones `boss_phase.c` already runs, at 75, 50 and 25% HP.

| Act | Fists | What is new |
|---|---|---|
| I | 2 | as before |
| II | 3 | a third tears out of the torso |
| III | 4 | a fourth |
| IV | 4, or 1 | now and then all four fuse into one giant fist |

## The ramp

- A new fist flies from the torso's foot to its own mark, harmless on the way.
- At most **two fists attack at once** (`SG_FIST_ATTACKERS`), whatever their
  number. More fists means more hands to watch and shorter gaps, never a third
  blow on top of two.
- At most **one of them sweeps** (#1874); another whose sweep is due waits. Two
  fists on the hero's row left no side to dodge to, and took the sprites the
  bullets there need. A sweep holds still 40 ticks first (Easy 60), and fists
  fly home at 4 px a tick, so the volleys keep their pace.
- **Beside his upper body** (#1879) a slam follows the hero up to the ceiling.
  Slams used to stop at his feet's row, and a hero above it fought him in
  peace. The fist lands beside the body, never on it, and hangs lower under
  the ceiling so the tell stays on screen, and trembles in front of the gold
  wall. A sweep would cross his own chest,
  so a fist whose sweep is due slams there instead.
- A fist rests longer the more there are: 200 ticks with three, 250 with four,
  230 in Act IV (two fists: 170, 130, 100, unchanged). A slam holds still for
  40 ticks (#1823; it was 24).
- With three or more, the resting fists stack in two rows beside the torso,
  above the hero's lane and the idols' rows. That keeps every line at 10 OBJ.

## The Solar Judgment with three and four fists

- The two shadows stay the safe ground.
- Fists 3 and 4 hover above the first two, over the same shadows.
- Breaking the Judgment takes every raised fist: two hits on each of the first
  two (as before), one on each extra. That is 4, 5 and 6 hits. A broken fist
  lets shots by to the one above it. Easy: one hit each.
- On the slam the first two drop onto the shadows; the extras go home.
- When a Judgment (or a fusion) is due, resting fists wait, so it starts
  promptly once the last blow has landed.

## The fusion (Act IV)

First 420 ticks into the act, then 900 after each. Never during a Judgment, a
grid, the cracks or a Sunfall. While it runs, the volley, new meteors, the
idols, the grid and the walk all wait: it is the one thing to read.

1. **Gather**, 56 ticks. The four fly together on the far side of the hero, at
   the edge of the screen (the arena is wider than the view, and a tell nobody
   sees is no tell), and burst into one 32x32 fist.
2. **Aim**, 96 ticks (Easy 144). It follows the hero's row, then holds still
   and shakes for the last 50 (Easy 75): the tell. The slowest hero needs about
   45 to leave the row after a slow reaction.
3. **Charge.** It crosses the room at up to 6 px a tick. A hero in its row is
   carried on the knuckles into the far wall. A ward breaks on it and spares
   the hero, and i-frames (a dodge-dash) let it by. It sweeps over Act III's
   pillars, hero and all: they stand in nearly every row, and a charge they
   stopped would seldom reach anyone.
4. **Stuck**, 100 ticks (Easy 130). The heart lies open, as after a Judgment,
   and the stuck fist counts as the heart: hits on either land double.
5. It comes apart, and the four go home.

## State and budgets

- Fists 0 and 1 stay in `SCRATCH_GOLEM`. Fists 2 and 3, the count and the
  fusion sit in the `boss_overlay` SUN guest (`golem_fuse.h`), which grew from
  56 to 72 bytes and is read only while `sg_live`. No `reach_queue` lease is
  touched.
- The giant's 16 tiles use the slots of the fists and the idols (OBJ 40..55),
  which are hidden while it exists.

## Tests

`scripts/test_golem_fists.py`; the pilot (`quintra_pyboy_env.py`) reads all
four fists and the giant's lane.
