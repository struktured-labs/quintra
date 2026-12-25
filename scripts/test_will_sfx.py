#!/usr/bin/env python3
"""Will tier-ups have their own sound, never the coin or victory theme.

Every banked tier plays the bank chime (#1740, sfx_play_will_bank): four quick
rising notes, a chord tone higher per tier, and a fifth when the gauge is full.
It takes CH1 at once, leaves CH2/CH3/CH4 to the music and gives CH1 back with
the sweep off. A fanfare finishes first and the chime follows it. A tier used
to reuse the coin blip (#268). SFX_WILL belongs to the mastery cap-up.
"""

import re
from pathlib import Path

from test_will_max import (
    PLAYER, LEVEL_OFFSET, WILL_OFFSET, addr, boot, clear_arena,
)


ROOT = Path(__file__).resolve().parent.parent
MUSIC_VICTORY = int(re.search(
    r"#define MUSIC_VICTORY\s+(\d+)",
    (ROOT / "src/audio/music.h").read_text(),
).group(1))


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
    assert "ch1_busy_frames > 2" in sfx
    assert "will_chime_pending = 1" in sfx

    rewards = (ROOT / "src/audio/sfx_will.c").read_text()
    figure = rewards.split("void sfx_play_will", 1)[1]
    # Pitch registers read back as 0xFF, so the climb is checked in the table.
    table = [int(n) for n in re.search(
        r"bank_freq\[8\] = \{[^\n]*\n([^}]*)\}", rewards).group(1).split(",")]
    assert table == sorted(set(table)) and len(table) == 8, table
    assert "bank_note = (u8)(tier - 1);" in rewards
    # The mastery figure is the rising sweep. It must not reuse the coin's
    # B5->E6 pair, its loud decreasing envelope, or a combat-level peak.
    assert "static const u8 will_sweep[WILL_NOTES] = { 0x55, 0x00 };" in rewards
    assert "static const u8 will_env[WILL_NOTES] = { 0x4C, 0xA1 };" in rewards
    assert "static const u16 will_freq[WILL_NOTES] = { 1547, 1964 };" in rewards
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
        seen, chimes = [], []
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
            assert 0xB2 in envelopes and 0xC4 in envelopes, envelopes
            assert envelopes.index(0xB2) < envelopes.index(0xC4)
            assert 0xD2 not in envelopes, ("coin envelope", envelopes)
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
            if pb.memory[0xFF12] != 0xC4:
                break
        else:
            raise AssertionError("the music never took CH1 back")

        # During a fanfare the chime waits, then plays.
        lock_chime(pb, chimes, addr("_sfx_will_pending"))
    finally:
        pb.stop(save=False)
    print("[will-sfx] PASS every banked tier chimes at once on CH1 alone, "
          "higher per tier; the music and the coin stay theirs")


if __name__ == "__main__":
    main()
