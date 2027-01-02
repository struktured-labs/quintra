#!/usr/bin/env python3
"""balance_arena.py's mini-boss kinds walk into a real Warden room (#1090).

`--kinds warden deep_warden` load a stage's progression-matched entry
checkpoint and cross the real door into that run's mission-graph mini-boss
cell (test_stage_archetypes.enter_cell). For every stage 1-7, both kinds and
one hero this checks that:

  * the hero stands in the run's own cell (mission_graph of the checkpoint's
    seed);
  * the room holds its Warden: a Stone Sentinel entity (stages 1-5), or
    the 32x32 late Warden built on one (stage 6, and stage 7 since #1282),
    and nothing reads it as already beaten;
  * a one-seed slice ends cleared or died, never "empty" (a room with no
    hostiles would make every rate zero, which reads as a perfect fight).

Honours QUINTRA_TEST_ROM and QUINTRA_STATE_DIR.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc")).resolve()
STATES = Path(os.environ.get("QUINTRA_STATE_DIR", ROOT / "tmp/stage-states"))
os.environ["QUINTRA_TEST_ROM"] = str(ROM)

import balance_arena as ba  # noqa: E402
from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402
from quintra_topology import STAGE_START, dungeon_size, mission_graph  # noqa: E402

HERO = "picsean"
ENEMY_STONE_SENTINEL, ENEMY_DREAD_BELL = 1, 20
WARDEN_IDS = {ENEMY_STONE_SENTINEL, ENEMY_DREAD_BELL}


def main() -> int:
    bad = []
    for stage in range(1, 8):
        state = STATES / f"quintra-stage-{stage:02d}-entry-{HERO}.pyboy"
        assert state.exists(), f"missing {state}; run make (stage states) first"
        for kind in ba.MINIBOSS_KINDS:
            env = QuintraPyBoyEnv(ROM)
            try:
                env.load_state(state)
                rs = env.addrs["_run_state"]
                mem = env.pb.memory
                seed = int.from_bytes(bytes(mem[rs + 2 + i] for i in range(4)), "little")
                cell = mission_graph(dungeon_size(stage - 1), seed, stage - 1)[kind]
                obs = ba.enter_miniboss(env, stage, kind)
                for _ in range(30):
                    obs, *_ = env.step(0, 1)
                room = mem[rs + 1]
                ents = env.addrs["_entities"]
                ids = [mem[ents + i * 28 + 17] for i in range(32)
                       if mem[ents + i * 28] == 2 and mem[ents + i * 28 + 1] & 1]
                wardens = [i for i in ids if i in WARDEN_IDS]
                ok = room == STAGE_START[stage - 1] + cell and wardens
                print(f"[arena-wardens] stage {stage} {kind}: cell {cell} room {room} "
                      f"enemies {ids} {'ok' if ok else 'FAIL'}", flush=True)
                if not ok:
                    bad.append(f"stage {stage} {kind}: room {room}, enemies {ids}")
            finally:
                env.close()
            row = ba.run_slice(dict(rom=str(ROM), state=str(state), skill="average",
                                    cls=ba.CHAMPIONS.index(HERO), stage=stage, kind=kind,
                                    seed=1, frames=10800, will_cap=None, start="jitter",
                                    jitter_span=ba.DEFAULT_JITTER_SPAN))
            print(f"[arena-wardens] stage {stage} {kind}: slice {row['outcome']} in "
                  f"{row['frames']} frames, dealt {row['dmg_dealt']}", flush=True)
            if row["outcome"] not in ("cleared", "died"):
                bad.append(f"stage {stage} {kind}: slice ended {row['outcome']}")
    # #2070: the trap hunt kind springs the Stage Reaper hunt (its variant
    # by stage) in an ordinary return court of the checkpoint's own seed.
    for stage in (1, 2, 3):
        state = STATES / f"quintra-stage-{stage:02d}-entry-{HERO}.pyboy"
        env = QuintraPyBoyEnv(ROM)
        try:
            env.load_state(state)
            ba.enter_hunt(env, stage, state)   # asserts a live hunt body
        finally:
            env.close()
        row = ba.run_slice(dict(rom=str(ROM), state=str(state), skill="average",
                                cls=ba.CHAMPIONS.index(HERO), stage=stage, kind="hunt",
                                seed=1, frames=10800, will_cap=None, start="jitter",
                                jitter_span=ba.DEFAULT_JITTER_SPAN))
        print(f"[arena-wardens] stage {stage} hunt: slice {row['outcome']} in "
              f"{row['frames']} frames, dealt {row['dmg_dealt']}", flush=True)
        if row["outcome"] not in ("cleared", "died"):
            bad.append(f"stage {stage} hunt: slice ended {row['outcome']}")
    if bad:
        print(f"[arena-wardens] FAIL {bad}")
        return 1
    print("[arena-wardens] PASS stages 1-7: warden and deep_warden slices enter the run's "
          "own Warden room and end cleared or died; hunt slices spring the trap hunt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
