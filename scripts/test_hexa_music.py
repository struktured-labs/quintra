#!/usr/bin/env python3
"""ROM contract (#1529): Hexa Dragmar's sanctum plays Hexa's own theme.

The sanctum borrowed the Crystal Colossus theme (play_boss_music picks
MUSIC_BOSS_BASE + bosses_beaten % 9, and bosses_beaten is 9 there). Now:

  * the qualified sanctum plays MUSIC_HEXA (25): the Suno take whole in
    song mode (#1528, the song index's rows and bank for track 25, its row
    advancing), opted in to the low-HP heartbeat. The provisional 8-bar cut in
    the take's key (B Aeolian) plays only for a ROM without the song;
  * at two hearts the heartbeat comes in, and a heal takes it out, on the
    same unbroken track at the same tempo (#1827);
  * opening and closing the Pack mid-fight keeps the theme;
  * the sanctum bit alone does not pick it: with eight Colossi down (the
    Void Lord's own fight) the arena plays the Void Lord's theme.

The other half (nine down without the bit, the post-win descent) is not
driven here: the Void arena does not admit the hero at nine down (the
victory screen sends the descent to Riftwild instead), and no fixture
drives a descent hunt encounter, the other play_boss_music caller.

CONTINUE from the sanctum checkpoint is pinned in test_hexa_checkpoint.py.

  uv run --with pyboy --with pillow python scripts/test_hexa_music.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import test_hexa_dragmar as th  # noqa: E402
import test_music as tm  # noqa: E402
from quintra_song_index import LAYER_SONG, song_header  # noqa: E402
from quintra_topology import (  # noqa: E402
    STAGE_BOSS_ROOM, STAGE_START, dungeon_predecessor, dungeon_size,
)

MUSIC = th.addr("_music_track_id")
LAYERS = th.addr("_music_layers")
SONG_COUNT = th.addr("_music_song_count")
SONG_BANK = th.addr("_music_song_bank")
SONG_ROW = th.addr("_music_song_row")
PL = th.PL
MUSIC_HEXA, MUSIC_BOSS_BASE = 25, 9
SANCTUM_BIT = 1 << 4
VOID = len(STAGE_BOSS_ROOM) - 1         # the ninth dungeon, stage index 8
HEART_OK, HEART = 0x02, 0x80
LOW_HP = 4                    # MUSIC_LOW_HP, half hearts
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


def u16(pb, at):
    return pb.memory[at] | pb.memory[at + 1] << 8


def sanctum_theme(pb):
    """#1529: the sanctum plays Hexa's take whole, in song mode."""
    song = song_header(MUSIC_HEXA)
    assert track(pb) == MUSIC_HEXA, (
        f"Hexa's sanctum plays track {track(pb)}, not its own theme ({MUSIC_HEXA})")
    assert pb.memory[LAYERS] & LAYER_SONG, \
        "Hexa's sanctum plays the provisional cut, not the song"
    assert u16(pb, SONG_COUNT) == song["rows"] and pb.memory[SONG_BANK] == song["bank"], (
        f"the song playing has {u16(pb, SONG_COUNT)} rows in bank {pb.memory[SONG_BANK]}, "
        f"not {song['slug']}'s {song['rows']} in bank {song['bank']}")
    assert pb.memory[LAYERS] & HEART_OK, "Hexa's theme is not opted in to the heartbeat"
    row = u16(pb, SONG_ROW)
    assert hold(pb, pb.memory[PL + 1] or 8, 60, lambda p: u16(p, SONG_ROW) != row), \
        f"Hexa's song is stuck on row {row}"


def heartbeat(pb):
    full = pb.memory[PL + 1] or 8

    def rows(hp, frames=480):
        start = u16(pb, SONG_ROW)
        hold(pb, hp, frames, lambda p: False)
        return (u16(pb, SONG_ROW) - start) % u16(pb, SONG_COUNT)
    calm = rows(full)
    # One of three steps every 16 rows, ~100 frames.
    assert hold(pb, LOW_HP, 500, lambda p: p.memory[LAYERS] & 0xB0 == 0xB0), \
        "two hearts never brought Hexa's heartbeat all the way in"
    low = rows(LOW_HP)
    # Hexa's tempo map moves a little from bar to bar.
    assert abs(low - calm) <= 4, f"the tempo moved: {calm} rows, then {low}"
    assert hold(pb, full, 500, lambda p: not p.memory[LAYERS] & HEART), \
        "a heal never took the heartbeat out"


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


def colossus_arena(bosses, sanctum_bit):
    """test_music's boss-room route into the Void arena (room 220), with
    bosses_beaten and the sanctum bit planted: the music selector runs on
    that entry. The predecessor and door come from the run's own maze."""
    pb = tm.boot_run()
    m = pb.memory
    room = STAGE_BOSS_ROOM[VOID]
    size = dungeon_size(VOID)
    seed = int.from_bytes(bytes(m[tm.RS + 2:tm.RS + 6]), "little")
    source, direction = dungeon_predecessor(room - STAGE_START[VOID], size, seed, bosses)
    m[tm.RS + 1] = STAGE_START[VOID] + source
    m[tm.RS + 11] = bosses
    m[tm.RS + 12] = m[tm.RS + 13] = 0
    sigils = (m[tm.RS + 23] | m[tm.RS + 24] << 8) | (1 << VOID)
    m[tm.RS + 23], m[tm.RS + 24] = sigils & 0xFF, sigils >> 8
    # The Void route's full prerequisite chain (test_music's runtime_track).
    m[tm.RS + 27] = (1 << 0) | (1 << 3) | (1 << 6) | (1 << 7) \
        | (SANCTUM_BIT if sanctum_bit else 0)
    m[tm.RS + 28] |= (1 << 7) | (1 << 2)
    for i in range(32):
        if m[tm.EN + i * 28] == 2:
            m[tm.EN + i * 28] = m[tm.EN + i * 28 + 1] = 0
    m[tm.RS + 6], m[tm.RS + 17] = 0xFF, 0
    m[tm.LARGE] = 0
    m[tm.WORLD_W], m[tm.WORLD_H] = 160, 136
    m[tm.CAMERA_X] = m[tm.CAMERA_Y] = 0
    m[0xFF43] = m[0xFF42] = 0
    for tx, ty in {0: ((9, 0), (10, 0)), 1: ((19, 8), (19, 9)),
                   2: ((9, 16), (10, 16)), 3: ((0, 8), (0, 9))}[direction]:
        m[tm.TM + ty * tm.ROOM_W + tx] = 3
    x, y = {0: (72, 0), 1: (144, 60), 2: (72, 120), 3: (0, 60)}[direction]
    tm.put16(pb, tm.PL + 9, x)
    tm.put16(pb, tm.PL + 11, y)
    for _ in range(150):
        pb.tick()
        if m[tm.RS + 1] == room and m[tm.PROC_BOSS] and track(pb) != 0xFF:
            break
    pb.tick(30)
    state = (f"room {m[tm.RS + 1]} boss {m[tm.PROC_BOSS]} via local {source} "
             f"dir {direction}, bosses {bosses}, bit {sanctum_bit}")
    entered = m[tm.RS + 1] == room and m[tm.PROC_BOSS]
    got = track(pb)
    pb.stop(save=False)
    assert entered, f"could not enter the Void arena: {state}"
    return got


def bit_alone():
    got = colossus_arena(8, True)
    assert got == MUSIC_BOSS_BASE + VOID, (
        f"the sanctum bit with eight Colossi down plays track {got}, "
        f"not the Void Lord's ({MUSIC_BOSS_BASE + VOID})")


def main():
    pb = th.qualified_sanctum()
    try:
        sanctum_theme(pb)
        heartbeat(pb)
        pack(pb)
    finally:
        pb.stop(save=False)
    bit_alone()
    print("[hexa-music] PASS Hexa's own theme (the song, whole) in the sanctum, the heartbeat at "
          "two hearts and out on a heal, through the Pack; the bit alone keeps the "
          "Void Lord's theme")
    return 0


if __name__ == "__main__":
    sys.exit(main())
