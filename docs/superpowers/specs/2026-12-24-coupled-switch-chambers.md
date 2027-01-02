# Coupled switch chambers (#1728)

The switch rooms that fill most of the screen are the **Prism Toggle**
chambers (`PUZZLE_PRISM_TOGGLE`): a 24x22-tile chamber laid over a wide 31x31
court. The puzzle pool can put one in the Trial or the Waystone slot of any
dungeon, Stages 1 to 9. No other room kind is a full-room door-switch room.

Until #1728 every orb in a chamber flipped the same single bit. Any orb was as
good as any other, so nothing ever had to be struck twice on purpose.

## Model

- A chamber has 2 or 3 numbered **switches** and up to 5 **gates**.
- Every switch flips its own set of gates (`prism_flips[n]`, a bitmask). The
  sets overlap: a gate answers to one or two switches.
- `prism_raised` is the bitmask of raised gates. A strike on switch n is
  `prism_raised ^= prism_flips[n]`. So a later switch can shut the way an
  earlier one opened, and going back to the earlier one reopens it.
- The gold seal stands in a room of its own; standing on it solves the room.
- A strike that would raise a gate under the hero is refused (dull "nuh-uh").
  Letting the gate wait for the hero to step off gave shooters a shortcut:
  strike from a gateway and leave by its far side.
- A strike starts the chamber's clock (24 s in Stage 1, 20 s in Stages 2-3,
  22 s later, Easy +6 s; #2071 raised them from 14 and 16, which asked for a
  sprint). At zero the chamber sets itself back and the hero returns to
  switch 1. Each clock is at least twice the longest leg of the solution
  (three times in Stage 1), a leg being the slowest hero's walk plus the
  strike and the gates' pulse.

## Reading the wiring

- Each switch has a fixed colour, on every stage: red, blue, gold (the seed
  may trade red and blue).
- A gate's two posts carry the colours of the switches that move it: both the
  same for one switch, one each for two. Raised (pillars) or lowered (tinted
  floor), the colours stay, so the wiring can be read before any strike.
- A switch is four round studs and the seal inlaid plates on every stage
  (`prism_art_load`, VRAM bank 1), so neither can be taken for a gate.
- After a strike the switch and exactly the gates it flipped pulse for about a
  second between bare stone and their colours. Each switch has its own pitch.

## Curve

| Stages | Switches | Only shortest solution | Return trips |
|---|---|---|---|
| 1 | 2 | 1-2 | 0 |
| 2-3 | 2 | 1-2-1 | 1 |
| 4-6 | 3 | 1-2-1-3 | 1 |
| 7-9 | 3 | 1-2-3-2-1 | 2 |

A return trip is a strike on a switch struck before, coming from another one.
There are 2, 3, 3 and 3 chambers per band; the room seed picks one, mirrors it
and trades colours.

## Proof

`src/game/prism_layout.c` is the single source of truth. The Rust mirror
(`tools/crates/quintra-procgen/src/prism_toggle.rs`) parses it and searches
(hero position, gates raised) for every chamber and its mirror image:

- solvable with walking and melee, in exactly the band's number of strikes and
  return trips; line-of-sight shots need no fewer of either;
- the band's sequence is the only shortest one (melee);
- from every state the hero can get into, also with shots or delayed bombs,
  the seal can still be reached with melee: no soft-lock;
- switches share gates, switch faces have room for the hero, and the longest
  walk between two strikes fits in the clock for the slowest hero.

`scripts/test_pilot_puzzles.py` repeats the depth check with each hero's own
strike, diagonal shots included. Shooters may take one chamber in Stages 4-6
as 1-2-3-1: the same strikes and the same one return trip.
`scripts/test_prism_toggle.py` plays each band on the cart.

## Monsters

`src/game/prism_spawner.c`. Every unsolved chamber, on every stage, has
burrows: one in each room but the seal's, two in the ring's corners. (Other
puzzle rooms keep the #1280 sources, from Stage 2, by chance.)

The next body comes from the nearest burrow the hero can walk to with the
gates as they stand. That puts the pressure in the switch pocket or on the
path the hero is on, and never fills a shut pocket with bodies nobody reaches.

| Stage | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
|---|---|---|---|---|---|---|---|---|---|
| Frames between bodies | 480 | 420 | 390 | 340 | 310 | 280 | 250 | 225 | 200 |
| Reachable bodies at most | 2 | 2 | 3 | 3 | 3 | 4 | 4 | 5 | 5 |

The hero's zone is flooded one light sweep per clock step before each body, so
the search costs no frame; a gate that flips meanwhile restarts it.

Easy: half again the period, one body fewer. A chamber never holds more than
10 enemies (`PRISM_SPAWN_ROOM_CAP`), guards and inmate included. Bodies are
told by a muzzle flash, keep off the hero, and drop coins only. The seal turns
every burrow dormant and nothing more comes.
