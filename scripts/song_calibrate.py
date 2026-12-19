#!/usr/bin/env python3
"""Calibrate song mode's per-bar gains against what the cart sounds (#1557).

For every song in MANIFEST, writes <song>.cal.json beside its IR (see
retro_chip_music/calibration.py): the take's per-bar level, the cart's with
every bar at gain 15, and the cart's at the first compensated gains. Each
level is score.bar_features' DC-blocked RMS, the one the gate's heard_r
reads. Three music-render builds:

  1. song_emit_quintra --full-gain, render  -> take, full
  2. emit with {take, full},          render  -> pass, pass_gains
  3. emit with the finished file (the gains the cart ships)

It leaves src/audio/songs emitted from the finished calibration and the
music-render ROM built from it. If any step fails, the calibrations it
replaced are put back and src/audio/songs is re-emitted from them. Note
that the emitter writes the MANIFEST's songs only: calibrate with the
manifest of every song that ships. The gate never runs this: a calibration is
an input, made on purpose, and the same ROM sources and IR give the same
file.

  uv run --with pyboy==2.7.0 --with numpy --with scipy --with soundfile \\
      --with librosa --with mido python scripts/song_calibrate.py MANIFEST.json
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "retro_chip_music"))
sys.path.insert(0, str(ROOT / "scripts"))
import song_emit_quintra                                  # noqa: E402
from quintra_tmp import tmp_root                          # noqa: E402
from render_song_gate import ROM, SongRender, console_events, write_wave   # noqa: E402
from retro_chip_music import calibration, score           # noqa: E402
from retro_chip_music.ir import Song                      # noqa: E402


def build(log: Path) -> None:
    # A song object from an earlier emit links into the ROM even when its
    # source has moved banks or gone: the render then plays nothing.
    for o in (ROOT / "obj-music-render/src/audio/songs").glob("*"):
        o.unlink()
    with log.open("w") as f:
        r = subprocess.run(["make", "-j4", "music-render"], cwd=ROOT, stdout=f, stderr=subprocess.STDOUT)
    if r.returncode:
        raise SystemExit(f"make music-render failed: see {log}")


def per_bar(audio: Path, starts: list[float], n: int) -> list[float]:
    """n bars of DC-blocked RMS; a render that ends early is extended at its
    own mean bar length (the last bars then read what is there)."""
    starts = list(starts[:n + 1])
    step = (starts[-1] - starts[0]) / max(1, len(starts) - 1)
    while len(starts) < n + 1:
        starts.append(starts[-1] + step)
    rms, _ = score.bar_features(audio, starts)
    return [float(x) for x in rms]


def render_levels(manifest: list[dict], work: Path) -> dict[str, list[float]]:
    out = {}
    for e in manifest:
        song = Song.load(Path(e["ir"]))
        # The render slot, as render_song_gate picks it (#1563's "render").
        slot = int(e["render"], 0) if "render" in e else e["track"] - 9
        r = SongRender(ROM).play(slot, song.rows)
        ev = console_events(r["played"], song.rows, song.grid.rows_per_bar)
        wav = work / f"{e['slug']}.wav"
        write_wave(wav, r["pcm"])
        out[e["slug"]] = per_bar(wav, ev["bar_starts"], song.bars)
    return out


def calibrate(manifest: list[dict], work: Path) -> None:
    lanes = work / "lanes"
    song_emit_quintra.emit(manifest, lanes, full_gain=True)
    build(work / "make-full.log")
    full = render_levels(manifest, work)
    for e in manifest:
        song = Song.load(Path(e["ir"]))
        g = song.grid
        take = per_bar(Path(e["take"]), [g.t0 + b * g.bar_sec for b in range(song.bars + 1)], song.bars)
        calibration.save(Path(e["ir"]), {"version": 1, "take": take, "full": full[e["slug"]]})

    # The pass render plays what the emitter reads back from the files just
    # saved (rounded), so its gains are taken from those files too.
    song_emit_quintra.emit(manifest, lanes)
    build(work / "make-pass.log")
    sounded = render_levels(manifest, work)
    for e in manifest:
        c = calibration.load(Path(e["ir"]))
        c["pass_gains"] = calibration.gains(c)
        c["pass"] = sounded[e["slug"]]
        p = calibration.save(Path(e["ir"]), c)
        c = calibration.load(Path(e["ir"]))
        g = calibration.gains(c)
        full_a = np.asarray(calibration.effective_full(c))
        lvl = np.asarray(g) / calibration.GAIN_FULL * full_a
        r = float(np.corrcoef(lvl, c["take"])[0, 1])
        print(f"[song-cal] {e['slug']}: {p.name}, gains {min(g)}..{max(g)}, mean level "
              f"{lvl.mean() / full_a.mean():.2f} of full, predicted heard_r {r:.3f}", flush=True)

    song_emit_quintra.emit(manifest, lanes)
    build(work / "make-final.log")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("manifest", type=Path)
    a = ap.parse_args()
    manifest = json.loads(a.manifest.read_text())
    work = Path(tempfile.mkdtemp(prefix="song-cal-", dir=tmp_root()))
    # Any calibration this run replaces, to put back if it fails part way:
    # a half-made file would otherwise set the next emit's gains.
    old = {e["slug"]: (calibration.path_for(Path(e["ir"])).read_bytes()
                       if calibration.path_for(Path(e["ir"])).exists() else None)
           for e in manifest}
    try:
        calibrate(manifest, work)
    except BaseException:
        for e in manifest:
            p = calibration.path_for(Path(e["ir"]))
            if old[e["slug"]] is None:
                p.unlink(missing_ok=True)
            else:
                p.write_bytes(old[e["slug"]])
        song_emit_quintra.emit(manifest, work / "lanes")
        print(f"[song-cal] FAILED: calibrations restored and src/audio/songs re-emitted from "
              f"them; rebuild before rendering. Logs and renders: {work}", file=sys.stderr)
        raise
    shutil.rmtree(work)
    return 0


if __name__ == "__main__":
    sys.exit(main())
