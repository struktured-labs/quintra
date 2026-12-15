# Per-level terrain art: before and after, in the emulator

Headless PyBoy captures of a generated room in each of the nine dungeons. Each room is entered the real way, through `test_stage_archetypes.generated_room`. On the left is the ROM built from main at 420803a; on the right is #1110 with main merged in.

- `ingame-before-after.png` uses seed 0xCAFE1234.
- `ingame-before-after-seed2.png` uses seed 0x13371337.

The tiles that change per stage are the floor (and its crack and pebble variants), the wall, the bomb wall, the door, the pot and the pushable block. Everything else is the same in both columns: room layouts, collision, switches, spikes and HUD.

`scripts/test_stage_looks.py` checks the same thing byte for byte: each room's VRAM holds its stage's tiles from `src/render/tiles_stage_look_gen.c`.
