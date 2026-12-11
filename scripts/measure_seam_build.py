#!/usr/bin/env python3
"""#755: time every Riftwild seam on the landmarks walk and dump its output.

Walks test_riftwild_landmarks' ROUTE (70 crossings, all 36 fields, six
climates). For each crossing it records:
  - seam frames: PyBoy cycles from procgen_generate_current_room to the
    suspend save (sram_save_run), the end of the seam;
  - optional inclusive time of chosen functions (--funcs), via
    profile_calls.Profiler;
  - the wide tile map and entity table at the suspend save, and both BG
    VRAM banks once the seam's offscreen tail has drained.

    PYTHONPATH=scripts/quintra_sitecustomize uv run --with pyboy \
        python scripts/measure_seam_build.py --out tmp/seams-main.json \
        [--funcs riftwild_setpiece_apply,mark_enemy_spawn_reachable]
    ... --seed 0x1234abcd   (another run seed; same walk)
    ... --compare tmp/seams-main.json tmp/seams-new.json

The compare mode fails unless tiles, entities and BG match on every
crossing, and prints the seam-length change.
"""
import argparse
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

CYCLES_PER_FRAME = 140448


def measure(out, funcs, limit, seed=None):
    from test_riftwild_landmarks import ROUTE, boot_world, cross_to, wide_tiles
    from test_overworld import EN, PL, RS, addr
    from profile_calls import Profiler, code_symbols

    pb = boot_world()
    if seed is not None:
        # run_state.run_seed (u32 at offset 2): every later field build
        # salts its terrain and set piece from it.
        for k in range(4):
            pb.memory[RS + 2 + k] = (seed >> (8 * k)) & 0xFF
    syms = code_symbols() if funcs else {}

    def bank_addr(name):
        v = addr(name)
        a = v & 0xFFFF
        return (0 if a < 0x4000 else v >> 16), a

    state = {"t0": None, "done": None}

    def on_gen(_):
        state["t0"] = pb._cycles()

    def on_save(_):
        if state["t0"] is None or state["done"] is not None:
            return
        state["done"] = {
            "cycles": pb._cycles() - state["t0"],
            "tiles": [t for row in wide_tiles(pb) for t in row],
            "entities": list(pb.memory[EN:EN + 32 * 28]),
        }

    pb.hook_register(*bank_addr("_procgen_generate_current_room"), on_gen, None)
    pb.hook_register(*bank_addr("_sram_save_run"), on_save, None)
    prof = None
    if funcs:
        prof = Profiler(pb)
        prof.install({f: syms[f] if f in syms else bank_addr("_" + f)
                      for f in funcs})
        prof.active = True

    rows = []
    try:
        for i, (screen, x, y) in enumerate(ROUTE[:limit]):
            pb.memory[PL + 2] = pb.memory[PL + 1]
            pb.memory[PL + 15] = 120
            from_screen = pb.memory[RS + 18]
            state["t0"] = state["done"] = None
            if prof:
                prof.incl.clear()
                prof.calls.clear()
                prof.excl.clear()
            cross_to(pb, screen, x, y)
            # Let the offscreen tail drain before reading VRAM.
            for _ in range(40):
                pb.memory[PL + 2] = pb.memory[PL + 1]
                pb.memory[PL + 15] = 120
                pb.tick()
            d = state["done"]
            assert d, f"crossing {i} into {screen}: no suspend save seen"
            bg = (list(pb.memory[0, 0x9800:0x9C00])
                  + list(pb.memory[1, 0x9800:0x9C00]))
            row = {
                "i": i, "from": from_screen, "to": screen,
                "frames": round(d["cycles"] / CYCLES_PER_FRAME, 2),
                "tiles": hashlib.sha1(bytes(d["tiles"])).hexdigest(),
                "entities": hashlib.sha1(bytes(d["entities"])).hexdigest(),
                "bg": hashlib.sha1(bytes(bg)).hexdigest(),
            }
            if prof:
                row["funcs"] = {f: round(prof.incl[f] / CYCLES_PER_FRAME, 2)
                                for f in funcs}
                row["calls"] = {f: prof.calls[f] for f in funcs}
                row["excl"] = {f: round(prof.excl[f] / CYCLES_PER_FRAME, 2)
                               for f in funcs}
            rows.append(row)
            extra = (" " + " ".join(f"{k}={v}" for k, v in row["funcs"].items())
                     if prof else "")
            print(f"{i:2d} {from_screen:2d}->{screen:2d} "
                  f"{row['frames']:6.2f}{extra}", flush=True)
    finally:
        pb.stop(save=False)
    with open(out, "w") as f:
        json.dump(rows, f, indent=0)
    fr = [r["frames"] for r in rows]
    print(f"crossings {len(fr)} mean {sum(fr) / len(fr):.1f} "
          f"max {max(fr):.1f} over45 {sum(v > 45 for v in fr)}")


def compare(a_path, b_path):
    a = json.load(open(a_path))
    b = json.load(open(b_path))
    assert len(a) == len(b), f"{len(a)} vs {len(b)} crossings"
    bad = 0
    for ra, rb in zip(a, b):
        for k in ("to", "tiles", "entities", "bg"):
            if ra[k] != rb[k]:
                print(f"MISMATCH crossing {ra['i']} ({ra['from']}->{ra['to']}): {k}")
                bad += 1
    fa = [r["frames"] for r in a]
    fb = [r["frames"] for r in b]
    worst = sorted(zip(fa, fb, a), key=lambda t: -t[0])[:10]
    for x, y, r in worst:
        print(f"  {r['from']:2d}->{r['to']:2d} {x:6.2f} -> {y:6.2f}")
    print(f"mean {sum(fa) / len(fa):.1f} -> {sum(fb) / len(fb):.1f}  "
          f"max {max(fa):.1f} -> {max(fb):.1f}  "
          f"over45 {sum(v > 45 for v in fa)} -> {sum(v > 45 for v in fb)}")
    print("IDENTICAL" if not bad else f"{bad} MISMATCHES")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--funcs", default="")
    ap.add_argument("--limit", type=int, default=999)
    ap.add_argument("--compare", nargs=2)
    ap.add_argument("--seed", type=lambda v: int(v, 0),
                    help="override run_state.run_seed after boot")
    a = ap.parse_args()
    if a.compare:
        return compare(*a.compare)
    funcs = [f for f in a.funcs.split(",") if f]
    measure(a.out, funcs, a.limit, a.seed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
