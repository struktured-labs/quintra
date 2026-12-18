"""Quintra theme scores in music_compose.py notation (#1283, round 2 #1430).

Rows are sixteenth notes; at tempo 6 a bar is 1.6 s (150 BPM). Bar A is the
boss's hook: a short, rhythmic figure built on the opening cell of its
stage's own theme (the leitmotif), stated in the first second of the fight.
B answers it, C restates it with a climbing ending, D is the turnaround that
drives back into the hook. E-H are the development: E and F twist the hook
(call and response, a sequence), G builds (a written arpeggio sweep), H is
the climax line.

Round 2 (Carmelo, Dec 16): every theme opens strong and then doubles down
harder instead of tailing off. escalate() is the shared plan, in four
eight-bar acts, using the sequencer's section effects (music_compose.py):

  0-7    the hook, then the hook again over dense drums
  8-15   the twist (the theme's own development order) over dense drums,
         then a doubled-lead build out of it
  16-23  the key lifts a whole step: the hook and the development doubled
  24-31  the key lifts again: a tapped chord arpeggio (CH1) under the lead,
         over dense drums, the peak, ending on the turnaround; the loop then
         drops home

The frantic low-HP layer (two hearts) goes further on top: a faster tempo,
dense drums and hats everywhere, and every doubled section taps.
"""


def escalate(twist: tuple[str, str, str, str], peak: tuple[str, str, str, str]) -> list[str]:
    """The round-2 form: the theme's twist (sections 8-11) and its peak order
    (sections 28-31) over the shared four-act plan."""
    return ["A", "B", "C", "D",
            "Ad", "Bd", "Cd", "Dd",
            *(f"{m}d" for m in twist),
            "Hxd", "Gxd", "Hxd", "Dxd",
            "A2xd", "B2xd", "C2xd", "D2xd",
            "E2xd", "F2xd", "G2xd", "H2xd",
            "A3td", "B3td", "C3td", "G3td",
            *(f"{m}3td" for m in peak)]


# Blood Hydra (Carmelo): the tapping lead is the song's pinnacle from the
# middle to the end, so it starts at the midpoint, a lift earlier than the
# shared plan, under the hook and its answers rather than the written
# arpeggio bars, and climbs a second time for the last act.
HYDRA_FORM = ["A", "B", "C", "D",
              "Ad", "Bd", "Cd", "Dd",
              "Ed", "Fd", "Ed", "Fd",
              "Hxd", "Gxd", "Hxd", "Dxd",
              "A2td", "B2td", "C2td", "D2td",
              "E2td", "F2td", "C2td", "D2td",
              "A3td", "B3td", "C3td", "F3td",
              "A3td", "C3td", "E3td", "D3td"]


BOSS_THEMES = [
    dict(name="Crystal Colossus",
         lore="the cavern's ringing D-A-F cell, struck twice like a bell and carried upward",
         bars=[
             "F5 D6 F5 - A5 . D5 - D6 - D5 - A5 - G5 A5",
             "A5 D6 F5 A5 D6 A5 D5 D5 G5 D6 - G5 - - A5 -",
             "D5 . A5 D5 A5 - A5 F5 G5 A5 D5 E6 B5 - B5 D5",
             "A5 A5 D5 D6 D5 F5 A5 - D5 - A5 F5 C6 A5 G5 .",
             "A5 D6 A5 D5 - D5 D5 - . C5 - . . . D5 -",
             "D6 D5 D6 A5 - . . . G5 - D6 G5 - . F5 A5",
             "A5 D6 D5 D6 - F5 D6 F5 D6 A5 D6 F5 G5 F5 D6 F5",
             "F5 A5 D6 A5 - - A5 - C5 C6 E6 G5 C6 E6 G5 -",
         ],
         bass=["D3 D3 D3 D3", "D3 D3 D3 D3", "D3 D3 A3 C3", "D3 F3 G3 A3",
               "D3 D3 D3 C3", "A3 F3 D3 G3", "F3 D3 D3 A3", "A3 D3 C3 C3"],
         form=escalate(("E", "F", "E", "G"), ("H", "G", "H", "D"))),
    dict(name="Briar Crown",
         lore="the hollow's rising E-G-B call, now a fanfare stabbed through with thorns",
         bars=[
             "E5 . E5 G5 B5 - G5 . A5 B5 C6 B5 A5 - F#5 .",
             "G5 . G5 B5 D6 - B5 . C6 D6 E6 D6 C6 - B5 .",
             "E5 . E5 G5 B5 - G5 . A5 B5 C6 D6 E6 - - .",
             "D6 C6 B5 A5 G5 A5 B5 G5 F#5 G5 A5 F#5 E5 - - .",
             "B5 - . A5 G5 - . F#5 E5 - F#5 G5 A5 - . .",
             "C6 - . B5 A5 - . G5 F#5 - G5 A5 B5 - . .",
             "E5 B5 G5 B5 E6 B5 G5 B5 D6 A5 F#5 A5 D6 A5 F#5 -",
             "B5 . E6 . D6 . B5 . C6 - B5 A5 B5 - - .",
         ],
         bass=["E3 E3 A3 A3", "G3 G3 C3 C3", "E3 E3 A3 C3", "D3 D3 B3 E3",
               "E3 E3 D3 D3", "A3 A3 D3 D3", "E3 E3 D3 A3", "C3 C3 B3 E3"],
         form=escalate(("E", "F", "G", "F"), ("G", "H", "H", "D"))),
    dict(name="Kilnback / Cinder Rex",
         lore="the forge's A-E hammer on the anvil, and its Phrygian B-flat sting",
         bars=[
             "A5 A5 E5 . A5 A5 F5 . A5 A5 A#5 - A5 - E5 .",
             "C6 C6 G5 . C6 C6 A5 . C6 C6 D6 - C6 - A#5 .",
             "A5 A5 E5 . A5 A5 F5 . E6 - D6 C6 A#5 - A5 .",
             "E6 A5 D6 A5 C6 A5 A#5 A5 G5 E5 F5 D5 E5 - - .",
             "D6 - . C6 A#5 - . A5 G5 - A5 . F5 - E5 .",
             "E5 . F5 . G5 . A5 . A#5 . C6 . D6 - - .",
             "A#5 A5 F5 A5 A#5 A5 F5 A5 C6 A#5 G5 A#5 C6 A#5 G5 -",
             "D6 C6 A#5 A5 E6 - D6 . C6 A#5 A5 G5 A5 - - .",
         ],
         bass=["A3 A3 A#3 A3", "C3 C3 G3 G3", "A3 A3 G3 F3", "G3 F3 E3 E3",
               "A#3 A#3 A3 A3", "C3 D3 E3 G3", "A#3 A#3 C3 C3", "F3 G3 A3 A3"],
         form=escalate(("F", "E", "F", "G"), ("H", "H", "G", "D"))),
    dict(name="Frost Wyrm",
         lore="the vault's bright Lydian G-C#-D glint, beaten twice like a wing",
         bars=[
             "G5 - C#6 D6 B5 - A5 . G5 - C#6 D6 . E6 D6 .",
             "B5 - E6 D6 . C#6 B5 . A5 - D6 C#6 . B5 A5 .",
             "G5 - C#6 D6 B5 - A5 . E6 - D6 . C#6 - B5 .",
             "A5 B5 C#6 D6 C#6 B5 A5 F#5 G5 A5 B5 A5 G5 - - .",
             "D5 . F#5 A5 - . F#5 . E5 . G5 B5 - . G5 .",
             "A5 . C#6 E6 - . C#6 . B5 . D6 F#5 - . A5 .",
             "G5 B5 D6 B5 A5 C#6 E6 C#6 B5 D6 F#5 D6 C#6 E6 G5 -",
             "E6 - D6 C#6 D6 - B5 . C#6 - A5 B5 G5 - - .",
         ],
         bass=["G3 G3 E3 E3", "E3 E3 D3 D3", "G3 G3 A3 A3", "D3 D3 G3 G3",
               "D3 D3 C#3 C#3", "A3 A3 B3 B3", "G3 A3 B3 C#3", "A3 A3 D3 G3"],
         form=escalate(("E", "G", "F", "G"), ("G", "H", "G", "D"))),
    dict(name="Mire Sovereign",
         lore="the mire's F-A-flat sway, crowned and marched in heavy boots",
         bars=[
             "F5 . F5 G#5 C6 - A#5 . G#5 . F5 G#5 D#5 - F5 .",
             "G#5 . G#5 C6 D#6 - C6 . A#5 . G#5 A#5 G5 - G#5 .",
             "F5 . F5 G#5 C6 - A#5 . D6 - C6 . A#5 - G#5 .",
             "G5 G#5 A#5 C6 A#5 G#5 G5 F5 D#5 F5 G5 D#5 F5 - - .",
             "C6 - . C6 A#5 - G#5 . G5 - . G5 F5 - D#5 .",
             "D#6 - . D#6 D6 - C6 . A#5 - . A#5 G#5 - G5 .",
             "F5 G#5 C6 G#5 F5 G#5 C6 G#5 G5 A#5 D6 A#5 G5 A#5 D6 -",
             "C6 . D#6 . D6 . C6 . A#5 - G#5 G5 F5 - - .",
         ],
         bass=["F3 F3 D#3 F3", "G#3 G#3 D#3 D#3", "F3 F3 A#3 A#3", "D#3 D#3 C3 F3",
               "C3 C3 D#3 D#3", "G#3 G#3 A#3 A#3", "F3 F3 G3 G3", "G#3 A#3 C3 F3"],
         form=escalate(("E", "F", "E", "H"), ("H", "G", "H", "D"))),
    dict(name="Shadow Reaper",
         lore="the keep's D-F-A-C# minor arc, swung low and fast like a scythe",
         bars=[
             "D5 . D5 F5 A5 - C#6 D6 . A5 F5 . E5 F5 D5 .",
             "A#5 . A#5 A5 G5 - F5 E5 . C#6 D6 . E6 D6 C#6 .",
             "D5 . D5 F5 A5 - C#6 D6 . E6 - D6 C#6 A#5 A5 .",
             "G5 F5 E5 F5 G5 A5 A#5 C#6 D6 - A#5 A5 G5 E5 D5 .",
             "F5 - E5 . F5 - E5 . D5 - C#5 . D5 - - .",
             "A#5 - A5 . A#5 - A5 . G5 - F5 . E5 - - .",
             "D5 F5 A5 D6 C#6 A5 F5 A5 A#5 G5 E5 G5 A#5 C#6 E6 -",
             "D6 . D6 . E6 . D6 C#6 A#5 - A5 G5 A5 - - .",
         ],
         bass=["D3 D3 A3 A3", "A#3 A#3 G3 A3", "D3 D3 F3 A3", "G3 G3 A3 D3",
               "D3 D3 A3 D3", "A#3 A#3 A3 A3", "D3 D3 G3 A3", "A#3 A#3 A3 D3"],
         form=escalate(("F", "G", "E", "G"), ("G", "G", "H", "D"))),
    dict(name="Sun Golem",
         lore="the temple's C-G-B sunrise, raised into a golden march",
         bars=[
             "C5 C5 G5 B5 C6 - D6 . C5 C5 G5 B5 E6 - D6 .",
             "E6 . D6 . C6 - B5 A5 . G5 - F#5 G5 - - .",
             "C5 C5 G5 B5 C6 - D6 . E6 D6 C6 B5 A5 - G5 .",
             "G5 C6 B5 G5 A5 D6 C6 A5 B5 E6 D6 B5 C6 - G5 .",
             "E5 . E5 G5 C6 - . G5 A5 . A5 C6 E6 - - .",
             "D5 . D5 F#5 A5 - . F#5 G5 . G5 B5 D6 - - .",
             "C5 E5 G5 C6 B5 G5 E5 G5 D5 F#5 A5 D6 C6 A5 F#5 -",
             "E6 - D6 . E6 - D6 . C6 B5 C6 D6 C6 - - .",
         ],
         bass=["C3 C3 C3 G3", "C3 C3 D3 G3", "C3 C3 E3 A3", "D3 D3 G3 G3",
               "E3 E3 A3 A3", "D3 D3 B3 B3", "C3 C3 D3 D3", "A3 B3 C3 C3"],
         form=escalate(("G", "E", "F", "E"), ("H", "G", "G", "D"))),
    dict(name="Blood Hydra",
         lore="the bloodmoon's A-C-E-G# omen, three heads in harmonic minor, tapped to a frenzy",
         bars=[
             "A5 . C6 E6 G#5 A5 B5 C6 B5 - G#5 E6 - D6 C6 -",
             "B5 . B5 G#5 . A5 B5 . C6 . D6 E6 D6 - - .",
             "A5 . C6 E6 G#5 A5 B5 C6 D6 - C6 . B5 - G#5 .",
             "A5 B5 C6 B5 A5 G#5 F5 E5 F5 G#5 B5 G#5 A5 - - .",
             "E5 . E5 . A5 - G#5 . F5 . F5 . D6 - C6 .",
             "B5 . B5 . E6 - D6 . C6 . B5 . G#5 - A5 .",
             "A5 C6 E6 C6 A5 C6 E6 C6 G#5 B5 E6 B5 G#5 B5 E6 -",
             "F5 A5 D6 A5 F5 A5 D6 A5 E5 G#5 B5 E6 - . . .",
         ],
         bass=["A3 A3 E3 E3", "E3 E3 A3 A3", "A3 A3 D3 E3", "D3 D3 E3 A3",
               "A3 A3 D3 D3", "E3 E3 A3 A3", "A3 A3 E3 E3", "D3 D3 E3 E3"],
         form=HYDRA_FORM),
    dict(name="Void Lord",
         lore="the sanctum's octatonic C-F#-C fracture, stacked in minor thirds into a last stand",
         bars=[
             "C5 . C6 F#5 . C6 D#5 . A5 . D6 C6 B5 - A5 .",
             "F#5 . D#6 C6 . A5 F#5 . D#5 . F5 F#5 G#5 - - .",
             "C5 . C6 F#5 . C6 D#5 . A5 . D6 . D#6 - D6 .",
             "C6 B5 A5 G#5 F#5 F5 D#5 D5 C5 D5 D#5 F5 F#5 - C5 .",
             "D#5 - . D#5 F#5 - . F#5 A5 - . A5 C6 - - .",
             "B5 - . A5 G#5 - . F#5 F5 - . D#5 D5 - - .",
             "C5 D#5 F#5 A5 C6 A5 F#5 D#5 D5 F5 G#5 B5 D6 B5 G#5 -",
             "C6 . D#6 . D6 . C6 . B5 A5 G#5 F#5 G#5 - - .",
         ],
         bass=["C3 C3 F#3 F#3", "F#3 F#3 D#3 D#3", "C3 C3 A3 A3", "A3 F#3 D3 C3",
               "D#3 D#3 F#3 A3", "B3 G#3 F3 D3", "C3 D#3 D3 F3", "A3 G#3 F#3 C3"],
         form=escalate(("E", "F", "G", "H"), ("G", "H", "H", "D"))),
]
