#!/usr/bin/env python3
"""Music-only renders of one Colossus theme, normal + frantic (Suno pilot).

The capture follows lane6's scripts/render_boss_page.py (#1431): the boss
room is entered by test_music.runtime_track and one full 32-section form is
recorded by render_music_preview.capture_full_form, at full health and then
at two hearts (the frantic layer). #1431's driver-level SFX mute is not on
main yet, so this render silences SFX at their entry points instead: a hook
on every sfx_play*/boss_voice/jingle/sfx_claim_channels entry points PC at a
RET, so the call returns at once and nothing reaches the APU. The cartridge
is unchanged. Each take reports how many SFX calls it suppressed, and the
script fails if music ever borrowed a channel back for an effect.

    PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
      uv run --with "pyboy==2.7.0" --with numpy python scripts/render_suno_pilot.py OUTDIR [STAGE]

STAGE counts from 0 (7 = Blood Hydra). Writes <OUTDIR>/<slug>-{normal,frantic}.wav
and manifest.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import numpy as np  # noqa: E402

import render_music_preview as rmp  # noqa: E402
import test_music as music_test  # noqa: E402

SFX_ENTRIES = ("_sfx_play", "_boss_voice", "_jingle_play", "_jingle_queue",
               "_sfx_claim_channels", "_sfx_lock_secret",
               "_sfx_play_puzzle_after_note")
NOI = {l.split()[1]: int(l.split()[2], 16)
       for l in music_test.NOI.splitlines() if l.startswith("DEF ")}


# The intro and the foyer vignette are skipped by scripts/quintra_sitecustomize
# (PYTHONPATH), as in every PyBoy test, so test_music's own boot_run applies.
# render_boss_page.py replaces boot_run because it runs without sitecustomize.


def ret_address() -> int:
    """A RET (0xC9) byte in bank 0: jumping there returns from the call."""
    rom = music_test.ROM.read_bytes()
    return next(i for i in range(0x150, 0x4000) if rom[i] == 0xC9)


def mute_sfx(pb, counts: dict) -> None:
    ret = ret_address()
    names = sorted({n for n in NOI if n in SFX_ENTRIES or n.startswith("_sfx_play_")}
                   - {"_sfx_tick", "_sfx_tick_will"})
    for name in names:
        a = NOI[name]
        bank, addr = (a >> 16, a & 0xFFFF)
        if addr >= 0x8000:          # a RAM symbol (e.g. _sfx_will_active)
            continue
        counts[name] = 0

        def skip(n):                # PyBoy passes the hook's context
            counts[n] += 1
            pb.register_file.PC = ret
        pb.hook_register(bank if addr >= 0x4000 else 0, addr, skip, name)


def main() -> int:
    out = Path(sys.argv[1])
    stage = int(sys.argv[2]) if len(sys.argv) > 2 else 7
    out.mkdir(parents=True, exist_ok=True)
    name = rmp.BOSSES[stage]
    frantic = music_test.addr("_music_layers")
    records = []
    for variant in ("normal", "frantic"):
        pb, track = music_test.runtime_track(stage, True, keep_emulator=True)
        counts: dict = {}
        try:
            mute_sfx(pb, counts)
            on = [0, 0]
            orig = rmp.tick_mix

            def tick(pb_, track_):
                f = orig(pb_, track_)
                on[0] += pb_.memory[frantic] >> 7
                on[1] += 1
                return f
            rmp.tick_mix = tick
            rmp.HERO_HP = rmp.FRANTIC_HP if variant == "frantic" else None
            try:
                pcm = rmp.capture_full_form(pb, track)
            finally:
                rmp.tick_mix = orig
                rmp.HERO_HP = None
        finally:
            pb.stop(save=False)
        if variant == "frantic" and on[0] < on[1] - 120:
            raise SystemExit(f"frantic layer held only {on[0]}/{on[1]} frames")
        if variant == "normal" and on[0]:
            raise SystemExit(f"frantic layer on in the normal take ({on[0]} frames)")
        path = out / f"{rmp.slug(name)}-{variant}.wav"
        rmp.write_wave(path, pcm)
        rec = dict(stage=stage + 1, name=name, variant=variant, track_id=int(track),
                   seconds=round(len(pcm) / rmp.SAMPLE_RATE, 2),
                   peak_int8=int(np.max(np.abs(pcm.astype(np.int16)))),
                   silence_ratio=round(float(np.mean(np.all(pcm == 0, axis=1))), 4),
                   frantic_frames=on, sfx_suppressed={k: v for k, v in counts.items() if v},
                   file=path.name)
        records.append(rec)
        print(rec, flush=True)
    (out / "manifest.json").write_text(json.dumps(
        dict(rom=str(music_test.ROM), rom_sha256=rmp.sha256(music_test.ROM),
             method="render_boss_page.py capture + SFX entry points returned at once",
             records=records), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
