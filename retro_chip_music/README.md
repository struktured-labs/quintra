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
| `voices.py` | lead = the sounding top voice of the `other` stem: a note keeps the lead to its own end, and a lower onset while it rings goes to the counter; split repeats with no re-attack in the stem are held, one-row blips off the contour are absorbed, ghost notes 12 dB under the loudest pitch drop, short rests are held (#1565). Counter = an inner voice below the lead, preferring a pitch class the lead and bass are not sounding, then voice-leading, holding a repeated chord tone. Bass = every attacked bass onset, split repeats held |
| `melody.py` | Melody v3 (Briar, grokbot): every line on the take's 16th grid, a pedal finder, a DP lead tracker that keeps the lead off the tapped pedal, CH1 plays the tapped figure, the bass keeps every onset with staccato 8th pulses (#1588) |
| `melody_convert.py` | Melody v3 for any take: the 16th grid fitted near the drum grid, each stem's latency, the take's drift bar by bar, and placement (a note stays on its 16th within half a row of the take, else the nearest 32nd row) (#1588) |
| `arrange.py` | the expressive pass: articulation flags and per-bar style bytes the driver reads (bit 7 staccato, duty, sustain pace, delayed vibrato) |
| `salience.py` | the stems' pitch energy (constant-Q, a bin a semitone): re-attack, still ringing, weak (#1565) |
| `tightness.py` | the #1565 numbers: stolen lead, short notes and blips, split repeats, ringing rests, continuity, melody agreement (`scripts/song_tightness.py`) |
| `drums.py` | drum-stem onsets, classified into kit classes |
| `ir.py` | the console-neutral song: notes, hits, per-bar loudness |
| `convert.py` | one take to an IR plus the reference the gate scores against |
| `profiles/gbc.py` | GB/GBC: CH2 lead, CH1 counter, CH3 bass, CH4 drums; folds only out-of-range notes; one drum a row by priority |
| `calibration.py` | per-bar gains a listener hears: density compensation from a stored calibration (#1557) |
| `score.py` | the gate, per-bar CSV and heatmap |

## The gate (#1528)

Console time 0 is the take's first downbeat, and the alignment is fixed:
nothing searches for a better offset. The console side is read from the
cartridge as it plays: each row's lane bytes, and whether the APU sounds
them (NR52's channel-on bit and a start volume above 0). A lead or drum byte
whose channel stays silent counts as missed; one the driver sounds a frame
later (a bar start's gain read can push its APU write past the frame edge)
is timed when it sounds.

- **Lead:** scored against the take's top voice (voices.lead_reference:
  the same rules the converter plays, on the take's own onset times; #1565).
  A take onset counts when the console starts the same pitch within one row,
  or 50 ms above 150 BPM, where a 32nd row is shorter than the grid's rounding
  plus a frame (#1565, grokbot). An octave counts only where the profile had
  to fold. The #1528 onset-skyline score is reported beside it, not gated.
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
  own novelty peaks say little. The same change 2 bars late scores about 0.
- **Loudness (#1557, grokbot's call):** `heard_r`, the per-bar Pearson r
  between the rendered audio's RMS and the take's, ≥ 0.80. Both are
  DC-blocked first (`score.dc_block`, a 1/20 s moving-mean high-pass):
  PyBoy's raw samples keep each channel's unipolar offset, which the
  console's output capacitor removes, and an unfiltered RMS counts it as
  loudness. #1528's rule, r between the gain the cart played (read from
  its RAM) and the take's RMS, is reported as `loudness_r`, not gated: the
  gains below follow the take as heard, not its RMS.

**Gains a listener hears (#1557).** A bar's level on the console follows
its note density far more than its gain: with every bar at gain 15, the
render's per-bar RMS correlates with the take's at 0.01 to 0.55 on the
shipped songs. So `scripts/song_calibrate.py MANIFEST` measures, per song,
the take's per-bar level, the cart's with every bar at 15, and the cart's at
the first compensated gains, and stores them beside the IR as
`<song>.cal.json`. `song_emit_quintra.py` then emits each bar the gain that
puts its heard level on a line through the take's (`calibration.gains`):
the loudest bars stay at 15, so nothing plays louder than at full gain, and
the song's mean level stays at ≥ 0.60 of full. The gate never calibrates.
On the cart, a bar's gain scales the pulses' and the kit's start volumes
(a sounding voice keeps at least volume 1 above gain 0) and the wave's
samples about their midpoint; gain 15 is the song's own voices, byte for
byte.

**Drum ceiling.** The drum reference is this package's own onset detector,
run on the Demucs drum stem. So drum F1 measures how faithfully the console
keeps those hits; it does not measure detection. Against Suno's own labelled
drum MIDI (Blood Hydra v1, offset 0.21 s), the detector scores onset F1
0.85 and class agreement 0.94. That is the real ceiling.

Tests: `scripts/test_retro_chip_music.py` (core, no audio),
`scripts/test_song_gain_mutations.py` (#1557: no DC block, gains from the
take's RMS alone, and an ungated heard_r each go red by name) and
`scripts/test_music_song_mode.py` (Quintra's driver).
