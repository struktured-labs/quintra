#!/usr/bin/env python3
"""Capture Steam store screenshots and a gameplay trailer from a built cart.

Everything runs headless in PyBoy (window="null"); nothing opens a window,
uploads, or publishes. The script

1. builds deterministic stage-state fixtures with scripts/make_stage_states.py
   (blank SRAM, real title -> class select -> dungeon gate flow),
2. plays a short scene from each fixture with a simple aim-and-fire autoplay
   policy (controller input only; the hero's hearts are topped up so a clip
   never ends on a death screen), recording every frame and the APU output,
3. writes 1920x1080 PNG screenshots: the 160x144 screen at an exact 7x
   integer scale (1120x1008, nearest neighbour) centred on a blurred,
   darkened backdrop of the same frame,
4. cuts a 1920x1080 60 fps H.264/AAC trailer with the game's own audio.

Usage (from the repo root, after `make`):

    uv run --with pyboy==2.7.0 --with pillow --with numpy \\
        python tools/steam_store_assets.py --out tmp/quintra-steam-assets

Outputs (in --out): screenshots/NN-<scene>.png, trailer/quintra-trailer.mp4,
trailer/contact-sheet.png, and manifest.json binding them to the ROM hash.
The ROM itself is never copied into --out.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import wave
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
DEFAULT_ROM = ROOT / "rom/working/quintra.gbc"
FONT = ROOT / "docs/manual/fonts/NotoSerif-Bold.ttf"
FONT_BODY = ROOT / "docs/manual/fonts/NotoSans-Regular.ttf"

# The PyBoy wrapper that mutes the power-on lore intro and stage vignettes
# must wrap pyboy.PyBoy before any fixture module imports it.
_spec = importlib.util.spec_from_file_location(
    "quintra_sitecustomize_hook", SCRIPTS / "quintra_sitecustomize/sitecustomize.py")
_hook = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_hook)
sys.path.insert(0, str(SCRIPTS))

from pyboy import PyBoy  # noqa: E402  (after the mute hook)

W, H = 1920, 1080
SCALE = 7
GB_W, GB_H = 160, 144
GAME_W, GAME_H = GB_W * SCALE, GB_H * SCALE          # 1120 x 1008
GAME_X, GAME_Y = (W - GAME_W) // 2, (H - GAME_H) // 2  # 400, 36
GB_FPS = 4194304 / 70224                               # 59.7275 Hz
FADE_FRAMES = 14
BLANK_SRAM = 32 * 1024
SCREEN_ROOM, SCREEN_BOSS = 5, 7
CHAMPIONS = ("wolfkin", "sauran", "corvin", "picsean", "vespine")


@dataclass
class Scene:
    name: str
    caption: str
    seconds: float
    state: str | None = None          # fixture file name, None = title boot
    champion: str = "wolfkin"
    stage: int = 1
    policy: str = "fight"              # fight | explore | idle
    shot: bool = True                  # also yields a store screenshot
    trailer: bool = True
    seed: int = 1
    frames: list = field(default_factory=list, repr=False)
    audio: list = field(default_factory=list, repr=False)
    scores: list = field(default_factory=list, repr=False)


# Order is the trailer's edit order. Five champions, the first Colossus,
# the Riftwild overworld, puzzle-locked entry courts and late-game bosses.
SCENES = (
    Scene("title", "QUINTRA", 6.0, policy="idle"),
    Scene("crystal-court", "Nine procedural dungeons", 5.0,
          "quintra-stage-01-court-wolfkin.pyboy", "wolfkin", 1),
    Scene("crystal-colossus", "A Colossus guards every dungeon", 5.5,
          "quintra-stage-01-boss-wolfkin.pyboy", "wolfkin", 1),
    Scene("riftwild", "Roam the Riftwild between dungeons", 4.5,
          "quintra-riftwild-after-stage-01-wolfkin.pyboy", "wolfkin", 1, policy="explore"),
    Scene("ember-puzzle", "Puzzle rooms seal the way forward", 4.5,
          "quintra-stage-03-entry-sauran.pyboy", "sauran", 3, policy="explore"),
    Scene("ember-court", "Five monster-human champions", 5.0,
          "quintra-stage-03-court-sauran.pyboy", "sauran", 3),
    Scene("frost-boss", "Bullet-hell boss patterns", 5.0,
          "quintra-stage-04-boss-corvin.pyboy", "corvin", 4),
    Scene("mire-court", "Items reshape every run", 4.5,
          "quintra-stage-05-court-picsean.pyboy", "picsean", 5),
    Scene("shadow-boss", "Permadeath. Only knowledge persists.", 5.0,
          "quintra-stage-06-boss-vespine.pyboy", "vespine", 6),
    Scene("void-boss", "Reach the Void Sanctum", 5.0,
          "quintra-stage-09-boss-wolfkin.pyboy", "wolfkin", 9),
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def symbols(rom: Path) -> dict[str, int]:
    out = {}
    for line in rom.with_suffix(".noi").read_text().splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[0] == "DEF":
            try:
                out[parts[1]] = int(parts[2], 16)
            except ValueError:
                pass
    return out


def ensure_states(rom: Path, states: Path, log: Path) -> None:
    """Build the fixtures the scenes need (one make_stage_states call each)."""
    wanted: dict[tuple[str, int], set[str]] = {}
    for scene in SCENES:
        if scene.state:
            wanted.setdefault((scene.champion, scene.stage), set()).add(scene.state)
    states.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        [str(SCRIPTS / "quintra_sitecustomize"), str(SCRIPTS), env.get("PYTHONPATH", "")])
    for (champion, stage), files in sorted(wanted.items()):
        if all((states / f).exists() for f in files):
            continue
        cmd = [sys.executable, str(SCRIPTS / "make_stage_states.py"), "--rom", str(rom),
               "--out", str(states), "--champion", champion, "--stage", str(stage),
               "--difficulty", "normal"]
        print(f"[steam] fixtures: {champion} stage {stage}", flush=True)
        with log.open("a") as stream:
            subprocess.run(cmd, check=True, cwd=ROOT, env=env, stdout=stream,
                           stderr=subprocess.STDOUT)
        missing = [f for f in files if not (states / f).exists()]
        if missing:
            raise RuntimeError(f"make_stage_states did not write {missing}")


class Autoplay:
    """Aim-and-fire controller policy over public WRAM (no cartridge hooks)."""

    DIRS = ("up", "right", "down", "left")

    def __init__(self, pb: PyBoy, addrs: dict[str, int], policy: str, seed: int):
        self.pb, self.policy = pb, policy
        self.pl, self.ent = addrs["_player"], addrs["_entities"]
        self.screen = addrs.get("_loop_current_screen")
        self.held: set[str] = set()
        self.frame = 0
        self.rng = np.random.default_rng(seed)
        self.wander = "right"

    def i16(self, address: int) -> int:
        v = self.pb.memory[address] | (self.pb.memory[address + 1] << 8)
        return v - 0x10000 if v & 0x8000 else v

    def hostiles(self) -> tuple[list, list]:
        mem, bodies, shots = self.pb.memory, [], []
        for slot in range(32):
            base = self.ent + slot * 28
            kind, flags = mem[base], mem[base + 1]
            if not flags & 0x01:
                continue
            if kind == 2:
                bodies.append((self.i16(base + 3), self.i16(base + 7)))
            elif kind == 1 and not flags & 0x10:
                shots.append((self.i16(base + 3), self.i16(base + 7)))
        return bodies, shots

    def set_buttons(self, want: set[str]) -> None:
        for b in self.held - want:
            self.pb.button_release(b)
        for b in want - self.held:
            self.pb.button_press(b)
        self.held = set(want)

    def keep_alive(self) -> None:
        mem = self.pb.memory
        # Hearts only: MP stays real (topping it up spams the MP FULL banner).
        if mem[self.pl + 1]:
            mem[self.pl + 2] = mem[self.pl + 1]

    def step(self) -> None:
        self.frame += 1
        if self.policy == "idle":
            return
        self.keep_alive()
        if self.frame % 4:
            return
        px, py = self.i16(self.pl + 9), self.i16(self.pl + 11)
        bodies, shots = self.hostiles()
        want: set[str] = set()
        # Sidestep the closest hostile bullet first.
        close = [(abs(sx - px) + abs(sy - py), sx, sy) for sx, sy in shots]
        close = [c for c in close if c[0] < 22]
        if close:
            _, sx, sy = min(close)
            want.add("down" if sy < py else "up") if abs(sx - px) > abs(sy - py) \
                else want.add("right" if sx < px else "left")
        elif bodies and self.policy == "fight":
            _, bx, by = min((abs(bx - px) + abs(by - py), bx, by) for bx, by in bodies)
            dx, dy = bx - px, by - py
            # Line up on the shorter axis, then face the target and fire.
            if abs(dx) >= abs(dy):
                if abs(dy) > 6:
                    want.add("down" if dy > 0 else "up")
                elif abs(dx) < 34:
                    want.add("left" if dx > 0 else "right")      # back off
                elif self.frame % 24 < 8:
                    want.add("right" if dx > 0 else "left")
            else:
                if abs(dx) > 6:
                    want.add("right" if dx > 0 else "left")
                elif abs(dy) < 34:
                    want.add("up" if dy > 0 else "down")
                elif self.frame % 24 < 8:
                    want.add("down" if dy > 0 else "up")
            if self.frame % 8 == 0:
                want.add("a")
            if self.frame % 150 == 0:
                want.add("b")
        else:
            # Explore: drift around the room, changing heading now and then.
            if self.frame % 60 == 0 or not 16 < px < 144 or not 24 < py < 120:
                if px < 24:
                    self.wander = "right"
                elif px > 136:
                    self.wander = "left"
                elif py < 32:
                    self.wander = "down"
                elif py > 112:
                    self.wander = "up"
                else:
                    self.wander = self.DIRS[int(self.rng.integers(4))]
            want.add(self.wander)
            if bodies and self.frame % 8 == 0:
                want.add("a")
        self.set_buttons(want)

    def release(self) -> None:
        self.set_buttons(set())


def frame_score(pb: PyBoy, img: Image.Image, auto: Autoplay, addrs: dict[str, int]) -> float:
    """Screenshot desirability: lively, colourful, unflashed gameplay."""
    small = np.asarray(img.convert("RGB").resize((80, 72), Image.NEAREST)).reshape(-1, 3)
    colours = len(np.unique(small, axis=0))
    bright = small.mean()
    if bright > 225 or bright < 20:            # hit flash / fade to black
        return -1.0
    bodies, shots = auto.hostiles() if auto.policy != "idle" else ([], [])
    iframes = pb.memory[addrs["_player"] + 14]
    return colours + 6 * min(len(bodies), 6) + 2 * min(len(shots), 12) - (25 if iframes else 0)


def record_scene(scene: Scene, rom: Path, states: Path, addrs: dict[str, int]) -> None:
    ram = io.BytesIO(bytes(BLANK_SRAM))
    pb = PyBoy(str(rom), window="null", cgb=True, sound_emulated=True,
               sound_sample_rate=48000, ram_file=ram)
    if scene.state:
        with (states / scene.state).open("rb") as stream:
            pb.load_state(stream)
        warm = 20
    else:
        warm = 200          # power-on -> title (intro muted by the hook)
    pb.tick(warm, True, True)
    auto = Autoplay(pb, addrs, scene.policy, scene.seed)
    count = round(scene.seconds * GB_FPS)
    for _ in range(count):
        auto.step()
        pb.tick(1, True, True)
        img = pb.screen.image.copy().convert("RGB")
        scene.frames.append(img)
        pcm = pb.sound.ndarray
        scene.audio.append(pcm.copy() if pcm.size else np.zeros((0, 2), np.int8))
        scene.scores.append(frame_score(pb, img, auto, addrs))
    auto.release()
    pb.stop(save=False)


def font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size)


def backdrop(gb: Image.Image) -> Image.Image:
    """Blurred, darkened 16:9 fill taken from the frame's own colours."""
    crop = gb.crop((0, (GB_H - 90) // 2, GB_W, (GB_H - 90) // 2 + 90))
    small = crop.resize((64, 36), Image.BILINEAR).filter(ImageFilter.GaussianBlur(3))
    big = small.resize((W, H), Image.BILINEAR)
    return Image.blend(Image.new("RGB", (W, H), (6, 7, 14)), big, 0.42)


def compose(gb: Image.Image, caption: str | None = None, alpha: float = 1.0) -> Image.Image:
    canvas = backdrop(gb)
    draw = ImageDraw.Draw(canvas)
    # Thin bezel around the exact 7x screen.
    draw.rectangle((GAME_X - 6, GAME_Y - 6, GAME_X + GAME_W + 5, GAME_Y + GAME_H + 5),
                   outline=(18, 20, 32), width=6)
    draw.rectangle((GAME_X - 2, GAME_Y - 2, GAME_X + GAME_W + 1, GAME_Y + GAME_H + 1),
                   outline=(196, 160, 82), width=2)
    canvas.paste(gb.resize((GAME_W, GAME_H), Image.NEAREST), (GAME_X, GAME_Y))
    if caption and alpha > 0:
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        f = font(FONT, 38)
        words, lines, line = caption.split(), [], ""
        for word in words:                      # wrap inside the 400px margin
            trial = f"{line} {word}".strip()
            if ld.textlength(trial, font=f) > GAME_X - 110 and line:
                lines.append(line)
                line = word
            else:
                line = trial
        lines.append(line)
        y = H - 110 - 52 * len(lines)
        a = int(255 * alpha)
        ld.rectangle((30, y - 14, 36, y + 52 * len(lines) - 8), fill=(196, 160, 82, a))
        for text in lines:
            ld.text((52, y), text, font=f, fill=(244, 236, 214, a))
            y += 52
        canvas = Image.alpha_composite(canvas.convert("RGBA"), layer).convert("RGB")
    return canvas


def title_card(gb: Image.Image, alpha: float) -> Image.Image:
    """End card: the live title screen plus a tagline in the margins."""
    canvas = compose(gb)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    a = int(255 * alpha)
    lines = ("A Game Boy Color", "action roguelike")
    size = 44
    while size > 20 and max(ld.textlength(t, font=font(FONT, size)) for t in lines) > GAME_X - 80:
        size -= 2
    f = font(FONT, size)
    y = H // 2 - 60
    for text in lines:
        ld.text((GAME_X // 2, y), text, font=f, fill=(244, 236, 214, a), anchor="mm")
        y += 60
    f2 = font(FONT_BODY, 34)
    y = H // 2 - 60
    for text in ("Five champions", "Nine dungeons", "One life"):
        ld.text((W - GAME_X // 2, y), text, font=f2, fill=(220, 210, 190, a), anchor="mm")
        y += 52
    return Image.alpha_composite(canvas.convert("RGBA"), layer).convert("RGB")


def pick_shot(scene: Scene) -> int:
    # Skip the first second so fixtures settle, and the fade-out tail.
    lo = min(len(scene.frames) - 1, 60)
    hi = max(lo + 1, len(scene.frames) - FADE_FRAMES)
    window = scene.scores[lo:hi]
    return lo + int(np.argmax(window))


def write_wav(path: Path, pcm: np.ndarray, rate: int = 48000) -> None:
    pcm16 = (pcm.astype(np.int16) * 256).clip(-32768, 32767).astype("<i2")
    with wave.open(str(path), "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(pcm16.tobytes())


def scene_audio(scene: Scene) -> np.ndarray:
    chunks = [c for c in scene.audio if c.size]
    pcm = np.concatenate(chunks).astype(np.float32) if chunks else np.zeros((0, 2), np.float32)
    # Exact length for the frame count so cuts stay in sync.
    want = round(len(scene.frames) * 48000 / GB_FPS)
    if len(pcm) < want:
        pcm = np.vstack([pcm, np.zeros((want - len(pcm), 2), np.float32)])
    return pcm[:want]


def build_trailer(scenes: list[Scene], out: Path, log: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    video = out / "quintra-trailer.mp4"
    wav = out / "trailer-audio.wav"
    used = [s for s in scenes if s.trailer]
    title = used[0]
    # End card reuses the title clip's quietest settled frames.
    end_frames = title.frames[-int(GB_FPS * 4):]
    end_audio = scene_audio(title)[-round(len(end_frames) * 48000 / GB_FPS):]

    # Audio: per-scene PCM with matching linear crossfades.
    fade_samples = round(FADE_FRAMES * 48000 / GB_FPS)
    tracks = [scene_audio(s) for s in used] + [end_audio]
    mix = tracks[0]
    for track in tracks[1:]:
        ramp = np.linspace(0.0, 1.0, fade_samples, dtype=np.float32)[:, None]
        overlap = mix[-fade_samples:] * (1 - ramp) + track[:fade_samples] * ramp
        mix = np.vstack([mix[:-fade_samples], overlap, track[fade_samples:]])
    tail = min(len(mix), round(1.2 * 48000))
    mix[-tail:] *= np.linspace(1.0, 0.0, tail, dtype=np.float32)[:, None]
    write_wav(wav, mix)

    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", f"{GB_FPS:.6f}", "-i", "-", "-i", str(wav),
           "-r", "60", "-c:v", "libx264", "-preset", "slow", "-crf", "16",
           "-pix_fmt", "yuv420p", "-profile:v", "high", "-movflags", "+faststart",
           "-c:a", "aac", "-b:a", "192k", "-shortest", str(video)]
    with log.open("a") as stream:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=stream)
    frames_written = 0

    def emit(img: Image.Image) -> None:
        nonlocal frames_written
        proc.stdin.write(img.tobytes())
        frames_written += 1

    clips: list[tuple[list[Image.Image], str | None, str]] = []
    for s in used:
        clips.append((s.frames, None if s.name == "title" else s.caption, "scene"))
    clips.append((end_frames, None, "end"))

    prev_tail: list[Image.Image] = []
    for ci, (frames, caption, kind) in enumerate(clips):
        n = len(frames)
        body_end = n - FADE_FRAMES if ci < len(clips) - 1 else n
        rendered = []
        for i in range(n):
            if kind == "end":
                alpha = min(1.0, i / 30)
                rendered.append(title_card(frames[i], alpha))
                continue
            a = min(1.0, i / 20, max(0.0, (body_end - i) / 20)) if caption else 0
            rendered.append(compose(frames[i], caption, a))
        start = 0
        if prev_tail:
            for i, old in enumerate(prev_tail):
                t = (i + 1) / (len(prev_tail) + 1)
                emit(Image.blend(old, rendered[i], t))
            start = len(prev_tail)
        for i in range(start, body_end):
            img = rendered[i]
            if ci == 0 and i < 30:                        # fade in from black
                img = Image.blend(Image.new("RGB", (W, H)), img, i / 30)
            if ci == len(clips) - 1 and i >= n - 45:      # fade out
                img = Image.blend(Image.new("RGB", (W, H)), img, (n - i) / 45)
            emit(img)
        prev_tail = rendered[body_end:]
    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(f"ffmpeg failed; see {log}")
    wav.unlink()
    return {"file": str(video), "frames_in": frames_written,
            "seconds": round(frames_written / GB_FPS, 2)}


def probe(video: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels:format=duration",
         "-of", "json", str(video)], check=True, capture_output=True, text=True).stdout
    return json.loads(out)


def contact_sheet(paths: list[Path], dest: Path) -> None:
    thumbs = [Image.open(p).resize((480, 270), Image.LANCZOS) for p in paths]
    cols = 3
    rows = (len(thumbs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * 480 + (cols + 1) * 12, rows * 270 + (rows + 1) * 12), (12, 12, 18))
    for i, t in enumerate(thumbs):
        sheet.paste(t, (12 + (i % cols) * 492, 12 + (i // cols) * 282))
    sheet.save(dest)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rom", type=Path, default=DEFAULT_ROM)
    ap.add_argument("--out", type=Path, default=Path(os.environ.get("TMPDIR") or Path(__file__).resolve().parent.parent / "tmp") / "quintra-steam-assets")
    ap.add_argument("--states", type=Path, default=None,
                    help="fixture dir (default: <out>/work/states)")
    ap.add_argument("--no-trailer", action="store_true")
    args = ap.parse_args()
    rom = args.rom.resolve()
    if not rom.exists() or not rom.with_suffix(".noi").exists():
        raise SystemExit(f"missing {rom} or its .noi; run make first")
    out = args.out.resolve()
    work = out / "work"
    states = (args.states or work / "states").resolve()
    shots_dir = out / "screenshots"
    for d in (work, shots_dir):
        d.mkdir(parents=True, exist_ok=True)
    log = work / "steam_store_assets.log"
    log.write_text("")

    from make_stage_states import select_rom_topology
    select_rom_topology(rom)
    ensure_states(rom, states, log)
    addrs = symbols(rom)

    scenes = [Scene(**{k: getattr(s, k) for k in (
        "name", "caption", "seconds", "state", "champion", "stage", "policy",
        "shot", "trailer", "seed")}) for s in SCENES]
    manifest = {"rom_sha256": sha256(rom), "rom_title": None, "scale": SCALE,
                "canvas": [W, H], "game_rect": [GAME_X, GAME_Y, GAME_W, GAME_H],
                "screenshots": [], "trailer": None}
    shot_paths = []
    for n, scene in enumerate(scenes, 1):
        print(f"[steam] recording {scene.name} ({scene.seconds}s)", flush=True)
        record_scene(scene, rom, states, addrs)
        if scene.shot:
            idx = pick_shot(scene)
            path = shots_dir / f"{n:02d}-{scene.name}.png"
            compose(scene.frames[idx]).save(path, optimize=True)
            raw = work / f"{n:02d}-{scene.name}-native.png"
            scene.frames[idx].save(raw)
            shot_paths.append(path)
            manifest["screenshots"].append({
                "file": str(path), "scene": scene.name, "frame": idx,
                "score": round(float(scene.scores[idx]), 1), "state": scene.state,
                "native": str(raw)})
    contact_sheet(shot_paths, out / "screenshots-contact-sheet.png")
    if not args.no_trailer:
        print("[steam] encoding trailer", flush=True)
        trailer = build_trailer(scenes, out / "trailer", log)
        trailer["probe"] = probe(Path(trailer["file"]))
        manifest["trailer"] = trailer
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(json.dumps({"screenshots": [s["file"] for s in manifest["screenshots"]],
                      "trailer": manifest["trailer"] and manifest["trailer"]["file"]}, indent=2))


if __name__ == "__main__":
    main()
