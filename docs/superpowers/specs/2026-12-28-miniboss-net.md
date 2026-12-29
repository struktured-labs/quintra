# Mini-bosses that cannot be cheesed (#1928)

A mini-boss could be shot dead from behind a wall: it walked straight at the
hero, met the wall, and slid along it and back for the rest of the fight. In a
probe of stages 1 to 7 (four worlds, ten spots a room, a hero who stands still in
view) 121 of 560 mini-bosses were stuck.

All of it is `src/game/miniboss_net.c`; the numbers are in `miniboss_net.h`.

## The walk

A mini-boss that is blocked follows the wall with one hand on it, and leaves it
once it is nearer the hero than where it met it and the way it wanted is open.
If the hero moves 12 px it starts afresh. Now 8 of the 560 are, and none of the 160 of stages 8 and 9.

## The warp

What the walk cannot solve, the warp does.

| | |
|---|---|
| when | it wants to move, has come no nearer the hero for 45 ticks (Easy 60), or has gone along walls for about twice that, and was hurt in the last 90 |
| never | in a close fight (36 px; 24 px for the Featherbarb and the Bubble Bolt, which shoot), while it winds up or attacks, or within 5 seconds of the last one |
| where | a flank of the hero or behind them, 44 to 62 px off: floor under all of it, no pit or magma, off the room's edge (so no doorway), in view, and a straight way to the hero that a 14x14 body fits every 8 px along (only the midpoint was checked before #1986's contract red: a warp across a Riftwild wall left a Warden in a pocket the hero could not reach) |
| cue | 36 ticks: it blinks, a ring stands on the spot, and the portal sounds. 21 ticks to see it, and a step |
| hits | a hit during the cue counts at once, also the one that starts the enraged phase |
| landing | no attack for 40 ticks. If the hero stands on the mark it stays put, and may try again 1 second later |

## The lob

A hero who keeps within 14 px of one spot out of the mini-boss's reach gets a
ring on that spot: after 4 seconds of standing, or 1.6 seconds of standing and
firing. 48 ticks later a ball that came over every wall
lands there, for an ordinary hit: wards, armour and mercy frames all count. The
ring never moves, so walking off it is always enough. Stay, and the next one
comes sooner. Easy: 6 seconds (2.4 firing), and 72 ticks of ring.

Not while the hero is held (Stop), and the clock stands still in the Pack.
Fighting up close never starts it, which is how Wolfkin fights.

## Shot dead where it stood (#1974)

On the carts of #1928 a strong ranged hero still killed a mini-boss from one
spot before either net acted. A probe of 3600 fights (nine stages, four worlds,
five heroes, both Warden rooms, up to ten spots, run-matched ATK) found the net
acting in 7 to 12 percent of them, and Corvin killing unhurt in 64 percent. The
body was not held by a wall: each hit pushed it back as far as it walks in 9 to
15 ticks, so it always "got somewhere" by the 10 px box and the clock never ran.
Three changes:

- **Progress means nearer.** The clock starts over only when the body is at least
  6 px (by half the Manhattan distance) nearer the hero than where it last was,
  or in a close fight. A push back is no progress. Along a wall, moving past the
  12 px box still earns half the clock back.
- **Time is counted as it passes.** Hit-stop and ice give a mini-boss fewer
  updates than frames (0.84 a frame for Corvin at stage 5). The clocks count the
  elapsed entity ticks, up to two an update, so firing does not slow the answer.
- **Firing counts faster.** Each tick on the camp spot counts 5 while the hero's
  weapon is cooling down, 2 otherwise: 1.6 seconds against 4.

The first fight's 3-second grace is gone, the rest between warps is 5 seconds
(was 12), and the warp comes after 45 ticks without progress (was 150).

The Sun Golem's bear stopped at a pillar between it and the hero, where it could
be shot for its whole life. It now steps round the pillar by its nearer end
(`golem_bears.c`, `walk()`). The Kiln King, Rimeweaver's claws and The Unnamer
were probed from fixed spots for 90 seconds each: every spot that could damage
them cost the hero 10 or more health a minute, so they need no net.

Results are in the PR for #1974.

## Art

Four OBJ tiles of its own, 108 to 111 in bank 1, loaded at the start of each cue,
in OBJ palette 5 (the coins': amber, brown, pale yellow, the same in every
room). The warp's marks are pale yellow, the lob's amber, both with a dark edge:
on pale ice the edge carries them, elsewhere the fill. The ball is a full 8x8 with
a shadow under it on the ground. Both rings stand from the cue's first tick.

## Tests

`scripts/test_miniboss_net.py`: all nine stages, live cart. The walk reaches a
hero who stands still; the warp and the lob each happen when they should, land
where they should, and leave alone a hero who is close, moving or held. A
Corvin who stands and fires at a body kept at full health gets a ring within
`CAMP_T / 5` ticks (twice that for hit-stop), again while they stay, and their
hits never hold it off past the warp's rest. `scripts/test_golem_bears.py` walks
the bear at a hero beyond each pillar.
