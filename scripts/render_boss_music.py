#!/usr/bin/env python3
"""Render clean, music-only takes of the nine Colossus themes (#1431).

The live-room renders (render_music_preview.py / render_boss_page.py) record
a real boss room, so the boss's own cues bleed into the take. This renders
the music-only ROM instead (`make music-render`, QUINTRA_MUSIC_RENDER): its
main() runs the sequencer and nothing else. Every SFX entry point in that
ROM is hooked, and a single call fails the render, so "no SFX" is measured,
not assumed.

For each boss (and Hexa Dragmar, #1529) it writes one complete 32-section
form, normal, then the frantic variant (the hero held at two hearts) over
the same complete form, as 16-bit 48 kHz stereo WAVs plus a manifest.json
with the timings and the section-0 sync proof.

  uv run --with pyboy==2.7.0 --with numpy python scripts/render_boss_music.py \\
      --out ~/projects/quintra-artifacts/lane6/music2/render
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import wave
from pathlib import Path

import numpy as np
from pyboy import PyBoy

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/music-render/quintra.gbc"
SAMPLE_RATE = 48_000
FRANTIC_HP = 4  # MUSIC_FRANTIC_HP: two hearts, in half hearts
BOSSES = ("Crystal Colossus", "Briar Crown", "Kilnback / Cinder Rex",
          "Frost Wyrm", "Mire Sovereign", "Shadow Reaper", "Sun Golem",
          "Blood Hydra", "Void Lord", "Hexa Dragmar")  # Hexa: 0x40 | 7 (#1529)
CUES = ("Title", "Game Over", "Victory")                 # 0x40 | 0..2
FIELDS = ("Village", "Riftwild", "Hollow Riftwild", "Riftwild Den")  # 0x40 | 3..6
STAGES = ("Crystal Caverns", "Verdant Hollow", "Ember Depths", "Frost Vault",
          "Toxic Mire", "Shadow Keep", "Golden Temple", "Bloodmoon",
          "Void Sanctum")


def symbols(noi: Path) -> dict[str, int]:
    found = {}
    for line in noi.read_text().splitlines():
        m = re.match(r"DEF (\S+) 0x([0-9A-Fa-f]+)", line)
        if m:
            found[m.group(1)] = int(m.group(2), 16)
    return found


class Renderer:
    def __init__(self, rom: Path):
        sym = symbols(rom.with_suffix(".noi"))
        self.track = sym["_render_track"]
        self.request = sym["_render_request"]
        self.player = sym["_player"]
        self.track_id = sym["_music_track_id"]
        self.form_step = sym["_music_form_step"]
        self.pattern_row = sym["_music_pattern_row"]
        self.layers = sym["_music_layers"]
        self.music_row = sym["_music_row"]
        self.music_context = sym["_music_context"]
        self.entities = sym["_entities"]
        self.context: int | None = None
        self.pb = PyBoy(str(rom), window="null", cgb=True,
                        sound_emulated=True, sound_sample_rate=SAMPLE_RATE)
        self.pb.set_emulation_speed(0)
        # Every SFX entry point: the render must never reach one.
        self.sfx_calls: list[str] = []
        hooked = []
        for name, full in sym.items():
            if not re.match(r"_sfx_(play|claim_channels|tick)", name):
                continue
            bank, addr = full >> 16, full & 0xFFFF
            if addr >= 0x8000:
                continue
            self.pb.hook_register(bank, addr, self._sfx_hit, name)
            hooked.append(name)
        if "_sfx_play" not in hooked:
            raise RuntimeError("could not hook sfx_play: is this the render ROM?")
        self.hooked = sorted(hooked)
        for _ in range(120):
            self.pb.tick()

    def _sfx_hit(self, name):
        self.sfx_calls.append(name)

    def tick(self) -> np.ndarray | None:
        if self.context is not None:
            # The render ROM has no room: the director, which sets the
            # context each section from the entity table, sees one on-screen
            # elite enemy in slot 0, as in a miniboss fight (#1501).
            e = self.entities
            self.pb.memory[e] = 2                 # ENT_ENEMY
            self.pb.memory[e + 1] = 0x27           # ACTIVE|ALIVE|ON_SCREEN|ELITE
        self.pb.tick()
        frame = self.pb.sound.ndarray
        return frame.copy() if frame.size else None

    def set_hp(self, hp: int) -> None:
        # struct player: hp_max at +1, hp at +2 (render_music_preview.py).
        self.pb.memory[self.player + 1] = 20
        self.pb.memory[self.player + 2] = hp

    def start(self, stage: int) -> None:
        # render_track bit 7 picks the stage theme (src/main.c).
        self.pb.memory[self.track] = stage
        self.pb.memory[self.request] = 1
        for _ in range(4):
            self.pb.tick()

    def cue_loops(self, track: int, loops: int = 4) -> tuple[np.ndarray, dict]:
        """A home cue (no form): `loops` passes of its 32-row phrase."""
        self.set_hp(20)
        self.start(track)
        track_id = self.pb.memory[self.track_id]
        for _ in range(240):
            self.tick()
            if self.pb.memory[self.music_row] == 1:
                break
        chunks, frames, wraps, last = [], 0, 0, 1
        for _ in range(60 * 60):
            frame = self.tick()
            row = self.pb.memory[self.music_row]
            if row < last:
                wraps += 1
            last = row
            if wraps == loops and row == 1:
                break
            frames += 1
            if frame is not None:
                chunks.append(frame)
        pcm = np.concatenate(chunks, axis=0)
        return pcm, dict(track_id=track_id, frames=frames, frantic_frames=0,
                         seconds=round(len(pcm) / SAMPLE_RATE, 2))

    def full_form(self, stage: int, hp: int, context: int | None = None) -> tuple[np.ndarray, dict]:
        """One complete form: from the frame section 0 row 0 sounds to the
        frame it sounds again."""
        self.set_hp(hp)
        self.start(stage)
        self.context = context
        boss_id = self.pb.memory[self.track_id]
        for _ in range(240):
            self.tick()
            if (self.pb.memory[self.form_step] == 0
                    and self.pb.memory[self.pattern_row] == 1):
                break
        else:
            raise RuntimeError(f"stage {stage} never reached section 0")
        chunks, frames, frantic_frames, seen_last = [], 0, 0, False
        for _ in range(60 * 150):
            frame = self.tick()
            step = self.pb.memory[self.form_step]
            row = self.pb.memory[self.pattern_row]
            if self.pb.memory[self.track_id] != boss_id:
                raise RuntimeError(f"stage {stage}: track changed mid-render")
            if step >= 28:
                seen_last = True
            if seen_last and step == 0 and row == 1:
                break
            frames += 1
            frantic_frames += bool(self.pb.memory[self.layers] & 0x80)
            if frame is not None:
                chunks.append(frame)
        else:
            raise RuntimeError(f"stage {stage}: form did not wrap in 150 s")
        pcm = np.concatenate(chunks, axis=0)
        return pcm, dict(track_id=boss_id, frames=frames,
                         frantic_frames=frantic_frames,
                         seconds=round(len(pcm) / SAMPLE_RATE, 2))


def write_wave(path: Path, pcm8: np.ndarray) -> None:
    pcm16 = (pcm8.astype(np.int16) << 8).astype("<i2", copy=False)
    with wave.open(str(path), "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(SAMPLE_RATE)
        out.writeframes(pcm16.tobytes())


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--rom", type=Path, default=ROM)
    ap.add_argument("--stage", type=int, action="append",
                    help="stage 1-9 (boss 10: Hexa Dragmar), repeatable "
                         "(default all)")
    ap.add_argument("--theme", choices=("boss", "stage", "miniboss", "cue", "field"),
                    default="boss",
                    help="the Colossus themes (normal + frantic), the stage "
                         "themes (normal only), a stage theme in the miniboss "
                         "context (#1501), the home cues (--stage 1-3: title, "
                         "game over, victory) or the field scores (--stage "
                         "1-4: village, Riftwild, Hollow Riftwild, the Den)")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    r = Renderer(args.rom)
    print(f"[render] hooked {len(r.hooked)} SFX entry points", flush=True)
    names = {"boss": BOSSES, "stage": STAGES, "miniboss": STAGES,
             "cue": CUES, "field": FIELDS}[args.theme]
    stages = args.stage or list(range(1, len(names) + 1))
    manifest = dict(rom=str(args.rom),
                    rom_sha256=hashlib.sha256(args.rom.read_bytes()).hexdigest(),
                    sfx_hooks=r.hooked, tracks=[])
    variants = (("normal", 20), ("frantic", FRANTIC_HP)) if args.theme == "boss" \
        else (("normal", 20),)
    for stage in stages:
        name = names[stage - 1]
        for variant, hp in variants:
            if args.theme == "cue":
                pcm, info = r.cue_loops(0x40 | (stage - 1))
            elif args.theme == "field":
                pcm, info = r.full_form(0x40 | (stage + 2), hp)
            elif args.theme == "miniboss":
                pcm, info = r.full_form(0x80 | (stage - 1), hp, context=3)
            elif args.theme == "boss" and stage == 10:
                pcm, info = r.full_form(0x40 | 7, hp)    # Hexa's own theme
            else:
                pcm, info = r.full_form((stage - 1) | (0x80 if args.theme == "stage" else 0), hp)
            r.context = None
            for k in range(28):                  # clear the planted elite
                r.pb.memory[r.entities + k] = 0
            if variant == "normal" and info["frantic_frames"]:
                raise RuntimeError(f"{name}: frantic at full HP")
            if variant == "frantic" and info["frantic_frames"] < info["frames"] - 60:
                raise RuntimeError(f"{name}: frantic layer did not hold: {info}")
            peak = int(np.abs(pcm.astype(np.int16)).max())
            if peak < 8:
                raise RuntimeError(f"{name} {variant}: silent take")
            prefix = "" if args.theme == "boss" else f"{args.theme}-"
            path = args.out / f"{prefix}{stage:02d}-{slug(name)}-{variant}.wav"
            write_wave(path, pcm)
            info.update(stage=stage, theme=args.theme, variant=variant,
                        name=name, file=path.name,
                        peak=peak, sfx_calls=len(r.sfx_calls))
            if args.theme == "boss":
                info["boss"] = name
            elif args.theme in ("stage", "miniboss"):
                info["stage_name"] = name
            manifest["tracks"].append(info)
            print(f"[render] {path.name} {info['seconds']}s peak {peak} "
                  f"sfx {len(r.sfx_calls)}", flush=True)
    manifest["sfx_calls_total"] = len(r.sfx_calls)
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    if r.sfx_calls:
        print(f"[render] FAIL: SFX reached: {sorted(set(r.sfx_calls))}")
        return 1
    print(f"[render] OK {len(manifest['tracks'])} takes, zero SFX calls")
    return 0


if __name__ == "__main__":
    sys.exit(main())
