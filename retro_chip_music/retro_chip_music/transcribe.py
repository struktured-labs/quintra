"""Transcriptions of a take's stems, as timed note events.

A stem's transcription (Basic Pitch, or a stem MIDI Suno exports) is read
as (onset s, offset s, MIDI pitch, velocity) events, in seconds, untouched:
the grid quantizes later, and the gate scores against these times.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Event:
    t: float
    end: float
    midi: int
    velocity: int


def read_midi(path: Path) -> list[Event]:
    """Every note of a MIDI file, merged across tracks, sorted by onset."""
    import mido   # only reading MIDI needs it; the IR, profile and gate do not
    mid = mido.MidiFile(str(path))
    events: list[Event] = []
    t = 0.0
    on: dict[tuple[int, int], tuple[float, int]] = {}
    for msg in mid:                      # iterating a MidiFile yields seconds
        t += msg.time
        if msg.type == "note_on" and msg.velocity > 0:
            on[(msg.channel, msg.note)] = (t, msg.velocity)
        elif msg.type in ("note_off", "note_on"):
            start = on.pop((msg.channel, msg.note), None)
            if start is not None and t > start[0]:
                events.append(Event(start[0], t, msg.note, start[1]))
    events.sort(key=lambda e: (e.t, -e.midi))
    return events
