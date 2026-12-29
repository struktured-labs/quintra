# A Colossus answers a hero who fires from one spot (#1996)

Playtest: "You can really just kind of stand in some square and essentially spam
them, except for maybe one moment in the battle where you have to stand on a
safety square." Named: the Sun Golem and the Blood Hydra.

The mini-bosses' lob (#1928, `2026-12-28-miniboss-net.md`) already answers a hero
who keeps to one spot. This is the same lob, made quicker, for the Blood Hydra
now and the Sun Golem next (below, "The Sun Golem waits"). All of it is `boss_camp_tick` in `src/game/miniboss_net.c`; the numbers
are in `miniboss_net.h`.

## The rule

| | mini-boss lob | Colossus lob |
|---|---|---|
| which | every mini-boss | the skins `BOSS_CAMPS` names: the Blood Hydra (7); the Sun Golem (6) to follow |
| what counts | a tick on the spot counts 2, or 5 while the weapon cools | only firing ticks count, 5 each |
| how long | 480: 4 s standing, 1.6 s firing | `BOSS_CAMP_T` 300: about 1 s of firing |
| close fight | never starts it | counts: a giant's body is no wall to hide behind |
| the spot | 14 px either way (`CAMP_BOX`) | the same |
| the ring | `LOB_WARN` 48 ticks (Easy 72), the ball in the air for the last 28 | the same |
| the hit | one ordinary hit, the mini-boss's damage | one ordinary hit of `BOSS_LOB_DMG` 2, as the area strike's (#1872); the giant's own `e->damage` is its body's, 5 here, a third of a hero |
| stay | `LOB_AGAIN`: the next comes in half the time | `BOSS_LOB_AGAIN` 150: the same |
| hop back | a new spot starts from zero | a camp that starts within `BOSS_LOB_NEAR` 24 px of the last ring, less than 4 s after it landed, starts at `BOSS_LOB_AGAIN` |
| paused | Stop, the Pack | Stop, the Pack, a Doom Strike omen, the Sun Golem's Solar Grid (ready for him) |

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

The Golem's rows are with his ring on (measured before he was held back, below).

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

## The frozen pilot sees it

`quintra_pyboy_env.py` reports the ring as a `mark` (as it reports The Unnamer's
ring), so the balance pilot sees it after its reaction time, as a person would.
Nothing else about how it plays changed. Fights with no ring come out identical:
`balance_arena --stages 1-6,9 --kinds boss --seeds 1` on one cart, the env before
and after, gives byte-identical CSVs (105 fights, sha256 `0cf65f69...`).

Stage 8, 4 seeds a hero, clears of 20 (nonexpert / average / skilled): main
0 / 1 / 18; this, the pilot blind to the ring 0 / 1 / 17; this, the pilot seeing
it 0 / 4 / 16. Within noise.

## The Sun Golem waits

With the ring the Golem's arena lost most of its clears (stage 7, average tier:
6 of 20 on main, 1 with the ring), because a dodging hero loses about a quarter of
its damage (113 -> 85 a minute). A slower ring (2 s of firing) gave the camper its
damage back and the pilot still 1 of 20. With #1997's harder hits (#2003) merged
in as well and a fifth off his HP pool (act refill 140 -> 81), the average tier
cleared 0 of 20 and died at 144 s with 64% left, so a small HP cut can't close it.
He joins `BOSS_CAMPS` once #2003 is on main, with his HP measured there so
the pair keeps about 3 in 10 at the average tier and main's fight length.

## Not explained: the ring slows the Hydra's heads (#2006)

`test_boss_guard`'s planted, invulnerable Wolfkin under the Hydra's head needs
1928 to 2127 frames to kill it over six start phases with the ring on, against
1647 to 1685 on main (the ceiling is 1710): the same 52 hits, about 20% fewer of
its shots landing, and the heads aim longer (an aiming head is shut). It is the
ring's four marks: with them not drawn it is 1715; drawn 60 px off the hero, 1942;
drawn half as often, 1985. The run needs about 12% more updates and 4% more lag.
Not the entity table, the hero's fire rate, the strike, the boss overlay or the
Hydra's draw. It reaches only a hero who stays under the ring, the camper the
ring is for, and the stage-8 arena is within noise; `measure_boss_hits.py` holds
the ring off, since that test measures the guard, not camping.

## Tests

`scripts/test_boss_camp_lob.py`, for the Hydra (Corvin, pinned):
- after about a second of firing there is a ring on the hero's feet;
- a hero who stays is hit by its strike, and one 24 px off is not;
- stay, and the next ring comes sooner;
- 400 frames of standing without firing draw none;
- on Easy it is later and stands half again as long;
- the Sun Golem and Harkstone never do it.

`test_hydra_coil.py` parks a hero who fires for its whole probe; its `quiet()` keeps
the ring down, as it keeps the heads idle.

`measure_boss_hits.py` (`test_boss_guard.py`) holds the ring off: its steady
hitter is planted under the head.
## Stages 1 to 5 (lane 6)

The same camper on stages 1 to 5 of main, typical build, Normal, five heroes,
eight spots, three minutes:

| boss | HP removed, median | best | cleared | on its spot, median |
|---|---|---|---|---|
| Harkstone | 35% | 100% (Wolfkin) | 1 of 25 | 36% |
| Briar Crown | 35% | 98% (Wolfkin) | 0 of 30 | 32% |
| Kiln King | 17% | 42% | 0 of 20 | about 23% |
| Rimeweaver | 9% | 31% | 0 of 25, all dead inside a minute | about 15% |
| Bogheart | 9% | 64%, then died | 0 of 35 | about 23% |

Kiln King, Rimeweaver and Bogheart already kill a camper (#1905's Bogheart
cheese is gone), so they are left alone. Harkstone and the Briar Crown join
`BOSS_CAMPS`, with two differences from the Hydra:

| | the Hydra | Harkstone, the Briar Crown |
|---|---|---|
| the hit | `BOSS_LOB_DMG` 2 | the boss's own 1 (`BOSS_LOB_OWN_HIT`, skins 0 and 1: `HK_HIT`, `BR_HIT`); a stage-1 hero has 6 to 10 HP |
| paused | Doom Strike omen (cleared) | also its payback window, held, not cleared: Harkstone's open core (`hk_window`), the Briar Crown's open mouth (`br_bloom`, where the Thorn Wreath already moves the hero, #1968) |
| which | by skin | Harkstone only while the boss room's statue is skin 0: skin 0 is every giant's default |

The net reads the statue bytes (`gh_statue`, `gh_statue_skin`), so it is
listed on the ARENA statue row in `spawn_reach.h`. It does not include
`harkstone.h`, which would name the part-body bytes it has no use for.

**The camper with the ring** (same setup, the camper steps off the ring):

| | Harkstone, main | with the ring | Briar Crown, main | with the ring |
|---|---|---|---|---|
| HP removed, median | 35% | 35% | 35% | 44% |
| best | 100%, cleared | 96% | 98% | 84% |
| on its spot, median | 36% | 26% | 32% | 25% |
| rings | 0 | 659 in 25 fights | 0 | 474 in 30 |

As with the Golem, a camper who dodges the ring keeps its damage but no longer
keeps its spot: a ring about every 5 to 6 s.

**Normal play** (`balance_arena`, average tier, boss, 8 seeds a hero, seeds
901 to 908, same pilot on both carts):

| won | main | with the ring |
|---|---|---|
| stage 1 | 23 of 40 | 20 of 40 |
| stage 2 | 18 of 40 | 23 of 40 |
| median win | 2.6 / 3.2 min | 2.7 / 3.0 min |

Both inside the noise of 40 fights (about 6 wins), and in opposite directions.
