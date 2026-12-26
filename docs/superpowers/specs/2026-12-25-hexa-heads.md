# Hexa Dragmar's heads can be shot down (#1818)

Carmelo, Dec 25: "it would be quite unsatisfying for most players if you didnt
*eventually* shoot at the heads". This replaces the rule of #1300 step 4 that
the heads are never targets. The rest stands: hatchlings first, the giant body
as the background, the heart as the finish.

## The one rule

**What glows in the heart's colours can be hurt.** An open head, the head the
Six-fold Breath spotlights, and at the end the heart itself all wear BG palette
6, beat white-hot with the drum, and have the gold arrow. Everything else is
armour and answers with a spark and a clink.

## The fight

1. One standing head is the challenger. It holds the spotlight, and each turn
   it summons one of its own hatchlings, three alive at most (two hornets).
2. Its brood cleared, its armour cracks: the arena's shots are wiped, the head
   drops, stunned, and lies open. Nothing new starts while it does.
3. Shot down, it is out for good: a burst, a shake, its broken face. It never
   fires, summons, bites or hurts to touch again.
4. Missed, it wakes in its armour and the next standing head takes the turn.
   Its wounds stay, and its next brood is half as large.

| Heads out | Act |
|---|---|
| 0 | I |
| 1, 2 | II |
| 3, 4 | III |
| 5 | the heart opens |

A head has 24 HP, 3 a hit at most, and lies open 210 ticks (Easy 255). The first
challenger's brood is 7, the second's and third's 9, the last two's 10: 45
hatchlings, where a run had 48 before.

**Nobody gets stuck.** The turn goes round the standing heads in order, so each
comes up again after at most four others, and a head's damage is never undone.
Hatchlings asleep out of view are pointed at every 128 frames, as before.

The boss bar is the heart, every head's own health, and one point a hatchling
of each head's first brood. It never goes up.

## Three looks

| | Shape | Motion | Colour |
|---|---|---|---|
| Armoured | upright | opens its mouth to strike | its own |
| Open | a cell lower, mouth open | stars circle it, it jolts up when hit | the heart's, beating |
| Out | crossed eyes, cracked | none | its own |

- No new art. The open head is its strike pose, one cell lower, on palette 6.
  The shut heart, stone anyway, moves to the body's palette meanwhile. A hit's
  white flash (`boss_flash.c`) already belongs to palette 6.
- The broken faces are the death scene's. Each now fits in the tiles its own
  head stops using (24, 26, 14, 26 and 18 of them), so all five can stay on
  screen, in any order. Before, they shared tiles and only two could show.

## What falls silent

A head that is out leaves the head attacks, the curtains (they come from the
nearest heads still standing) and the Breath: its lane is shut from the start
when it is the head nearest the hero.

## The Six-fold Breath

The nearest standing head opens for the omen, by the one rule. 8 damage (Easy
5) still shuts its lane, and it is now damage to the head, which stays. It can
be shot down there.

## The end

The heart dies, the broken heads drop off the coil one by one, and last the
heart itself shatters. A head still standing (a test can do that) breaks first.
