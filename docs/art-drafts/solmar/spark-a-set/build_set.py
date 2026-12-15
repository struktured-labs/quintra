"""Assemble Solmar's Spark A sprite set (#1302) from the sprite-eval winners + a contact sheet."""
import json
from pathlib import Path
from PIL import Image, ImageDraw
S = Path("/home/struktured/projects/quintra-artifacts/solmar-drafts/spark-a-set")
R = S / "runs"; OUT = S / "frames"; OUT.mkdir(exist_ok=True)
PAL = {1: (0xf7, 0xad, 0x31), 2: (0x5a, 0x29, 0x10), 3: (0xf7, 0x52, 0xc5)}
HEROES = ["wolfkin", "sauran", "corvin", "picsean", "vespine"]
def grid(p): return json.load(open(p))["frames"][0]
def scores(run):
    d = json.load(open(R / run / "scores.json"))
    w = next(c for c in d["candidates"] if c["id"] == d.get("winner"))
    return w
FRAMES = {
    "idle": (grid("/home/struktured/projects/quintra-artifacts/solmar-drafts/v2/runs2/solmar_spark/winner_frames.json"), "Spark A, Carmelo's pick (v2 runs2/solmar_spark A)"),
    "walk_a": (grid(R / "walk_a/winner_frames.json"), "walk_a"),
    "walk_b": (grid(R / "walk_b/winner_frames.json"), "walk_b"),
    "hurt": (grid(R / "hurt/winner_frames.json"), "hurt"),
    "claim": (grid(R / "claim2/winner_frames.json"), "claim2"),
    "ascended": (grid(R / "ascended4/winner_frames.json"), "ascended4"),
}
step_src = grid(R / "ascended_step/winner_frames.json")
FRAMES["ascended_step"] = ([step_src[y - 1] for y in range(8, 16)], "ascended_step (rows 7..14 of winner M: best join with the ascended top)")
def img(g):
    im = Image.new("RGBA", (16, len(g)), (0, 0, 0, 0))
    for y, r in enumerate(g):
        for x, c in enumerate(r):
            if c in "123": im.putpixel((x, y), PAL[int(c)] + (255,))
    return im
def tiles(g):
    n = len(g) // 8
    order = [(0, 0), (8, 0), (0, 8), (8, 8)] if n == 2 else [(0, 0), (8, 0)]
    out = []
    for ox, oy in order:
        for y in range(8):
            lo = hi = 0
            for x in range(8):
                c = g[oy + y][ox + x]; v = int(c) if c in "123" else 0
                if v & 1: lo |= 0x80 >> x
                if v & 2: hi |= 0x80 >> x
            out += [lo, hi]
    return out
meta = {}
for k, (g, src) in FRAMES.items():
    img(g).save(OUT / f"solmar_{k}.png")
    meta[k] = {"rows": g, "c_bytes": [f"0x{b:02X}" for b in tiles(g)], "source": src}
    if k not in ("idle", "ascended_step"):
        w = scores({"claim": "claim2", "ascended": "ascended4"}.get(k, k))
        meta[k]["winner"] = w["id"]; meta[k]["panel"] = w.get("panel"); meta[k]["reads_as"] = w.get("reads_as")
asc = FRAMES["ascended"][0]
img(asc[:8] + FRAMES["ascended_step"][0]).save(OUT / "solmar_ascended_step_in_context.png")
json.dump({"palette": {"1 body": "#f7ad31", "2 outline": "#5a2910", "3 accent": "#f752c5"},
           "tile_order": "16x16: TL, TR, BL, BR (8x8 OBJ tiles, as sprites_gen.c); step: L, R",
           "frames": meta}, open(S / "frames.json", "w"), indent=1)
# contact sheet
Z = 4; BG = (123, 123, 148, 255); cell = 16 * Z + 8
ROWS = ["idle", "walk_a", "walk_b", "hurt", "claim", "ascended", "ascended_step"]
W = 110 + 24 + cell + 5 * cell + 300; H = 30 + len(ROWS) * (cell + 22)
sh = Image.new("RGBA", (W, H), (32, 32, 40, 255)); d = ImageDraw.Draw(sh)
d.text((8, 8), "Solmar (Spark A) sprite set #1302  |  1x  4x  |  shipped heroes' matching frames (4x): wolfkin sauran corvin picsean vespine", fill=(255, 220, 120))
def tile_on(im, x, y, z):
    t = Image.new("RGBA", (16 * z + 8, 16 * z + 8), BG); t.alpha_composite(im.resize((im.width * z, im.height * z), Image.NEAREST), (4, 4)); sh.alpha_composite(t, (x, y))
for r, k in enumerate(ROWS):
    y = 30 + r * (cell + 22)
    d.text((8, y + 4), k, fill=(255, 255, 255))
    s = img(FRAMES[k][0])
    tile_on(s, 110, y, 1)
    tile_on(s, 134, y, Z)
    for i, h in enumerate(HEROES):
        tile_on(Image.open(S / "refs" / f"{h}_{k}.png"), 134 + cell + 6 + i * cell, y, Z)
    m = meta[k]
    note = m["source"] if "panel" not in m else f"winner {m['winner']}  panel {m['panel']}  reads_as {m['reads_as']}"
    d.text((134 + 6 * cell + 14, y + 4), note[:44], fill=(220, 220, 220))
sh.save(S / "contact_sheet.png")
print(json.dumps({k: {kk: v for kk, v in m.items() if kk in ("winner", "panel", "reads_as")} for k, m in meta.items()}))
