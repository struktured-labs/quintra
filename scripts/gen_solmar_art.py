#!/usr/bin/env python3
"""Solmar's Spark A sprite set (#1302) -> src/render/solmar_art.{c,h}.

Input: assets/solmar/spark_a_frames.json, the seven poses every hero ships
(idle, walk A, walk B, hurt, ascended, ascended step) as 16-wide
pixel rows ('.' transparent, 1 body, 2 outline, 3 accent). The art came from
the sprite-eval pipeline (gpt-image-2.6-sunburst, Carmelo's Spark A pick);
docs/art-drafts/solmar/spark-a-set/ on art/solmar-drafts has the runs.

assets/solmar/views.json adds his right-facing side view and his back view
(idle and the two walk beats) and his three gear-tier colour sets. They come from
the same pipeline; see docs/art-drafts/solmar/views/ on art/solmar-drafts. The side
and back of his Convergence form are own pixel work (#1966): the flames of its
front on the body of his walk views.

Solmar has no hero slot of his own: OBJ VRAM is full around every hero band.
He channels one of the five heroes' attacks, and that hero's slot in each band
holds nothing else while he plays, so his poses are written over it. His side
and back views go where the attack hero's own extra views go (hero_dir.h): the
slots hero_dir_slot(class, 1) and hero_dir_slot(class, 2), after the atlas.

  --check   regenerate in memory and fail if the checked-in C differs.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "assets" / "solmar" / "spark_a_frames.json"
VIEWS = ROOT / "assets" / "solmar" / "views.json"
OUT_C = ROOT / "src" / "render" / "solmar_art.c"
OUT_H = ROOT / "src" / "render" / "solmar_art.h"
BANK = 69
# (pose, OBJ band, tiles, stride): the native-slot bands tiles.h defines.
BANDS = (
    ("idle", "SPR_CLASS_BASE", 4, "SPR_CLASS_STRIDE"),
    ("walk_a", "SPR_CLASS_WALK_A_BASE", 4, "SPR_CLASS_STRIDE"),
    ("walk_b", "SPR_CLASS_WALK_B_BASE", 4, "SPR_CLASS_STRIDE"),
    ("hurt", "SPR_CLASS_HURT_BASE", 4, "SPR_CLASS_STRIDE"),
    ("ascended", "SPR_CLASS_ASCENDED_BASE", 4, "SPR_CLASS_STRIDE"),
    ("ascended_step", "SPR_CLASS_ASCENDED_STEP_BASE", 2, "2u"),
)

# A view's poses, in the bands tiles_load_hero_dir_atlas fills (rank 1 = side, rank 2 = back).
VIEW_POSES = ("idle", "walk_a", "walk_b", "ascended", "ascended_step")
VIEW_RANK = (("side", 1), ("up", 2))


def hex_rgb(s: str) -> tuple[int, int, int]:
    return int(s[1:3], 16), int(s[3:5], 16), int(s[5:7], 16)


def tiles(rows: list[str]) -> list[int]:
    """OAM order (TL, TR, BL, BR; a step strip is L, R), 2bpp."""
    assert all(len(r) == 16 for r in rows), "rows must be 16 wide"
    order = [(0, 0), (8, 0), (0, 8), (8, 8)] if len(rows) == 16 else [(0, 0), (8, 0)]
    out = []
    for ox, oy in order:
        for y in range(8):
            lo = hi = 0
            for x in range(8):
                c = rows[oy + y][ox + x]
                assert c in ".123", f"bad pixel {c!r}"
                v = int(c) if c != "." else 0
                if v & 1:
                    lo |= 0x80 >> x
                if v & 2:
                    hi |= 0x80 >> x
            out += [lo, hi]
    return out


def build() -> tuple[str, str]:
    d = json.loads(SRC.read_text())
    frames = d["frames"]
    arrays = []
    for pose in [b[0] for b in BANDS]:
        data = tiles(frames[pose]["rows"])
        assert data == [int(b, 16) for b in frames[pose]["c_bytes"]], f"{pose}: rows and c_bytes differ"
        body = "\n".join("    " + ", ".join(f"0x{b:02X}" for b in data[i:i + 16]) + ","
                         for i in range(0, len(data), 16))
        arrays.append(f"static const u8 solmar_{pose}[{len(data)}] = {{\n{body}\n}};")
    v = json.loads(VIEWS.read_text())
    for view, _ in VIEW_RANK:
        for pose in VIEW_POSES:
            rows = v["views"][view][pose]
            assert len(rows) == (8 if pose == "ascended_step" else 16), f"{view} {pose}: row count"
            data = tiles(rows)
            body = "\n".join("    " + ", ".join(f"0x{b:02X}" for b in data[i:i + 16]) + ","
                             for i in range(0, len(data), 16))
            arrays.append(f"static const u8 solmar_{view}_{pose}[{len(data)}] = {{\n{body}\n}};")
    pal = d["palette"]
    rgb = [hex_rgb(pal["1 body"]), hex_rgb(pal["2 outline"]), hex_rgb(pal["3 accent"])]
    cols = ", ".join(f"BGR555({r >> 3:2d}, {g >> 3:2d}, {b >> 3:2d})" for r, g, b in rgb)
    tiers = []
    for t in v["tiers"]:
        assert all(0 <= c <= 31 for k in ("body", "outline", "accent") for c in t[k]), "tier colours are 5-bit"
        tiers.append("{ BGR555( 0,  0,  0), " + ", ".join(
            "BGR555({:2d}, {:2d}, {:2d})".format(*t[k]) for k in ("body", "outline", "accent")) + " }")
    assert len(tiers) == 3, "three gear tiers"
    tier_s = ", \\\n    ".join(tiers)
    view_writes = "\n".join(
        f"    solmar_view_write(hero_dir_slot(slot, {rank}), solmar_{view}_idle, solmar_{view}_walk_a,\n"
        f"        solmar_{view}_walk_b, solmar_{view}_ascended, solmar_{view}_ascended_step);"
        for view, rank in VIEW_RANK)
    writes = "\n".join(
        f"    set_sprite_data((u8)({band} + (u8)(slot * {stride})), {n}, solmar_{pose});"
        for pose, band, n, stride in BANDS)
    arrays_s = "\n\n".join(arrays)
    c = f"""// Auto-generated by scripts/gen_solmar_art.py from assets/solmar/. Do not edit.
#pragma bank {BANK}
// Banks 1-31 are full; new files live in bank 32 and up.
//
// Solmar's Spark A poses (#1302). He has no OBJ slot of his own: he plays
// with one hero's attack, and that hero's slot in every band is his for the
// run, so solmar_art_load writes his poses over it after the shared hero
// loads.

#include <gb/gb.h>
#include "core/types.h"
#include "game/hero_dir.h"
#include "game/player.h"
#include "render/solmar_art.h"
#include "render/tiles.h"

BANKREF(solmar_art_load)

{arrays_s}

static void solmar_art_write(u8 slot) {{
    VBK_REG = 0;
{writes}
}}

// One extra view into a free slot, in the idle, stride and Convergence bands.
static void solmar_view_write(u8 slot, const u8 *idle, const u8 *walk_a,
        const u8 *walk_b, const u8 *ascended, const u8 *step) {{
    set_sprite_data((u8)(SPR_CLASS_BASE + (u8)(slot * SPR_CLASS_STRIDE)), 4, idle);
    set_sprite_data((u8)(SPR_CLASS_WALK_A_BASE + (u8)(slot * SPR_CLASS_STRIDE)), 4, walk_a);
    set_sprite_data((u8)(SPR_CLASS_WALK_B_BASE + (u8)(slot * SPR_CLASS_STRIDE)), 4, walk_b);
    set_sprite_data((u8)(SPR_CLASS_ASCENDED_BASE + (u8)(slot * SPR_CLASS_STRIDE)), 4, ascended);
    set_sprite_data((u8)(SPR_CLASS_ASCENDED_STEP_BASE + (u8)(slot * 2u)), 2, step);
}}

// His front poses over the attack hero's slot, then his side and back
// views over the slots the attack hero's own extra views were just loaded into.
void solmar_art_load(void) BANKED {{
    u8 slot;
    if (!PLAYER_IS_SOLMAR) return;
    slot = player.class_id < 5 ? player.class_id : 0;
    solmar_art_write(slot);
{view_writes}
}}

void solmar_preview_load(u8 tile) BANKED {{
    VBK_REG = 0;
    set_sprite_data(tile, 4, solmar_idle);
}}

void solmar_rival_load(u8 tile) BANKED {{
    VBK_REG = 1;
    set_sprite_data(tile, 4, solmar_idle);
    set_sprite_data((u8)(tile + 4), 4, solmar_walk_a);
    set_sprite_data((u8)(tile + 8), 4, solmar_walk_b);
    set_sprite_data((u8)(tile + 12), 4, solmar_side_idle);
    set_sprite_data((u8)(tile + 16), 4, solmar_side_walk_a);
    set_sprite_data((u8)(tile + 20), 4, solmar_side_walk_b);
    set_sprite_data((u8)(tile + 24), 4, solmar_up_idle);
    set_sprite_data((u8)(tile + 28), 4, solmar_up_walk_a);
    set_sprite_data((u8)(tile + 32), 4, solmar_up_walk_b);
    set_sprite_data((u8)(tile + 36), 4, solmar_hurt);
    set_sprite_data((u8)(tile + 57), 4, solmar_ascended);
    VBK_REG = 0;
}}
"""
    h = """// Auto-generated by scripts/gen_solmar_art.py. Do not edit.
#ifndef QUINTRA_RENDER_SOLMAR_ART_H
#define QUINTRA_RENDER_SOLMAR_ART_H

#include <gb/gb.h>
#include "core/types.h"

// Solmar's OBJ colours (0 transparent, body, outline, accent), as an
// initializer: class_palettes.c keeps its copy in its own bank.
#define SOLMAR_OBJ_PALETTE { BGR555( 0,  0,  0), %s }
// His gear tiers 1-3 (amber and rose), the same order and colour slots.
#define SOLMAR_OBJ_TIER_PALETTES { \\
    %s }

// Writes Solmar's poses over the native slot of the hero whose attack he
// carries (player.class_id), in the idle, stride, hurt, Convergence and
// Convergence-step bands, and his side and back views over that hero's two
// extra-view slots in the same bands but hurt (call it after
// tiles_load_hero_dir_atlas). No-op unless the player is Solmar.
void solmar_art_load(void) BANKED;
// His idle pose at OBJ tiles tile..tile+3 (class select's preview).
void solmar_preview_load(u8 tile) BANKED;
// The duel's Solmar (#1915), 40 tiles of OBJ bank 1 from `tile`: idle and two
// strides from the front, the side (facing right) and the back, then hurt; his
// Convergence form at tile + 57.
void solmar_rival_load(u8 tile) BANKED;

#endif
""" % (cols, tier_s)
    return c, h


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    c, h = build()
    if a.check:
        bad = [p.name for p, t in ((OUT_C, c), (OUT_H, h)) if not p.exists() or p.read_text() != t]
        if bad:
            print(f"gen_solmar_art: stale {bad}; run scripts/gen_solmar_art.py", file=sys.stderr)
            return 1
        print("gen_solmar_art: up to date")
        return 0
    OUT_C.write_text(c)
    OUT_H.write_text(h)
    print(f"gen_solmar_art: wrote {OUT_C.name}, {OUT_H.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
