#!/usr/bin/env python3
"""Record the animated ending (#326) to GIFs under evidence/ending/.

  PYTHONPATH=scripts/quintra_sitecustomize \\
    uv run --with pyboy==2.7.0 --with pillow python scripts/record_ending_gif.py
"""
from test_ending import EVIDENCE, HEXA_FRAMES, ROM, VOID_FRAMES, Cart

VARIANTS = (
    ("ending-void-lord-hints", {}, VOID_FRAMES),
    ("ending-void-lord-dragmar-ready", dict(reaper=True, companion=True), VOID_FRAMES),
    ("ending-hexa-coda", dict(bosses=10, hexa=True), HEXA_FRAMES),
)
STEP = 3   # 20 fps


def main():
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    cart = Cart(ROM)
    for name, kw, frames in VARIANTS:
        pb = cart.boot_room()
        try:
            cart.offer_victory(pb, **kw)
            shots = []
            while 0 < cart.ef(pb) < frames - 1:
                if cart.ef(pb) % STEP == 0:
                    shots.append(pb.screen.image.convert("RGB").resize((320, 288), 0))
                pb.tick()
            pb.tick(16)
            for _ in range(20):           # hold on the results page
                shots.append(pb.screen.image.convert("RGB").resize((320, 288), 0))
            out = EVIDENCE / f"{name}.gif"
            shots[0].save(out, save_all=True, append_images=shots[1:],
                          duration=1000 * STEP // 60, loop=0, optimize=True)
            print(f"[ending-gif] {out} ({len(shots)} frames)")
        finally:
            pb.stop(save=False)


if __name__ == "__main__":
    main()
