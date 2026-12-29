# The Solmar duel (#1915): approved Dec 28, in three drafts

60 ticks = 1 s. Pictures from the cart: `evidence/fixes/1915-duel.png`.

**Built so far (draft 1):** the title's entry, his arena, the three acts with all
five borrowed attacks, his magic, ward and Convergence, blades that meet, his
hearts, the dusk twin, the twin spark with its time; equal hearts, his answers to
habits and the tuning (part 3); the rush after Hexa and its records (part 2, Dec 29).
**Not yet:** Records' eleventh `? ? ?` line before he is first beaten.
`src/game/duel.h` has every number.

## The idea

**Solmar is the hero who borrows the others' attacks and magic, and he fights
you with exactly that.** He is hero-sized, walks and dashes like you, and obeys
your rules: the same 20 px dash with its cooldown, the same held B before a
ward, magic points that run out. He has no gun and no giant body. You read him
by the hero he is borrowing.

## His moves

Every warning lasts at least 21 ticks (to react) plus the step out at the
slowest hero's 0.8 px a tick. Easy: half as long again.

| Borrowed from | Move | What you see first | Warning | Way out | Costs |
|---|---|---|---|---|---|
| Wolfkin | Claw Sword, one arc in front of him | blade up, its reach dotted on the floor | 48 | back off, or behind him | 1 heart |
| Sauran | Tail charge, a straight line to the wall | he crouches, the lane is dotted | 44 | 14 px sideways | 1 heart |
| Corvin | Feather fan: 5 slow feathers, a gap on each side of you | wings spread, a dot in each feather's way | 36 | one step into a gap | 1 heart |
| Picsean | 3 bubbles, small and harmless on their way, that hang for 1.7 s | cheeks puff, their three places marked | 36 | walk round, or pop them | 1 heart |
| Vespine | Three short stings, each at your new place | he hovers, a mark for each | 44 each | keep moving, never back | 1 heart each |
| His magic | Moonfire, Thunder, Hex, Blizzard or Bramble: one per act | the hero's motes and colour | 48 | leave the mark, or outrun it | 1 heart |
| Wolfkin and Corvin | Act III: the sword's swing throws 7 feathers, from any distance | the sword's dots, and a dot in each feather's way outside its reach | 48 | out of the reach, into a gap | 1 heart |
| His own | Convergence, last act only: eight lanes, one missing | he glows in the middle, lanes dotted | 72 | the gap, or between two lanes | 1 heart |

His feathers fly closer together past 44 px and wider apart within 36 px (2 and 4
instead of 3 of 32 of a turn), so the gaps stay about as wide. Not on Easy.

After an attack he is **winded**: your turn. 24 ticks in Acts I and II, 10 in
Act III, 60 on Easy. No hit costs more than one heart; on Easy each costs half.

**Blades meet.** Swing while his blade comes down and both step back unhurt,
with a bright clang. It's the moment people remember from Shadow Link, and it
gives a brave player an answer with every hero's A, within 44 px of him. From
farther off a shot is a shot. A clash also stops the feathers.

**His ward** (2 magic points, blue motes circle for 24 ticks as they do for you)
stops shots for 1.5 s, not blades. One an act, at half his hearts; blades that
meet break it. A yellow square is always a mark, never anything else.

## He learns your habits, fairly

He never reads the buttons. He sees what a player sees, **21 ticks late**, and
remembers only the last few exchanges. An answer always comes with its normal
warning and never twice in a row. **An answer goes on:** two more attacks follow
before he rests (six in Act III, where every attack does), each with its whole
warning, one at a time.

| You keep… | He answers… | And you can use it |
|---|---|---|
| swinging as soon as he is near | dashes back, then goes on | bait him, wait, hit him winded |
| dodging to the same side (3 of the last 4) | sets feathers, stings or magic a little to that side; the dots show it | go the other way |
| standing far off and shooting | dashes in | let him come |
| standing still (1.5 s) | his magic, on you | keep moving |

On Easy he doesn't answer at all.

## How it builds up

- **Act I, one hero.** One attack, one spell. You learn his rhythm.
- **Act II, he swaps** in the middle of the fight: the next hero shows above him
  for 60 ticks, harmless. Two attacks, and he starts to answer habits.
- **Act III, all of them, and the peak.** He swaps after every second attack; his
  own sword, which throws feathers now, returns between the others: Sauran, sword,
  Corvin, sword, Picsean, sword, Vespine, sword. His Convergence comes once every
  12 s at most. **Never two warnings at once**: a new one starts only when nothing
  of the last attack is left, hanging bubbles included.

The order is fixed, so it can be learned.

## Equal hearts

**A duel between equals: five hearts each.** As he greets you your hearts go down to
five, one by one, and yours come back when it is over, won or lost. His row on
the top wall has the same five in every act. Gear does not decide: no more
hearts, and what gives a second life (Phoenix Thread, Last Light, the Crown)
sleeps in the duel and is not spent. The cuts a hero has on hits elsewhere are off
(Vespine paid half for a feather). One exception: Corvin knows their own feathers, and
in Act II they cost Corvin half a heart. A hero's own healing art still works. The
class select page says EQUAL HEARTS on the way to him.

A clean hit takes a sixth of one of his hearts (Easy a third) whatever your
attack is, two at most between two of his attacks; the heart shows each one.

| | Boss Rush | Secret duel | Easy |
|---|---|---|---|
| Your hearts | 5 | 5 | 5 |
| His hearts | 5 an act (10 hits; Easy 5) | 5 an act (30 hits) | 5 an act (15 hits) |

**Targets (coordinator, Dec 28):** average 20 to 35% wins, skilled 60 to 80%, no
hero below 1 in 10 at average, 2.5 to 4 minutes.

Measured by the balance pilot on the final version, Normal, 16 fights a hero and
tier, starts never used for tuning: **average 22 of 80 (28%), skilled 69 of 80
(86%)**, median win 4.0 minutes both. By hero, average / skilled: Wolfkin 3 / 8,
Sauran 9 / 16, Corvin 8 / 16, Picsean 0 / 13, Vespine 2 / 16. The coordinator
accepted about 90% for skilled (Dec 28). **Open:** Picsean at the average tier won
1 of 32 over the last two runs, below the 1-in-10 floor; left to Carmelo's
playtest, as agreed, with no further balance round.

## Who you face

- **As one of the five:** Solmar himself, gold and rose.
- **As Solmar:** his **dusk twin**, violet with amber eyes (picture 8). In Act I
  he carries the attack and magic you picked, so it really is your mirror.

## Where he waits

`solmar_unlocked()` decides both, nothing else does.

1. **Boss Rush, after Hexa Dragmar.** The next page says `NEXT  ? ? ?`.
   START goes in, B stops there and keeps the cleared rush.
2. **The secret duel: DOWN and B held for two seconds on the title**, as UP and
   B for the Rift Index (#1817): short chords are unsafe on a Bluetooth pad, and B
   alone starts Boss Rush. Then class select, all six
   heroes, with the gear the Rift Index gives for stage 9 (#1925).

**The hint.** Once he is unlocked a small gold spark blinks just below
`B  BOSS RUSH` on the title, with a small arrow pointing down. No text says more. Records
show an eleventh line `? ? ?` until you have beaten him.

## What winning gives

- **The twin spark**, a small mark beside Solmar's crown on class select and in
  Records: pale on Easy, gold on Normal. And the best time of the duel.
- He bows, and his arena's seal closes into one whole sun. No item, no power:
  it's an honour.
- **Saves:** a new block of its own behind Solmar's crown in SRAM bank 1 (from
  byte 28, eight bytes), with its own checksum. An old save reads
  as "not beaten yet"; older versions never look there.

**In the rush** (as built): once Hexa falls the rush is stored as cleared; the page
then says `NEXT ? ? ?` with START GO IN and B STOP HERE. B shows the results as
before. His fight uses the rush's hero and gear, equal hearts, and the rush's own
short acts; it writes nothing to the duel's twin-spark block. Win or lose, the rush's
results follow, his line set into the ladder's bottom edge: his time in gold, or FELL
in red. Records say SOLMAR TOO under CLEARED for an eleven-fight best. The act length
is a first guess, not yet measured against 60 to 90 seconds.

**Records of a rush with him.** The ten fights are stored as a cleared rush
before the duel starts, so losing to him, or switching off, takes nothing away.
Beating him makes it 11 fights, which today's rule already ranks above 10 (more
fights won first, then the time). The time of a ten-fight record never includes
him. The results page gets an eleventh line, only when he was there.

## What it takes

- One room, no scrolling (20x17), so he is never off screen. His four sprites
  replace a boss's 16 to 24: no missing bullets expected, and I'll count them.
- His own art tiles, about 48 (three views, two strides, hurt, glow), in slots I
  measure as free first. One new sprite palette.
- Code in new banks (70 and up); his state in the bosses' shared block, no new
  work RAM.
- His voice and song: an existing theme at first. A song of his own later, if
  you want one.
- The balance pilot must see his marks, or his numbers say nothing.
- Three PRs: the duel with its secret entry; the rush and its records; the
  habits with the fine tuning.

## Decided (coordinator, Dec 28)

- The secret entry is on the title, a held DOWN and B, with an arrow by the spark.
- The rush counts as cleared before he appears.
- Hits, not damage. Later the same day: equal hearts, gear does not decide.
- Two hits at most between his attacks; habits are the main lever, then pace.
- To check on the real cart: his violet twin against the violet floor.
