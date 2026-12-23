"""Game Boy / Game Boy Color profile: 2 pulse + wave + noise.

The lead goes to CH2, the counter-line to CH1 (both pulse), the bass to CH3
(wave) and the drums to CH4 (noise, one piece at a time). Each line keeps
its pitches; only a note outside a voice's range moves, by whole octaves,
and every such fold is logged with its bar.

Lanes are one code a row, the encoding a GBC driver's song mode reads:
  0 rest (cut the voice), 1 hold (keep ringing), else MIDI note - 22;
  drums: 0 none, else kit piece + 1, bit 7 soft.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .. import calibration
from ..ir import Hit, Note, Song

REST, HOLD = 0, 1
ARTIC = 0x80
NOTE_OFFSET = 22

# Voice ranges in MIDI. Pulse periods hold within 15 cents of equal
# temperament up to G6 on an 11-bit register; the wave channel sounds an
# octave below the same register.
RANGES = {"lead": (36, 91), "counter": (36, 91), "bass": (24, 79)}

# The #1459/#1503 kit (music_fx.c DR_*), and the issue's mapping table.
KIT = ("kick_punch", "kick_deep", "kick_tight", "kick_boom",
       "snare_crisp", "snare_fat", "snare_clap", "snare_dark",
       "hat", "hat_ghost", "hat_open", "crash",
       "tom_hi", "tom_mid", "tom_lo", "snare_ghost")
CLASS_PIECE = {
    "kick": "kick_punch", "snare": "snare_crisp", "clap": "snare_clap",
    "closed_hat": "hat", "open_hat": "hat_open", "crash": "crash",
    "ride": "hat_open", "tom_hi": "tom_hi", "tom_mid": "tom_mid",
    "tom_lo": "tom_lo",
    "snare_ghost": "snare_ghost",
    "hat_ghost": "hat_ghost",
}
# When two classes fall on one row, CH4 plays one: drums over cymbals.
PRIORITY = ("kick", "snare", "clap", "tom_lo", "tom_mid", "tom_hi",
            "crash", "snare_ghost", "open_hat", "ride", "closed_hat", "hat_ghost")
SOFT_BELOW = 0.2
GAIN_FULL = 15        # a hit this much weaker than the stem's loudest


@dataclass
class Lanes:
    lead: list[int]
    counter: list[int]
    bass: list[int]
    drum: list[int]
    gains: list[int] = field(default_factory=list)   # 0..15 a bar
    styles: list[int] = field(default_factory=list)  # per-bar style byte (optional)
    folds: list[dict] = field(default_factory=list)
    collisions: list[dict] = field(default_factory=list)

    def rows(self) -> int:
        return len(self.lead)

    def interleaved(self) -> bytes:
        out = bytearray()
        for i in range(self.rows()):
            out += bytes((self.lead[i], self.counter[i], self.bass[i], self.drum[i]))
        return bytes(out)


def fold_line(notes: list[Note], voice: str, rows_per_bar: int) -> tuple[list[Note], list[dict]]:
    """Notes outside the voice's range move by whole octaves, one at a time;
    every other note keeps its pitch. Each fold is logged with its bar."""
    lo, hi = RANGES[voice]
    out, log = [], []
    for n in notes:
        m = n.midi
        while m < lo:
            m += 12
        while m > hi:
            m -= 12
        if m != n.midi:
            log.append({"voice": voice, "bar": n.row // rows_per_bar, "row": n.row,
                        "midi": n.midi, "shift": m - n.midi})
        out.append(Note(n.row, n.length, m, n.velocity, n.artic))
    return out, log


def in_range(voice: str, midi: int) -> bool:
    lo, hi = RANGES[voice]
    return lo <= midi <= hi


def lane(notes: list[Note], rows: int) -> list[int]:
    codes = [REST] * rows
    for n in sorted(notes, key=lambda n: n.row):
        if not 0 <= n.row < rows:
            continue
        codes[n.row] = (n.midi - NOTE_OFFSET) | (ARTIC if n.artic else 0)
        for r in range(n.row + 1, min(rows, n.row + n.length)):
            codes[r] = HOLD
    # A rest after a rest is the same cut; keep it so every row is explicit.
    return codes


def drum_lane(hits: list[Hit], rows: int) -> tuple[list[int], list[dict]]:
    by_row: dict[int, list[Hit]] = {}
    for h in hits:
        if 0 <= h.row < rows:
            by_row.setdefault(h.row, []).append(h)
    codes, log = [0] * rows, []
    for r, hs in by_row.items():
        hs.sort(key=lambda h: PRIORITY.index(h.cls))
        h = hs[0]
        if len(hs) > 1:
            log.append({"row": r, "played": h.cls, "dropped": [x.cls for x in hs[1:]]})
        piece = KIT.index(CLASS_PIECE[h.cls])
        codes[r] = (piece + 1) | (0x80 if h.strength < SOFT_BELOW else 0)
    return codes, log


def lay_out(song: Song, cal: dict | None = None, full_gain: bool = False) -> Lanes:
    """cal: the song's stored calibration (calibration.load), if any.
    full_gain: every bar at 15, for the calibration's own full render."""
    rpb = song.grid.rows_per_bar
    lead, f1 = fold_line(song.lead, "lead", rpb)
    counter, f2 = fold_line(song.counter, "counter", rpb)
    bass, f3 = fold_line(song.bass, "bass", rpb)
    drum, coll = drum_lane(song.drums, song.rows)
    styles = list(song.bar_style[:song.bars])
    if styles:
        pad = styles[-1]
        styles += [pad] * (-len(styles) % 4)
    return Lanes(lane(lead, song.rows), lane(counter, song.rows),
                 lane(bass, song.rows), drum, bar_gains(song, cal, full_gain),
                 styles, f1 + f2 + f3, coll)


def bar_gains(song: Song, cal: dict | None = None, full_gain: bool = False) -> list[int]:
    """A 4-bit volume a bar, padded with 15 to a multiple of 4 (the driver
    reads four at a time). With a calibration, the density-compensated gains
    (calibration.gains, #1557); without, the IR's bar_gain (15 when it has
    none)."""
    g = [GAIN_FULL] * song.bars
    if full_gain:
        pass
    elif cal is not None:
        cg = calibration.gains(cal)
        if len(cg) != song.bars:
            raise ValueError(f"{song.name}: calibration has {len(cg)} bars, the song {song.bars}")
        g = cg
    else:
        for b, v in enumerate(song.bar_gain[:song.bars]):
            g[b] = max(1, round(GAIN_FULL * v)) if v > 0.02 else 0
    return g + [GAIN_FULL] * (-len(g) % 4)


def piece_of(code: int) -> str | None:
    p = code & 0x7F
    return KIT[p - 1] if p else None


def midi_of(code: int) -> int | None:
    c = code & 0x7F
    if 70 <= c <= 125:  # soft pulse attack
        c -= 56
    return c + NOTE_OFFSET if c > HOLD else None
