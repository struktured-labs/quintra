# Stone guardians: Glarestone and Cragmortar (#1923)

The stone statue that turns (the Glare Sentry of #1377) did little harm: half a
heart, from a bolt that was easy to miss. It is now two kinds, and both hurt:
**Glarestone**, the laser, and **Cragmortar**, the lobber (Carmelo's names, #1976). The
code says laser and lobber; no text in the game names either.
Stage 4's Sentry, the monster with the turning cross, is raised with them.

| | Glarestone (laser) | Cragmortar (lobber) | Sentry (monster) |
|---|---|---|---|
| looks like | round dome, turning eye | square mortar | turning cross |
| stages | 3, 5 to 9 | 5 to 9, about half the statues | from 4 |
| attack | a beam along its line | a ball over the walls | four shots |
| walls | stop the line and the beam | do not matter | stop the shots |
| warning (Easy) | 40 (56) ticks, line flashes | 40 (56) ticks, ring, then 32 of flight | 40 ticks, blinks |
| cost, half-hearts, stages to 5 / from 6 | 2 / 3 | 3 / 4 | 2 |
| one attack every | about 116 frames | about 195 frames | 70 ticks |

- The cost is on top of DEF: armour does not take it away. On Easy every hit in
  the game costs half a heart, and so do these.
- No statue stands in stage 1 or 2, or in the Frost Vault (4), whose ice
  already makes dodging a skating lesson.
- Cragmortar marks the spot the hero stands on when it locks, and never moves
  the mark. Its ball harms nothing in the air. The ring's corners are the edge
  of the strike (12 px).
- The ring and the ball's shadow are yellow and dark red, so that one of the two
  stands out on each floor. The test asks for a contrast of 2.5 on stages 5 to 9.
- Art: OBJ tiles 104..107, bank 1. 37..39 were the statue's until the bullet
  kit's art (30..39) took them, which turned its eye into a crescent; 40..63
  hold a Colossus in stages 4, 5 and 8 in every room.
- The balance pilot and the mGBA bot see the line and the ring as danger.

Tests: `test_trap_guardians.py`, `test_guardian_pilots.py`,
`test_sentry_turret.py`, `test_trap_sentry.py`.

## Sounds (#1977, #1978)

| | sound | when |
|---|---|---|
| Glarestone | two clicks on one note (D5) | it locks on |
| | a low buzz (D3) cut in and out, with noise | from the beam's first tick, hit or not |
| Cragmortar | bell strokes C5 A4 G4 E4 | ticks 0, 8, 16, 24 of the ball's 32 |
| | a crack, then a rumble, on G3 falling | the tick it lands, hit or not |

- `guardian_sfx.c` is called with the attack's own clock, so sound and picture
  cannot drift apart.
- No tone is above D5 (587 Hz); the noise channel gives the bite.
- They leave a channel to the low-health blip and heartbeat, the hero's hurt, a
  fanfare and any sound that claims it for more than 8 frames.
- Of two guardians the heavier sound is heard (boom, zap, bell, lock); of two
  alike, the one that began first.
- Heard only if the statue or the lobber's mark is on screen.
- The mini-boss net's lob (#1945) keeps its own tick and thud.

Test: `test_guardian_sounds.py`.
