#!/usr/bin/env python3
"""ROM contract (#1529): Hexa Dragmar's sanctum plays Hexa's own theme.

The sanctum borrowed the Crystal Colossus theme (play_boss_music picks
MUSIC_BOSS_BASE + bosses_beaten % 9, and bosses_beaten is 9 there). Now:

  * the qualified sanctum plays MUSIC_HEXA (25) in the take's own key
    (B Aeolian, the sequencer's scale mask), opted in to the boss layers;
  * at two hearts the frantic layer comes in, and a heal takes it out,
    on the same unbroken track (#1283);
  * opening and closing the Pack mid-fight keeps the theme;
  * an unqualified victory's post-win descent goes to the Riftwild score,
    never Hexa's (the sanctum bit is what selects it).

CONTINUE from the sanctum checkpoint is pinned in test_hexa_checkpoint.py.

  uv run --with pyboy --with pillow python scripts/test_hexa_music.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import test_hexa_dragmar as th  # noqa: E402

MUSIC = th.addr("_music_track_id")
LAYERS = th.addr("_music_layers")
SCALE = th.addr("_music_scale")
PL = th.PL
MUSIC_HEXA, MUSIC_RIFTWILD = 25, 22
HEXA_SCALE = 0x0AD6           # B Aeolian: B C# D E F# G A
FRANTIC_OK, FRANTIC = 0x02, 0x80
FRANTIC_HP = 4                # MUSIC_FRANTIC_HP, half hearts
SCREEN_ROOM, SCREEN_INVENTORY = 5, 9


def track(pb):
    return pb.memory[MUSIC]


def hold(pb, hp, frames, until):
    """Hold the hero at hp (i-frames on, so Hexa cannot end the take) and
    tick until until(pb) or frames run out; the track must stay Hexa's."""
    for _ in range(frames):
        pb.memory[PL + 2] = hp
        pb.memory[PL + 15] = 2
        pb.tick()
        assert track(pb) == MUSIC_HEXA, f"the sanctum left Hexa's theme for {track(pb)}"
        if until(pb):
            return True
    return False


def sanctum_theme(pb):
    scale = pb.memory[SCALE] | pb.memory[SCALE + 1] << 8
    assert track(pb) == MUSIC_HEXA, (
        f"Hexa's sanctum plays track {track(pb)}, not its own theme ({MUSIC_HEXA})")
    assert scale == HEXA_SCALE, f"sanctum scale 0x{scale:04X}, not B Aeolian"
    assert pb.memory[LAYERS] & FRANTIC_OK, "Hexa's theme is not opted in to the frantic layer"


def frantic(pb):
    full = pb.memory[PL + 1] or 8
    # The layer is re-read every half bar (8 rows of 5 frames).
    assert hold(pb, FRANTIC_HP, 240, lambda p: p.memory[LAYERS] & FRANTIC), \
        "two hearts never turned Hexa's theme frantic"
    assert hold(pb, full, 240, lambda p: not p.memory[LAYERS] & FRANTIC), \
        "a heal never took the frantic layer out"


def pack(pb):
    th.press(pb, "start")
    opened = hold(pb, pb.memory[PL + 1] or 8, 90,
                  lambda p: p.memory[th.SCREEN] == SCREEN_INVENTORY)
    assert opened, f"START did not open the Pack in the sanctum ({pb.memory[th.SCREEN]})"
    # The Pack ignores input while it opens; press B until it closes.
    back = False
    for _ in range(8):
        th.press(pb, "b")
        back = hold(pb, pb.memory[PL + 1] or 8, 30,
                    lambda p: p.memory[th.SCREEN] == SCREEN_ROOM)
        if back:
            break
        assert pb.memory[th.SCREEN] == SCREEN_INVENTORY, \
            f"B left the Pack for screen {pb.memory[th.SCREEN]}"
    assert back, "B did not close the Pack"
    sanctum_theme(pb)


def descent():
    pb = th.boot_room()
    try:
        th.offer_victory(pb)            # nine Colossi, not qualified for Hexa
        th.skip_to_results(pb)
        th.press(pb, "a")
        for _ in range(240):
            pb.tick()
            if pb.memory[th.SCREEN] == SCREEN_ROOM and pb.memory[th.HEXA_ON] == 0 \
                    and track(pb) != 0xFF:
                break
        pb.tick(30)
        assert pb.memory[th.SCREEN] == SCREEN_ROOM, "the descent did not reach a room"
        assert track(pb) == MUSIC_RIFTWILD, (
            f"the post-win descent plays track {track(pb)}, not the Riftwild score")
    finally:
        pb.stop(save=False)


def main():
    pb = th.qualified_sanctum()
    try:
        sanctum_theme(pb)
        frantic(pb)
        pack(pb)
    finally:
        pb.stop(save=False)
    descent()
    print("[hexa-music] PASS Hexa's own theme in the sanctum, the frantic layer at "
          "two hearts and out on a heal, through the Pack; the descent keeps Riftwild's")
    return 0


if __name__ == "__main__":
    sys.exit(main())
