# The Sun Golem's bear (#1908)

In Acts II and III the Golem's third fist turns into a bear. While it is out that
fist is gone, and it counts as one of the two attackers he allows himself, so it
takes the place of a blow instead of adding one.

| | |
|---|---|
| Size | 24x16, six OBJ (the fist it replaces has four), in the fists' gold |
| Comes | 6 s into the act, then 15 s after the last one left; away from the hero |
| Announced | a ring of its own size on the floor for half a second, the drop, then a curled second in which it shakes; all harmless |
| Walks | half a pixel a tick, slower than the slowest hero; a pillar in its row it passes by the nearer end (#1974) |
| Attacks | on the hero's row it rears up for 40 ticks (Easy 60), lunges 32 px straight ahead, then rests for a second |
| Costs | a lunge one heart, a touch while it walks half a heart; Easy half a heart each. No boss share on top |
| Falls | after 4 hits (Easy 2), and flies home as a fist; after 12 s it leaves by itself |

- **One at a time.** Two in Act III were tried: 5.5% of his bullets were not
  drawn there, against 0.9% without a bear.
- **Never with** a sweep, the Solar Grid, a Solar Judgment, the giant fist or
  Sunfall. It waits for the first two, and they for it; the others call it home.
- Its art is in OBJ bank 1, tiles 82..111, which nothing else loads in his arena
  (watched for 2,400 frames in each act). It goes up while the ring shows.
- State: the third fist's own five bytes, and two clocks in the SUN overlay.

Code: `src/game/golem_bears.c`. Art: `assets/golem_huge/bears.txt`, through
`scripts/gen_bear_art.py`. Test: `scripts/test_golem_bears.py`.
