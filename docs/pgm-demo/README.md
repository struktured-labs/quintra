# PGM demo kit: Quintra's AI dev workflow

A kit for showing **how** Quintra is built at a Philly Game Mechanics night,
not only the game. The talk is [`talk-outline.md`](talk-outline.md). The
hardware rig and recovery saves for letting visitors play are unchanged:
see [`../2026-08-31-philly-demo-runbook.md`](../2026-08-31-philly-demo-runbook.md)
and [`../2026-12-07-stream-demo-hardware-checklist.md`](../2026-12-07-stream-demo-hardware-checklist.md).

The kit is files only. The ROM and every save state are built on the demo
machine from the current checkout, so they always match each other. Nothing
binary goes in the repo.

## Before the night (all headless; `states` is the slow step)

```bash
make                                    # rom/working/quintra.gbc
export PYTHONPATH=$PWD/scripts/quintra_sitecustomize
uv run --with pyboy==2.7.0 --with pillow python scripts/pgm_demo.py route
uv run --with pyboy==2.7.0 --with pillow --with numpy \
    python scripts/pgm_demo.py states
```

- `route` plays the scripted demo route and writes `tmp/pgm-demo/route/`:
  one PNG per beat, `contact.png` (the whole route as one strip, for a
  slide) and `route.json` (beats, seam frame counts, ROM hash).
- `states` builds the checkpoints in [`fixtures.json`](fixtures.json) with
  `scripts/make_stage_states.py` into `tmp/pgm-demo/states/`, with a
  `manifest.json` that binds each state to this ROM's hash. Today that is
  stages 1-2, Wolfkin and Picsean, Easy: entry, dungeon court, sanctuary,
  live boss, and the Riftwild after each stage (20 states).

`scripts/test_pgm_demo.py` runs the route as a contract in the PyBoy suite,
so a gameplay change that breaks the route fails CI, not the demo.

## The scripted route

| beat | what the audience sees |
|---|---|
| title | power-on to the title (the lore intro is muted for scripts) |
| riftwild-arrival | the first dungeon's exit lets out into the Riftwild, field 0 |
| south-seam | a real field exit south; `route.json` records how many frames the seam took |
| east-seam | a real exit east (the seam #755 made ~25 frames faster) |
| compass-chart | SELECT opens the Spirit Compass; the chart (#291) shows the terrain of the three fields just walked |

The route enters the Riftwild through `boot_world()`, the same debugger
fixture every Riftwild regression test starts from (a few RAM pokes that
stand in for clearing dungeon 1). Every step after that is real input.

## Live play from a checkpoint

```bash
uv run --with pyboy==2.7.0 --with pillow --with numpy \
    python scripts/play_stage_state.py --state-dir tmp/pgm-demo/states \
    --stage 1 --difficulty easy --champion wolfkin --checkpoint boss
```

This opens a PyBoy window (the one GUI step; run it on the demo laptop, not
in automation). `--check` verifies and restores a state headlessly instead.
Checkpoints: `entry`, `court`, `sanctuary`, `boss`, `riftwild`.
