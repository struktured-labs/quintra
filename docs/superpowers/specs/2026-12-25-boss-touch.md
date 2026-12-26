# What touching a boss costs (#1828)

Carmelo, Dec 25: the bosses' body damage "should hit way harder", on all of
them. A touch was half a hit, cut by DEF and then by the stage's share. Five
seconds held against Duskharrow cost nothing, and Rimeweaver, Bogheart and the
Sun Golem's torso had no touch at all.

## The rule

| | Normal | Easy |
|---|---|---|
| a touch of any boss's body | 2 half-hearts, one full heart | 1 |
| the Golem's fused slam; any strike of Hexa's | 3 | 1 |
| Rimeweaver's fangs (#1756) | 4 | 1 |
| the Kilnbacks standing by, not attacking | 1 | 1 |

- A floor: DEF, the stage's share and the hero's share never take it lower.
  Brittle and an incoming-damage curse still add to it.
- The same in Boss Rush, where fights 6 to 9 used to add a half-heart.
- One table, per fight, in `boss_touch.c`. To raise one boss, raise its entry.

## Fair

- **Thrown clear.** 18 px away from the body, through collision. If that way is
  a wall, a hazard or a floor patch, another way (#1825). 60 ticks of safety,
  180 on Easy.
- **The body came to the hero:** a glide, a walk or a lunge that ends against
  them throws them clear for nothing. The Unnamer's jump onto the hero gives
  30 ticks first.
- **The body has just shut:** the solid bodies do not hurt while they lie open,
  nor for 48 ticks after. A hero who was in close, striking, can step off.
- **Only what is drawn.** The solid bodies block as a box, but the empty
  corners of the box never hurt. Duskharrow, The Unnamer and Briar's crown,
  drawn as sprites, hurt where the body is drawn, not in a 13 px square at its
  top-left corner; Duskharrow's scythe and torn hem do not.
- The coils beside Rimeweaver's jaws keep their old brush (2, under the
  stage's share): they catch the player who stepped out of the jaws.
- The ward, Aegis and a Doom Strike's shelter work as before.

## The pilot

`quintra_pyboy_env._solid_body` gives the pilot the three solid bodies as
hazards while they hurt. It used to lean on them: in the soak of #1838 it stood
against the Golem's flank for most of every fight.

`scripts/audit_boss_touch.py` prints the cost of every part for every hero;
`scripts/test_boss_touch.py` holds the rule.
