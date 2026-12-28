# Bogheart's roots (#1905)

Status: proposal, nothing built. Picture (a mock-up drawn over a real
screenshot): `evidence/fixes/bogheart-roots-1905-mockup.png`.

## The problem, measured

A hero can stand under the valve and tap the attack.

- **Pinned, HP refilled, 30 s an act** (105 spots: 5 heroes, 5 directions,
  several distances): 53 spots lose nothing in Act I, 5 in Act II, 15 in
  Act III, none in Act IV. The safest is 40 to 52 px straight below the valve.
- **Real HP, never dodging, never moving:** 1 win in 160 fights with the
  curtain on every beat (#1894), 0 in 160 on beta199.
- **Real HP, dodging, then walking back to the spot:** being measured, 8 fights
  for each hero, tier and spot. This is the camper the roots are for, and the
  number they are judged by.

What hits a camper is mostly bullets. Nothing on the floor aims at where the
hero stands.

## The attack

Every fourth beat, in every act, in place of that beat's bullet curtain.

| Stage | Ticks | On the floor | Sound |
|---|---|---|---|
| 1. Crack | 40 | Three cracks run out from the heart's foot: one through the hero's column as it was when the cast began, one each side. They fork and reach the walls. Harmless. | `sfx_floor_wind_big` over stages 1 and 2 |
| 2. Sap | 32 | Sap fills the cracks from the heart outward and pulses. Harmless. | the wind-up quickens |
| 3. Roots | 24 | Roots burst up along the whole network. 1 HP, once a cast. | `sfx_floor_strike_big` |
| 4. Wither | 16 | The roots go limp. Harmless, then floor again. | |

- **It aims once.** The path is fixed on the first tick, so moving always works
  and standing never does. It does not track.
- **It covers the arena.** The hero may camp above, beside or below the body:
  the cracks leave from the side the hero is on.
- **Easy:** the warning is half as long again (108 ticks), and it comes every
  eighth beat.
- The sounds are the shared pair from #1917, so this waits for that PR.

## Always a way out

- The warning is 72 ticks. An average player reacts in 21; stepping clear of a
  root is about 12 px, 15 ticks for the slowest hero (0.8 px a tick). That
  leaves 36 to spare.
- Every gap between two roots is at least 32 px wide on the hero's rows.
- Before a cast starts, the game checks that a gap can be walked to from where
  the hero stands, also from a wall and from beside the body. If not, it drops
  one side root, then the other. Lane 2 learned this one on the Golem.
- No cast during a Doom Strike, a gasp, the act change or the flood's warning.

## Limits

- **Floor tiles only, no sprites:** the 40-sprite limit is already busy with
  bullets.
- **Colours are the main risk.** The mock-up uses three colour sets (ember
  crack, pink sap, green root). If the fight has fewer to spare, sap and root
  share one, recoloured in VBlank at the strike.
- **New tiles** (crack, sap, root) need slots that no other part of the fight
  uses; to be found first.
- **Code** goes in a new file in the empty upper half of the cartridge
  (bank 64 up). Bank 0 is not touched.

## Done when

1. The dodging camper, average tier, wins at most 1 fight in 10, and none of the
   105 pinned spots is free in any act.
2. The honest average player still wins about 1 in 3, with 3 to 8 minute
   fights, and every hero can win at skilled. Fresh seeds, a table by hero.
   If it gets too hard: a longer warning first, then fewer casts.
3. Easy is no harder than before.
4. A test, seen to fail without the change: a hero who stands still is hit, one
   who steps into the gap is not, from open floor, a wall and beside the body.

It makes the fight harder, so its PR stays a draft until Carmelo or the user
agrees.
