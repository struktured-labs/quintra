#!/usr/bin/env python3
"""A rift's room (#1926): the dial, and opening the way.

In each of stages 3 to 6, over a few seeds with a rift there:

- the dial lies in that room alone, on floor the hero can stand on, and stays
  still while an enemy lives; then its hand goes round the seed's way;
- walking over it does nothing, and neither does the Compass beside it, the Pack
  on it, or the Compass with an enemy left;
- the Compass opened on it opens the rift. Then a prompt names where it leads;
  B says no and leaves the hero in the room, and one A alone goes nowhere;
- with the switch off there is no dial.

    uv run --with pyboy python scripts/test_warp_rift.py
"""
import os
import subprocess
from pathlib import Path

from quintra_vram import vram
from test_exit_confirm import MUTE, EXIT_SKIP, phase
from test_stage_archetypes import EN, PL, RS, TM, addr, generated_room

os.environ["QUINTRA_RIFTS"] = "1"      # as the cart ships them (the shim turns them off)
ROOT = Path(__file__).resolve().parent.parent
ON, ZONE, RIFT, SCREEN = map(addr, ("_warp_zones_on", "_warp_zone", "_warp_rift", "_loop_current_screen"))
VEIL = addr("_palette_veil")
DIAL, PORTAL, ROOM, MAP = 50, 34, 5, None
QUIET, READ, OPEN, DECLINED = 1, 2, 4, 8
SEEDS = (0xCAFE1234, 0x51A70031, 0x0BADF00D, 0x7A11E5ED, 0x1A2B3C4D, 0x73CF256D, 0x00C0FFEE, 0x9E3779B1)
QUICK = os.environ.get("QUINTRA_RIFT_QUICK")
if os.environ.get("QUINTRA_RIFT_SEEDS"):
    SEEDS = tuple(int(s, 16) for s in os.environ["QUINTRA_RIFT_SEEDS"].split(","))
SHOTS = os.environ.get("QUINTRA_SHOTS")


def run(pb, n, clear=True, held=None):
    m = pb.memory
    for _ in range(n):
        m[ON] = 1
        m[MUTE] &= ~EXIT_SKIP & 0xFF
        m[PL + 15] = 60
        if clear:
            for i in range(32):
                e = EN + i * 28
                if m[e] in (1, 2):
                    m[e] = m[e + 1] = 0
        if held:
            m[PL + 9], m[PL + 11] = held
        pb.tick()


def tap(pb, key, wait=40, **kw):
    pb.button_press(key)
    run(pb, 5, **kw)
    pb.button_release(key)
    run(pb, wait, **kw)


def page(pb, key, **kw):
    """Open a page with `key` and come back."""
    m = pb.memory
    tap(pb, key, 60, **kw)
    assert m[SCREEN] != ROOM, f"{key} opened no page"
    tap(pb, "b", 5, **kw)
    for _ in range(200):
        if m[SCREEN] == ROOM and not m[VEIL]:
            break
        run(pb, 1, **kw)
    run(pb, 6, **kw)


def dial_at(m):
    return [i for i in range(340) if DIAL <= m[TM + i] & 0x7F <= DIAL + 3]


def walk_to(m, x, y):
    """Can the hero's two-by-two body walk from where he stands to (x, y)?"""
    wide = m[addr("_procgen_current_room_is_large")]
    w, h = (31, 31) if wide else (20, 17)
    ext, low = addr("_room_world_extension"), addr("_room_world_bottom")

    def tile(i, j):
        if j < 17:
            return m[TM + j * 20 + i] & 0x7F if i < 20 else m[ext + j * 11 + i - 20]
        return m[low + (j - 17) * 31 + i]

    solid = {2, 21, 22, 23, 24, 25, 28, 29, 30, 31, 32, 99, 100, 101, 102, 103, 104, 108, 109, 110, 124, 125, 126}
    free = lambda i, j: 0 <= i < w - 1 and 0 <= j < h - 1 and not any(
        tile(i + a, j + b) in solid for a in (0, 1) for b in (0, 1))
    start = ((m[PL + 9] + 4) >> 3, (m[PL + 11] + 4) >> 3)
    todo, seen = [start], {start}
    while todo:
        i, j = todo.pop()
        if (i, j) == (x, y):
            return True
        for n in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
            if n not in seen and free(*n):
                seen.add(n)
                todo.append(n)
    return False


def hand(pb):
    return bytes(vram(pb, 1, 0x9000 + 16 * DIAL + i) for i in range(64))


def enter(stage, seed, cell, on=1, used=0, poke=()):
    def prep(pb, _a):
        for at, value in poke:
            pb.memory[at] = value
        pb.memory[ON] = on
        pb.memory[RS + 98] = used & 0x1C         # rifts gone through
    os.environ["QUINTRA_KEEP_EXIT_CONFIRM"] = "0"    # through the gates on the way
    pb = generated_room(stage, seed, local_room=cell, pre_cross=prep, keep_running=True)
    os.environ["QUINTRA_KEEP_EXIT_CONFIRM"] = "1"    # and the prompt from here on
    return pb


def shot(pb, name):
    if SHOTS:
        pb.screen.image.convert("RGB").resize((480, 432), 0).save(f"{SHOTS}/{name}.png")


def reference(seed):
    """{dungeon: (room, ...)} from warp.rs."""
    out = subprocess.run(["cargo", "run", "-q", "--release", "-p", "quintra-procgen", "--bin", "warp-dump", "--",
                          f"{seed:08X}"], cwd=ROOT / "tools", check=True, capture_output=True, text=True).stdout
    rows = [w.split() for w in out.strip().split("|")[1:] if w != "-"]
    return {int(w[0]): (int(w[1]),) for w in rows}


def one(stage, seed):
    want = reference(seed).get(stage)
    cell = want[0] if want else 255
    other = 1 if cell != 1 else 3
    pb = enter(stage, seed, other)
    assert not dial_at(pb.memory), f"stage {stage + 1}, {seed:08X}: a dial in room {other}"
    pb.stop(save=False)
    if cell == 255:
        return 0
    what = f"stage {stage + 1}, {seed:08X}, room {cell}"
    pb = enter(stage, seed, cell, on=0)
    assert not dial_at(pb.memory), f"{what}: a dial with rifts off"
    pb.stop(save=False)
    pb = enter(stage, seed, cell)
    m = pb.memory
    at = dial_at(m)
    assert len(at) == 4 and m[RIFT], f"{what}: no dial {at}"
    x, y = m[RIFT] - 1, m[RIFT + 1]
    here = (x * 8, y * 8)
    assert walk_to(m, x, y), f"{what}: no way to the dial at {x},{y}"
    if QUICK:
        pb.stop(save=False)
        return 1
    room, clockwise = m[RS + 1], m[ZONE + 7]
    assert m[ZONE] == cell, f"{what}: the plan says room {m[ZONE]}"
    shot(pb, f"dial-{stage + 1}-{seed:08X}")
    run(pb, 40)                                  # quiet: the hand goes round
    seen = []
    for _ in range(420):
        h = hand(pb)
        if not seen or seen[-1] != h:
            seen.append(h)
        run(pb, 1)
    from gen_warp_dial import frame, tiles
    art = [bytes(tiles(frame(n))) for n in range(8)]
    order = [art.index(h) for h in seen]
    step = 1 if clockwise else 7
    assert len(order) > 5 and all((b - a) % 8 == step for a, b in zip(order, order[1:])), f"{what}: turned {order}"
    run(pb, 30, held=here)
    assert m[RS + 1] == room and not m[RIFT + 2] & OPEN and not phase(pb), f"{what}: walking on it did something"
    page(pb, "start", held=here)
    assert not m[RIFT + 2] & OPEN, f"{what}: the Pack opened it"
    away = (here[0] + (24 if x < 9 else -24), here[1])
    page(pb, "select", held=away)
    assert not m[RIFT + 2] & OPEN, f"{what}: the Compass beside it opened it"
    m[RIFT + 2] &= ~QUIET & 0xFF                 # as with an enemy left
    page(pb, "select", held=here)
    opened = m[RIFT + 2] & OPEN
    if not opened:
        page(pb, "select", held=here)
        opened = m[RIFT + 2] & OPEN
    assert opened and not dial_at(m), f"{what}: the Compass did not open it"
    run(pb, 6, held=here)
    assert phase(pb) == 1, f"{what}: no prompt ({phase(pb)})"
    shot(pb, f"open-{stage + 1}-{seed:08X}")
    tap(pb, "a", 20)
    assert phase(pb) == 2 and m[RS + 1] == room, f"{what}: one A"
    tap(pb, "b", 30)
    assert phase(pb) == 0 and m[RS + 1] == room and m[RIFT + 2] & DECLINED, f"{what}: B did not say no"
    run(pb, 10, held=away)
    run(pb, 10, held=here)
    assert phase(pb) == 1, f"{what}: did not ask again"
    pb.stop(save=False)
    return 1


def main():
    found = sum(one(stage, seed) for stage in (2, 3, 4, 5) for seed in SEEDS)
    assert found
    print(f"[warp-rift] PASS {found} rift rooms: a dial only there, turning the seed's way; only the Compass on it "
          "opens the rift; two A presses or none")


if __name__ == "__main__":
    main()
