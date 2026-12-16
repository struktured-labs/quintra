"""#1300 step 3: Hexa Dragmar's limb poses on the approved 2x2 F base.

Each head and the tail has a box (boxes.py). gpt-image-2.6-sunburst redraws the box from the
base crop in a TELEGRAPH (wind-up) and an ATTACK pose; idle is the base itself. Each render is
quantized onto the base's five art palettes. A cell that still matches the base keeps the base
tile (free); any other tile already among the 447 body tiles is free too. The rest are the pose's
new tiles, merged down to a per-pose cap. Spend goes to the shared sprite-eval ledger.

  limbs.py refs                  crop references
  limbs.py gen --n 2 [--round 1] renders (skips renders already on disk)
  limbs.py quant [--cap 20]      quantize every render -> quant/<id>.pkl + stats
OPENAI_API_KEY comes from the environment and is never printed.
"""
import argparse
import base64
import json
import pickle
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import base as B  # noqa: E402
from boxes import BOXES, PERSONA  # noqa: E402

from sprite_eval.spend import Ledger, usage_cost  # noqa: E402

HERE = B.HERE
T = B.T
MODEL = "gpt-image-2.6-sunburst"
RUN_MAX_USD = 6.0
SIDE = 1024
# Palettes a limb's cells may take (0 body, 1 heart/flame, 2 orange, 3 yellow, 4 cool).
# Round 1-2 limited each head to its own family; the wolf's yellow eyes then had nowhere to go.
ALLOWED = {"wolf": (0, 1, 2, 3), "crow": (0, 1, 3, 4), "wasp": (0, 1, 3, 2), "lizard": (0, 1, 4, 3),
           "fish": (0, 1, 4), "tail": (0, 1)}
POSES = {
    "telegraph": {
        "wolf": "it REARS BACK to warn the hero: ears pinned flat, eyes glowing, the mouth opening wide to show its fangs, about to snap",
        "crow": "it PULLS ITS HEAD BACK to warn the hero: crest raised high, eyes narrowed, beak cracked open, about to peck",
        "wasp": "it WINDS UP to warn the hero: antennae shot straight up, eyes glaring, mandibles spread open, about to spit a stinger",
        "lizard": "it WINDS UP to warn the hero: cheeks puffed out, a bright fire spark glowing in its half-open mouth, about to breathe fire",
        "fish": "it WINDS UP to warn the hero: cheeks puffed round, fins flared wide, a bubble forming in its open mouth",
        "tail": "it WINDS UP to warn the hero: the tail curls back and the flame fin flares big and extra bright, about to sweep",
    },
    "attack": {
        "wolf": "it ATTACKS: snapping forward with its jaws wide open in a big cute bite",
        "crow": "it ATTACKS: jabbing forward, beak wide open in a loud caw",
        "wasp": "it ATTACKS: mandibles wide open, spitting a small stinger shot forward",
        "lizard": "it ATTACKS: jaws wide open, breathing a short cute burst of pink and cream fire",
        "fish": "it ATTACKS: mouth wide open, spitting a big round bubble forward",
        "tail": "it ATTACKS: the tail whips across in a sweep, the flame fin swung forward with a few motion streaks",
    },
}
STYLE = ("Retro Game Boy Color boss art: true low-resolution pixel art shown enlarged with big crisp square "
         "pixels, no anti-aliasing, no gradients, no glow, flat colours, a dark navy sanctum floor, seen "
         "straight from above like a Zelda: Link's Awakening DX room.")
PROMPT = """{style}
The FIRST image is a crop of the arena of HEXA DRAGMAR, a huge, cute five-headed dragon boss whose violet scaly body coils around the arena. The crop shows {persona}, rising from its violet scaly neck, on the navy floor. The SECOND image is the whole arena, for context only.
Redraw the FIRST image EXACTLY: the same crop, the same framing, the same size and position, the same big square pixels, the same colours, the same violet scales and the same navy floor, with ONE change: {pose}.
It stays the same character with the same face and personality, cute and appealing like Kirby's Dream Land 2 and Pokemon Crystal, and the pose must read at a glance at tiny size. Keep it inside the crop. Few colours, big simple shapes, no texture noise. No text, no labels, no borders.{fix}"""


def ledger():
    return Ledger(Path("~/.local/share/argon_usage.jsonl").expanduser(), 300.0, RUN_MAX_USD, "quintra-lane3")


def spent():
    p = HERE / "spend.json"
    return json.loads(p.read_text())["usd"] if p.exists() else 0.0


def add_spend(usd):
    (HERE / "spend.json").write_text(json.dumps({"usd": round(spent() + usd, 3)}))


def box_px(limb):
    x0, y0, x1, y1 = BOXES[limb]
    return x0 * T, y0 * T, x1 * T, y1 * T


def frame(limb):
    """Where the box crop sits in the square reference: (scale, ox, oy)."""
    x0, y0, x1, y1 = box_px(limb)
    w, h = x1 - x0, y1 - y0
    s = SIDE // max(w, h)
    return s, (SIDE - w * s) // 2, (SIDE - h * s) // 2


def cmd_refs(_):
    clean = Image.open(HERE / "refs/base_clean.png").convert("RGB")
    floor = tuple(int(v) for v in np.asarray(clean)[2, 2])
    for limb in BOXES:
        x0, y0, x1, y1 = box_px(limb)
        s, ox, oy = frame(limb)
        crop = clean.crop((x0, y0, x1, y1)).resize(((x1 - x0) * s, (y1 - y0) * s), Image.NEAREST)
        ref = Image.new("RGB", (SIDE, SIDE), floor)
        ref.paste(crop, (ox, oy))
        ref.save(HERE / f"refs/crop_{limb}.png")
    clean.resize((960, 864), Image.NEAREST).save(HERE / "refs/arena_ctx.png")


def render(led, tag, prompt, refs, n):
    raw = HERE / "raw"
    have = sorted(raw.glob(f"{tag}_*.png"))
    if len(have) >= n:
        return
    if spent() + n * 0.3 > RUN_MAX_USD:
        raise SystemExit(f"run budget: ${spent():.2f} spent of ${RUN_MAX_USD}")
    led.check(extra=n * 0.3)
    (raw / f"{tag}.prompt.txt").write_text(prompt)
    from openai import OpenAI
    client = OpenAI()
    resp = None
    for attempt in range(3):
        files = [open(r, "rb") for r in refs]
        try:
            resp = client.images.edit(model=MODEL, image=files, prompt=prompt, size="1024x1024",
                                      quality="high", n=n)
            break
        except Exception as ex:  # noqa: BLE001 - report (never the key) and retry
            print(f"  {tag} attempt {attempt + 1}: {type(ex).__name__}: {str(ex)[:200]}", flush=True)
            time.sleep(5 * (attempt + 1))
        finally:
            for f in files:
                f.close()
    if resp is None:
        return
    est = usage_cost("image", getattr(resp, "usage", None)) or n * 0.3
    led.record("openai", MODEL, f"hexa limbs #1300 {tag}", {"images": n}, est)
    add_spend(est)
    for k, d in enumerate(resp.data):
        (raw / f"{tag}_{k}.png").write_bytes(base64.b64decode(d.b64_json))
    print(f"  {tag}: {n} render(s), ${est:.2f}", flush=True)


def cmd_gen(a):
    (HERE / "raw").mkdir(exist_ok=True)
    led = ledger()
    fixes = json.loads((HERE / "fixes.json").read_text()) if a.round > 1 else {}
    limbs = a.limbs.split(",") if a.limbs else list(BOXES)
    for limb in limbs:
        for pose, descs in POSES.items():
            key = f"{limb}_{pose}"
            if a.round > 1 and key not in fixes:
                continue
            fix = f"\nAlso: {fixes[key]}" if key in fixes else ""
            prompt = PROMPT.format(style=STYLE, persona=PERSONA[limb], pose=descs[limb], fix=fix)
            render(led, f"r{a.round}_{key}", prompt,
                   [HERE / f"refs/crop_{limb}.png", HERE / "refs/arena_ctx.png"], a.n)


# ---- quantization ------------------------------------------------------------------------------

def sample_box(path, limb):
    """The render's box region back at 1 art pixel per pixel (centre samples), GBC 5-bit levels."""
    im = np.asarray(Image.open(path).convert("RGB").resize((SIDE, SIDE)), np.float32)
    x0, y0, x1, y1 = box_px(limb)
    s, ox, oy = frame(limb)
    ys = (oy + (np.arange(y1 - y0) + 0.5) * s).astype(int)
    xs = (ox + (np.arange(x1 - x0) + 0.5) * s).astype(int)
    # a 3x3 median around each centre resists a stray anti-aliased pixel
    out = np.zeros((len(ys), len(xs), 3), np.float32)
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            out[j, i] = np.median(im[y - 1:y + 2, x - 1:x + 2].reshape(-1, 3), 0)
    return B.q2c.gc.gbc5(out)


def fit(cell, pal):
    d = np.linalg.norm(cell[:, :, None, :] - pal[None, None], axis=3)
    ix = d.argmin(2)
    return ix.astype(np.int8), float(d.min(2).mean())


def fit_pose(path, limb, q, keep_err=26.0):
    g = B.cell_grid(q)
    pals = q["pals"]
    ft = B.eq.floor_tile()
    x0, y0, x1, y1 = BOXES[limb]
    img = sample_box(path, limb)
    cells = {}
    for ty in range(y0, y1):
        for tx in range(x0, x1):
            c = img[(ty - y0) * T:(ty - y0 + 1) * T, (tx - x0) * T:(tx - x0 + 1) * T]
            kind, p0, ix0 = g[ty][tx]
            base_img = ft if kind == "floor" else pals[p0][ix0]
            if np.linalg.norm(c - base_img, axis=2).mean() < keep_err:
                cells[(ty, tx)] = g[ty][tx]            # unchanged from the base: free
                continue
            if np.linalg.norm(c - ft, axis=2).mean() < 30 or (np.linalg.norm(c - pals[0][0], axis=2) < 40).mean() > 0.9:
                cells[(ty, tx)] = ("floor", None, None)
                continue
            best = min((fit(c, pals[p]) + (p,) for p in ALLOWED[limb]), key=lambda r: r[1])
            cells[(ty, tx)] = ("art", best[2], best[0])
    return cells


def merge_poses(poses, body, pals, cap):
    """Joint cap over one limb's poses: the new tiles (not in the body set) of all its poses
    together, merged down to `cap` by dropping the tile whose cells cost least to redraw with the
    best other resident tile (any flip). Only cells already in this palette's colours compete, so a
    merge never borrows a tile whose indices turn into stray colours: cost is measured in the
    cell's own palette. Returns per-pose stats."""
    key = B.canon
    new = {}
    for pi, cells in enumerate(poses):
        for pos, (kind, p, ix) in cells.items():
            if kind == "art" and key(ix) not in body:
                new.setdefault(key(ix), []).append((pi, pos))
    raw_new = len(new)
    body_arr = np.array([np.frombuffer(k, np.int8).reshape(T, T) for k in body])
    merge_err = 0.0
    while len(new) > cap:
        keys = list(new)
        new_arr = np.array([np.frombuffer(k, np.int8).reshape(T, T) for k in keys])
        best = None
        for n_i, k in enumerate(keys):
            others = np.concatenate([body_arr, np.delete(new_arr, n_i, 0)])
            cands = np.concatenate([others, others[:, :, ::-1], others[:, ::-1], others[:, ::-1, ::-1]])
            cost = np.zeros(len(cands))
            for pi, pos in new[k]:
                _, pp, ix = poses[pi][pos]
                cost += np.linalg.norm(pals[pp][cands] - pals[pp][ix][None], axis=3).max(2).mean(1) * 0.5 \
                    + np.linalg.norm(pals[pp][cands] - pals[pp][ix][None], axis=3).mean((1, 2))
            c = int(cost.argmin())
            if best is None or cost[c] < best[0]:
                best = (float(cost[c]), k, cands[c].copy())
        e, k, f = best
        merge_err += e
        fk = key(f)
        for pi, pos in new.pop(k):
            _, pp, _ = poses[pi][pos]
            poses[pi][pos] = ("art", pp, f)
            if fk not in body:
                new.setdefault(fk, []).append((pi, pos))
    per_pose = []
    for pi, cells in enumerate(poses):
        mine = {key(ix) for (kind, p, ix) in cells.values() if kind == "art" and key(ix) not in body}
        per_pose.append(len(mine))
    return {"raw_new": raw_new, "new": len(new), "per_pose": per_pose, "merge_err": round(merge_err, 1)}


def quantize_pose(path, limb, q, body, cap, keep_err=26.0):
    cells = fit_pose(path, limb, q, keep_err)
    st = merge_poses([cells], body, q["pals"], cap)
    g = B.cell_grid(q)
    changed = sum(1 for pos, v in cells.items() if v[0] != g[pos[0]][pos[1]][0]
                  or (v[0] == "art" and (v[1] != g[pos[0]][pos[1]][1] or not np.array_equal(v[2], g[pos[0]][pos[1]][2]))))
    return {"limb": limb, "cells": cells, "raw_new": st["raw_new"], "new": st["new"],
            "merge_err": st["merge_err"], "changed_cells": changed}


def pose_image(q, limb, cells, pals=None):
    g = [row[:] for row in B.cell_grid(q)]
    for (ty, tx), v in cells.items():
        g[ty][tx] = v
    return B.render_grid(g, q["pals"] if pals is None else pals)


def cmd_quant(a):
    q = B.load()
    body = B.body_tiles(q)
    out = HERE / "quant"
    out.mkdir(exist_ok=True)
    stats = {}
    for p in sorted((HERE / "raw").glob("r*_*.png")):
        cid = p.stem
        limb = cid.split("_")[1]
        r = quantize_pose(p, limb, q, body, a.cap)
        (out / f"{cid}.pkl").write_bytes(pickle.dumps(r))
        pose_image(q, limb, r["cells"]).save(out / f"{cid}.png")
        stats[cid] = {k: r[k] for k in ("raw_new", "new", "merge_err", "changed_cells")}
        print(cid, stats[cid], flush=True)
    (out / "stats.json").write_text(json.dumps(stats, indent=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("--n", type=int, default=2)
    ap.add_argument("--round", type=int, default=1)
    ap.add_argument("--cap", type=int, default=20)
    ap.add_argument("--limbs", default="")
    a = ap.parse_args()
    {"refs": cmd_refs, "gen": cmd_gen, "quant": cmd_quant}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
