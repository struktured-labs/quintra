# Reaper hunt respec (#315)

Playtest: the return-leg Reaper hunt (`ENCOUNTER_HUNT`, Reaper variant,
`bosses_beaten % 3 == 0`) folds to one stand-off spot. Stand diagonal at
range and spam. A shot-cutting (physical) stroke also deletes the mortal
scythe, the one projectile that cuts the hero to one heart.

## Changes

1. **The scythe is dodged, not parried.** `combat_cut_hostile_shot` skips
   `PROJ_AUX_MORTAL_SCYTHE`. This matches the existing exemptions in magic,
   Will MAX, Tide Vortex and the Wolfkin wave. Unchanged: Sauran's raised
   shield (a timed, cooldown-gated block) and the Chime/Mirror dungeon tools
   (rare consumable answers).
2. **Release-time 16-way aim.** `stage_reaper_release` (bank 32,
   `reaper_cast.c`) aims at the hero when the scythe leaves the blade. It no
   longer uses the eight-way direction latched 42 frames earlier. Speed is
   still 2 px/frame on the major axis, and the minor axis leans 0/1/2. The
   worst angular error is 11.5° (was 22.5°). The two side wings keep their
   ±45° spread around the new aim. The 20/8-frame tells are unchanged.
3. **Larger escort, in addition.** Hunts add Facet Rams: 1 on Easy, 2 on
   Normal. They come on top of the unchanged Hornet swarm (4/6). A Ram is
   16x16 with rear-only armour and a heavy rear shot, so a fixed stand-off
   spot has to move. Rams use their default stats. The hunt still ends when
   the Reaper falls. Weaver and Maw hunts get the Rams too, though they have
   no scythe.

No HP, damage-cap or guard numbers change.

## Tests

`scripts/test_reaper_respec.py` (in `make verify`) covers all three changes:
- An off-axis hero (40 px right, 16 px down) gets a (2,1) scythe.
- A physical stroke laid over the scythe for six frames leaves it flying.
- The escort is 6 Hornets + 2 Rams on Normal and 4 + 1 on Easy.

`test_return_miniboss` still sees the 24x24 champion across OAM rotation with
the Rams present.

## Amendment: the scythe hit on Normal is capped (#1144)

Stage-4 Normal entry runs died in the hunt room (room 79). In 20 direct fights,
the "15 to 2 HP" collapse was one 11-14 damage scythe hit. Reaper projectiles
did most of the damage. Hornets did about 15-25%, almost all of it in the
first 300 frames.

We tried cutting the escort to 3 staggered Hornets first. It made the room
deadlier (sweep deaths 4 to 8 of 30) because the Rams took up the slack, so
that change was dropped and the escort stays 6 Hornets + 2 Rams.

The call: **on Normal, one scythe hit takes at most half the hero's max HP.**
`stage_reaper_mortal_hit` (`enemy_patrol.c`) now behaves like this:
- From full HP the hero keeps half.
- Above half, the hero loses half its max HP.
- At half or less, the hero still drops to one heart, as before.
- At one heart or less, the hit is still lethal (#1089), and a revive item
  such as Phoenix Thread still answers it.
- Easy (#1988) takes the same hit as Normal above one heart, so an Easy hero
  never loses more than a Normal one. At one heart or less the scythe never
  kills on Easy: the hero keeps what it has.

`scripts/test_reaper_scythe_lethal.py` pins each of these HP outcomes.
