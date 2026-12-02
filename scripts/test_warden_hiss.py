#!/usr/bin/env python3
"""Regression for #192: no surf-like CH4 hiss after the stage-1 Warden.

Kill the required Crystal Caverns Warden Sentinel and its escorts, then
sample the noise channel for ~4 s while the explore kit returns. Before the
fix, Crystal's strong drum was low-clock 15-bit noise (NR43 0x35, s=3) on a
~156 ms decay (NR42 0x52); with the hits landing every two rows it read as a
soft "shh" wash, like surf, right as the room cleared. The kit must still
play, but as a bright, tight hit rather than a low 15-bit bed.

Set WARDEN_HISS_WAV=/path/out.wav to also dump the post-clear PCM.
"""
import os
import sys
import wave
from pathlib import Path

from quintra_topology import dungeon_size, mission_graph
from test_stage_archetypes import EN, PL, addr, generated_room, put16

SEED = 0x51A70000
ENTITY_SIZE = 28
ENT_PROJECTILE, ENT_ENEMY = 1, 2
ENEMY_STONE_SENTINEL = 1
MUSIC_CONTEXT_MINIBOSS = 3
WINDOW = 240  # ~4 s after the room clears
NR42, NR43, NR52 = 0xFF21, 0xFF22, 0xFF26
SAMPLE_RATE = 48_000


def slot(i):
    return EN + i * ENTITY_SIZE


def live_enemies(pb):
    return [slot(i) for i in range(32)
            if pb.memory[slot(i)] == ENT_ENEMY and pb.memory[slot(i) + 1] & 1]


def keep_hero_safe(pb):
    pb.memory[PL + 2] = 200
    pb.memory[PL + 15] = 120


def lethal_shot(pb, target):
    """Overlap a one-damage player shot with a 1-HP enemy."""
    shot = next(slot(i) for i in range(32)
                if slot(i) != target and pb.memory[slot(i)] == 0)
    for n in range(ENTITY_SIZE):
        pb.memory[shot + n] = 0
    pb.memory[shot] = ENT_PROJECTILE
    pb.memory[shot + 1] = 0x13  # active | alive | player projectile
    for off in (3, 4, 7, 8):
        pb.memory[shot + off] = pb.memory[target + off]
    pb.memory[shot + 12] = 28
    pb.memory[shot + 14] = 4
    pb.memory[shot + 16] = 90
    pb.memory[shot + 25] = 0x77
    pb.memory[shot + 26] = 80
    pb.memory[target + 1] |= 0x04  # on-screen so collision runs
    pb.memory[target + 14] = 1


def is_wash(nr42, nr43):
    """Low-clock 15-bit noise left to ring for >= ~125 ms."""
    volume, rising, pace = nr42 >> 4, nr42 & 0x08, nr42 & 0x07
    fifteen_bit, shift = not nr43 & 0x08, nr43 >> 4
    return (fifteen_bit and shift >= 3 and not rising and pace
            and volume * pace >= 8)


def main():
    warden = mission_graph(dungeon_size(0), SEED, 0)["warden"]
    context = addr("_music_context")
    result = {}

    def probe(pb, _tiles):
        sentinel = next((e for e in live_enemies(pb)
                         if pb.memory[e + 17] == ENEMY_STONE_SENTINEL
                         and pb.memory[e + 14] >= 40), None)
        assert sentinel is not None, "no stage-1 Warden Sentinel in its cell"
        put16(pb, PL + 9, 40)
        put16(pb, PL + 11, 64)
        for _ in range(45):
            keep_hero_safe(pb)
            pb.tick()
        assert pb.memory[context] == MUSIC_CONTEXT_MINIBOSS, (
            f"Warden fight did not reach the miniboss mix: "
            f"context={pb.memory[context]}")

        # Sentinel first, then each escort, as a real clear would end.
        for _ in range(12):
            foes = live_enemies(pb)
            if not foes:
                break
            target = sentinel if sentinel in foes else foes[0]
            lethal_shot(pb, target)
            for _ in range(30):
                keep_hero_safe(pb)
                pb.tick()
                if target not in live_enemies(pb):
                    break
        assert not live_enemies(pb), "Warden room did not clear"

        samples, pcm = [], []
        for _ in range(WINDOW):
            keep_hero_safe(pb)
            pb.tick()
            samples.append((pb.memory[NR42], pb.memory[NR43],
                            bool(pb.memory[NR52] & 0x08)))
            frame = pb.sound.ndarray
            if frame.size:
                pcm.append(frame.copy())
        result["samples"] = samples
        result["pcm"] = pcm
        result["context"] = pb.memory[context]

    generated_room(0, SEED, probe=probe, local_room=warden)

    samples = result["samples"]
    assert result["context"] != MUSIC_CONTEXT_MINIBOSS, (
        "music stayed in the miniboss context after the room cleared")
    on = [(a, b) for a, b, ch4 in samples if ch4]
    wash = [(a, b) for a, b in on if is_wash(a, b)]
    timbres = sorted({b for _a, b in on})
    print(f"post-clear CH4 on {len(on)}/{WINDOW} frames; "
          f"wash frames {len(wash)}; NR43 seen "
          + " ".join(f"{t:02X}" for t in timbres))

    out = os.environ.get("WARDEN_HISS_WAV")
    if out and result["pcm"]:
        import numpy as np
        pcm16 = (np.concatenate(result["pcm"]).astype(np.int16) << 8)
        with wave.open(out, "wb") as stream:
            stream.setnchannels(2)
            stream.setsampwidth(2)
            stream.setframerate(SAMPLE_RATE)
            stream.writeframes(pcm16.astype("<i2").tobytes())
        print(f"wrote {out}")

    # The kit must still come back: this is a timbre fix, not a mute.
    # 0x52/0x42 are play_percussion()'s explore strong/soft envelopes.
    kit = [(a, b) for a, b in on if a in (0x52, 0x42)]
    assert len(kit) >= WINDOW // 3, (
        f"explore drums did not return after the clear ({len(kit)} frames)")
    assert len(wash) < 10, (
        f"CH4 rang a low 15-bit long-decay bed for {len(wash)} frames after "
        f"the Warden clear (#192): "
        + " ".join(f"{a:02X}/{b:02X}" for a, b in sorted(set(wash))))
    print("PASS: Warden clear brings back a tight drum kit, no surf hiss")
    return 0


if __name__ == "__main__":
    sys.exit(main())
