# Warp Zones (#1926)

Status: **proposal, for the coordinator's and Carmelo's look. No code yet.**

## The idea in short

Every run hides **two rifts that lead ahead and one that leads back**. Three
witnesses in the same dungeon each know one thing about the room. Put together
with the Compass, their hints leave one room. A rift opens only when the player
reads the map in the right place, and nobody goes through without saying yes
twice.

## Where they are

| | Dungeon | Leads to |
|---|---|---|
| First way ahead | stage 2 or 3 | 2 stages ahead, sometimes 3 |
| Second way ahead | stage 5 or 6 | 2 stages ahead, sometimes 3, never past stage 8 |
| The way back | in one of those two dungeons, usually the second | 1 stage back, or half the way, or stage 1 |

- The run's seed picks the dungeon, the room and the target, on a stream of its
  own. No existing room, drop or seed changes.
- Never in stage 1, never within three rooms of the entrance, and never in a room
  with a job (key, Warden, merchant, sanctuary, boss, puzzle, cache, witness).
- The player always fights at least the last two bosses.

## Working it out

**The witnesses.** Every dungeon from stage 2 on has three peaceful creatures in
its quiet courts (four in stage 8). In a dungeon with a rift, their second page
is a hint instead of the usual advice. Each knows a different one:

| Kind of hint | Example |
|---|---|
| Doors | `IT HAS THREE DOORS` |
| Height on the map | `HIGH ON YOUR MAP` |
| Side | `TOWARD THE EAST` |
| Beside a Warden | `A WARDEN IS NEXT DOOR` |
| Beside a witness | `I HEAR IT FROM HERE` |

The seed picks the three kinds that leave exactly one room.

**This can really be worked out.** Checked on 10,500 dungeon maps, stages 2 to 8:

| | |
|---|---|
| Dungeons where some room is singled out by three of the five hints | 78% (stage 2) to 100% (stages 6 and 8) |
| The same with three fixed kinds of hint | 14% to 42% |
| Rooms still possible after two hints | 6 to 8 |

If the seed's dungeon has no such room, the other one of the pair is used. If
neither has one, the hints may leave two rooms. Picture of one real map:
`~/projects/quintra-artifacts/lane5/1926/example.png`.

**The room itself.** One floor ornament turns slowly while its neighbours stand
still, once the room is quiet. A player without hints can find it by looking
closely; the hints say where to look.

**How it opens.** Stand on that ornament with no enemies left and open the
Compass (SELECT). On the way back to the room, the rift is there. A Riftwild
witness after stage 1 and the village storytellers say so in a riddle: `READ YOUR
MAP WHERE THE FLOOR IS WRONG`.

## Telling the way back apart

The way back looks the same and opens the same way. It is a trap for whoever stops
listening too early:

1. **The hints do not fit it.** Its room fits exactly two of the three. A player
   who heard only two can land there; one who heard all three cannot.
2. **It turns the other way.** Which turn is the bad one changes from run to run.
   One person says which: the Riftwild witness for the first dungeon, the
   village storyteller for the second. `THIS TIME, WITH THE CLOCK IS HOME`.
3. **The Road Echo** will not go near it, if he is with you.

The turn is a shape, not a colour, so it can be read by colour-blind players.

## What happens to the hero

**Ahead.** The hero gets what the skipped stages would have given, by the rules of
the Rift Index (#1925):

- for each skipped boss: its relic, ATK, hearts and coins, as the Index gives;
- the Waygear of the skipped Wardens: exactly those, never one twice;
- tools, relics and charges rolled for the skipped stages only, never one the
  hero owns. With a full Pack, coins instead.

A short page lists it, as at an Index start.

**Back.** The hero keeps everything and gets nothing. Bosses beaten before are
fought again for hearts and coins, but give no second relic, so going back is not
a way to farm.

**Both.** Each rift works once and then closes. The run is saved on arrival.

## No dead ends

Arriving is the same step as an Index start: the target dungeon begins fresh at
its entrance, its own key and Wardens in place. The build has to prove:

- the target dungeon can be finished from the entrance, for every hero, from
  every dungeon a rift can be in, ahead and back;
- the Riftwild after it works: gate, Warden and Waygear, also when a region was
  skipped, or is walked a second time;
- a village on the way is not needed; its market is only missed;
- Continue works in the room, in front of the rift, and just after it;
- a stage's relic, hidden heart and key are never given twice, and never lost
  for good unless the run skipped that stage;
- old saves load: the three "used" marks fit in spare bits of the save.

Skipping a stage does cost its Farfold relic, so the crown for all nine is out of
reach on that run. The page says so before the second yes.

## Nobody goes in by accident

- Two separate acts: opening the Compass on the ornament, then the two-press
  prompt that stage gates already use. Walking over it does nothing.
- **Pilots:** I found no place where the pilots press SELECT in play. A test will
  hold them to it, and tests get one switch that turns rifts off.
- **Attract demos:** no rift, no ornament and no hints while a demo runs.
- **Boss Rush** has no dungeons, so nothing there changes.
- **Runs started from the Rift Index** can have them, from later dungeons only.

## Checks before it ships

- the same rifts for the same seed in the game and in the Rust reference, over
  thousands of seeds;
- hints always true, and the way back never fits all three;
- how much of the time a pilot that reads the hints finds it, and how much
  shorter such a run is;
- frame time in the rift room, and pictures from a real Game Boy Color mode.

## Order of work

1. Placement and hints as a plan in the reference and the game, with tests; not
   visible yet.
2. The ornament, the opening and the way ahead, with the gear.
3. The witnesses' words.
4. The way back.

Each is its own PR, and the feature stays switched off until the last one.

## Questions for Carmelo

1. **Should a win with a warp count for best time?** I suggest it counts as a win
   and gets a mark, like the Road Echo in Boss Rush, but does not set the best
   time.
2. **How cruel should the way back be?** I suggest: one stage back in half of all
   runs, half the way in three of ten, stage 1 in one of five.
3. **How many ways ahead?** I suggest two a run. One would make them rarer and
   the hints matter more.
