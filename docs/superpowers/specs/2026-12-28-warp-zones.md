# Warp Zones (#1926)

Status: **approved to build as a draft.** The three answers under "Provisional
values" are placeholders for Carmelo, each in one named constant or table.

## The idea in short

Every run hides **two rifts that lead ahead and one that leads back**. Three
witnesses in the same dungeon each know one thing about the room. Put together
with the Compass, their hints leave one room. A rift opens only when the player
reads the map in the right place, and nobody goes through without saying yes
twice.

## Where they are

| | Dungeon | Leads to |
|---|---|---|
| First way ahead | stage 3 or 4 | 2 stages ahead, sometimes 3 |
| Second way ahead | stage 5 or 6 | 2 stages ahead, sometimes 3, never past stage 8 |
| The way back | in one of those two dungeons, usually the second | 1 stage back, or half the way, or stage 1 |

- The run's seed picks the dungeon, the room and the target, on a stream of its
  own. No existing room, drop or seed changes.
- Never in stages 1 and 2, never within three rooms of the entrance, and never in a room
  with a job (key, Warden, merchant, sanctuary, boss, puzzle, cache, witness, portal, Reaper's hunt).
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
| Edge of the map | `AT THE MAP'S EDGE` |
| Far from the start | `FAR FROM YOUR DOOR` |
| A door north | `IT OPENS NORTH` |
| A door south | `IT OPENS SOUTH` |

The seed picks the room and three kinds that leave **exactly one** room of the
whole map. A dungeon with no such room gets no rift, and the other dungeon of the
pair is tried.

**Correction.** The first version of this spec said the hints work in 78% to 100%
of dungeons, stage 2 included. That count left out rooms that puzzle chambers,
the hidden merchant, the portals and the Reaper's hunt already use. With those
out, stage 2 has almost no free room, so the first rift moved to stages 3 and 4,
and there are nine kinds of hint, not five. The Rust reference
(`tools/crates/quintra-procgen/src/warp.rs`) places them now, with the Dungeon
Law's altar rooms ruled out too. Its test, on 6,000 seeds:

| | Runs that have it |
|---|---|
| A way ahead in stage 3 or 4 | 95.3% |
| A way ahead in stage 5 or 6 | 99.5% |
| A way back | 97.7% (one in five of those in the first pair) |
| No rift at all | 5 runs of 6,000 |

Picture of one real map:
`~/projects/quintra-artifacts/lane5/1926/example.png`.

**The room itself.** One floor ornament turns slowly while its neighbours stand
still, once the room is quiet. A player without hints can find it by looking
closely; the hints say where to look.

**How it opens.** Stand on that ornament with no enemies left and open the
Compass (SELECT). On the way back to the room, the rift is there. A Riftwild
witness and the village storytellers say so in a riddle: `READ YOUR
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
- over many seeds: the hints are true and leave one room, or there is no rift;
  the way back always fails exactly one hint; no rift shares a room with a
  mini-boss, merchant, sanctuary, Colossus or any other room with a job;
- saves from before still load;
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

## Provisional values

Placeholders until Carmelo decides, each in one constant or table:

| | Value |
|---|---|
| A win after a warp | counts as a win, carries a mark, does not set the best time |
| Where the way back leads | 1 stage back 50%, half the way 30%, stage 1 20% |
| Ways ahead in a run | 2 |
| What a rift's prompt says | `A RIFT`, for both kinds (`RIFT_SAYS_WHERE` 0). 1 names the dungeon it leads to, and what the trip costs |

With 0 nothing at the rift warns that the skipped stages' Farfold relics are lost:
saying so would tell the two kinds apart.
