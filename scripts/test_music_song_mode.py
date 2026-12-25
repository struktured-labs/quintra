#!/usr/bin/env python3
"""Song mode plays a converted take row by row (#1528).

A Suno take converted by retro_chip_music keeps its own length, tempo,
pitches, counter-line, bass and drums: four one-byte lanes a row (CH2 lead,
CH1 counter-line, CH3 bass, CH4 drum), read by music.c and played by
music_fx.c. This checks the driver, with a song written into WRAM at the
title screen (the room tilemap is unused there), so it needs no song in ROM:

  * pitch, static: song_period16 is 131072 * 16 / f for C2..B2, and the
    driver's integer pitch math lands within 15 cents of equal temperament
    from C2 to G6 on the pulse voices and C1 to G5 on the wave bass;
  * tempo: rows advance on a 4.12 accumulator, 6.5 frames a row gives 40
    rows in 260 frames (a take keeps a BPM between whole frames a row);
  * loop: after its last row the song continues at its loop row;
  * voices: a note row writes the song's envelopes (NR22, NR12, NR32's level)
    and a kit piece starts the #1459/#1503 drum program (NR42 = its first
    envelope; the soft bit plays it at 5/8 volume); a bar's gain scales the
    pulses' and the kit's start volumes and the wave's samples about their
    midpoint (#1557; gain 15 is the song's own voices, byte for byte); a rest row cuts CH2,
    CH1 and CH3; a hold row leaves them ringing;
  * pitch, audible: a held lead A4 (MIDI 69) sounds at 440 Hz in the APU's
    own output, and A5 at 880 Hz;
  * LOW HP: two hearts or less leaves the tempo alone and adds a soft
    heartbeat on rows the take leaves empty (#1827).

usage: python3 scripts/test_music_song_mode.py [rom]
"""
from __future__ import annotations

import math
import re
import sys
from pathlib import Path

import numpy as np
from pyboy import PyBoy

from quintra_vignettes import reach_title

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()
FX = (ROOT / "src/audio/music_fx.c").read_text()
RATE = 48_000
LAYER_SONG, LAYER_HEART_OK, LAYER_HEART = 0x08, 0x02, 0x80
REST, HOLD = 0, 1
DR_KICK_PUNCH, DR_SNARE_CRISP = 0, 4
NR12, NR22, NR30, NR32, NR42 = 0xFF12, 0xFF17, 0xFF1A, 0xFF1C, 0xFF21
NR21 = 0xFF16
NR52 = 0xFF26
SILENT = 0x08          # #1603: volume 0 with the DAC on; 0x00 turns it off (a pop)
WAVE = (0x01, 0x23, 0x45, 0x67, 0x89, 0xAB, 0xCD, 0xEF,       # the crystal triangle
        0xFE, 0xDC, 0xBA, 0x98, 0x76, 0x54, 0x32, 0x10)


def wave_at(gain: int) -> list[int]:
    """music_fx.c song_wave_nibble on every sample: 8 + (s - 8) * gain / 15,
    as (d * gain * 17 +- 128) / 256 with C's truncating division."""
    def nib(v: int) -> int:
        d = v - 8
        x = d * gain * 17 + (-128 if d < 0 else 128)
        return 8 + int(x / 256)
    return [(nib(b >> 4) << 4) | nib(b & 0x0F) for b in WAVE]
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def addr(name: str) -> int:
    m = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not m:
        raise SystemExit(f"missing symbol {name}")
    return int(m.group(1), 16)


def note(midi: int) -> int:
    return midi - 22


def drum(piece: int, soft: bool = False) -> int:
    return (piece + 1) | (0x80 if soft else 0)


# ---------------------------------------------------------------- static
def period_table() -> list[int]:
    m = re.search(r"song_period16\[12\] = \{([^}]*)\}", FX)
    assert m, "song_period16 not found in music_fx.c"
    return [int(v) for v in re.findall(r"\d+", m.group(1))]


def song_freq(table: list[int], semis: int) -> int:
    """music_fx.c song_freq, in Python's integers."""
    octave, semis = divmod(semis, 12)
    octave += 4
    return 2048 - ((table[semis] + (1 << (octave - 1))) >> octave)


def cents(f: float, ref: float) -> float:
    return 1200 * math.log2(f / ref)


def static_checks() -> None:
    print("pitch (static)")
    table = period_table()
    want = [round(131072 * 16 / (440 * 2 ** ((m - 69) / 12))) for m in range(36, 48)]
    check(table == want, f"song_period16 is 131072*16/f for C2..B2 ({table[:3]}...)")
    worst = 0.0
    for midi in range(36, 92):                  # pulse: C2..G6
        x = song_freq(table, midi - 36)
        worst = max(worst, abs(cents(131072 / (2048 - x), 440 * 2 ** ((midi - 69) / 12))))
    check(worst < 15, f"pulse C2-G6 within 15 cents (worst {worst:.1f})")
    worst = 0.0
    for midi in range(24, 80):                  # wave: C1..G5
        x = song_freq(table, midi - 24)
        worst = max(worst, abs(cents(65536 / (2048 - x), 440 * 2 ** ((midi - 69) / 12))))
    check(worst < 15, f"wave C1-G5 within 15 cents (worst {worst:.1f})")
    lookup_tables(table)


def c_table(name: str) -> list[int]:
    m = re.search(rf"static const u(?:8|16) {name}\[(\d+)\] = \{{([^}}]*)\}}", FX)
    assert m, f"{name} not found in music_fx.c"
    vals = [int(v) for v in re.findall(r"\d+", m.group(2))]
    assert len(vals) == int(m.group(1)), f"{name}: {len(vals)} values for [{m.group(1)}]"
    return vals


def lookup_tables(table: list[int]) -> None:
    """#1669: the driver reads pitch and gain from tables; each entry must be
    what the formulas they replaced computed."""
    print("lookup tables (static)")
    period = c_table("song_period")
    bad = [s for s in range(len(period)) if period[s] != song_freq(table, s)]
    check(len(period) == 126 and not bad,
          f"song_period is song_freq for semis 0..125 ({len(period)} entries, wrong at {bad[:5]})")

    def env_vol(v: int, g: int) -> int:
        x = ((((v * g) & 0xFF) * 17 + 128) >> 8)
        return 1 if (not x and g and v) else x
    gv = c_table("song_gain_vol")
    bad = [i for i in range(256) if gv[i] != env_vol(i & 15, i >> 4)]
    check(len(gv) == 256 and not bad,
          f"song_gain_vol is vol * gain / 15 rounded, 1 at the floor ({len(gv)} entries, wrong at {bad[:5]})")
    banks = {f: re.search(r"#pragma bank (\d+)", (ROOT / f).read_text()).group(1)
             for f in ("src/audio/music_fx.c", "src/audio/music_song.c")}
    check(len(set(banks.values())) == 1,
          f"music_fx.c and music_song.c share a bank, so their plain calls are safe ({banks})")


# ------------------------------------------------------------------ ROM
class Rig:
    def __init__(self) -> None:
        self.pb = PyBoy(str(ROM), window="null", cgb=True,
                        sound_emulated=True, sound_sample_rate=RATE)
        reach_title(self.pb, ROM)
        self.a = {n: addr(n) for n in (
            "_music_playing", "_music_layers", "_music_song_bank",
            "_music_song_rows", "_music_song_ptr", "_music_song_row",
            "_music_song_count", "_music_song_loop", "_music_song_row_q12",
            "_music_song_acc", "_music_song_voice", "_music_track_id",
            "_music_song_gains", "_music_song_gain", "_music_song_bar_shift",
            "_music_song_styles", "_music_song_style",
            "_song_wave_base", "_song_wave_gain",
            "_room_tilemap", "_player")}

    def w8(self, name: str, v: int, off: int = 0) -> None:
        self.pb.memory[self.a[name] + off] = v & 0xFF

    def w16(self, name: str, v: int) -> None:
        self.w8(name, v)
        self.w8(name, v >> 8, 1)

    def r16(self, name: str) -> int:
        a = self.a[name]
        return self.pb.memory[a] | (self.pb.memory[a + 1] << 8)

    def play(self, rows: list[tuple[int, int, int, int]], q8: int, loop: int = 0,
             voice=(0x80, 0xA0, 0x40, 0x80, 0x20), gains: list[int] | None = None,
             styles: list[int] | None = None) -> None:
        """Start a WRAM song: stop the sequencer, write, then start it.
        gains: a volume a bar (after the rows), or None for none (all 15).
        styles: a style byte a bar (#1588, after the gains), or None for the
        legacy flat voices (and no stale pointer from an earlier song)."""
        self.w8("_music_playing", 0)
        buf = self.a["_room_tilemap"]
        g = gains or []
        st = styles or []
        assert len(rows) * 4 + len(g) + len(st) <= 20 * 17 and len(g) % 4 == 0 and len(st) % 4 == 0
        for i, v in enumerate(st):
            self.pb.memory[buf + len(rows) * 4 + len(g) + i] = v
        self.w16("_music_song_styles", buf + len(rows) * 4 + len(g) if styles else 0)
        self.w8("_music_song_style", 0)
        for i, row in enumerate(rows):
            for k, b in enumerate(row):
                self.pb.memory[buf + i * 4 + k] = b
        for i, v in enumerate(g):
            self.pb.memory[buf + len(rows) * 4 + i] = v
        self.w16("_music_song_gains", buf + len(rows) * 4 if gains else 0)
        self.w8("_music_song_gain", 15)
        # The song's wave as music_song_select leaves it: loaded in wave RAM,
        # kept in song_wave_base, the RAM at gain 15 (#1557).
        self.pb.memory[NR30] = 0x00
        for i, b in enumerate(WAVE):
            self.pb.memory[0xFF30 + i] = b
            self.w8("_song_wave_base", b, i)
        self.pb.memory[NR30] = 0x80
        self.w8("_song_wave_gain", 15)
        self.w8("_music_song_bar_shift", 4)           # 16 rows a bar
        self.w8("_music_song_bank", 0)
        self.w16("_music_song_rows", buf)
        self.w16("_music_song_ptr", buf)
        self.w16("_music_song_row", 0)
        self.w16("_music_song_count", len(rows))
        self.w16("_music_song_loop", loop)
        self.w16("_music_song_row_q12", q8 << 4)     # the tests speak 8.8
        self.w16("_music_song_acc", q8 << 4)         # the first row plays at once
        for k, v in enumerate(voice):
            self.w8("_music_song_voice", v, k)
        self.w8("_music_track_id", 0x7E)
        self.w8("_music_layers", LAYER_SONG | LAYER_HEART_OK)
        self.w8("_music_playing", 1)

    def row(self) -> int:
        return self.r16("_music_song_row")

    def until_row(self, target: int, limit: int = 600) -> int:
        for n in range(limit):
            if self.row() == target:
                return n
            self.pb.tick(1)
        raise AssertionError(f"row {target} never came (at {self.row()})")


def tempo_and_loop(rig: Rig) -> None:
    print("tempo and loop")
    rig.play([(HOLD, HOLD, HOLD, 0)] * 64, q8=0x0680)
    rig.until_row(1)
    start = rig.row()
    rig.pb.tick(260)
    got = rig.row() - start
    check(abs(got - 40) <= 1, f"6.5 frames a row: {got} rows in 260 frames (want 40)")

    rig.play([(HOLD, HOLD, HOLD, 0)] * 8, q8=0x0300, loop=2)
    seen = []
    for _ in range(60):
        rig.pb.tick(1)
        if not seen or seen[-1] != rig.row():
            seen.append(rig.row())
    after7 = seen[seen.index(7) + 1] if 7 in seen[:-1] else None
    check(after7 == 2, f"after row 7 the song continues at loop row 2 ({seen[:14]})")

    rig.pb.memory[rig.a["_player"] + 2] = 0   # hp 0 reads as no run: no heartbeat
    rig.play([(HOLD, HOLD, HOLD, 0)] * 64, q8=0x0800)
    rig.until_row(1)
    hp = rig.a["_player"] + 2
    rig.pb.memory[hp] = 4                # two hearts: MUSIC_LOW_HP
    start = rig.row()
    beats, last = [], None
    for _ in range(320):
        rig.pb.tick()
        env = rig.pb.memory[NR42]
        if env != last and env & 0x0F == 2:      # the heartbeat's own envelope
            beats.append((rig.row() - 1, env >> 4))
        last = env
    got = rig.row() - start
    check(abs(got - 40) <= 1, f"LOW HP keeps the tempo: {got} rows in 320 frames (want 40)")
    check(len(beats) >= 6 and all(row & 5 == 5 for row, _ in beats),
          f"and beats softly on empty rows: {beats}")
    rig.pb.memory[hp] = 0


def voices(rig: Rig) -> None:
    print("voices")
    rows = [
        (note(69), note(64), note(45), drum(DR_KICK_PUNCH)),
        (HOLD, HOLD, HOLD, 0),
        (REST, REST, REST, drum(DR_SNARE_CRISP, soft=True)),
        (HOLD, HOLD, HOLD, 0),
    ] * 4
    rig.play(rows, q8=0x0C00, voice=(0x80, 0xA0, 0x40, 0x70, 0x20))
    rig.until_row(1)
    m = rig.pb.memory
    check(m[NR22] == 0xA0, f"a lead note writes the song's NR22 (0x{m[NR22]:02X})")
    check(m[NR12] == 0x70, f"a counter note writes the song's NR12 (0x{m[NR12]:02X})")
    check(m[NR32] & 0x60 == 0x20, f"a bass note writes the song's wave level (NR32 0x{m[NR32]:02X})")
    check(m[NR42] == 0xF1, f"a kick lane byte starts the kit's punch kick (NR42 0x{m[NR42]:02X})")
    rig.until_row(2)
    check(m[NR22] == 0xA0 and m[NR12] == 0x70, "a hold row leaves CH2 and CH1 as they were")
    rig.until_row(3)
    check(m[NR22] == SILENT and m[NR12] == SILENT and m[NR32] & 0x60 == 0,
          f"a rest row cuts CH2, CH1 and CH3 (NR22 {m[NR22]:02X} NR12 {m[NR12]:02X} NR32 {m[NR32]:02X})")
    check(m[NR52] & 0x03 == 0x03,
          f"a rest keeps CH1 and CH2 on, DACs powered: no pop (NR52 0x{m[NR52]:02X})")
    check((m[NR42] >> 4) == 7, f"a soft snare plays at 5/8 volume (NR42 0x{m[NR42]:02X}, crisp is 0xC1)")


def expressive(rig: Rig) -> None:
    """#1588 (Melody v3 driver): a song with a style table takes its lead
    duty and sustain pace from the bar's style byte; bit 7 on a lead note is
    staccato (pace 3, cut after 5 frames); on a bass note a chug (cut after 7)."""
    print("expressive")
    ART = 0x80
    rows = [
        (note(69), REST, note(45) | ART, 0),
        (HOLD, HOLD, HOLD, 0),
        (HOLD, HOLD, HOLD, 0),
        (HOLD, HOLD, HOLD, 0),
        (note(71) | ART, HOLD, HOLD, 0),
    ] + [(HOLD, HOLD, HOLD, 0)] * 11
    # Style 0x85: lead 50% duty, sustain pace index 1 (pace 7), vibrato on.
    rig.play(rows * 2, q8=0x0C00, voice=(0x40, 0xA0, 0x40, 0x70, 0x20), styles=[0x85] * 4)
    m = rig.pb.memory
    rig.until_row(1)
    check(m[NR21] & 0xC0 == 0x80, f"the bar's style sets the lead duty, not the song's (NR21 0x{m[NR21]:02X})")
    check(m[NR22] == 0xA7, f"the style's sustain pace 7 on a held lead note (NR22 0x{m[NR22]:02X})")
    check(m[NR32] & 0x60 == 0x20, f"a chugged bass note sounds (NR32 0x{m[NR32]:02X})")
    rig.pb.tick(8)
    check(m[NR32] & 0x60 == 0, f"the bass chug is cut after 7 frames (NR32 0x{m[NR32]:02X})")
    check(m[NR22] == 0xA7, "a held lead note is not cut")
    rig.until_row(5)
    check(m[NR22] == 0xA3, f"a staccato lead note decays at pace 3 (NR22 0x{m[NR22]:02X})")
    rig.pb.tick(6)
    check(m[NR22] == SILENT and m[NR52] & 0x02,
          f"a staccato lead note is cut after 5 frames, DAC on (NR22 0x{m[NR22]:02X} NR52 0x{m[NR52]:02X})")
    # The same rows without a style table keep the legacy voices.
    rig.play(rows * 2, q8=0x0C00, voice=(0x40, 0xA0, 0x40, 0x70, 0x20))
    rig.until_row(1)
    check(m[NR21] & 0xC0 == 0x40 and m[NR22] == 0xA0,
          f"no style table: the song's own duty and flat envelope (NR21 0x{m[NR21]:02X} NR22 0x{m[NR22]:02X})")


def soft_pulses(rig: Rig) -> None:
    ART = 0x80
    rows = [((note(69) + 56) | ART, note(64) + 56, note(45), 0)]
    rows += [(HOLD, HOLD, HOLD, 0)] * 31
    rig.play(rows, q8=0x0C00, voice=(0x40, 0xA0, 0x40, 0x70, 0x20), styles=[0x85] * 4)
    rig.until_row(1)
    m = rig.pb.memory
    check(m[NR22] == 0x83, "soft lead keeps articulation and drops two volume steps")
    check(m[NR12] == 0x43, "soft counter drops three volume steps")
    rig.pb.tick(6)
    check(m[NR22] == SILENT, "soft staccato lead still cuts after five frames")


def dynamics(rig: Rig) -> None:
    print("dynamics (a gain a bar)")
    bar = [(note(69), note(64), note(45), drum(DR_KICK_PUNCH))] + [(HOLD, HOLD, HOLD, 0)] * 15
    rig.play(bar * 4, q8=0x0300, voice=(0x80, 0xA0, 0x40, 0x70, 0x20), gains=[15, 6, 1, 0])
    m = rig.pb.memory
    def wave_ram() -> list[int]:
        """Wave RAM as stored. While CH3 plays, a read returns the sample
        being played (every address alike), so stop the DAC to read it, as
        the cart does to write it; the next bar's bass note retriggers CH3."""
        m[NR30] = 0x00
        got = [m[0xFF30 + i] for i in range(16)]
        m[NR30] = 0x80
        return got
    rig.until_row(1)
    check(m[NR22] == 0xA0 and m[NR12] == 0x70 and m[NR32] & 0x60 == 0x20 and m[NR42] == 0xF1,
          f"gain 15 plays the song's own voices (NR22 {m[NR22]:02X} NR12 {m[NR12]:02X} "
          f"NR32 {m[NR32]:02X} NR42 {m[NR42]:02X})")
    check(wave_ram() == list(WAVE), f"gain 15 keeps the song's wave byte for byte ({wave_ram()})")
    rig.until_row(17)
    # 10 x 6 / 15 = 4, 7 x 6 / 15 = 2.8 -> 3; 15 x 6 / 15 = 6 for the kick.
    check(m[NR22] == 0x40 and m[NR12] == 0x30 and m[NR32] & 0x60 == 0x20,
          f"gain 6 scales the pulses, the wave keeps its level (NR22 {m[NR22]:02X} NR12 "
          f"{m[NR12]:02X} NR32 {m[NR32]:02X})")
    check(wave_ram() == wave_at(6) and wave_ram() != list(WAVE),
          f"gain 6 scales the wave's samples about the midpoint (#1557: {wave_ram()} "
          f"want {wave_at(6)})")
    check((m[NR42] >> 4) == 6, f"gain 6 scales the kick's start volume to 6 (#1557: NR42 0x{m[NR42]:02X})")
    rig.until_row(33)
    check(m[NR22] == 0x10 and m[NR32] & 0x60 == 0x20 and wave_ram() == wave_at(1),
          f"gain 1 leaves the lead at volume 1 and the wave near flat (NR22 {m[NR22]:02X} "
          f"NR32 {m[NR32]:02X} wave {wave_ram()})")
    check((m[NR42] >> 4) == 1, f"gain 1 plays the kick at volume 1 (NR42 0x{m[NR42]:02X})")
    check((m[NR12] >> 4) == 1,
          f"gain 1 keeps the counter (volume 7) at 1, not silent (#1557: NR12 0x{m[NR12]:02X})")
    rig.until_row(49)
    check(m[NR22] == SILENT and m[NR12] == SILENT and m[NR32] & 0x60 == 0 and m[NR52] & 0x03 == 0x03,
          f"gain 0 is silent, DACs on (NR22 {m[NR22]:02X} NR12 {m[NR12]:02X} NR32 {m[NR32]:02X} NR52 {m[NR52]:02X})")
    # Back to full: the wave comes back exactly.
    rig.play(bar * 4, q8=0x0300, voice=(0x80, 0xA0, 0x40, 0x70, 0x20), gains=[6, 15, 15, 15])
    rig.until_row(17)
    check(wave_ram() == list(WAVE), f"a bar back at 15 restores the wave byte for byte ({wave_ram()})")


def expr_frame_writes() -> tuple[int, int]:
    """music_song_expr_frame's NR23 and NR24 writes (the vibrato), as offsets
    from the function, read from the listing so a rebuild can't stale them.
    The registers are write-only, so a hook there is the only way to see
    the period the driver actually writes."""
    lst = (ROOT / "obj/src/audio/music_fx.lst").read_text().splitlines()
    start = next(i for i, l in enumerate(lst) if "_music_song_expr_frame::" in l)
    base = int(lst[start].split()[0], 16)
    offs = {}
    in_vibrato = False
    for l in lst[start + 1:]:
        # The pitch scoop has a distinct, earlier NR23/NR24 pair.
        if "if (song_vib_active)" in l:
            in_vibrato = True
        if "; Function " in l:
            break
        for reg in ("NR23", "NR24"):
            if f"ldh\t(_{reg}_REG" in l and in_vibrato and reg not in offs:
                offs[reg] = int(l.split()[0], 16) - base
    assert set(offs) == {"NR23", "NR24"}, f"vibrato writes not found in the listing: {offs}"
    return offs["NR23"], offs["NR24"]


VIB_CENTS = 15.5      # #1617: the swing at D5 with the old fixed +/-2


def vibrato_depth(rig: Rig) -> None:
    """#1617: the lead vibrato swings a constant depth in cents, not a fixed
    register step that is ten times wider on high notes than on low ones.
    Each note's swing must be +/-15.5 cents within half a register unit (the
    finest step that note has)."""
    print("vibrato depth (cents)")
    fn = addr("_music_song_expr_frame")
    bank = fn >> 16                      # a plain (not BANKED) call since #1669
    o23, o24 = expr_frame_writes()
    seen: list[int] = []
    lo = [0]

    def on23(_c):
        lo[0] = rig.pb.register_file.A

    def on24(_c):
        seen.append(lo[0] | ((rig.pb.register_file.A & 7) << 8))

    base = fn & 0xFFFF
    rig.pb.hook_register(bank, base + o23, on23, None)
    rig.pb.hook_register(bank, base + o24, on24, None)
    try:
        for midi in (52, 60, 64, 69, 74, 79, 84, 89, 93):
            rig.play([(note(midi), REST, REST, 0)] + [(HOLD, REST, REST, 0)] * 40,
                     q8=0x0800, voice=(0x80, 0xF0, 0x40, 0x00, 0x00), styles=[0x85] * 4)
            rig.until_row(1)
            seen.clear()
            rig.pb.tick(60)                  # 11 frames' delay + four 12-frame cycles
            if len(seen) < 36:
                check(False, f"MIDI {midi}: the vibrato wrote the period only {len(seen)} times")
                continue
            hi_x, lo_x = max(seen), min(seen)
            half = cents(2048 - lo_x, 2048 - hi_x) / 2
            unit = 1200 / math.log(2) / (2048 - (hi_x + lo_x) / 2)
            check(abs(half - VIB_CENTS) <= unit / 2 + 0.5,
                  f"MIDI {midi}: vibrato +/-{half:.1f} cents (want {VIB_CENTS} "
                  f"within {unit / 2 + 0.5:.1f}; period {lo_x}..{hi_x})")
    finally:
        rig.pb.hook_deregister(bank, base + o23)
        rig.pb.hook_deregister(bank, base + o24)


def audible_pitch(rig: Rig) -> None:
    print("pitch (audible)")
    for midi, hz in ((69, 440.0), (81, 880.0)):
        rig.play([(note(midi), REST, REST, 0)] + [(HOLD, REST, REST, 0)] * 80,
                 q8=0x0800, voice=(0x80, 0xF0, 0x40, 0x00, 0x00))
        rig.until_row(2)
        frames = []
        for _ in range(30):
            rig.pb.tick(1)
            frames.append(np.asarray(rig.pb.sound.ndarray, dtype=np.float64).copy())
        audio = np.concatenate(frames).reshape(-1, 2).mean(axis=1)
        audio -= audio.mean()
        spec = np.abs(np.fft.rfft(audio * np.hanning(len(audio))))
        freqs = np.fft.rfftfreq(len(audio), 1 / RATE)
        band = (freqs > 100) & (freqs < 4000)
        peak = float(freqs[band][np.argmax(spec[band])])
        check(abs(cents(peak, hz)) < 25,
              f"lead MIDI {midi} sounds at {peak:.1f} Hz (want {hz:.0f})")


def main() -> int:
    static_checks()
    rig = Rig()
    try:
        tempo_and_loop(rig)
        voices(rig)
        expressive(rig)
        vibrato_depth(rig)
        soft_pulses(rig)
        dynamics(rig)
        audible_pitch(rig)
    finally:
        rig.pb.stop(save=False)
    if failures:
        print(f"[song-mode] FAIL {len(failures)}: {failures}")
        return 1
    print("[song-mode] PASS song mode walks, loops, keeps tempo, plays the kit and real pitches")
    return 0


if __name__ == "__main__":
    sys.exit(main())
