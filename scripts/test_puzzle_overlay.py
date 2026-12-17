#!/usr/bin/env python3
"""Live-ROM contract for the Sun Lattice / Prism Toggle overlay (#1499).

Three Sun Lattice bitmaps (sl_fixbits, sl_occ, old_h) live inside
prism_class (sun_lattice.h, SL_OVERLAY_*). scripts/check_puzzle_overlay.py
proves at link time that every path to those bytes tests room_puzzle_kind;
this runs both puzzles in one dungeon and watches them.

On Stage 3, seed 0x7A11C0DE (Sun Lattice trial in cell 14, Prism Toggle
waystone in cell 4), in one run that goes Sun -> Prism -> Sun:

* every function that reads or writes an overlay byte (the gate's own
  listing analysis names them) is entered only while its own puzzle is the
  room's room_puzzle_kind;
* each room's puzzle state (the whole class map, the beams, the fixtures,
  the room tilemap) equals a fresh boot straight into that room, so the
  other puzzle's visit left nothing behind;
* the main overlay functions of both puzzles (both prepares, the trace, the
  beam memory and flare, the prism tick) each ran.

Not covered here: strikes, shots, bombs and the hookshot. Those paths are
guarded statically by the gate and exercised per puzzle by
test_prism_toggle.py and test_sun_lattice_tools.py.

Run: uv run --with pyboy python scripts/test_puzzle_overlay.py
"""
import re
import sys
from pathlib import Path

from test_stage_archetypes import ROM, enter_cell, symbol_addresses, boot_to_stage, select_rom_topology

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import check_puzzle_overlay as gate  # noqa: E402

STAGE, SEED, SUN_CELL, PRISM_CELL = 2, 0x7A11C0DE, 14, 4
NOI = ROM.with_suffix(".noi").read_text()
KINDS = {"PUZZLE_SUN_LATTICE": 5, "PUZZLE_PRISM_TOGGLE": 6}
SL_BITS, SL_MAX_FIX, CLASS_BYTES = 43, 20, 132
OVERLAY_BYTES = 3 * SL_BITS       # SL_OVERLAY_END: the Sun Lattice's share
# Every one of these must run at least once, so a misplaced hook cannot pass.
MUST_RUN = {"sl_generate", "sl_trace", "remember_beams", "beam_flare",
            "prism_prepare", "prism_tick"}
TM_BYTES = 20 * 17


def noi(name):
    m = re.search(rf"DEF _{name} 0x([0-9A-Fa-f]+)", NOI)
    return int(m.group(1), 16) if m else None


def lst_offsets(mod):
    """name -> offset of its label in the module's listing (statics too)."""
    out = {}
    for line in (ROOT / "obj/src" / f"{mod}.lst").read_text(errors="replace").splitlines():
        m = re.match(r"^\s+([0-9A-F]{8})\s+(?:\d+\s+)?_(\w+)::?\s*$", line)
        if m:
            out.setdefault(m.group(2), int(m.group(1), 16))
    return out


def toucher_hooks():
    """(kind, name, bank, addr) for every overlay-touching function."""
    graph, _ind, _prefs, touch, _tables = gate.load(str(ROOT / "obj"))
    hooks = []
    for kind, mods in gate.GROUPS.items():
        for mod in mods:
            offs = lst_offsets(mod)
            anchor = next((n for n in offs if noi(n) is not None
                           and (mod, n) in graph), None)
            assert anchor, f"no global function anchors {mod}"
            full = noi(anchor)
            bank, base = full >> 16, (full & 0xFFFF) - offs[anchor]
            for m, fn in sorted(touch):
                if m == mod:
                    hooks.append((kind, fn, bank, base + offs[fn]))
    assert len(hooks) >= 8, hooks
    return hooks


def state(pb):
    a = symbol_addresses(ROM)

    def rd(name, n):
        base = noi(name)
        return bytes(pb.memory[base + i] for i in range(n))
    return {
        "class": rd("prism_class", CLASS_BYTES),
        "overlay": rd("prism_class", OVERLAY_BYTES),
        "beam_h": rd("sl_beam_h", SL_BITS), "beam_v": rd("sl_beam_v", SL_BITS),
        "sl_x": rd("sl_x", SL_MAX_FIX), "sl_y": rd("sl_y", SL_MAX_FIX),
        "sl_kind": rd("sl_kind", SL_MAX_FIX), "sl_n": rd("sl_n", 1),
        "tiles": rd("room_tilemap", TM_BYTES),
        "kind": rd("room_puzzle_kind", 1),
    }


def compare(tag, got, want, keys):
    for k in keys:
        assert got[k] == want[k], (
            f"{tag}: {k} differs from a fresh boot at "
            f"{[i for i, (x, y) in enumerate(zip(got[k], want[k])) if x != y][:8]}")


def boot(cells, hooks=None, log=None):
    select_rom_topology(ROM)
    addrs = symbol_addresses(ROM)
    pb, _ram, _entry = boot_to_stage(ROM, addrs, STAGE, "normal", 0)
    kind_at = noi("room_puzzle_kind")
    if hooks:
        for kind, fn, bank, at in hooks:
            def hit(_ctx, k=kind, f=fn):
                log.append((f, k, pb.memory[kind_at]))
            pb.hook_register(bank, at, hit, None)
    snaps = []
    for cell in cells:
        enter_cell(pb, addrs, STAGE, SEED, cell)
        pb.tick(120)              # tick, animate, retrace, paint
        snaps.append(state(pb))
    pb.stop(save=False)
    return snaps


def main():
    hooks = toucher_hooks()
    fresh_sun = boot([SUN_CELL])[0]
    fresh_prism = boot([PRISM_CELL])[0]
    assert fresh_sun["kind"][0] == KINDS["PUZZLE_SUN_LATTICE"], fresh_sun["kind"]
    assert fresh_prism["kind"][0] == KINDS["PUZZLE_PRISM_TOGGLE"], fresh_prism["kind"]
    log = []
    s1, p, s2 = boot([SUN_CELL, PRISM_CELL, SUN_CELL], hooks, log)
    wrong = [(f, k, got) for f, k, got in log if got != KINDS[k]]
    assert not wrong, f"overlay touched under another puzzle kind: {wrong[:6]}"
    ran = {f for f, _k, _g in log}
    assert MUST_RUN <= ran, f"never ran: {sorted(MUST_RUN - ran)}; ran {sorted(ran)}"
    # The class map's last 3 bytes are Prism-only, so a Sun room keeps
    # whatever the last Prism room left there; compare the overlay's share.
    sun_keys = ("overlay", "beam_h", "beam_v", "sl_x", "sl_y", "sl_kind", "sl_n", "tiles")
    compare("sun, first visit", s1, fresh_sun, sun_keys)
    compare("prism after sun", p, fresh_prism, ("class", "tiles"))
    compare("sun after prism", s2, fresh_sun, sun_keys)
    names = sorted({f for f, _k, _g in log})
    print(f"[puzzle-overlay] {len(log)} overlay calls by {len(names)} functions "
          f"({', '.join(names)}), each under its own puzzle; Sun -> Prism -> Sun "
          "matches fresh boots")
    print("[puzzle-overlay] PASS")


if __name__ == "__main__":
    main()
