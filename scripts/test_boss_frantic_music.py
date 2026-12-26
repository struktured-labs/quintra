#!/usr/bin/env python3
"""#1827: low HP puts a soft heartbeat under a boss theme and nothing else.

Until #1827 two hearts made the music "frantic" (#1283): a frame a row faster
(14 to 25 percent), a sixteenth arpeggio and twice the drums, all within half
a bar. Carmelo: "we could do something more subtle maybe", and then: a quiet
lub-dub under the song "without hijacking the song tempo".

Every Colossus theme, on the real route into its arena, the hero held alive:
  healthy   no heartbeat; rows take the authored tempo;
  low       MUSIC_LOW_HP: the heartbeat comes in one of three steps a bar, on
            the bar, soft (never over MUSIC_HEART_VOL), and is heard; the
            tempo does not move;
  hovering  HP goes over and under the line all the time: the level still
            moves at most one step a bar;
  healed    it fades out the same way, and the tempo has not moved.
Through all of it the track id never changes and the song only moves forward:
no restart.

    PYTHONPATH=scripts/quintra_sitecustomize \\
        uv run --with "pyboy==2.7.0" python scripts/test_boss_frantic_music.py
"""
import re
import sys

import test_music as tm

LAYERS = tm.addr("_music_layers")
LOW_HP = 4
HP_MAX = 16
STAGES = range(9)
NR42 = 0xFF21
MUSIC_H = (tm.ROOT / "src/audio/music.h").read_text()
HEART_VOL = int(re.search(r"#define MUSIC_HEART_VOL +(\d+)", MUSIC_H)[1])
TEMPO_LIMIT = 0.01       # a hundredth: measuring noise. The issue allows 8%.


def run(stage: int, tempo: int) -> list[str]:
    fails = []
    pb, track = tm.runtime_track(stage, True, keep_emulator=True)
    mem = pb.memory

    def r16(a):
        return mem[a] | mem[a + 1] << 8
    song = bool(mem[tm.MUSIC_LAYERS] & tm.LAYER_SONG)
    calm = r16(tm.SONG_Q12) / 4096 if song else tempo
    hp = [HP_MAX]
    pos = [None]
    bars = [0]
    beats = []                 # volume of each lub or dub
    env = [0]

    def level():
        return mem[LAYERS] >> 4 & 3 if mem[LAYERS] & 0x80 else 0

    def tick():
        mem[tm.PL + 1] = HP_MAX
        mem[tm.PL + 2] = hp[0]
        mem[tm.PL + 15] = 255
        mem[tm.PL + 20] = 30   # the ward: World Collapse lands through i-frames
        last_row = mem[tm.MUSIC_PATTERN_ROW]
        pb.tick()
        if mem[tm.MUSIC] != track:
            fails.append(f"stage {stage}: the track changed to {mem[tm.MUSIC]}")
        p = (r16(tm.SONG_ROW) if song
             else mem[tm.MUSIC_FORM_STEP] * 16 + mem[tm.MUSIC_PATTERN_ROW])
        if pos[0] is not None and p < pos[0] and pos[0] - p < 400:
            fails.append(f"stage {stage}: the song went back {pos[0]} -> {p}")
        pos[0] = p
        bars[0] += mem[tm.MUSIC_PATTERN_ROW] < last_row
        # Only the heartbeat uses envelope period 2 (music_fx.c).
        now = mem[NR42]
        if now != env[0] and now & 0x0F == 2:
            beats.append(now >> 4)
        env[0] = now

    def row_frames(n_rows: int) -> float:
        """Average frames a row over at least n_rows whole rows.

        A loop pass that spans two VBlanks makes audio_tick catch the music
        up by two frames at once (#1695), so one emulator frame can move it
        two rows. Count every row it moved, from the song position."""
        start = mem[tm.MUSIC_ROW]
        while mem[tm.MUSIC_ROW] == start:
            tick()
        frames, rows, last = 0, 0, pos[0]
        while rows < n_rows:
            tick()
            frames += 1
            step = pos[0] - last
            if step:
                rows += step if 0 < step < 8 else 1
                last = pos[0]
        return frames / rows

    def fade(name, want):
        """Frames until the level reads want; it may only step once a bar."""
        frames, last, bar, trail = 0, level(), None, []
        while level() != want and frames < 1200:
            tick()
            frames += 1
            if level() != last:
                trail.append(level())
                if abs(level() - last) != 1 or bars[0] == bar:
                    fails.append(f"stage {stage} {name}: {last} to {level()} "
                                 f"in bar {bars[0]}")
                last, bar = level(), bars[0]
        if level() != want:
            fails.append(f"stage {stage} {name}: stuck at level {level()}")
        return trail, frames

    try:
        for _ in range(120):
            tick()
        healthy = row_frames(48)
        if level() or beats:
            fails.append(f"stage {stage}: a heartbeat at full HP")
        hp[0] = LOW_HP
        up, up_frames = fade("coming in", 3)
        beats.clear()
        start = bars[0]
        low = row_frames(256)               # the fight's own noises take CH4 too
        heard, loud = len(beats) / max(1, bars[0] - start), max(beats, default=0)
        last, bar = level(), bars[0]
        for f in range(900):                 # hover round two hearts
            hp[0] = LOW_HP + (f // 7) % 2
            tick()
            if level() != last:
                if abs(level() - last) != 1 or bars[0] == bar:
                    fails.append(f"stage {stage}: fluttered {last} to {level()}")
                last, bar = level(), bars[0]
        hp[0] = HP_MAX
        down, down_frames = fade("fading out", 0)
        back = row_frames(48)
        print(f"[boss-heart] stage {stage + 1}: {'song' if song else 'form'} "
              f"{calm:.2f} frames a row; healthy {healthy:.2f}, low {low:.2f}, "
              f"healed {back:.2f}; in {up} over {up_frames} frames, "
              f"{heard:.1f} beats a bar at volume {loud}, out {down} over "
              f"{down_frames}")
        for name, got in (("healthy", healthy), ("low", low), ("healed", back)):
            if abs(got - calm) > max(0.1, calm * TEMPO_LIMIT):
                fails.append(f"stage {stage} {name}: {got:.2f} frames a row, "
                             f"want {calm:.2f}")
        # The takes leave room for 3 to 4 beats a bar (test_music_song_mode
        # pins the rule); here the fight's own noises hold CH4 and come first.
        if heard < 0.25:
            fails.append(f"stage {stage}: {heard:.1f} heartbeats a bar")
        if loud > HEART_VOL:
            fails.append(f"stage {stage}: heartbeat at {loud}, over {HEART_VOL}")
    finally:
        pb.stop(save=False)
    return fails


def main() -> int:
    tempos = tm.table_tempos("boss_music")
    fails = []
    for stage in STAGES:
        fails += run(stage, tempos[stage])
    if fails:
        print("[boss-heart] FAIL", fails)
        return 1
    print("[boss-heart] PASS low HP adds a soft heartbeat, a step a bar, a heal "
          "takes it out; the tempo, the track and the place never move")
    return 0


if __name__ == "__main__":
    sys.exit(main())
