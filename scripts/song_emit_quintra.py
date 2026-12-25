#!/usr/bin/env python3
"""Emit converted songs into Quintra's song mode (#1528).

retro_chip_music turns a take into a song IR and the GBC profile lays it
out as four lanes a row; this writes Quintra's side of it:

  src/audio/songs/song_<slug>.c   the rows, packed into the highest free banks
  src/audio/songs/song_index.h    each song's header and its track id,
                                  included by music_song_start.c
  <out>/<slug>.lanes.json         the lanes, folds and drum collisions

A song whose IR has a stored calibration beside it (<song>.cal.json, from
scripts/song_calibrate.py) gets its density-compensated bar gains (#1557).

usage: song_emit_quintra.py MANIFEST.json [--out DIR] [--songs-dir DIR] [--full-gain]
  --songs-dir  emit standalone C scores outside the reviewed split-bank catalog
  --full-gain  every bar at gain 15 (the calibration's own full render)
  MANIFEST: [{"track": 9, "slug": "crystal_colossus", "ir": "path.json",
              "lead_duty": 128, ...}, ...]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

if __package__:
    from .song_expression import pack_expression
    from . import song_pack
else:
    from song_expression import pack_expression
    import song_pack

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "retro_chip_music"))
from retro_chip_music import calibration                 # noqa: E402
from retro_chip_music.ir import Song                     # noqa: E402
from retro_chip_music.profiles import gbc                # noqa: E402

SONGS = ROOT / "src/audio/songs"
FIRST_BANK = 33         # banks 1-31 are full (CLAUDE.md); 32 is the pin floor
LAST_BANK = 63          # a 1 MiB cart (scripts/check_cartridge.py)


def free_banks() -> list[int]:
    """Banks no other source pins, highest first: songs fill the top of the
    cart, so new gameplay files keep taking the low free banks."""
    pinned = set()
    for c in (ROOT / "src").rglob("*.c"):
        if c.parent == SONGS:
            continue
        m = re.search(r"^\s*#pragma bank (\d+)", c.read_text(errors="replace"), re.M)
        if m:
            pinned.add(int(m.group(1)))
    return [b for b in range(LAST_BANK, FIRST_BANK - 1, -1) if b not in pinned]
FRAME_HZ = 4194304 / 70224      # 59.7275 frames a second
BANK_BYTES = 16384
# Song voices unless a manifest entry says otherwise: a sustaining lead
# (no envelope decay, so a held note holds), a quieter counter-line, the
# bass at full wave level.
VOICE = {"lead_duty": 0x80, "lead_envelope": 0xB0, "counter_duty": 0x40,
         "counter_envelope": 0x70, "wave_level": 0x20, "wave_shape": 1}


def pack(sizes: list[int], banks: list[int], limit: int = BANK_BYTES) -> list[int]:
    """A bank for each song: first fit, largest first, into the free banks
    highest first. A bank may hold several songs (each its own file pinned
    to it); 11 songs share the 10 banks the cart has free (54-63)."""
    used: dict[int, int] = {}
    out = [0] * len(sizes)
    for i in sorted(range(len(sizes)), key=lambda i: -sizes[i]):
        for b in banks:
            if used.get(b, 0) + sizes[i] <= limit:
                used[b] = used.get(b, 0) + sizes[i]
                out[i] = b
                break
        else:
            raise SystemExit(f"no free bank left for song {i} ({sizes[i]} B); free banks {banks}")
    return out


def q12(song: Song) -> int:
    """Frames a row in 4.12; the driver's u16 accumulator needs < 15."""
    v = round(song.grid.row_sec * FRAME_HZ * 4096)
    if v >= 0xF000:
        raise SystemExit(f"{song.name}: {v / 4096:.2f} frames a row is too slow for 4.12")
    return v


def emit(manifest: list[dict], out: Path, full_gain: bool = False,
         replace_catalog: bool = False, songs_dir: Path = SONGS) -> list[dict]:
    # This emitter places all data beside the note rows. The listening
    # build has independently banked tables and a split Hexa coda.
    if (songs_dir / "coda.c").exists() or any(songs_dir.glob("expression_*.c")):
        raise SystemExit("split-bank score detected: choose --songs-dir pointing to an empty directory to preserve reviewed tables")
    songs_dir.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    slugs = [e["slug"] for e in manifest]
    if not slugs or len(set(slugs)) != len(slugs) or len({e["track"] for e in manifest}) != len(slugs):
        raise SystemExit("expected a non-empty manifest with unique slugs and tracks")
    if any(not re.fullmatch("[a-z][a-z0-9_]*", slug) for slug in slugs):
        raise SystemExit("invalid song slug")
    stale = set(songs_dir.glob("song_*.c")) - {songs_dir / f"song_{slug}.c" for slug in slugs}
    if stale and not replace_catalog:
        raise SystemExit("manifest would remove songs: " + ", ".join(sorted(p.name for p in stale))
                         + ". Use --replace-catalog only in a disposable build.")
    headers, report = [], []
    laid = []
    for entry in manifest:
        song = Song.load(Path(entry["ir"]))
        q12(song)  # validate tempo before touching any output
        # A stored calibration beside the IR sets the gains (#1557).
        lanes = gbc.lay_out(song, None if full_gain else calibration.load(Path(entry["ir"])),
                            full_gain)
        raw_ir = json.loads(Path(entry['ir']).read_text())
        rpb = song.grid.rows_per_bar
        if rpb <= 0 or rpb & (rpb - 1):
            raise SystemExit(f"{entry['slug']}: {rpb} rows a bar is not a power of two")
        for key, size, limit in (("row_expr", lanes.rows(), 255), ("row_fx", lanes.rows(), 3),
                                 ("bar_arp", (lanes.rows() + rpb - 1) // rpb, 255)):
            if key in raw_ir:
                arr = raw_ir[key]
                if (not isinstance(arr, list) or len(arr) != size or
                        any(type(v) is not int or not 0 <= v <= limit for v in arr)):
                    raise SystemExit(f"{entry['slug']}: {key} requires {size} integers in 0..{limit}")
        exprs, fxs = pack_expression(raw_ir.get("row_expr", []), raw_ir.get("row_fx", []), lanes.rows())
        arps = list(raw_ir.get('bar_arp', []))
        if arps:
            while len(arps) % 4:
                arps.append(0x00)
        data = song_pack.pack(lanes.interleaved())
        total_b = len(data) + len(lanes.gains) + len(lanes.styles) + len(exprs) + len(arps) + len(fxs)
        if total_b > BANK_BYTES:
            raise SystemExit(f"{entry['slug']}: {total_b} B does not fit a bank")
        if lanes.styles and len(lanes.styles) < -(-song.bars // 4) * 4:
            raise SystemExit(f"{entry['slug']}: {len(lanes.styles)} style bytes for {song.bars} bars "
                             "(the driver reads a style a bar, four at a time)")
        laid.append((entry, song, lanes, data, exprs, arps, fxs))
    where = pack([len(d) + len(l.gains) + len(l.styles) + len(e) + len(a) + len(f) for _, _, l, d, e, a, f in laid], free_banks())
    for (entry, song, lanes, data, exprs, arps, fxs), bank in zip(laid, where):
        slug = entry["slug"]
        rows = song_pack.c_bytes(data)
        (songs_dir / f"song_{slug}.c").write_text(
            f"#pragma bank {bank}\n"
            f"// {song.name}: {lanes.rows()} rows ({song.bars} bars at "
            f"{song.grid.bpm:.2f} BPM), CH2 lead, CH1 counter, CH3 bass, CH4 drum.\n"
            "// Generated by scripts/song_emit_quintra.py from retro_chip_music (#1528).\n"
            "// Do not edit: re-run the converter.\n"
            "#include <gb/gb.h>\n#include \"core/types.h\"\n\n"
            f"{song_pack.MARK}\n"
            f"const u8 song_{slug}_rows[{len(data)}] = {{\n{rows}\n}};\n\n"
            "// A volume a bar (0..15): the take's own loudness, fades included.\n"
            f"const u8 song_{slug}_gains[{len(lanes.gains)}] = {{\n"
            + ",\n".join("    " + ",".join(f"{v:2d}" for v in lanes.gains[k:k + 16])
                          for k in range(0, len(lanes.gains), 16))
            + "\n};\n"
            + ("" if not lanes.styles else
               "\n// Per-bar timbre/vibrato style byte (music_song.h).\n"
               f"const u8 song_{slug}_styles[{len(lanes.styles)}] = {{\n"
               + ",\n".join("    " + ",".join(f"0x{v:02X}" for v in lanes.styles[k:k + 16])
                             for k in range(0, len(lanes.styles), 16))
               + "\n};\n")
            + ("" if not exprs else
               "\n// Four-row velocity/sustain dictionary.\n"
               f"const u8 song_{slug}_exprs[{len(exprs)}] = {{\n"
               + ",\n".join("    " + ",".join(f"0x{v:02X}" for v in exprs[k:k + 16])
                             for k in range(0, len(exprs), 16))
               + "\n};\n")
            + ("" if not arps else
               "\n// Per-bar CH1 30Hz chord arpeggio intervals (v5).\n"
               f"const u8 song_{slug}_arps[{len(arps)}] = {{\n"
               + ",\n".join("    " + ",".join(f"0x{v:02X}" for v in arps[k:k + 16])
                             for k in range(0, len(arps), 16))
               + "\n};\n")
            + ("" if not fxs else
               "\n// Dictionary index and four packed 2-bit CH2 effects per group, then padding.\n"
               f"const u8 song_{slug}_fxs[{len(fxs)}] = {{\n"
               + ",\n".join("    " + ",".join(f"0x{v:02X}" for v in fxs[k:k + 16])
                             for k in range(0, len(fxs), 16))
               + "\n};\n"))
        voice = {k: entry.get(k, v) for k, v in VOICE.items()}
        rpb = song.grid.rows_per_bar
        headers.append((entry["track"], slug, lanes.rows(), song.loop_row, q12(song), bank, voice,
                        rpb.bit_length() - 1, bool(lanes.styles), bool(exprs), bool(arps), bool(fxs)))
        (out / f"{slug}.lanes.json").write_text(json.dumps({
            "slug": slug, "track": entry["track"], "bank": bank, "rows": lanes.rows(),
            "row_frames_q12": q12(song), "bytes": len(data), "voice": voice,
            "lanes": {"lead": lanes.lead, "counter": lanes.counter,
                      "bass": lanes.bass, "drum": lanes.drum}, "gains": lanes.gains,
            "folds": lanes.folds, "collisions": lanes.collisions}))
        report.append({"slug": slug, "bank": bank, "rows": lanes.rows(), "bytes": len(data),
                       "folds": len(lanes.folds), "collisions": len(lanes.collisions)})
    lines = [
        "// Song mode's track index (#1528). Generated by scripts/song_emit_quintra.py:",
        "// one entry per converted take, its track id (music.h) and its header,",
        "// for music_song_start.c; music_song.c takes the names only. Do not edit.",
        "#ifndef QUINTRA_AUDIO_SONGS_SONG_INDEX_H",
        "#define QUINTRA_AUDIO_SONGS_SONG_INDEX_H", "",
        '#include "audio/music_song.h"', ""]
    for track, slug, rows, loop, rq12, bank, v, shift, has_style, has_expr, has_arp, has_fx in headers:
        lines.append(f"extern const u8 song_{slug}_rows[];")
        lines.append(f"extern const u8 song_{slug}_gains[];")
        if has_style:
            lines.append(f"extern const u8 song_{slug}_styles[];")
        if has_expr:
            lines.append(f"extern const u8 song_{slug}_exprs[];")
        if has_arp:
            lines.append(f"extern const u8 song_{slug}_arps[];")
        if has_fx:
            lines.append(f"extern const u8 song_{slug}_fxs[];")
    lines += ["", "#ifndef SONG_INDEX_NAMES_ONLY"]
    for track, slug, rows, loop, rq12, bank, v, shift, has_style, has_expr, has_arp, has_fx in headers:
        style_ptr = f"song_{slug}_styles" if has_style else "0"
        expr_ptr = f"song_{slug}_exprs" if has_expr else "0"
        arp_ptr = f"song_{slug}_arps" if has_arp else "0"
        fx_ptr = f"song_{slug}_fxs" if has_fx else "0"
        lines.append(
            f"static const music_song_t song_{slug} = {{ song_{slug}_rows, {rows}, {loop}, "
            f"0x{rq12:04X}, {bank}, 0x{v['lead_duty']:02X}, 0x{v['lead_envelope']:02X}, "
            f"0x{v['counter_duty']:02X}, 0x{v['counter_envelope']:02X}, "
            f"0x{v['wave_level']:02X}, {v['wave_shape']}, song_{slug}_gains, {shift}, {style_ptr}, {expr_ptr}, {arp_ptr}, {fx_ptr}, 0 }};")
    n = len(headers)
    lines += ["", f"#define SONG_INDEX_COUNT {n}"]
    if n:
        lines.append(f"static const u8 song_index_track[{n}] = {{ "
                     + ", ".join(str(h[0]) for h in headers) + " };")
        lines.append(f"static const music_song_t *const song_index_header[{n}] = {{ "
                     + ", ".join(f"&song_{h[1]}" for h in headers) + " };")
    else:
        lines.append("static const u8 song_index_track[1] = { 0xFF };")
        lines.append("static const music_song_t *const song_index_header[1] = { 0 };")
    lines += ["#endif  // SONG_INDEX_NAMES_ONLY", "", "#endif", ""]
    (songs_dir / "song_index.h").write_text("\n".join(lines))
    for old in stale:
        old.unlink()
    return report


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("manifest", type=Path)
    ap.add_argument("--out", type=Path, default=ROOT / "tmp/songs")
    ap.add_argument("--songs-dir", type=Path, default=SONGS, help="standalone C score output directory")
    ap.add_argument("--full-gain", action="store_true")
    ap.add_argument("--replace-catalog", action="store_true", help="remove songs omitted from manifest")
    a = ap.parse_args()
    for r in emit(json.loads(a.manifest.read_text()), a.out, a.full_gain, a.replace_catalog, a.songs_dir):
        print(f"[song-emit] {r['slug']}: bank {r['bank']}, {r['rows']} rows, "
              f"{r['bytes']} B, {r['folds']} folds, {r['collisions']} drum collisions")
    return 0


if __name__ == "__main__":
    sys.exit(main())
