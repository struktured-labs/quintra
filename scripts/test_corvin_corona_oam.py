#!/usr/bin/env python3
"""Corvin's L4 corona only takes OAM cells nobody else drew (#1681).

The corona lights cells 24..31 for the eight ticks after the feathers snap.
The entity pass allocates upward from 4 and a Serpent body owns 4..31, so
the corona must stand aside: it is cosmetic, the eclipse's hits are not.

Checked at every finished build (oam_guard_end) while the corona is due:
- an empty court shows all eight cells;
- a crowd that ends inside 24..31 keeps its cells: the corona starts at or
  above entity_oam_high;
- a crowd past 31 gets no corona, and the eclipse still hits;
- a Basilisk, whose body sits above entity_oam_high and uses the same tile
  numbers in VRAM bank 1, keeps all its cells;
- a live Serpent fight never shows one.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from pyboy import PyBoy  # noqa: E402

import test_will_max_v2 as fx  # noqa: E402
from test_sauran_aftershock import pin, press_max_held, run_art_by_pass  # noqa: E402
from quintra_new_monsters import (  # noqa: E402
    ENEMY_LEYBEAM, OFF_AI1, OFF_AI2, poke_enemy,
)
from test_will_max import (  # noqa: E402
    MAXWILL_OFFSET, PLAYER, ROM, addr, boot, clear_arena, put16,
)

SHADOW = addr("_shadow_OAM")
HIGH = addr("_entity_oam_high")
SERPENT = addr("_serpent_tail_active")
GUARD_END = addr("_oam_guard_end")
DRAW = addr("_will_corona_draw")
STATE = ROOT / "tmp/stage-states/quintra-stage-02-boss-corvin.pyboy"
HID_Y = addr("_oam_cap_hid_y")
CORONA = (201, 202)
SNAP = 40


def check(label: str, cond: bool, detail: str = "") -> None:
    assert cond, f"{label} FAILED {detail}"
    print(f"  ok  {label} {detail}")


def watch(pb, builds):
    """Record (tick, corona cells, entity_oam_high, crowd cells) per build."""
    found: list[tuple] = []

    def built(_ctx):
        m = pb.memory
        if not m[fx.LIVE]:
            return
        high = m[HIGH]
        cells = [k for k in range(24, 32)
                 if m[SHADOW + k * 4] and m[SHADOW + k * 4 + 2] in CORONA
                 and m[SHADOW + k * 4 + 3] & 0x0F == 2]
        # The bank-1 cells (a Basilisk's body) that the corona's draw found,
        # and those it changed. One the line cap hid is still the body's.
        lost = [k for k, *was in found
                if [m[SHADOW + k * 4] or m[HID_Y + k], m[SHADOW + k * 4 + 1],
                    m[SHADOW + k * 4 + 2], m[SHADOW + k * 4 + 3]] != was]
        builds.append((m[fx.TICK], cells, high, [f[3] for f in found], lost))
        found.clear()

    def drawing(_ctx):
        m = pb.memory
        found[:] = [(k, *(m[SHADOW + k * 4 + b] for b in range(4)))
                    for k in range(24, 32)
                    if m[SHADOW + k * 4] and m[SHADOW + k * 4 + 3] & 0x08]
    pb.hook_register(DRAW >> 16, DRAW & 0xFFFF, drawing, None)
    pb.hook_register(GUARD_END >> 16, GUARD_END & 0xFFFF, built, None)


def court(n, basilisk=False):
    """Cast over n pinned 8x8 bodies; return (builds, eclipse damage)."""
    pb = boot(2, maxwill=4)
    try:
        clear_arena(pb)
        put16(pb, PLAYER + 9, 32)
        put16(pb, PLAYER + 11, 64)
        at = [(72 - 3, 72 - 3)] + [(16 + (i % 9) * 15, 16 + (i // 9) * 12 + (88 if i > 8 else 0))
                                   for i in range(n - 1)]
        slots = [fx.crawler(pb, i, x, y) for i, (x, y) in enumerate(at)]
        if basilisk:
            snake = poke_enemy(pb, ENEMY_LEYBEAM, 104, 104, hp=200, i=n)
        builds, pre = [], {}
        fx.arm(pb)
        assert press_max_held(pb, "right"), "Corvin's MAX did not fire"
        watch(pb, builds)

        def each():
            for e, (x, y) in zip(slots, at):
                pin(pb, e, x, y)
            if basilisk:
                # Slithering, never beaming, clear of the eclipse.
                put16(pb, snake + 3, 104)
                put16(pb, snake + 7, 104)
                pb.memory[snake + OFF_AI1] = pb.memory[snake + OFF_AI2] = 0
            if pb.memory[fx.TICK] == SNAP:
                pre["hp"] = pb.memory[slots[0] + 14]
        run_art_by_pass(pb, each, limit=600)   # a crowd lags
        assert not pb.memory[fx.LIVE], "the art never ended"
        return builds, pre["hp"] - pb.memory[slots[0] + 14]
    finally:
        pb.stop(save=False)


def serpent():
    pb = PyBoy(str(ROM), window="null", cgb=True)
    try:
        with STATE.open("rb") as f:
            pb.load_state(f)
        pb.tick(4)
        for _ in range(600):
            if pb.memory[SERPENT]:
                break
            pb.tick()
        assert pb.memory[SERPENT], "the stage-2 boss state has no live Serpent"
        pb.memory[PLAYER + MAXWILL_OFFSET] = 4
        builds = []
        for _ in range(8):
            fx.arm(pb)
            if press_max_held(pb, "right"):
                break
        else:
            raise AssertionError("Corvin's MAX did not fire beside the Serpent")
        watch(pb, builds)

        def keep_alive():
            pb.memory[PLAYER + 2] = pb.memory[PLAYER + 1]
        run_art_by_pass(pb, keep_alive, limit=600)
        assert pb.memory[SERPENT], "the Serpent left before the snap"
        return builds
    finally:
        pb.stop(save=False)


def due(builds):
    """Builds where the corona may show: the snap has landed (41..47)."""
    out = [b for b in builds if SNAP < b[0] <= 47]
    assert out, "no build ran while the corona was due"
    return out


def main() -> int:
    if not STATE.exists():
        print(f"[corvin-corona] FAIL missing {STATE.relative_to(ROOT)}: run make all")
        return 1
    builds, eclipse = court(1)
    full = max(len(b[1]) for b in due(builds))
    check("an empty court shows the whole corona", full == 8, f"cells={full}")
    check("no corona before the snap", not any(b[1] for b in builds if b[0] <= SNAP))
    # The body count is short of the cell: the Effigy and shots add cells.
    builds, hit = court(22)
    late = due(builds)
    check("a crowd ends inside the corona's window",
          any(24 < b[2] < 32 for b in late), f"high={sorted({b[2] for b in late})}")
    check("the corona never takes a drawn entity's cell",
          all(k >= b[2] for b in late for k in b[1]))
    check("it still shows in the cells left over", any(b[1] for b in late),
          f"cells={max(len(b[1]) for b in late)}")
    check("the eclipse hits the same in a crowd", hit == eclipse > 0,
          f"{hit} vs {eclipse}")
    builds, hit = court(30)
    late = due(builds)
    check("a crowd past cell 31 gets no corona",
          min(b[2] for b in late) >= 32 and not any(b[1] for b in late),
          f"high={sorted({b[2] for b in late})}")
    check("the eclipse still hits there", hit == eclipse, f"{hit} vs {eclipse}")
    # Sizes that put the body cells with tiles 201 and 202 inside 24..31.
    for n in (9, 12):
        builds, _ = court(n, basilisk=True)
        late = due(builds)
        check(f"a Basilisk over {n} bodies keeps its cells",
              any(set(CORONA) & set(b[3]) for b in late)
              and not any(b[4] for b in late),
              f"cells={max(len(b[3]) for b in late)} "
              f"lost={sorted({k for b in late for k in b[4]})}")
    builds = serpent()
    check("no corona beside a Serpent", not any(b[1] for b in due(builds)),
          f"builds={len(due(builds))}")
    print("[corvin-corona] PASS the corona stands aside for bodies and the Serpent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
