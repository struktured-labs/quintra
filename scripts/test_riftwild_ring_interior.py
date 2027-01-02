#!/usr/bin/env python3
"""#2089: the fairy ring is the only ring, and every tile inside it works.

Carmelo (beta261) swung the Morningstar about ten times inside a ring that
was set piece 4 (the Standing ring of stones), not the fairy ring, and at a
real ring in the Hollow the meadow had turned to sinkholes around the heart.

Checks, from one boot into the Riftwild (test_riftwild_secrets.enter):
  * no ordinary field but the region's ring field holds the fairy-ring
    piece (9), for two run seeds; a field that holds piece 4 holds the stone
    avenue, whose stones do not close a ring;
  * in the Waking and in the Hollow, every tile strictly inside the stumps
    (the 5x5 the trigger accepts) that is not a stump is standable ground,
    and a Morningstar swing with the feet on it opens the ring.

    PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
    uv run --with "pyboy==2.7.0" python scripts/test_riftwild_ring_interior.py
"""
from __future__ import annotations

from pyboy import PyBoy

import test_riftwild_fairy_ring as R
import test_riftwild_secrets as S
from test_riftwild_dens import (
    BOTTOM, EXT, PORTAL, ROM, RS, RS_SHADOW, TM, WALKABLE, WIDE, calm,
    feet_on, teleport_field, tick, wide_tile, ws,
)

STANDING, STONE = 4, 98
HOLLOW_BIT = 0x01
DEBUG = __import__('os').environ.get('RING_DEBUG')


def go(pb, field):
    """teleport_field, with the hero kept alive: field foes over a long walk
    of teleports would otherwise end the run (SCREEN_GAMEOVER)."""
    R.heal(pb)
    pb.memory[R.PL + 15] = 255
    teleport_field(pb, field)
    calm(pb)
    R.heal(pb)
    assert pb.memory[R.SCREEN] == 5 and ws(pb) == field, (
        f"teleport to field {field} left screen {pb.memory[R.SCREEN]}, field {ws(pb)}")


def put_wide(pb, x, y, t):
    if y < 17:
        if x < 20:
            pb.memory[TM + y * 20 + x] = t
        else:
            pb.memory[EXT + y * 11 + (x - 20)] = t
    else:
        pb.memory[BOTTOM + (y - 17) * WIDE + x] = t


def ordinary_fields(pb):
    caves = set(pb.memory[R.CAVE_FIELDS:R.CAVE_FIELDS + 3])
    region = pb.memory[RS + R.RS_REGION]
    # S.FIXTURES adds 0, 22 and 35 (the landings) to the authored fixtures:
    # a teleport into those leaves the field screen.
    return [f for f in range(36) if f not in S.FIXTURES | R.FIXTURE
            and f not in S.DENS[region % 3] and f not in caves]


def avenue_rows():
    """Set piece 4's rows, from riftwild_setpiece.c (piece_rows[4])."""
    import re
    from pathlib import Path
    src = (Path(__file__).resolve().parent.parent / "src/game/riftwild_setpiece.c").read_text()
    body = src.split("    // 4 ", 1)[1].split("    // 5 ", 1)[0]
    return re.findall(r'"([^"]*)"', body)


def avenue_is_open():
    """The stones stand in two files (columns 1 and 7): no ring to stand in."""
    rows = avenue_rows()
    assert len(rows) == 9, f"piece 4 has {len(rows)} rows"
    cols = {x for row in rows for x, c in enumerate(row) if c == "S"}
    assert cols <= {1, 7}, f"piece 4's stones stand in columns {sorted(cols)}: a ring"


def no_decoys(pb, seed):
    # A new seed moves the secret caves, and so the ring field, at the next
    # field build (test_riftwild_fairy_ring.go_ring): build one first.
    go(pb, 2 if ws(pb) != 2 else 6)
    ring = R.ring_field(pb)
    seen = {}
    for f in ordinary_fields(pb):
        go(pb, f)
        seen[f] = pb.memory[R.SETPIECE_ID]
        if seen[f] == STANDING:
            x0, y0 = pb.memory[R.SETPIECE_X], pb.memory[R.SETPIECE_Y]
            # The avenue's files sit in columns 1 and 7: no stone in the
            # middle column of the first or last row closes a ring.
            for y in (y0, y0 + 8):
                for x in range(x0 + 2, x0 + 7):
                    assert wide_tile(pb, x, y) != STONE, (
                        f"seed {seed:#x} field {f}: a stone at ({x},{y}) closes "
                        "the Standing ring")
    rings = sorted(f for f, i in seen.items() if i == R.RING_PIECE)
    assert rings in ([ring], []), (
        f"seed {seed:#x}: fairy rings in fields {rings}, the ring field is {ring}")
    return len(seen), STANDING in seen.values()


def interior(pb, world):
    field, heart = R.go_ring(pb)
    x0, y0 = heart[0] - 3, heart[1] - 3
    cells = []
    for dy in range(1, 6):
        for dx in range(1, 6):
            t = wide_tile(pb, x0 + dx, y0 + dy)
            if R.RING[dy][dx] == "k":
                assert t == R.STUMP, f"{world}: stump ({dx},{dy}) is {t}"
                continue
            assert t in WALKABLE, (
                f"{world}: ring tile ({x0 + dx},{y0 + dy}) is {t}, not standable")
            cells.append((x0 + dx, y0 + dy, t))
    R.shot(pb, f"ring_{world}")
    for x, y, t in cells:
        heart_tile = wide_tile(pb, *heart)
        calm(pb)
        R.heal(pb)
        R.equip(pb, R.MORNINGSTAR)
        feet_on(pb, x, y)
        tick(pb, 4)
        fx = ((pb.memory[R.PL + 9] | pb.memory[R.PL + 10] << 8) + 8) >> 3
        fy = ((pb.memory[R.PL + 11] | pb.memory[R.PL + 12] << 8) + 12) >> 3
        R.press(pb, "b", 30)
        if DEBUG:
            print(world, (x - x0, y - y0), "feet", (fx - x0, fy - y0), "open", bool(R.perks_hi(pb) & R.OPEN))
        assert ws(pb) == field, f"{world}: a swing from ({x},{y}) left the field"
        assert R.perks_hi(pb) & R.OPEN, (
            f"{world}: a Morningstar swing from ({x},{y}) did not open the ring")
        assert wide_tile(pb, *heart) == PORTAL
        # Close it again for the next tile: the bit, then the heart's tile.
        pb.memory[RS + R.RS_PERKS_HI] &= ~R.OPEN & 0xFF
        put_wide(pb, *heart, heart_tile if heart_tile != PORTAL else t)
        feet_on(pb, heart[0], heart[1] + 5)
        tick(pb, 60)                          # the head's life runs out
    return len(cells)


FORCED_HEART = (15, 15)      # riftwild_hidden.c force_ring: RING_FORCE_X + 3


def set_seed(pb, seed):
    for i in range(4):
        pb.memory[RS + R.RS_SEED + i] = seed >> (8 * i) & 255


def main():
    avenue_is_open()
    pb = PyBoy(str(ROM), window="null", cgb=True)
    S.enter(pb)
    orig = sum(pb.memory[RS + R.RS_SEED + i] << (8 * i) for i in range(4))
    fields, standing = 0, False
    for seed in (orig, 0x00C0FFEE):
        set_seed(pb, seed)
        n, st = no_decoys(pb, seed)
        fields += n
        standing |= st
    # A ring the set-piece pass stamps meets the Hollow pass (it erodes
    # flowers); one force_ring() carves later never does. Cover a stamped
    # ring, and a carved one when a seed gives one.
    cases = {}
    for seed in (orig, 0x1234ABCD, 0x00C0FFEE, 0x7E57BEEF, 0x2089A5A5):
        set_seed(pb, seed)
        go(pb, 2 if ws(pb) != 2 else 6)
        _, heart = R.go_ring(pb)
        cases.setdefault("carved" if heart == FORCED_HEART else "stamped", seed)
    assert "stamped" in cases, "no seed gave a ring from the set-piece pass"
    counts = {}
    for kind, seed in sorted(cases.items()):
        set_seed(pb, seed)
        for world in ("waking", "hollow"):
            if world == "hollow":
                pb.memory[RS + RS_SHADOW] |= HOLLOW_BIT
            else:
                pb.memory[RS + RS_SHADOW] &= ~HOLLOW_BIT & 0xFF
            # Rebuild the ring field in this world: leave it, then come back.
            go(pb, 2 if ws(pb) != 2 else 6)
            ring = R.ring_field(pb)
            other = next(f for f in ordinary_fields(pb) if f != ring)
            go(pb, other)
            counts[f"{kind} {world}"] = interior(pb, f"{kind} {world}")
    pb.stop(save=False)
    print(f"[riftwild-ring-interior] PASS {fields} ordinary fields over two seeds, "
          f"the fairy ring only in the ring field"
          f"{', the stone avenue seen' if standing else ''}; piece 4 stands in two "
          f"files; a Morningstar swing opens the ring from every inside tile: "
          + ", ".join(f"{k} {v}" for k, v in counts.items()))


if __name__ == "__main__":
    main()
