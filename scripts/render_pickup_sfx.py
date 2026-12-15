#!/usr/bin/env python3
"""Render the #1296 pickup and menu voices from the real cartridge.

Records PyBoy's 48 kHz output (as render_music_preview.py does) around each
action from test_pickup_sfx.py: the menu confirm, cursor and cancel, then
a coin, heart, MP wisp, Iron Heart, key tool and relic picked up through the
real collision path. Each voice is written twice: solo (NR51 routes only
CH1 and CH4, the effect channels, so the stage music's CH2/CH3 drop out) and
in the live mix, to hear that nothing buries the music.

    uv run --with pyboy --with numpy python scripts/render_pickup_sfx.py OUT_DIR
"""
from __future__ import annotations

import sys
import wave
from pathlib import Path

import numpy as np
from pyboy import PyBoy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_pickup_sfx as t  # noqa: E402

SAMPLE_RATE = 48_000
FRAMES = 45          # 0.75 s: every voice here is far shorter
NR51 = 0xFF25
FX_ONLY = 0x99       # CH1 + CH4 to both terminals


def write_wave(path: Path, chunks: list) -> int:
    pcm8 = np.concatenate(chunks, axis=0)
    pcm16 = (pcm8.astype(np.int16) << 8).astype("<i2", copy=False)
    with wave.open(str(path), "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(SAMPLE_RATE)
        out.writeframes(pcm16.tobytes())
    return int(np.abs(pcm8.astype(np.int16)).max())


def record(pb, solo: bool, first=None) -> list:
    chunks = []
    for k in range(FRAMES):
        if solo:
            pb.memory[NR51] = FX_ONLY
        if k == 0 and first:
            first()
        else:
            pb.memory[t.PL + 15] = 120
            pb.tick()
        frame = pb.sound.ndarray
        if frame.size:
            chunks.append(frame.copy())
    return chunks


def drop(pb, kind, item, prep):
    """Place a pickup under the hero (collected on the next frame)."""
    t.settle(pb)
    for i in range(32 * t.ENT):
        pb.memory[t.EN + i] = 0
    e = t.EN + 31 * t.ENT
    px = pb.memory[t.PL + 9] | (pb.memory[t.PL + 10] << 8)
    py = pb.memory[t.PL + 11] | (pb.memory[t.PL + 12] << 8)
    if prep:
        prep()
    for off, val in ((0, 3), (1, 3), (14, 1), (16, 240), (17, kind),
                     (18, item), (25, 0x66)):
        pb.memory[e + off] = val
    t.put16(pb, e + 3, px + 4)
    t.put16(pb, e + 7, py + 8)


def main() -> int:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "sfx-renders")
    out.mkdir(parents=True, exist_ok=True)
    pb = PyBoy(str(t.ROM), window="null", cgb=True)
    peaks = []
    try:
        for _ in range(240):
            pb.tick()

        def menu(name, button, after=30):
            # Menus: one take only, in the live mix (title/class music).
            # Capture from the press frame: a menu voice is ~8 frames long.
            pb.button_press(button)
            chunks = []
            for k in range(FRAMES):
                if k == 4:
                    pb.button_release(button)
                pb.tick()
                frame = pb.sound.ndarray
                if frame.size:
                    chunks.append(frame.copy())
            peaks.append((name, write_wave(out / f"menu-{name}.wav", chunks)))
            for _ in range(after):
                pb.tick()

        menu("confirm", "start")
        menu("cursor", "down", 0)
        t.press(pb, "up")
        menu("cancel", "b")
        t.press(pb, "start")
        for _ in range(30):
            pb.tick()
        t.press(pb, "a")
        for _ in range(80):
            pb.tick()
        t.settle(pb, 60)

        tier = t.addr("_room_appearance_tier")

        def hurt():
            pb.memory[t.PL + 1] = 8
            pb.memory[t.PL + 2] = 6
            pb.memory[tier] = 3

        def low_mp():
            pb.memory[t.PL + 3] = 4
            pb.memory[t.PL + 4] = 2

        def pin():
            pb.memory[tier] = 3

        for name, kind, item, prep in (
            ("coin", 1, 0, None), ("heart", 0, 0, hurt), ("mp", 6, 0, low_mp),
            ("iron-heart", 3, t.IRON_HEART, hurt), ("key-tool", 3, t.BOOMERANG, pin),
            ("relic", 3, t.PLAIN_RELIC, pin),
        ):
            for solo in (True, False):
                drop(pb, kind, item, prep)
                chunks = record(pb, solo)
                tag = "solo" if solo else "mix"
                peaks.append((f"{name}-{tag}",
                              write_wave(out / f"pickup-{name}-{tag}.wav", chunks)))
    finally:
        pb.stop(save=False)
    for name, peak in peaks:
        print(f"[render-pickup-sfx] {name:<16} peak {peak}/127")
    print(f"[render-pickup-sfx] wrote {len(peaks)} files to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
