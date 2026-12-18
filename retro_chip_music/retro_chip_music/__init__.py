"""retro_chip_music: map a Suno take onto a retro console's channels, literally.

Project-agnostic core (no game imports). A take becomes a console-neutral
song IR (ir.py) on the take's own grid (grid.py): a lead, a counter-line and
a bass transcribed from its stems (transcribe.py, voices.py) and its drum
onsets classified into kit pieces (drums.py). A console profile
(profiles/) folds the lines into the hardware's ranges and lays them out as
per-row lanes; each game supplies only its driver emitter. score.py is the
full-song, bar-by-bar fidelity gate against the take.
"""
__version__ = "0.1.0"
