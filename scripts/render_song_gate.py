#!/usr/bin/env python3
"""Render converted Colossus songs from the ROM and run the #1528 gate.

The music-only ROM (`make music-render`) plays each boss theme; a stage with
a converted take plays its song (song mode). Each frame this reads which row
the driver just played and the four lane codes it played (music_song_cur),
and what the APU holds after it (NR52's channel-on bits, the CH2 and CH4
start volumes), so the gate scores what the cartridge sounded, on the
cartridge's own clock (59.7275 frames a second), with row 0 pinned to the
take's first downbeat. A lead or drum byte whose channel stays silent does
not count. Section starts are measured on the recorded audio; loudness on
the gain the cart played, with the audio's own r reported (heard_r).
Pitch per lane code is pinned separately by test_music_song_mode.py (FFT of
the real channel output).

Per song it writes <slug>.wav, <slug>.bars.csv, <slug>.heatmap.png and a
<slug>.gate.json, and exits 1 if any song fails a gate rule.

  uv run --with pyboy==2.7.0 --with numpy --with soundfile --with matplotlib \\
      python scripts/render_song_gate.py MANIFEST.json --out DIR
"""
from __future__ import annotations

import argparse
import json
import sys
import wave
from pathlib import Path

import numpy as np
from pyboy import PyBoy

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "retro_chip_music"))
sys.path.insert(0, str(ROOT / "scripts"))
from render_boss_music import ROM, SAMPLE_RATE, symbols   # noqa: E402
from retro_chip_music import score                        # noqa: E402
from retro_chip_music.ir import Song                      # noqa: E402
from retro_chip_music.profiles import gbc                 # noqa: E402

FRAME_HZ = 4194304 / 70224


class SongRender:
    def __init__(self, rom: Path):
        sym = symbols(rom.with_suffix(".noi"))
        self.sym = sym
        self.pb = PyBoy(str(rom), window="null", cgb=True,
                        sound_emulated=True, sound_sample_rate=SAMPLE_RATE)
        self.pb.set_emulation_speed(0)
        self.nr51: int | None = None       # diagnostics: force which channels reach the mix
        self.pin: dict[str, int] = {}      # diagnostics: hold these RAM bytes every frame
        for _ in range(120):
            self.pb.tick()

    def u16(self, name: str) -> int:
        a = self.sym[name]
        return self.pb.memory[a] | self.pb.memory[a + 1] << 8

    def play(self, stage: int, rows: int) -> dict:
        """Start a stage's boss theme; record every row the driver plays
        until row 0 of the second pass has sounded. A play is a change of
        music_row by one (the driver bumps it once a row). The bar and row within it
        identify the event independently of the next-row cursor."""
        m = self.pb.memory
        m[self.sym["_player"] + 1] = 20
        m[self.sym["_player"] + 2] = 20
        m[self.sym["_music_row"]] = 0x55        # begin() zeroes it
        m[self.sym["_render_track"]] = stage
        m[self.sym["_render_request"]] = 1
        played, chunks = [], []
        prev_mr, frame, start = 0x55, 0, None
        for _ in range(int(FRAME_HZ * 600)):
            if self.nr51 is not None:
                m[0xFF25] = self.nr51
            for name, v in self.pin.items():
                m[self.sym[name]] = v
            self.pb.tick()
            snd = self.pb.sound.ndarray
            mr = m[self.sym["_music_row"]]
            apu = (m[0xFF26], m[0xFF17], m[0xFF21])
            if played and len(played[-1][4]) == 1:
                played[-1][4].append(apu)       # the frame after the row
            # A play bumps music_row by one; begin() zeroing it is not one.
            # begin() and row 0 can land in one frame (0x55 straight to 1):
            # that is row 0's play too (#1557: the select's phase in the frame
            # moves with its length).
            first = start is None and prev_mr == 0x55 and mr == 1
            if m[self.sym["_music_layers"]] & 0x08 and ((mr - prev_mr) & 0xFF == 1 or first):
                if start is None:
                    start = frame
                # music_song_frame publishes these before bumping music_row.
                # A frame can end at that bump, before the 16-bit next-row
                # cursor advances or wraps. Reading it here can repeat a row.
                shift = m[self.sym["_music_song_bar_shift"]]
                idx = (m[self.sym["_music_form_step"]] << shift) + m[self.sym["_music_pattern_row"]]
                if m[self.sym["_music_song_loop"]] or m[self.sym["_music_song_loop"] + 1]:
                    raise RuntimeError("render assumes loop row 0")
                cur = [m[self.sym["_music_song_cur"] + k] for k in range(4)]
                # What the APU holds after the row and a frame later:
                # NR52's channel-on bits and the start volumes of CH2 (NR22)
                # and CH4 (NR42). music_song_frame bumps music_row before it
                # writes the APU, and a bar start's gain read can push those
                # writes past the frame edge: the hit then sounds a frame on.
                played.append((frame - start, idx, cur, m[self.sym["_music_song_gain"]], [apu]))
            prev_mr = mr
            if start is not None and snd.size:
                chunks.append(snd.copy())
            frame += 1
            if len(played) > rows:
                break
        else:
            raise RuntimeError(f"stage {stage}: song never finished a pass")
        if self.u16("_music_song_count") != rows:
            raise RuntimeError("ROM row count disagrees with the IR")
        # Audio: row 0 of the first pass up to row 0 of the second.
        samples = int(round(played[rows][0] / FRAME_HZ * SAMPLE_RATE))
        pcm = np.concatenate(chunks, axis=0)[:samples]
        return {"played": played, "pcm": pcm}


def write_wave(path: Path, pcm8: np.ndarray) -> None:
    pcm16 = (pcm8.astype(np.int16) << 8).astype("<i2", copy=False)
    with wave.open(str(path), "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(SAMPLE_RATE)
        out.writeframes(pcm16.tobytes())


def console_events(played: list, rows: int, rows_per_bar: int) -> dict:
    """What the cartridge played, in seconds from row 0, plus its length,
    bar count and bar start times (on its own clock)."""
    seq = [p[1] for p in played[:rows]] + [played[rows][1] + rows]
    if seq != list(range(rows + 1)):
        bad = next(i for i, r in enumerate(seq) if r != i)
        raise RuntimeError(f"row order broke at played row {bad}: {seq[bad - 2:bad + 3]}")
    t_row = [p[0] / FRAME_HZ for p in played]
    lead, bass, drums = [], [], []
    silent = {"lead": 0, "drum": 0}
    late = {"lead": 0, "drum": 0}

    def sounds(apus, bit, vol_of):
        """Frames after the row's frame until the channel sounds, or None."""
        for k, a in enumerate(apus):
            if a[0] & bit and vol_of(a) >> 4:
                return k
        return None
    for (f, r, cur, _g, apus) in played[:rows]:
        t = f / FRAME_HZ
        # A lane byte counts only if the cart sounds it: the channel on and
        # a start volume above 0 (gain 0, a code under the voice's floor or
        # a cut would leave it silent). Pitch per code is pinned by
        # test_music_song_mode's FFT.
        if (cur[0] & 0x7F) > gbc.HOLD:
            k = sounds(apus, 0x02, lambda a: a[1])
            if k is None:
                silent["lead"] += 1
            else:
                lead.append((t + k / FRAME_HZ, gbc.midi_of(cur[0])))
                late["lead"] += k
        if (cur[2] & 0x7F) > gbc.HOLD:
            bass.append((t, gbc.midi_of(cur[2])))
        if cur[3] & 0x7F:
            k = sounds(apus, 0x08, lambda a: a[2])
            if k is None or not gbc.piece_of(cur[3]):
                silent["drum"] += 1
            else:
                drums.append((t + k / FRAME_HZ, gbc.piece_of(cur[3])))
                late["drum"] += k
    seconds = t_row[rows]                        # row 0 of the next pass
    bars = -(-rows // rows_per_bar)
    starts = [t_row[min(rows, b * rows_per_bar)] for b in range(bars + 1)]
    # The gain the cart held on each bar's first row (read after the row
    # played, so it is that bar's).
    gains = [played[min(rows - 1, b * rows_per_bar)][3] for b in range(bars)]
    return {"lead": lead, "bass": bass, "drums": drums, "seconds": seconds, "bars": bars,
            "bar_starts": starts, "gains": gains, "silent": silent, "late_frame": late}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("manifest", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--rom", type=Path, default=ROM)
    ap.add_argument("--dump", action="store_true",
                    help="also write <slug>.events.json: the console's lead/bass/drum onsets")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    failed = 0
    for entry in json.loads(a.manifest.read_text()):
        song = Song.load(Path(entry["ir"]))
        ref = json.loads(Path(entry["ref"]).read_text())
        # Shift the take's clock so its first downbeat is console time 0.
        g = song.grid
        ref_c = {"lead": [(t - g.t0, m) for t, m in ref["lead"]],
                 "bass": [(t - g.t0, m) for t, m in ref["bass"]],
                 "drums": [(t - g.t0, c) for t, c in ref["drums"]],
                 "duration": ref["duration"] - g.t0}
        if "lead_skyline" in ref:
            ref_c["lead_skyline"] = [(t - g.t0, m) for t, m in ref["lead_skyline"]]
        grid0 = type(g)(bpm=g.bpm, t0=0.0, rows_per_beat=g.rows_per_beat,
                        beats_per_bar=g.beats_per_bar)
        # A Colossus plays from its boss slot (track - 9). Any other track
        # names its own render_track byte ("render": "0x47" is Hexa's,
        # main.c's 0x40 | k), so it is gated through its real play path.
        slot = int(entry["render"], 0) if "render" in entry else entry["track"] - 9
        r = SongRender(a.rom).play(slot, song.rows)
        out = console_events(r["played"], song.rows, g.rows_per_bar)
        slug = entry["slug"]
        write_wave(a.out / f"{slug}.wav", r["pcm"])
        out["rms"], out["features"] = score.bar_features(a.out / f"{slug}.wav", out["bar_starts"])
        take = Path(entry["take"])
        v = score.gate(slug, grid0, ref_c, out, take, take_t0=g.t0,
                       fold_ok=lambda m: not gbc.in_range("lead", m),
                       bass_fold_ok=lambda m: not gbc.in_range("bass", m))
        if a.dump:
            (a.out / f"{slug}.events.json").write_text(json.dumps(
                {k: out[k] for k in ("lead", "bass", "drums", "bar_starts")}))
        score.write_csv(v, a.out / f"{slug}.bars.csv")
        score.write_heatmap(v, a.out / f"{slug}.heatmap.png")
        (a.out / f"{slug}.gate.json").write_text(json.dumps({
            "slug": slug, "passed": v.passed, "failures": v.failures,
            "lead": round(v.lead_agg, 4), "drum_f1": round(v.drum_f1, 4),
            "drum_class": round(v.drum_class, 4), "length_ratio": round(v.length_ratio, 4),
            "loudness_r": round(v.loudness_r, 4), "bass_reported": round(v.bass_agg, 4),
            "heard_r": round(v.heard_r, 4),
            "lead_skyline_reported": None if v.lead_skyline is None else round(v.lead_skyline, 4),
            "silent_lane_bytes": out["silent"], "late_frame_onsets": out["late_frame"],
            "lead_merged": ref.get("lead_merged"),
            "chord_window": ref.get("chord_window"),
            "bars": v.bar_count, "apex": v.apex,
            "sections": [[b, round(c, 3)] for b, c in v.sections],
            "seconds": out["seconds"], "take_seconds": ref_c["duration"]}, indent=1))
        print(f"[song-gate] {slug}: {'PASS' if v.passed else 'FAIL'} lead {v.lead_agg:.3f} "
              f"drums F1 {v.drum_f1:.3f} class {v.drum_class:.3f} length {v.length_ratio:.3f} "
              f"bars {v.bar_count[0]}/{v.bar_count[1]} apex {v.apex[0]}-{v.apex[1] - 1} "
              f"{v.apex[2]:.3f} loudness r {v.loudness_r:.3f} (heard {v.heard_r:.3f}) "
              f"skyline lead {'-' if v.lead_skyline is None else f'{v.lead_skyline:.3f}'} merged {ref.get('lead_merged')}",
              flush=True)
        for f in v.failures:
            print(f"  - {f}")
        failed += not v.passed
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
