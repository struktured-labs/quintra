# Duskharrow overhaul: the Harvest (Boss 6/9, #1582)

Status: **design**. Parent #1444 (boss depth), boss bar v2 #1576. Builds on
the shared Doom Strike and arena tile systems (`boss_doom.c`,
`boss_floor.c`, #1577 / PR #1589).

## What stays (the owner's bar)

Duskharrow is the fight the owner named as the best one ("his animation is
solid and his gimmick is decent"). The overhaul keeps all of this:

- **The 32x40 OBJ body and its six poses:** rest, raise, link, cast, fold
  and wisp. The fold and wisp poses tell each teleport, and the arrival
  plays them in reverse (`reaper_anim.c`).
- **The hunt.** An 84-tick teleport countdown, a tick on the last 14, then
  it re-enters at a new flank. Its three-shot bursts, and the mortal-cast
  fan.
- **The Soul Link.** Raise (warning, 32 ticks), then link (96 ticks; the
  boss's shots that hit the hero also hit the boss; the hero's shots
  reflect onto the hero), then exposed. The HUD shows LINK, and a dotted
  tether runs between the reaper and the hero.
- **The Death Sweep:** the marked horizontal row.

The body stays a sprite. Large BG bodies are the norm, but this one is the
reference for animation, and its poses are the reason. The new BG work is
the room itself (darkness, lanterns, shadow pools) and the wreck.

## Acts

The fight moves from the old three phases (full, half, quarter) to four
acts at 75 / 50 / 25%, like the other overhauled Colossi. Each act change
gives the usual stagger, which is also a breather.

| Act | HP | New in this act | Mood |
|---|---|---|---|
| I, The Hunt | 100-75% | Today's opening: teleports, bursts, the mortal cast | Shadow Keep as it is |
| II, The Link | 75-50% | The Soul Link cycle starts; two Soul Wisps; **one Harvest** | the tether |
| III, The Shadows | 50-25% | Shadow pools under the hero's trail; the Death Sweep; one Harvest | the floor turns on you |
| IV, Nightfall | 25-0% | The room dims for good (lanterns stay lit); quicker teleports; wisps return; **two Harvests** | the stunner |

The link moves from "below half" to Act II, so it now covers half the
fight instead of a quarter. Act II is where the player learns it.

## Doom Strike: The Harvest

Shared Doom Strike rules apply (#1577): one heart left, or death on one
heart; Easy never kills; a dodge-dash avoids it; a ward turns it into an
ordinary 2.

1. **Omen, 180 ticks (Easy 252).** The reaper folds out and arrives at the
   north centre, scythe raised (the raise pose; the cast pose for the last
   16 ticks). The room goes dark: the floor takes the doom's amber, and the
   walls and doors fade to near black. A **lantern path** stays lit. It is
   three safe rectangles in the doom's calm blue, with lantern posts (BG
   tiles) at their ends.
2. **Strike.** The scythe sweeps the room: a crescent of scythe FX crosses
   from west to east under a white flash. Anyone off the path is reaped.
3. **Recover, 60 ticks.** The reaper hangs open, the scythe buried in the
   floor (the cast pose, hem still). Every hit lands at double damage.

**The lantern path.** One of three fixed layouts. The layout is chosen as
the one whose nearest safe cell is farthest from the reaper's arrival point
but within 120 px of the hero. Every floor cell of the arena is at most
120 px of walking from a safe cell in every layout, so the slowest hero
makes it with time to spare (asserted by test). The cells keep clear of the
reaper's arrival box.

**Answer two: the Soul Link reversal.** During the omen the link is on
(the HUD shows LINK, the tether is drawn). The reaper lets fall three
**soul motes**, slow shots each aimed once at the hero's position when it
leaves (they do not home). A mote that touches the hero costs 1 HP and,
through the link, hits the reaper too. When a second mote lands, the
harvest is shared back:

- the omen is cancelled (no strike);
- the reaper takes a tenth of its health;
- the reaper staggers into the recover window.

This is the skill route for a hero with HP to spare: pay one heart to cancel
a strike that would cost all but one, and earn a punish window. A hero who
ignores the motes and stands on the path is never touched. The motes and the
reflect are the only damage during the omen, and the player chooses both.
The rule "no other damage source live during the omen" is kept in spirit,
because nothing reaches a hero who does not go to it. Shooting the reaper
during the omen still reflects, as in any link.

**Frequency.** Act II once, Act III once, Act IV twice. The first comes
the third teleport into the act. It is never within 20 s of the last.

## Arena tile attack: Shadow Pools (`BF_VOID`)

From Act III the floor turns on the hero:

- Every 20 ticks the hero's feet cell is recorded in a ring of 4.
- Every 150 ticks (Act IV: 100), a 2x2 shadow pool opens on the oldest
  recorded cell, the hero's position about 60-80 ticks ago.
- The pool warns for 40 ticks (cracked tiles; Easy 60), lives 120, then the
  floor comes back.
- A fall costs 2 HP (Easy 1) and climbs out, the shared `BF_VOID` rule.
  It is never an instant death.

At most two pools are open at once, so `boss_floor` keeps two slots free.
Pools never open under the lantern path or within 24 px of the hero now.
They are cleared at a Harvest omen and at every act change. The effect is
that standing still is punished, and running in circles is too.

## Minions: Soul Wisps

- **Two Soul Wisps** rise out of the reaper when Acts II and IV begin.
  There are never more than two adds, and none during an omen; the omen
  takes them.
- A wisp orbits the reaper on a 28 px tether. A dotted tether line is drawn
  every 8 ticks. It does not shoot.
- While it lives, it **heals the reaper 1 HP a second**, with a green
  flicker on the reaper at each heal.
- A wisp has 6 HP (Easy 4), and its touch does 1.
- When one is shot, the tether snaps: a burst of motes and a sound.

They are the brute-force player's tax. Kill them first, or out-damage the
heal. During a link, the hero's shots reflect, so the wisps are the one safe
target in a link window. That makes the link window active, not a wait.

## AOE

The Death Sweep (Acts III and IV, the shared signature) and the Harvest.
The mortal-cast fan widens from Act III, as it does today by stage tier.

## Ways to win

1. **The punish route.** Read the fold tell and hit the arrival; shoot in
   the exposed window after each link and in the Harvest's recovery (double
   damage); kill the wisps.
2. **The link route.** Take the reaper's own shots during the link (each
   one shares back), and cancel the Harvest with the motes. You pay in
   hearts and are paid in its health and stagger windows.
3. **The skill route.** Dodge-dash through the strike instead of walking to
   the lantern path; i-frames avoid it, and you stay in position to punish
   the recovery.

## Telegraphs

| Attack | Telegraph |
|---|---|
| Teleport | fold, then wisp pose; a tick on the last 14 ticks |
| Burst / mortal cast | cast pose for 8 ticks |
| Soul Link | raise pose, HUD "LINK" warning, tether dots for 32 ticks |
| Death Sweep | the marked row walks across, then a tick (shared signature) |
| Harvest | 180-tick omen: darkness, amber floor, lit lanterns, three skull pips, ticks quickening |
| Shadow pool | cracked tiles, 40 ticks |
| Soul Wisps | rise in an aura; the tether is always drawn |

## The stunner: Nightfall

Act IV opens with the reaper rising, and the room's palette steps down to
night over 48 ticks. The walls go to near black and the floor to a deep
indigo. The lantern posts light one by one, with a tick on each, and stay
lit for the rest of the fight. Every Harvest after that darkens what
remains. The fight ends in a dark room lit by lanterns and the reaper's own
pale hood.

## The wreck

The reaper is an OBJ body, so it has no box to swap. On the kill:

- the hood falls through the fold and wisp poses (12 ticks);
- then a **BG wreck** is stamped at its last spot, snapped to tiles and
  kept inside the arena: the empty robe crumpled on the floor, and the
  scythe standing in it, blade down. That is 4x3 tiles, and its tile shapes
  are new, not a palette swap.
- The wreck uses the VRAM the live body used (bank-1 tiles 40..59, free
  once the body is gone).
- It is walkable scenery. It is never written to `room_tilemap`.
- It repaints after the Pack screen and on resume.
- The darkness lifts at the kill, and the lanterns go out one by one.

## Art (sprite-eval pipeline, gpt-image-2.6-sunburst, under $6, $0 Gemini)

1. The wreck: the empty robe and the planted scythe, 32x24, on the reaper's
   stage palette (body, outline, highlight).
2. The lantern post: 16x16 (four BG tiles; 8x16 was too small for the
   judges' grid check), lit, on a calm palette slot.
3. The Soul Wisp: not drawn new. The existing Wisp tile (`ENEMY_WISP`) on
   OBJ palette 2 reads well enough, and it kept the art spend down.

Spend: about $3.32 of the $6 cap. Winners: wreck `runs/wreck4` candidate F,
lantern `runs/lantern16` candidate C, kept in
`~/projects/quintra-artifacts/boss-lane/art/dusk/winners/`. The grids live
in `assets/dusk/*.txt`; `scripts/gen_dusk_tiles.py` writes
`src/game/dusk_tiles_gen.h` (`--check` in CI).

Each piece goes through a multi-candidate judge loop, cute over accurate.

## Numbers to tune (playtest)

| Knob | First value |
|---|---|
| Act HP thresholds | 75 / 50 / 25% (`FOUR_ACTS`) |
| Harvest omen | 180 ticks; Easy x1.4 |
| Harvest recover | 60 ticks, double damage |
| Mote cancel | 2 mote hits, then a tenth of the reaper's HP |
| Wisp heal | 1 HP / 60 ticks each |
| Wisp HP | 6 (Easy 4) |
| Pool cadence | 150 / 100 ticks; warn 40; live 120 |
| Phase HP (the length knob, Normal only) | 0 to start |

Targets: average tier 0-10% first-try wins and a median win of 3-8 min;
no unavoidable damage. If the fight is too short, add phase HP; never more
damage to the hero.

> Since #1766 the hunt's shots come from the bullet kit
> (`2026-12-25-bullet-kit.md`): a stream and a petal burst by turns.

### What the playtest set (balance_arena, stage 6, 4 seeds a hero)

| Knob | Value | Why |
|---|---|---|
| Normal HP | 255 (`DK_HP`, the u8 cap; was 102) | the old fight ended in 0.5 min |
| Phase HP | 80 an act (`DK_PHASE_HP`) | 40 left the median under 3 min |
| Stalk ring | 40 px (`DK_STALK`) | the hunt stops closing inside it |
| Volley pause | +150 ticks (`DK_VOLLEY_SLACK`) | see below |
| Hunt bolts | speed 2, `BOSS_SHOT_BOLT` (were speed 3, `RETURN`) | see below |

A PyBoy hook on `fight_body_share` (the shot's or body's slot) and on
`boss_link_reflect` found where an average hero's HP went. Each step below
fixed the largest source, then the fight was measured again:

1. The Soul Link's reflection took 36 HP over six runs: the pilot fired into
   the link. A player sees the link on the HUD, so the pilot now holds fire
   on the linked reaper and targets the wisps (`link_guard`, `pick_target`).
2. The hunt's aimed burst took most of what was left. The boomerangs came
   back past the ranged kits, who stood beyond the turn. The burst now fires
   straight bolts at speed 2, and its pause is 150 ticks longer.
3. The body took 7 HP: the pilot measured its spacing from the robe's
   top-left corner. It now measures from the robe's centre.

| | Average | Skilled | Median win (average) |
|---|---|---|---|
| Before (102 HP) | 6/20 = 30% | 10/20 = 50% | 0.5 min |
| Round 1 (255 HP, phase 40) | 0/20 | 0/20 | none |
| Round 3 (all of the above) | 2/20 = 10% | 4/20 = 20% | 4.0 min |
| Easy | 20/20 | | 0.8 min |

Wins split by class: only Sauran wins, in both tiers. The other four die at
1–3 min, still to Act II's bolts. That is the follow-up (#1582).

## Tests

- `test_duskharrow.py`:
  - four acts at their thresholds;
  - the link from Act II;
  - the Harvest: omen length, the darkness, safe cells reachable from every
    floor cell in time for the slowest hero, struck off the path, spared on
    it, Easy never kills;
  - the mote cancel: two hits, no strike, a tenth of HP, the stagger;
  - wisps: two at most, heal and stop healing when shot, none in the omen;
  - shadow pools: on the trail, not on the path, at most two, the floor
    restored exactly;
  - the wreck: the tiles are new shapes, it repaints after the Pack screen,
    and no darkness or lantern is left after the kill.
- Re-pin the existing Duskharrow tests:
  - `test_colossus_signatures` (Death Sweep, now Acts III-IV);
  - the reaper pose and link tests;
  - `test_oam_*` (two more OBJs from the wisps).
