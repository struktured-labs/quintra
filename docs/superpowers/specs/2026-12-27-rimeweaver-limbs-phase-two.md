# Rimeweaver: frost limbs and a second phase (#1904)

Status: **built** (approved Dec 27). Builds on
`2026-12-17-frost-wyrm-overhaul.md`; that fight stays, this adds to it.

Carmelo's playtest: too easy, wants bullet-hell chaos and a distinct second
phase near half health, and limbs that look dangerous and announce attacks.

## 1. In one paragraph

Two crystal limbs grow out of his coil. What they do is what comes next:
**spread wide**, a curtain; **one driven down**, that side of the floor
freezes. At half health his shell cracks and the limbs tear off: the claws
orbit him, throw lances from where they are, and he starts to spiral. A white
frost core, batted back by any hero, breaks him open.

## 2. The limbs (above half health)

Background tiles, like his body: **no sprites**, so they cannot hide a bullet.
Three poses of 24x40 px, drawn for the right side; the left is the hardware's
mirror. A round ice joint grows out of the coil and tapers into the arm; the elbow has one too.

| Pose | Means | Held | Reaction left (average, 21) |
|---|---|---|---|
| Folded, claws twitch | nothing | | |
| Both spread wide | an ice curtain | 28 ticks, then it flies | 7, then the curtain's own flight |
| One raised, then driven down | that side freezes | 8 + 48 | 35 |

- Today the curtain has no tell at all. The bite keeps its own (head rears,
  32 ticks) with both limbs folded, so no two tells look alike.
- They are picture only: no wall, no damage. The body's box is unchanged.
- They ride along when he slides, and fold away (floor) during a lunge. At a
  side post the outer limb has no room beside the wall and is not drawn; only
  the inner one can slam there.

**Floor freeze** (new, a safe-zone attack): the slammed side cracks for 48
ticks, then is deep ice for 90 (`BF_WATER`: slows, 1 damage a second). It
covers 6x6 tiles beside the hero's column, never under a hero in the middle
third, and never both sides at once. Every third cycle, Acts I and II.

## 3. Phase 2 (half health)

**The break:** shots clear, hit-stop, his crack picture, the limbs go to floor
and the claws fly out as sprites. 40 ticks in which nothing attacks.

It spans today's Acts III and IV: under the ice the claws circle his eyes, then
he rises cracked and they circle him. **Claws:** two, 16x16, half a turn apart
on an oval round him, never below row 10. They do not hurt; a claw that stops
and flashes is a tell. A claw's shots start at the claw, never nearer than 56 px.

One beat at a time, in turn, with the bite, icicles and Absolute Zero between:

| Beat | Tell | What flies | How it is woven |
|---|---|---|---|
| Snowflake spiral | claws stop level with him, 28 ticks | two arms of stars, 14 bullets, speed 1 | walk round with an arm; the arms are over 40 px apart |
| Lances | one claw stops and flashes, 28 | 3 aimed needles, 10 ticks apart | one sidestep: all three keep the first aim |
| Splitting shard | he inhales short, 24 | one slow orb that bursts into shards | leave its place; it never starts within 56 px |
| Frost core | claws bow toward him, 28 | one pearl at the hero, stars closing the sides | bat it (A in reach), or step out |

A hero standing right under his mouth is too near for three of them. Then the
farther claw stops, flashes and throws the beat: what flashes is what shoots.
(In the first 50 traced fights the pilot camped there and never saw a core.)

**The guard:** while his head hangs open a claw stops, flashes for 28 ticks and
throws three lances over it, once a window. Heroes stood there and struck for
free. Not on Easy, and not in the window of a batted core.

**The frost core's reward:** batted back, it deals its 10 and **opens his head
for 60 ticks**, shut or not. Any hero can do it. It comes every fourth beat.

Easy: tells and safe times 1.5x, 12 bullets at most, no lances.

## 4. Safe-zone attacks, and their sounds (#1903)

Three: Absolute Zero (as today), Thin Ice (as today) and the new floor freeze.
Lane 1's sounds (`floor_sfx.h`) play from `boss_floor_add` and `boss_doom_begin`,
which all three go through, so this adds no call; his own SFX_TICK at a slam's
start goes. A test holds that each of the three winds up and strikes once.

## 5. Budgets

| Limit | Today | Plan |
|---|---|---|
| Sprites on a line (10) | 10 in 1% of frames | limbs 0. Claws add 2 a line at most: never level with each other |
| Sprites in all (40) | 99% of frames under 30, peak 39 | claws 8, so a beat flies at most **14** bullets, not 18. Built: 39 at most |
| Hidden bullets (#1883's test) | under 3% an act | the same limit, no exception asked. Built: 0.9% at worst |
| Background tiles, VRAM bank 1 | 36 free | 33 for the poses. The shoulders are drawn into the coil, whose edge tiles were unique already: no cost |
| Bank room | 60: 349 usable, 53: 155 | needs about 2.5 KB: **bank 68**, empty on the 2 MiB cartridge (#1899) |
| Work RAM | stack reserve 584, floor 384 | about 10 bytes |
| Arena speed | pins in `test_arena_frame_time` | pins stay. A pose change redraws 15 cells, a quarter of a slide's step |
| Palettes | | his own two (5 and 6). No new palette write outside VBlank |

## 6. Difficulty

A full bar at every act, Vespine at 60%, Wolfkin at 80% and Corvin at 45% of
their shares, and
from half health on faster icicles on Normal (every 100 ticks under the ice,
52 in Act IV; were 120 and 60), with the same 40 ticks of warning.

What moved the win rate and what did not (tuning seeds 1-16, 80 fights a tier):

| | Average | Skilled |
|---|---|---|
| Limbs and four beats | 33 | 65 |
| Denser beats in Act IV (dropped) | 39 | 61 |
| + the guard | 35 | 62 |
| + Wolfkin's share, faster icicles | 23 | 59 |

Goals: average about 1 in 3, skilled 60 to 70%, 3 to 8 minutes, Easy no harder.

## 7. Not in this

- **Act III's pale room.** It was the white screen of #1902; lane 6 made it
  deep-ice blue (#1918).
- New sounds (lane 1), paid art, changes to other bosses.

## 8. Tests

- `test_rime_limbs.py`: each pose leads to its attack and to no other; the tell
  lengths; the floor comes back under a limb after every move, the Pack and the
  kill; no limb tile over a wall.
- `test_rime_phase_two.py`: the break once, at half; the claws never level,
  never below row 10; every beat walkable (`test_bullet_kit`'s walk); nothing
  starts within 56 px; a batted core opens a shut head.
- Extended: `test_boss_shot_visibility`, `test_wyrm_volley`,
  `test_arena_frame_time`, `test_boss_dense_performance`, Easy and Boss Rush.

## 9. Order of work

1. The harder numbers. 2. Limbs, spread and curtain. 3. Floor freeze.
4. The break and the claws. 5. The four beats, one commit each.
6. Pilot, tuning, fresh seeds. Each step runs the sprite and speed tests.
