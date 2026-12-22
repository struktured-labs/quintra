#!/usr/bin/env python3
"""#1283: a boss theme turns frantic at low HP and back on a heal, seamlessly.

Carmelo: the boss music should be catchy and heroic, with the old frantic
energy "mainly when the hero is near death". Each Colossus theme now carries
a frantic layer (music.c): at MUSIC_FRANTIC_HP half-hearts or less (2
hearts) a tempo step, a sixteenth-note CH1 arpeggio and CH4 hi-hats. It is
re-read every half bar (8 rows), and it is the same song: no restart.

Per boss route (stages 0, 1, 4, 8, test_music's real route into the arena),
the hero held alive (iframes) for:
  healthy  HP_MAX: the frantic bit stays 0, rows take the authored tempo
           (swing pairs average to it);
  low      MUSIC_FRANTIC_HP: the frantic bit is 1 within a half bar, rows
           take tempo - 1 frames;
  healed   HP_MAX again: the frantic bit is 0 within a half bar, the
           authored row time returns.
Through all three the track id never changes and the form keeps moving
forward (form_step * 16 + row only advances, modulo the loop): no restart.

A Colossus converted from its take (song mode, #1528) has no form and no
whole-frame tempo: its rows take the song's own 4.12 time, and LOW HP plays
them an eighth faster (the same tempo step). Its position is the song row.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" python scripts/test_boss_frantic_music.py
"""
import sys

import test_music as tm

FRANTIC = tm.addr("_music_layers")
FRANTIC_HP = 4
HP_MAX = 16
STAGES = (0, 1, 4, 8)   # 1: Briar Crown plays its converted take (#1528)


def run(stage: int, tempo: int) -> list[str]:
    fails = []
    pb, track = tm.runtime_track(stage, True, keep_emulator=True)
    mem = pb.memory

    def r16(a):
        return mem[a] | mem[a + 1] << 8
    song = bool(mem[tm.MUSIC_LAYERS] & tm.LAYER_SONG)
    if song:
        q12 = r16(tm.SONG_Q12)
        calm, fast = q12 / 4096, (q12 - (q12 >> 3)) / 4096
    else:
        calm, fast = tempo, tempo - 1
    hp = [HP_MAX]
    pos = [None]
    wraps = [0]

    def tick():
        mem[tm.PL + 1] = HP_MAX
        mem[tm.PL + 2] = hp[0]
        mem[tm.PL + 15] = 255
        mem[tm.PL + 20] = 30   # the ward: World Collapse lands through i-frames
        pb.tick()
        if mem[tm.MUSIC] != track:
            fails.append(f"stage {stage}: the track changed to {mem[tm.MUSIC]}")
        p = (r16(tm.SONG_ROW) if song
             else mem[tm.MUSIC_FORM_STEP] * 16 + mem[tm.MUSIC_PATTERN_ROW])
        if pos[0] is not None and p < pos[0]:
            if pos[0] - p < 400:
                fails.append(f"stage {stage}: the form went back {pos[0]} -> {p}")
            else:
                wraps[0] += 1
        pos[0] = p

    def row_frames(n_rows: int) -> float:
        """Average frames a row over at least n_rows whole rows.

        music_row counts every row (u8), and audio_tick plays the music
        ticks a busy frame missed on the next one, so the counter can step
        by two between two reads. Count the rows it advanced: counting
        "it changed" read a cart in time as 2.84 frames a row for 2.71.
        """
        start = mem[tm.MUSIC_ROW]
        while mem[tm.MUSIC_ROW] == start:
            tick()
        frames, rows, last = 0, 0, mem[tm.MUSIC_ROW]
        while rows < n_rows:
            tick()
            frames += 1
            step = (mem[tm.MUSIC_ROW] - last) & 0xFF
            if step > 3:
                fails.append(f"stage {stage}: the row counter jumped {step} rows in a frame")
                break
            rows += step
            last = mem[tm.MUSIC_ROW]
        return frames / max(rows, 1)

    def settle(want: int) -> int:
        """Frames until music_frantic reads `want` (bounded by 2 half bars)."""
        for f in range((tempo + 2) * 20):
            if (mem[FRANTIC] >> 7) == want:
                return f
            tick()
        return -1

    try:
        for _ in range(120):
            tick()
        healthy = row_frames(32)
        if mem[FRANTIC] & 0x80:
            fails.append(f"stage {stage}: frantic at full HP")
        hp[0] = FRANTIC_HP
        on = settle(1)
        low = row_frames(32) if on >= 0 else 0
        hp[0] = HP_MAX
        off = settle(0)
        back = row_frames(32) if off >= 0 else 0
        print(f"[boss-frantic] stage {stage}: {'song' if song else 'form'} tempo "
              f"{calm:.2f}, healthy {healthy:.2f} "
              f"frames a row, frantic after {on} frames at {low:.2f}, calm after {off} "
              f"frames at {back:.2f}, loop wraps {wraps[0]}")
        if on < 0:
            fails.append(f"stage {stage}: never turned frantic at {FRANTIC_HP} HP")
        if off < 0:
            fails.append(f"stage {stage}: never calmed after a heal")
        if abs(healthy - calm) > 0.1:
            fails.append(f"stage {stage}: healthy rows {healthy:.2f}, want {calm:.2f}")
        if on >= 0 and abs(low - fast) > 0.1:
            fails.append(f"stage {stage}: frantic rows {low:.2f}, want {fast:.2f}")
        if off >= 0 and abs(back - calm) > 0.1:
            fails.append(f"stage {stage}: healed rows {back:.2f}, want {calm:.2f}")
    finally:
        pb.stop(save=False)
    return fails


def main() -> int:
    tempos = tm.table_tempos("boss_music")
    fails = []
    for stage in STAGES:
        fails += run(stage, tempos[stage])
    if fails:
        print("[boss-frantic] FAIL", fails)
        return 1
    print("[boss-frantic] PASS low HP turns each theme frantic within a half bar, a heal "
          "turns it back, same track, no restart")
    return 0


if __name__ == "__main__":
    sys.exit(main())
