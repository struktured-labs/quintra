#!/usr/bin/env python3
"""Will tier-ups have their own sound: low, soft, once, never the coin's.

Every banked tier plays the bank cue (sfx_play_will_bank): a figure that starts
higher per tier and says more when the gauge is full. It takes CH1 at once,
leaves CH2/CH3/CH4 to the music and gives CH1 back with the sweep off. A
fanfare finishes first and the cue follows it. A tier used to reuse the coin
blip (#268). SFX_WILL belongs to the mastery cap-up.

It climbed to C#8, 4.4 kHz, and players called it shrill (#1901). So this test
records the cartridge's CH1 and holds everything on the path under LIMIT:
  * each tier: one call, the notes of bank_freq in order, none over LIMIT,
    little of the energy above 2 kHz, and a note that swells in;
  * the mastery cap-up, sweep and all;
  * the Limitless power-up's stored tier plays the same cue;
  * a gauge that stays full makes no sound;
  * the two figures WILL_CUE does not select keep to LIMIT too.
"""

import re
from pathlib import Path

import numpy as np

from test_will_max import (
    PLAYER, LEVEL_OFFSET, WILL_OFFSET, addr, boot, clear_arena,
)


ROOT = Path(__file__).resolve().parent.parent
MUSIC_VICTORY = int(re.search(
    r"#define MUSIC_VICTORY\s+(\d+)",
    (ROOT / "src/audio/music.h").read_text(),
).group(1))


LIMIT = 700          # Hz: the highest note anything on this path may sound
RATE = 48000


def will_source():
    """sfx_will.c's figures: {WILL_CUE: four rows of Hz}, and the selected one."""
    src = (ROOT / "src/audio/sfx_will.c").read_text()
    chosen = int(re.search(r"#define WILL_CUE (\d)", src).group(1))
    figures = {}
    for cue, table in enumerate(re.findall(
            r"bank_freq\[4 \* BANK_ROW\] = \{(.*?)\n\};", src, re.S), 1):
        rows = [[int(n) for n in re.findall(r"\d+", line.split("//")[0])]
                for line in table.strip().splitlines()]
        assert len(rows) == 4 and all(len(row) == 6 and not row[-1] for row in rows), rows
        figures[cue] = [[131072 / (2048 - n) for n in row if n] for row in rows]
    return figures, chosen


def record(pb, frames, each=None):
    """CH1 alone, `frames` long, as the cartridge plays it."""
    out = []
    for k in range(frames):
        pb.memory[PLAYER + 15] = 200
        pb.memory[PLAYER + 2] = 20
        pb.memory[0xFF25] = 0x11
        if each:
            each(k)
        pb.tick()
        if pb.sound.ndarray.size:
            # 800 samples a frame; an 801st can be a stale one, a click a frame
            # (as in test_floor_cues.py), and a click has its peak at once.
            out.append(pb.sound.ndarray[:800].copy())
    pb.memory[0xFF25] = 0xFF
    wave = np.concatenate(out).astype(float).mean(axis=1)
    return wave - wave.mean()


def listen(wave):
    """(notes heard in order, share of the energy over 2 kHz, ms to the peak)."""
    step = RATE // 100
    level = np.array([np.ptp(wave[i:i + step]) for i in range(0, len(wave) - step, step)])
    on = np.flatnonzero(level > level.max() * 0.15)
    wave = wave[on[0] * step:(on[-1] + 1) * step]
    level = level[on[0]:on[-1] + 1]
    power = np.abs(np.fft.rfft(wave * np.hanning(len(wave)))) ** 2
    freq = np.fft.rfftfreq(len(wave), 1 / RATE)
    notes, size = [], RATE // 20
    for i in range(0, len(wave) - size, size // 3):
        part = np.abs(np.fft.rfft(wave[i:i + size] * np.hanning(size), RATE))
        part[:90] = 0
        hz = int(part.argmax())
        if not notes or abs(notes[-1] - hz) > hz * 0.04:
            notes.append(hz)
    return (notes, power[freq > 2000].sum() / power[freq > 60].sum(),
            10 * int(np.flatnonzero(level >= level.max() * 0.9)[0]))


def sounds_warm(name, wave, want=None):
    notes, high, attack = listen(wave)
    assert max(notes) <= LIMIT, f"{name} sounds {max(notes)} Hz, over {LIMIT}: {notes}"
    assert high < 0.2, f"{name}: {high:.0%} of the energy is over 2 kHz"
    assert attack >= 20, f"{name} strikes ({attack} ms to its peak)"
    if want:
        heard = [hz for hz in want if any(abs(n - hz) < hz * 0.04 for n in notes)]
        assert heard == want, f"{name}: heard {notes}, want {[round(w) for w in want]}"
    print(f"[will-sfx] {name}: {notes} Hz, {high:.0%} over 2 kHz, {attack} ms to its peak")


def sfx_ids():
    body = (ROOT / "src/audio/sfx.h").read_text().split("enum {", 1)[1]
    body = body.split("};", 1)[0]
    ids = {}
    number = 0
    for raw in body.splitlines():
        line = raw.split("//", 1)[0].strip().rstrip(",")
        if not line:
            continue
        if "=" in line:
            name, value = (part.strip() for part in line.split("=", 1))
            number = int(value, 0)
        else:
            name = line
        ids[name] = number
        number += 1
    return ids


def structural_contract():
    sfx = (ROOT / "src/audio/sfx.c").read_text()
    header = (ROOT / "src/audio/sfx.h").read_text()
    will = (ROOT / "src/game/will_support.c").read_text()
    victory = (ROOT / "src/game/victory.c").read_text()
    room = (ROOT / "src/game/room.c").read_text()
    puzzle = (ROOT / "src/game/puzzle.c").read_text()

    assert "SFX_WILL," in header
    assert "sfx_play_will_bank();" in will
    assert "SFX_COIN" not in will, "a Will tier-up plays the coin sound again"
    assert "SFX_PUZZLE" not in will
    assert "music_play_victory" not in will
    assert "music_play_victory();" in victory
    assert "music_play_victory();" in room
    assert "sfx_play(SFX_PUZZLE);" in puzzle

    voice = sfx.split("case SFX_WILL:", 1)[1].split("default:", 1)[0]
    assert "sfx_play_will();" in voice
    assert "NR2" not in voice, "Will power-up rewrote the music lead"
    assert "ch4(" not in voice, "Will power-up took the noise channel"
    assert "melody_lock(" not in voice, "Will power-up locked out combat SFX"
    assert "sfx_ch1_busy > 2" in sfx
    assert "will_chime_pending = 1" in sfx

    rewards = (ROOT / "src/audio/sfx_will.c").read_text()
    figure = rewards.split("void sfx_play_will", 1)[1]
    figures, chosen = will_source()
    assert sorted(figures) == [1, 2, 3] and chosen in figures
    for cue, rows in figures.items():
        assert max(map(max, rows)) <= LIMIT, (cue, rows)
        assert all(row == sorted(row) for row in rows), ("a figure falls", cue, rows)
        assert rows[0][0] < rows[1][0] < rows[2][0], ("tiers do not rise", cue, rows)
        assert len(rows[3]) > max(map(len, rows[:3])), ("full says no more", cue, rows)
    powerup = (ROOT / "src/game/powerup.c").read_text()
    assert "sfx_play_will();" not in powerup, "a stored tier plays the mastery fanfare"
    # The mastery figure is the rising sweep. It must not reuse the coin's
    # B5->E6 pair, its loud decreasing envelope, or a combat-level peak.
    assert "static const u8 will_sweep[WILL_NOTES + 2] = { 0x56, 0x00, " in rewards
    assert "static const u8 will_env[WILL_NOTES + 2] = { 0x4C, 0xA3, " in rewards
    assert "static const u16 will_freq[WILL_NOTES + 2] = { 1547, 1798, " in rewards
    assert "sfx_claim_channels(WILL_CLAIM, 0);" in figure
    assert "#define WILL_CLAIM 34" in rewards
    assert "1915" not in figure and "0xD2" not in figure
    assert "NR2" not in figure and "NR4" not in figure


def release(pb):
    for button in ("a", "b", "start", "select", "up", "down", "left", "right"):
        pb.button_release(button)


def arm(pb, level, charge, owned):
    pb.memory[PLAYER + 1] = 20
    pb.memory[PLAYER + 2] = 20
    pb.memory[PLAYER + 15] = 200
    pb.memory[PLAYER + 20] = 0
    pb.memory[PLAYER + 44] = owned
    pb.memory[PLAYER + LEVEL_OFFSET] = level
    pb.memory[PLAYER + WILL_OFFSET] = charge
    pb.memory[addr("_will_charge_fraction")] = 39


def bank(pb, level):
    """Bank one tier from `level`. Returns the frame-by-frame CH1 state."""
    arm(pb, level, 89 + 30 * level, 7)
    trace = []
    for _ in range(60):
        pb.memory[PLAYER + 15] = 200
        pb.memory[PLAYER + 2] = 20
        pb.tick()
        trace.append((pb.memory[PLAYER + LEVEL_OFFSET],
                      pb.memory[addr("_sfx_will_active")],
                      pb.memory[0xFF10] & 0x7F, pb.memory[0xFF12]))
    assert trace[-1][0] == level + 1, f"tier {level + 1} did not bank"
    return trace


def calm(pb, frames):
    for _ in range(frames):
        pb.memory[PLAYER + 15] = 200
        pb.memory[PLAYER + 2] = 20
        pb.memory[PLAYER + WILL_OFFSET] = 0
        pb.tick()


def lock_chime(pb, chimes, owed):
    """clear_arena() with a body in the room replays the room-clear figure,
    which locks the melody: a bank inside it is held, not lost."""
    from test_will_max import ENTITIES, ENTITY_SIZE
    from test_picsean_tide_vortex import COUNT, make_crawler
    make_crawler(pb, 10, 120, 40, hp=1)
    pb.memory[COUNT] = 1
    calm(pb, 4)
    for i in range(32 * ENTITY_SIZE):
        pb.memory[ENTITIES + i] = 0
    pb.memory[COUNT] = 0
    calm(pb, 4)
    chimes.clear()
    arm(pb, 0, 89, 7)
    held = heard = False
    for _ in range(200):
        pb.memory[PLAYER + 15] = 200
        pb.memory[PLAYER + 2] = 20
        pb.tick()
        held |= bool(pb.memory[owed])
        heard |= bool(held and pb.memory[addr("_sfx_will_active")])
    assert held, "the bank did not wait for the fanfare"
    assert heard and not pb.memory[owed], "the held chime was dropped"


def main():
    structural_contract()
    ids = sfx_ids()
    pb = boot(0)
    try:
        clear_arena(pb)
        release(pb)
        seen, chimes, capups = [], [], []
        figures, chosen = will_source()
        block = (ROOT / "src/audio/sfx_will.c").read_text().split(
            "#if WILL_CUE == 1", 1)[1].split("#endif")[0]
        block = re.split(r"#elif[^\n]*|#else", block)[chosen - 1]
        swell, ring = (int(re.search(rf"BANK_{n}\s+(0x\w+)", block).group(1), 16)
                       for n in ("SWELL", "RING"))
        music = addr("_music_track_id")
        def hook(name, call):
            at = addr(name)
            pb.hook_register(at >> 16, at & 0xFFFF, call, None)

        hook("_sfx_play", lambda _: seen.append(pb.register_file.A))
        before = pb.memory[music]
        # clear_arena() trips the room-clear arpeggio, whose melody lock
        # holds the chime back. Let it finish.
        calm(pb, 120)
        hook("_sfx_play_will_bank", lambda _: chimes.append(1))
        lengths = []
        for level in range(4):
            seen.clear()
            chimes.clear()
            trace = bank(pb, level)
            assert len(chimes) == 1, f"tier {level + 1} chimed {len(chimes)}x"
            for bad in ("SFX_COIN", "SFX_PUZZLE", "SFX_WILL"):
                assert ids[bad] not in seen, (f"tier {level + 1} played {bad}",
                                              seen)
            at = next(i for i, t in enumerate(trace) if t[0] == level + 1)
            on = [i for i, t in enumerate(trace) if t[1]]
            assert on and on[0] <= at + 1, (
                f"tier {level + 1} chimed {on[:1]}, banked at frame {at}")
            assert all(t[2] == 0 for t in trace[at + 1:at + 24]), (
                "the chime left a sweep on CH1", trace[at:at + 24])
            envelopes = [t[3] for t in trace[at:at + 40]]
            assert swell in envelopes and ring in envelopes, envelopes
            assert envelopes.index(swell) < envelopes.index(ring)
            assert max(swell >> 4, ring >> 4) <= 12, "louder than a shot"
            lengths.append(on[-1] - on[0])
            print(f"[will-sfx] tier {level + 1}: chime at once, "
                  f"{lengths[-1]} frames to the ring")
        assert lengths[3] > max(lengths[:3]), (
            "a full gauge does not get its extra note", lengths)
        assert pb.memory[music] == before, "a Will bank changed the music track"
        assert pb.memory[music] != MUSIC_VICTORY
        assert not pb.memory[addr("_sfx_will_active")], "the chime never ended"
        # The claim is over, so the score's next CH1 note replaces the ring.
        for _ in range(600):
            calm(pb, 1)
            if pb.memory[0xFF12] != ring:
                break
        else:
            raise AssertionError("the music never took CH1 back")

        # What the player hears: the cartridge's own CH1, recorded.
        hook("_sfx_play_will", lambda _: capups.append(1))
        for level in range(4):
            calm(pb, 60)
            chimes.clear()
            arm(pb, level, 89 + 30 * level, 7)
            wave = record(pb, 36)
            assert len(chimes) == 1, f"tier {level + 1} chimed {len(chimes)}x"
            sounds_warm(f"tier {level + 1}" if level < 3 else "full gauge", wave,
                        figures[chosen][level])
        # The gauge is full and stays so: no strobe, notice or timer sounds.
        calls = len(seen), len(chimes), len(capups)
        for _ in range(300):
            pb.memory[PLAYER + 15] = 200
            pb.memory[PLAYER + 2] = 20
            pb.tick()
        assert (len(seen), len(chimes), len(capups)) == calls, "a full gauge makes a sound"

        # Limitless hands out a tier every two seconds while there is none.
        calm(pb, 60)
        chimes.clear()
        capups.clear()
        arm(pb, 0, 0, 7)
        pb.memory[addr("_powerup_id")] = 2
        pb.memory[addr("_powerup_ticks")] = 200
        begun = []

        def limitless(k):
            pb.memory[PLAYER + WILL_OFFSET] = 0     # the bar itself stays empty
            if chimes and not begun:
                begun.append(k - 1)
        wave = record(pb, 200, limitless)
        assert pb.memory[PLAYER + LEVEL_OFFSET] == 1, "Limitless stored no tier"
        assert (len(chimes), len(capups)) == (1, 0), (chimes, capups)
        at = begun[0] * len(wave) // 200
        sounds_warm("Limitless", wave[at:at + RATE * 6 // 10], figures[chosen][0])
        pb.memory[addr("_powerup_ticks")] = 1
        calm(pb, 90)

        # The mastery cap-up, asked for as a level-up does.
        def mastery(k):
            pb.memory[PLAYER + WILL_OFFSET] = 0
            if k == 2:
                pb.memory[addr("_sfx_will_pending")] = 1
        capups.clear()
        wave = record(pb, 46, mastery)
        assert len(capups) == 1, f"the cap-up played {len(capups)}x"
        sounds_warm("mastery cap-up", wave)

        # During a fanfare the chime waits, then plays.
        lock_chime(pb, chimes, addr("_sfx_will_pending"))
    finally:
        pb.stop(save=False)
    print("[will-sfx] PASS every banked tier chimes at once on CH1 alone, "
          "higher per tier and never over "
          f"{LIMIT} Hz; the music and the coin stay theirs")


if __name__ == "__main__":
    main()
