# Song gate results (#1528)

These are the per-bar results of `scripts/render_song_gate.py` for each
Colossus theme that ships as a converted take. The gate scores what the
cartridge actually played against the Suno take, bar by bar, on a fixed
alignment.

For each song:
- `<slug>.bars.csv`: lead, bass and drums for every bar (bass is reported, not gated);
- `<slug>.heatmap.png`: the same, as a picture;
- `<slug>.gate.json`: the aggregates, failures, apex, section starts with their rule (c) cosines,
  `heard_r` (rendered audio vs take, DC-blocked; gated at 0.80, #1557), the
  loudness r (gain played vs take, reported), and the count of lane bytes
  the APU left silent or sounded a frame late.

The music-only renders (WAV) are not in git. Re-run the script with the
takes from the Suno artifacts to regenerate them. The rules are in
`retro_chip_music/README.md`.
