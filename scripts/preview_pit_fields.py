"""Preview GIFs for #1379 (docs/previews/pit_fields): a crumble run-across and
a hatch beat. Run from the repo root with PyBoy."""
import sys
from pathlib import Path
sys.path.insert(0, "scripts")
src = open("scripts/test_trap_pit_fields.py").read().split("\ntry:\n    field_layouts()")[0]
g = {"__name__": "t"}
exec(compile(src, "t", "exec"), g)
OUT = Path("docs/previews/pit_fields"); OUT.mkdir(parents=True, exist_ok=True)
H, ce = g["holes"], g["clear_entities"]

def save(frames, name):
    frames = [f.convert("RGB").resize((320, 288), 0) for f in frames]
    frames[0].save(OUT / name, save_all=True, append_images=frames[1:], duration=67, loop=0)
    frames[len(frames) // 2].save(OUT / name.replace(".gif", ".png"))

def crumble(pb, _):
    idx = next(i for i, c in enumerate(H(pb)) if c["kind"] == 0)
    cx, cy = H(pb)[idx]["x"], H(pb)[idx]["y"]
    g["fresh_hero"](pb)
    side = -1 if g["world_tile"](pb, cx - 1, cy) in g["PLAIN"] else 1
    g["place_hero"](pb, cx - 4 if side < 0 else cx + 5, cy)
    pb.tick(4); ce(pb)
    to, back = ("right", "left") if side < 0 else ("left", "right")
    frames = []
    def run(n, key=None):
        if key: pb.button_press(key)
        for k in range(n):
            pb.tick(); ce(pb)
            if k % 2 == 0: frames.append(pb.screen.image.copy())
        if key: pb.button_release(key)
    run(14, to)
    while H(pb)[idx]["phase"] == 0 and len(frames) < 60: run(2, to)
    run(26, back)
    run(40)
    while H(pb)[idx]["phase"] != 0 and len(frames) < 220: run(4)
    run(12)
    save(frames, "crumble.gif")

def hatch(pb, _):
    idx = next(i for i, c in enumerate(H(pb)) if c["kind"] == 1)
    cx, cy = H(pb)[idx]["x"], H(pb)[idx]["y"]
    g["fresh_hero"](pb)
    g["place_hero"](pb, cx + 4, cy)
    frames = []
    for k in range(260):
        pb.tick(); ce(pb)
        if k % 3 == 0: frames.append(pb.screen.image.copy())
    save(frames, "hatch.gif")

g["generated_room"](*g["CRUMBLE_ROOM"][:1], seed=g["CRUMBLE_ROOM"][1], local_room=g["CRUMBLE_ROOM"][2], probe=crumble)
g["generated_room"](*g["HATCH_ROOM"][:1], seed=g["HATCH_ROOM"][1], local_room=g["HATCH_ROOM"][2], probe=hatch)
print("gifs in", OUT)
