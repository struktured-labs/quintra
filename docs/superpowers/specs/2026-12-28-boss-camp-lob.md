# A Colossus answers a hero who fires from one spot (#1996)

Playtest: "You can really just kind of stand in some square and essentially spam
them, except for maybe one moment in the battle where you have to stand on a
safety square." Named: the Sun Golem and the Blood Hydra.

The mini-bosses' lob (#1928, `2026-12-28-miniboss-net.md`) already answers a hero
who keeps to one spot. This is the same lob, made quicker, for the two named
Colossi. All of it is `boss_camp_tick` in `src/game/miniboss_net.c`; the numbers
are in `miniboss_net.h`.

## The rule

| | mini-boss lob | Colossus lob |
|---|---|---|
| which | every mini-boss | the skins in `BOSS_CAMP_SKINS`: the Sun Golem (6) and the Blood Hydra (7) |
| what counts | a tick on the spot counts 2, or 5 while the weapon cools | only firing ticks count, 5 each |
| how long | 480: 4 s standing, 1.6 s firing | `BOSS_CAMP_T` 300: about 1 s of firing |
| close fight | never starts it | counts: a giant's body is no wall to hide behind |
| the spot | 14 px either way (`CAMP_BOX`) | the same |
| the ring | `LOB_WARN` 48 ticks (Easy 72), the ball in the air for the last 28 | the same |
| the hit | one ordinary hit, the mini-boss's damage | one ordinary hit of `BOSS_LOB_DMG` 2, as the area strike's (#1872); the giant's own `e->damage` is its body's, 5 here, a third of a hero |
| stay | `LOB_AGAIN`: the next comes in half the time | `BOSS_LOB_AGAIN` 150: the same |
| hop back | a new spot starts from zero | a camp that starts within `BOSS_LOB_NEAR` 24 px of the last ring, less than 4 s after it landed, starts at `BOSS_LOB_AGAIN` |
| paused | Stop, the Pack | Stop, the Pack, a Doom Strike omen, the Sun Golem's Solar Grid |

The ring lands as an ordinary hit, so a ward, armour, mercy frames and
`fight_colossus_soak` all apply. It scales with every other boss hit.

Why only firing: a hero who stands still without shooting is waiting, maybe in
a safe square the boss gave them, and that is no cheese. The Doom Strike's safe
rectangles and the Solar Grid's safe cells are exactly where a player must stand,
so the count stops and is cleared while either is up.

Why it doesn't spare a close fight: a hero beside a giant who hits it from one
spot is the same complaint, and every hero can step off a ring.

## Art

The net's own four tiles, OBJ 108 to 111 in bank 1, palette 5. Nothing else in
the Golem's or the Hydra's arena uses those tiles (checked on the cart, 600 frames
of each fight). The ring is four amber marks round the hero's feet.

## Measured (the camper)

`scripts/camper_probe.py`: from a `make stage-states --build typical` boss
checkpoint (the stat model's median build for a thorough run, #1268), the hero
walks to one of up to eight spots round the boss. There it fires A (and
Convergence at full MP) and re-aims at the boss. It steps off only when its spot
is in a telegraphed danger (the pilot's `hazard_score`, plus this ring), and walks
back when the danger has passed. It tanks plain bullets. Five heroes, stages 7
and 8, three minutes, Normal.

| | Golem: HP removed | Golem: on its spot | Hydra: HP removed | Hydra: on its spot |
|---|---|---|---|---|
| main | median 64%, up to 102% | 45% | 39%, up to 85% | 32% (the west spot: 66 to 83%) |
| this, a camper who dodges the ring | 59% | 23% | 40% | 25% (west: 28 to 32%) |
| this, a camper who stays under it | 20% | 48% | 36% | 30% |

The camper who dodges the ring still takes a lot from the Golem, but it isn't
camping any more: it stands on one spot less than a quarter of the fight, and
draws a ring about every 2.5 s. The one who stays loses two thirds of its damage
on the Golem. The Hydra already kills a camper in about 30 s (its heads and the
Bloodtide), so the ring takes little from that camper's damage. What it takes is
the Hydra's one standing spot.

The other two big bosses get no ring: the camper already loses there. On main,
typical build, five heroes, five spots each (`camper_probe.py --stages 6 9`):

| | HP removed | on its spot | outcome |
|---|---|---|---|
| Duskharrow (6) | median 40%, up to 66% | 46% | 20 deaths, 5 timeouts, no clear; lives 101 s |
| The Unnamer (9) | median 25.5%, up to 62.5% | 55% (spots 1 to 3) | 20 of 20 dead in 26 to 53 s |

Stages 1 to 5 are lane 6's, on this rule (#1996).

## Tests

`scripts/test_boss_camp_lob.py`, for the Golem and the Hydra (Corvin, pinned):
- after about a second of firing there is a ring on the hero's feet;
- a hero who stays is hit by its strike, and one 24 px off is not;
- stay, and the next ring comes sooner;
- 400 frames of standing without firing draw none, nor does firing while the
  Solar Grid is up;
- on Easy it is later and stands half again as long;
- Harkstone never does it.

`test_hydra_coil.py` parks a hero who fires for its whole probe; its `quiet()` keeps
the ring down, as it keeps the heads idle.
