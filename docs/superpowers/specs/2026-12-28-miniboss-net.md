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
| when | it wants to move, has got nowhere (10 px) for 150 ticks, or has gone along walls for about 300, and was hurt in the last 90 |
| never | in a close fight (36 px), while it winds up or attacks, in a fight's first 3 seconds, or within 12 seconds of the last one |
| where | a flank of the hero or behind them, 44 to 62 px off: floor under all of it, no pit or magma, off the room's edge (so no doorway), in view, nothing between it and the hero |
| cue | 36 ticks: it blinks, a ring stands on the spot, and the portal sounds. 21 ticks to see it, and a step |
| hits | a hit during the cue counts at once, also the one that starts the enraged phase |
| landing | no attack for 40 ticks. If the hero stands on the mark it stays put, and may try again 1 second later |

## The lob

A hero who keeps within 14 px of one spot for 4 seconds, out of the mini-boss's
reach, gets a ring on that spot. 48 ticks later a ball that came over every wall
lands there, for an ordinary hit: wards, armour and mercy frames all count. The
ring never moves, so walking off it is always enough. Stay, and the next one
comes sooner. Easy: 6 seconds, and 72 ticks of ring.

Not while the hero is held (Stop), and the clock stands still in the Pack.
Fighting up close never starts it, which is how Wolfkin fights.

## Art

Four OBJ tiles of its own, 108 to 111 in bank 1, loaded at the start of each cue,
in OBJ palette 5 (the coins': amber, brown, pale yellow, the same in every
room). The warp's marks are pale yellow, the lob's amber, both with a dark edge:
on pale ice the edge carries them, elsewhere the fill. The ball is a full 8x8 with
a shadow under it on the ground. Both rings stand from the cue's first tick.

## Tests

`scripts/test_miniboss_net.py`: all nine stages, live cart. The walk reaches a
hero who stands still; the warp and the lob each happen when they should, land
where they should, and leave alone a hero who is close, moving or held.
