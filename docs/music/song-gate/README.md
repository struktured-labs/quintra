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

## Suno-MIDI arrangements (best-gbc, Dec 2026)

Nine themes (Crystal Colossus, Kilnback, Frost Wyrm, Mire Sovereign, Shadow
Reaper, Sun Golem, Void Lord, Hexa Dragmar and the Riftwild den) now ship
arrangements built from Suno's per-stem MIDI instead of the Demucs
conversion. They were approved by ear. The gate scores them against the full
Suno mix and is kept here for reference. It does not block them, and most of
all nine fail it:
- Five fail only the section rule (c), in passages a vocal carries that the
  console doesn't play: Crystal Colossus, Frost Wyrm, Shadow Reaper, Void
  Lord and Hexa Dragmar.
- Kilnback and Mire Sovereign also fail the section rule, and they have short
  runs of lead or drum bars below threshold.
- The den fails only on short runs of lead and drum bars.
- Sun Golem fails only on heard r, which is 0.76, under 0.80.

Briar Crown and Blood Hydra keep their v3 conversions, and both pass.
