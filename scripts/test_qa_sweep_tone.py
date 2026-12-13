#!/usr/bin/env python3
"""Unit test: qa_sweep's Tone Path tasks (#1013) start in the cart's cell.

qa_sweep.pocket_cell names the stage and cell a rime or tone task builds.
For a tone task it must be Golden Temple (bosses_beaten 6) and the first
Crux-scan candidate, the cell the cart's rime_pick_cell takes, so the task
really starts inside the Tone Path. A rime task keeps Verdant's Rime cell.
A seed with no candidate fails loudly instead of building some other room.
No ROM.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import qa_sweep  # noqa: E402
from quintra_topology import crux_cell_candidates, rime_cell_candidates  # noqa: E402

SEEDS = (0xCAFE1234, 0xD15EA5E0, 0x5EEDBEEF, 0x0FF1CE00, 0x1818E811)


def main() -> int:
    bad = []
    for seed in SEEDS:
        want = (6, crux_cell_candidates(seed, 6)[0])
        got = qa_sweep.pocket_cell("tone", seed)
        if got != want:
            bad.append(f"tone {seed:08X}: {got} != {want}")
        want = (1, rime_cell_candidates(seed, 1)[0])
        got = qa_sweep.pocket_cell("rime", seed)
        if got != want:
            bad.append(f"rime {seed:08X}: {got} != {want}")
    if qa_sweep.TONE_STAGE != 6 or "0xCAFE1234" not in qa_sweep.TONE_SEEDS:
        bad.append(f"tone defaults moved: {qa_sweep.TONE_STAGE} {qa_sweep.TONE_SEEDS}")
    orig = qa_sweep.__dict__.get("pocket_cell")
    import quintra_topology
    saved = quintra_topology.crux_cell_candidates
    quintra_topology.crux_cell_candidates = lambda seed, stage: []
    try:
        orig("tone", 0x12345678)
        bad.append("a seed with no Tone Path cell did not fail")
    except AssertionError as e:
        if "no Tone Path" not in str(e):
            bad.append(f"wrong failure for a cell-less seed: {e}")
    finally:
        quintra_topology.crux_cell_candidates = saved
    if bad:
        for b in bad:
            print(f"FAIL {b}")
        print("[qa-sweep-tone] FAIL")
        return 1
    print(f"[qa-sweep-tone] PASS {len(SEEDS)} seeds: tone and rime tasks start in the cart's cell")
    return 0


if __name__ == "__main__":
    sys.exit(main())
