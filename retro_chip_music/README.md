# retro_chip_music

Turns a Suno take into a retro-console song, literally and at full length:
the take's own tempo, key, melody, counter-line, bass and drums, row by row.
It ships with a full-song, bar-by-bar fidelity gate. The core is
project-agnostic and imports no game code. Each game supplies only an
emitter for its own driver; Quintra's is `scripts/song_emit_quintra.py`.

| module | role |
|---|---|
| `grid.py` | the take's grid: BPM, first downbeat, rows (32nds by default) |
| `transcribe.py` | stem MIDI (Basic Pitch or Suno's stem export) as timed events |
| `voices.py` | lead = onset skyline of the `other` stem; counter = an inner voice below it, preferring a pitch class the lead and bass are not sounding, then voice-leading; bass = every bass onset |
| `drums.py` | drum-stem onsets, classified into kit classes |
| `ir.py` | the console-neutral song: notes, hits, per-bar loudness |
| `convert.py` | one take to an IR plus the reference the gate scores against |
| `profiles/gbc.py` | GB/GBC: CH2 lead, CH1 counter, CH3 bass, CH4 drums; folds only out-of-range notes; one drum a row by priority |
| `score.py` | the gate, per-bar CSV and heatmap |

## The gate (#1528)

Console time 0 is the take's first downbeat, and the alignment is fixed:
nothing searches for a better offset. The console side is read from the
cartridge as it plays: each row's lane bytes, and whether the APU sounds
them (NR52's channel-on bit and a start volume above 0). A lead or drum byte
whose channel stays silent counts as missed; one the driver sounds a frame
later (a bar start's gain read can push its APU write past the frame edge)
is timed when it sounds.

- **Lead:** a take onset counts when the console starts the same pitch
  within one row. An octave counts only where the profile had to fold.
  Rules: aggregate ≥ 0.90; every bar ≥ 0.75; no two consecutive bars
  < 0.90; the loudest 8 bars ≥ 0.90. Take onsets within 50 ms are one
  attack (a console row, a 32nd, cannot voice a roll).
- **Drums:** onset F1 within ±50 ms ≥ 0.85; every bar ≥ 0.70; no two
  consecutive bars < 0.85; class agreement ≥ 0.80.
- **Length and structure:** length ratio ≥ 0.98, and the bar count within
  ±1. At each section start in the take (a chroma novelty peak),
  the console's harmony must change the same way: cos(Δconsole, Δtake)
  ≥ 0.50, where Δ is the mean chroma of the 2 bars from the start minus
  the 2 bars before it, on the rendered audio (rule (c), grokbot's call on
  #1528). A 4-voice render's chroma moves with its melody every bar, so its
  own novelty peaks say little. The same change 2 bars late scores about 0. Loudness:
  per-bar Pearson r between the gain the cart played (read from its RAM)
  and the take's RMS ≥ 0.90.
- **Heard loudness (reported, not gated):** `heard_r`, the same r with the
  rendered audio's per-bar RMS in place of the gain. It is low today (0.20
  to 0.75 on the shipped three): bars at full gain are at most ~20% louder
  than quiet bars, and note density moves the level more than the gain
  does. The gain is right; the voices barely make it heard.

**Drum ceiling.** The drum reference is this package's own onset detector,
run on the Demucs drum stem. So drum F1 measures how faithfully the console
keeps those hits; it does not measure detection. Against Suno's own labelled
drum MIDI (Blood Hydra v1, offset 0.21 s), the detector scores onset F1
0.85 and class agreement 0.94. That is the real ceiling.

Tests: `scripts/test_retro_chip_music.py` (core, no audio) and
`scripts/test_music_song_mode.py` (Quintra's driver).
