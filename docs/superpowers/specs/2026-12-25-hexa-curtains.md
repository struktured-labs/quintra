# Hexa Dragmar's curtains (#1765, part 2)

> **Changed Dec 25 (#1818):** the heads can be shot down once their own hatchlings are
> cleared: `2026-12-25-hexa-heads.md`. Where this file calls them armour for the whole
> fight, that one holds.

Point 3 of #1765: coordinated bullet curtains with tight pockets to weave
through, on the shared bullet kit (`2026-12-25-bullet-kit.md`).

## The rhythm

Every few seconds the beast draws one breath. No head, tail or area attack
starts; what is under way ends (at most 200 ticks). Then 30 ticks of sparks
and ticking where it will come from, the mouths of the heads that fire open,
and the curtain falls. Hatchlings keep hunting. The rest between two is 4.7,
3.9 and 3.1 seconds by phase and 2.7 with the heart open; Easy rests half as
long again. (At 7 to 4.3 seconds the average tier still won 6 of 40: the quiet
before a curtain gave back what the curtain took.) The Six-fold Breath waits for a curtain to end, and a new phase ends
one at once.

## The eight

| Phase | In turn |
|---|---|
| I | four fans of diamonds from the nearest head, 7 and 6 bullets by turns, so each straddles the last · two rings of stars from the heart, the gaps on opposite sides of the hero |
| II | two heads cross their fans · a double helix from the heart |
| III | petal rings (two speeds) with a fast fan between, open down the middle · a faster helix with fans across it |
| Open heart | a layered spiral · three petal rings of blades, one through the other |

Every bullet deals 1. The aim is taken as each beat fires, never after.

## Big orbs between the curtains (#1914)

In place of an ordinary volley, a head in view, or just outside it, throws a
16x16 orb between two diamonds: every other volley in phase I and on Easy, every
one after that, two orbs at a time in phase III. The orb is slow, bursts into
shards after a second and a half, and leaves its own line open; the head then
rests half a second longer. The spotlit head's strong attack ends in one orb.
None starts under a curtain, from a head farther out of view, or with many kit
bullets out: her breath needs the room.

The tail rests a seventh less, and its band sweeps from phase I on, two floor
attacks in five from phase II. An off-screen limb's arrow now goes with its
strike: the busier tail held one of the two arrows the six limbs share.

`scripts/test_hexa_big_shots.py` counts both and checks that no shot is hidden.

**Difficulty.** 80 bot fights, five heroes at two skills: 18 wins before, 16
with this. A first version (four diamonds, no longer rest, the tail resting a
third less) won 8 and was thrown out.

## Budgets

- 24 hostile shots at once on Normal (`KIT_CAP_HEXA`), 12 on Easy.
- Sprites 4..23 were kept for the limbs, which have been background art since
  #1300. Hexa now keeps 4..9 for her arrows and markers; the bar, hatchlings
  and bullets have the rest. Her death beat still uses 4..23.
- Code, split by where the banks have room: `hexa_curtain.c` (when), `_beat`
  (what), `_heads` and `_aim` (from where).

`scripts/test_hexa_curtains.py` plays all eight from two places, on Normal and
Easy, and walks a hero-sized box through each: 2 px clear, 4 on Easy.
