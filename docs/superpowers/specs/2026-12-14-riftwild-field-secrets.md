# Riftwild field secrets

Player ask (playtest, 2026-12-14): more secrets in the Rift world, "almost
one for every area", most needing items, and some opened "just walking in
the right place or right sequence".

## Where

Each region keeps its fixtures (discovery, Riftwell, Warden groves, gates,
class groves, boss landmark, vault, Hollow relic fields), its three dens and
its three cave merchants. That leaves exactly 14 ordinary fields per region;
each now hides one secret. The 14 candidate fields, in field order, take
secret index 0..13.

A secret is a 7x7 clearing at one of four anchors (top-left tile): south-east
(21, 19), south-west (2, 19), east (21, 10) or north-east (21, 1), each with
an always-open approach from the trail cross. The set-piece pass reserves the
footprint and approach, so authored stamps never land on it. Trail, edge
mouths, arches and gates are never rewritten.

## Kinds (14-card deck, shuffled per run and region)

| Kind | Tell | Opens with |
| --- | --- | --- |
| Step A | flagstone in a ring of flowers | stand still on the flagstone |
| Step B | four standing stones | stand still at their centre |
| Sequence | three flagstone pads with 1, 2 and 3 flowers above | step on the pads in count order |
| Circle | flagstone ring round a lone stone | walk one full lap, either way |
| Blast x2 | lone stone in a rubble ring | Bombs, Morningstar, Rift Bomb, or push with Titan Glove / Sauran |
| Island x2 | pond with a flagstone island | Tide Raft / Picsean |
| Chasm x2 | sinkhole ring with a flagstone island | Rift Hook / Corvin |
| Pocket x2 | flower sealed in a stone square | Boomerang or Hookshot thrown into it |
| Chime | three stones round a flower | ring the Echo Chime in the field |
| Hollow | reeds between four stumps | stand on the step-stone in the Hollow (Worldglass) |

Ten of fourteen need a tool or hero verb; four are walk secrets. Ringing the
Echo Chime in a field with any other unclaimed secret makes a glint at its
heart and shows SCOUT, so the Chime doubles as a hint tool. In the Hollow
the flower tells use pale snow or mud, since Hollow flowers become holes.

## Rewards

Never a permanent stat item. Each kind has two rewards and the run seed picks
one: coins, hearts plus a coin, MP wisps, a Surge, a Wildcard orb, a dungeon
tool (Rift Bomb, Echo Chime, Mirror Shard, Blast Seed, Rift Lens) plus a
coin, a roulette capsule, a power-up capsule, a Wild Chart with a coin to
mark the spot (a tool when the chart is already full), a Riftwell re-arm (coins when the well is unused),
and for the Hollow secret an uncommon roulette plus a tool.

## State

Zero new save bytes. Secret i's claim bit is `run_state.rift_caves` bit
18 + i (the cave merchants use bits 0..17). A new region clears rift_caves,
so every region brings fresh secrets; within a region the claim survives
backtracking and dungeon trips. The claim is set when the reward appears
(the Riftwild vault rule), and claimed Blast, Pocket and Chime secrets are
redrawn open.

## Code

`src/game/riftwild_secret.c` (bank 255). Hooks: the terrain pass stamps
after the den pass; `room.c` ticks while `riftwild_secret_armed`; the heavy
strikes, Rift Bomb burst and Echo Chime call wrappers that try the den and
cave first. Test: `scripts/test_riftwild_secrets.py`.
