# Fixed-room A/B harness for the mGBA pilot

`scripts/room_harness.py` judges a change to the balance pilot
(`scripts/quintra_balance_bot.lua`) on identical fights. Use it before you
judge a pilot change on the whole-run Endurance matrix (#203).

## Why

The weekly matrix plays 15 whole runs from boot. A pilot change alters the
inputs in the first room, and from then on every room is a different fight,
so the matrix compares trajectories, not policies. On 2026-12-11 three
unrelated pilot changes all scored exactly 68 rooms seen against main's 95.
Main's total also leaned on one 28-room Sauran run.

The harness fixes that. Every room is replayed from the same native mGBA
save state, with the same ROM and the same seed, once per pilot. The only
difference between a pair of replays is the pilot.

## Use

```bash
make                                   # the ROM the states will belong to
# 1. One state per room the pilot enters: the 15 weekly trials, at most
#    12 rooms each.
scripts/room_harness.py capture --out ~/projects/quintra-artifacts/room-harness/<sha>/states

# 2. Replay every room under pilot A and pilot B, and compare.
#    A defaults to the working pilot. B = the same pilot with a flag:
scripts/room_harness.py compare --states .../states --out .../my-change \
    --b-env QUINTRA_BOT_MY_FLAG=1
#    or B = another commit's pilot:
scripts/room_harness.py compare --states .../states --out .../my-branch \
    --b-ref my-branch
```

Wrap heavy runs as the lane rules ask:
`systemd-run --user --scope -p MemoryMax=8G uv run python scripts/room_harness.py ...`.
`--jobs` (default 4) caps parallel mGBA processes.

### Options

**`capture`**

| Option | Default | Meaning |
|---|---|---|
| `--runs` | `1 2 3` | Which run ids to play (the weekly seeds). |
| `--classes` | `0 1 2 3 4` | Which champions to play. |
| `--frames` | 30000 | Frames per capture trial. |
| `--max-rooms` | 12 | Room states saved per trial. |

**`compare`**

| Option | Default | Meaning |
|---|---|---|
| `--frames` | 5400 (90 s) | Per-room frame budget. |
| `--classes` | all | Replay only these champions. |
| `--limit N` | none | Replay only the first N states (smoke test). |
| `--{a,b}-ref` | none | Take that side's pilot from a git ref. |
| `--{a,b}-bot` | none | Take that side's pilot from a file path. |
| `--{a,b}-env KEY=VALUE` | none | Extra environment for that side; repeatable. |

`compare` refuses a ROM whose sha256 differs from the one recorded at capture:
a state only replays on the ROM it was captured on. Recapture after any
cartridge change.

## How it works

Two switches in the pilot, both off by default:

- `QUINTRA_BOT_ROOM_STATES=1`, with `QUINTRA_BOT_STATE_DIR` and
  `QUINTRA_BOT_STATE_REPORT`, saves `room-r<run>-c<class>-f<frame>.ss0` at the
  first save-safe frame of each new room. It uses the same safety checks as
  the five-minute training states: a live room, HP above 0, and no
  half-streamed tiles.
- `QUINTRA_BOT_STOP_ON_EXIT=1` ends a resumed trial when the room key
  (room, world mode, world screen) changes. A replay therefore measures one
  fight.

Each replay goes through `run_balance_bot.sh` with `QUINTRA_MGBA_STATE` and
`QUINTRA_BALANCE_RESUME_STATE=1`. Its outcome comes from the observation trace,
up to the first room change, together with the trial's CSV row for the final
frame:

| Outcome | Meaning |
|---|---|
| `exit` | Left the starting room alive. |
| `death` | HP reached 0 in the room. |
| `timeout` | Neither happened within `--frames`. |

The harness also records hits taken (HP drops), HP lost and frames used.

Each room is then a pair. B beats A when its outcome ranks higher
(exit > timeout > death). On equal outcomes it compares HP lost, then
frames. The harness prints totals per side and the paired tally, and writes
`results.json` and `rooms.csv`.

A pilot from an older ref that lacks `STOP_ON_EXIT` simply plays on, and it is
scored the same way, up to its first room change.

## Determinism check

Replaying the same room twice gives byte-identical traces. As a full control,
two different pilot scripts with the same behaviour were compared over all
65 rooms of the 77a024c7 capture: the working pilot (which stops on exit) and
the lane-aware commit with its flag off (which plays on). Both sides gave
49 exits, 15 deaths, 1 timeout and 170 hits, with every room tied.

`scripts/test_room_harness.py` (in `make verify` and CI) pins the scoring
without an emulator.

## Limits

- Stage 1 only, in practice: the pilot rarely clears stage 1, so captures
  hold stage-1 rooms. Capture from later save states (`make_stage_states.py`)
  to cover later stages.
- Rooms come from main's pilot, so they are the rooms main reaches. A change
  that routes differently is still judged on main's rooms.
- One fight is not a run. Use the harness to choose between pilot changes,
  then confirm the winner on the Endurance matrix, which must stay at 0 stalls.
