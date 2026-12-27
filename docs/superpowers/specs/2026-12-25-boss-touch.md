# What touching a boss costs (#1828)

Carmelo, Dec 25: the bosses' body damage "should hit way harder", on all of
them. A touch was half a hit, cut by DEF and then by the stage's share. Five
seconds held against Duskharrow cost nothing, and Rimeweaver, Bogheart and the
Sun Golem's torso had no touch at all.

## The rule

| | Normal | Easy |
|---|---|---|
| a touch of any boss's body | 2 half-hearts, one full heart | 1 |
| Briar Crown, hedge and crown (`BOSS_TOUCH_BRIAR`) | 1 | 1 |
| the Kiln King (`BOSS_TOUCH_KILN`) | 1 | 1 |
| the Sun Golem's shut body (his fists: the full price) | 1 | 1 |
| the Golem's fused slam; any strike of Hexa's | 3 | 1 |
| Rimeweaver's fangs (#1756) | 4 | 1 |
| the Kilnbacks, the Kiln King's pack | 1 | 1 |
| Harkstone's landing | 1 | 1 |

- A floor: DEF, the stage's share and the hero's share never take it lower.
  Brittle and an incoming-damage curse still add to it.
- The same in Boss Rush, where fights 6 to 9 used to add a half-heart.
- One table, per fight, in `boss_touch.c`. To raise one boss, raise its entry.

## Fair

- **Thrown clear.** 18 px away from the body, through collision. If that way is
  a wall, a hazard or a floor patch, another way (#1825). 60 ticks of safety,
  180 on Easy.
- **A hero pays for walking in, not for being walked over.** A body that glides,
  walks or crawls onto a hero throws them clear for nothing: Briar's hedge
  (unless the pad pushes the hero into it, by the longer axis) and crown (unless
  the hero's own last step took them in). Attacks
  still cost: Briar's lunge, the Kiln King's charge, the pack's drills. The
  Unnamer's jump onto the hero throws them clear too, with 30 ticks of safety
  (#1872: the 30 ticks alone only put the bill off), and for 24 ticks of his
  jump clock (it stops while he reels) he costs nothing: he lands unannounced,
  also right before a hero on the run.
- **An open body does not hurt**, on any boss, nor for 48 ticks after it shuts.
  A hero who was in close, striking, can step off. Each boss's own tick stamps
  the clock (`BOSS_LIES_OPEN`): the contact test does not run while the hero is
  safe, and missed a window that shut in the meantime. Hexa's open head is
  exempt in her own test (#1840).
  The Kilnbacks rest while the vent is open among them; on Easy it opens in the
  middle of a drill, so there only from tick 120. The Kiln King rests while his
  door is open.
- **Nobody stays inside the Kiln King.** His brick pushes out whoever overlaps
  it, also one still safe from an earlier hit: they used to stand in there and
  pay when the safety ran out (39 of 56 touches, traced).
- **Harkstone's landing costs half a heart**, whatever the pad does: the cracks
  warned of it. Free for a still hero, the best melee place was under him, and
  a hero running out from under him could pay the full heart.
- **Harkstone's opening jump** comes down on the arena's door. It moves whoever
  still stands there and costs nothing.
- **Only what is drawn.** The solid bodies block as a box, but the empty
  corners of the box never hurt. Duskharrow, The Unnamer and Briar's crown,
  drawn as sprites, hurt where the body is drawn, not in a 13 px square at its
  top-left corner; Duskharrow's scythe and torn hem do not.
- **The Kilnbacks cost half a heart**. At a heart each, the pack left the
  skilled pilot no win on stage 3. Only a drill's charge is marked, so off one
  they cost only a hero who walks into them (#1823): 114 of 125 touches traced
  were a Kilnback walking onto the hero, 91 of them with no mark. Standing by
  or walking to their place, they do not throw either (#1753).
- **The Kiln King's body costs half a heart** (#1823). His orb is not spat
  point-blank, as his fans are not: a hero under the kiln got it from 10 px.
- **Two of Rimeweaver's moves keep the stage's share**, as they did: the coils
  beside the jaws, which catch the player who stepped out of them (2), and her
  rise through the ice under the hero in Act III (3). At a full heart the rise
  alone cost 3.6 half-hearts a fight, and Corvin and Vespine never won.
- **Briar Crown costs half a heart** (the coordinator, Dec 26). At a full one
  the skilled pilot's Corvin won 3 of 32 fights and Vespine 2, against 9 and 8
  before #1828; at half, 9 and 8.
- **The Sun Golem's shut body costs half a heart** (the coordinator, Dec 27),
  not in the descent. It used to cost three half-hearts, half of his heavy hit.
  Wolfkin fights him from 32 px, and with a human reaction time the pilot lost
  more than half of Wolfkin's health to it and won 0 of 24.
- The ward, Aegis and a Doom Strike's shelter work as before.

## The pilot

`quintra_pyboy_env._solid_body` and `_sprite_body` give the pilot the solid
bodies and the ones drawn as sprites as hazards, while they hurt. Its aim taps
no longer add up to a dodge-dash into one (`dash_into_strike`), and its steps
stop short of a shut one (`off_shut_body`): 8 px for a body that moves (16 for
Wolfkin's stab, whose taps creep), but at the very edge of the solid three. Those
stay put and are struck while shut, so a hero must stand at reach of them; one
too close to aim or stab steps back (`make_room`). At the Sun Golem the heroes
with range fight from 14 px off (`golem_from_range`), so a slipped thumb is not a
heart; Wolfkin's sword has to work from the edge. It used
to lean on them: in the soak of #1838 it stood against the Golem's flank for
most of every fight, and 58% of Wolfkin's touches at Harkstone were stabs that
ended in the stone.

`scripts/audit_boss_touch.py` prints the cost of every part for every hero;
`scripts/test_boss_touch.py` holds the rule.
