#!/usr/bin/env python3
"""The PyBoy pilot solves real Trial puzzle rooms on the cart (#1061, #1068).

Before pilot_puzzles.py the pilot had no puzzle logic: it pushed on a locked
Trial room's shut doors, or chased a penned inmate, for the rest of a QA
task. Three Trial rooms, each entered directly with
generated_room on its seed (as qa_sweep's rime tasks start), so a change to
the pilot's route through the stage cannot move the test (#1113). From
there the pilot alone drives; nothing else writes WRAM:

  rime-0BADF00D   Verdant room 33, a mirrored Prism Toggle beside the Rime
                  chamber (lane 6's #1068 repro, Easy)
  s1 rune         stage 1, seed 0x54B82DF1, room 12: a Waystone Rune phrase
                  whose room seed picks the falling order (the pilot guesses
                  rising and learns from a dark plate), its guards retired
                  at the start: the seeded court mirror (deep-puzzles PR)
                  puts the opening plate beside the guard pack, and the
                  fight, not the solver, then carried the hero out of the
                  north door
  s2 prism        stage 2, seed 0x7A11C0DE, room 27: a Waystone Prism Toggle,
                  its guards retired at the start (the inmate stays penned)
  s5 prism sauran stage 5, seed 1, room 88 (the QA soak's, #1881), Easy, with
                  its guards: Sauran's fan threw the near switch,
                  over and over

The original repros (seed 0xDEC13001 rooms 13 and 30, played from the stage
states) passed on #1100 but depended on the pilot's route there (#1113).

Each case passes when the room's puzzle unlocks while the hero is inside it.
Room 33 has a time limit as well: the old pilot's stray shots open it at
frame ~2360 by luck, and the solver opens it at ~1020.

  uv run --with "pyboy==2.7.0" --with pillow --with numpy \
      python scripts/test_pilot_puzzle_rooms.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import pilot_puzzles as pp  # noqa: E402
from qa_sweep import rime_start  # noqa: E402
from quintra_pyboy_env import QuintraPyBoyEnv  # noqa: E402
from run_pyboy_checkpoints import controller_action  # noqa: E402

ROM = ROOT / "rom/working/quintra.gbc"
STATES = Path(os.environ.get("QUINTRA_STAGE_STATE_DIR", ROOT / "tmp/stage-states"))
# #1388: the rune cases play every one of these start offsets (frames ticked
# after the start state loads). The case used to pass at phase 0 only: at
# phases 1-5 the guard fight backed onto the north edge beside the door
# and slid into it, and the hero walked out of the locked room.
RUNE_PHASES = (0, 1, 2, 3, 4, 5)
CASES = (
    # name, start, room, puzzle kind, frame limit, start phases
    ("rime-0BADF00D prism", ("rime", 0x0BADF00D, "easy"), 33, pp.PUZZLE_PRISM, 1600, (0,)),
    # stage index, seed, local cell, difficulty: room = STAGE_START + cell
    # Seeds from test_prism_toggle's search (quintra_topology.puzzle_slot_kind).
    ("s1 rune", ("room", 0, 0x54B82DF1, 12, "normal", True), 12, pp.PUZZLE_RUNE, 3000,
     RUNE_PHASES),
    # The same room with its guards: the solver must hold the room through
    # their fight (main 024985b9 held it at 1 of these 6 phases).
    ("s1 rune guarded", ("room", 0, 0x54B82DF1, 12, "normal", False), 12, pp.PUZZLE_RUNE,
     3000, RUNE_PHASES),
    ("s2 prism", ("room", 1, 0x7A11C0DE, 7, "normal", True), 27, pp.PUZZLE_PRISM, 3000, (0,)),
    # The deeper coupled bands (#1728), burrows sending bodies all the while.
    ("s4 prism", ("room", 3, 0x7A11C0DE, 19, "normal", True), 83, pp.PUZZLE_PRISM, 5000, (0,)),
    # #1881: Sauran's fan threw the switch beside the one aimed at. From this
    # door luck got the old pilot out at 2157 to 4751; now 1014 to 1163.
    # The limit was 1700, from those three offsets. Over 32 (#1892): today's
    # pilot 938 to 1778 on main's cart and 945 to 1823 on #1892's; the old one
    # is over 2100 from 27 of 32.
    ("s5 prism sauran", ("hero", "sauran", 4, 0x1, 1), 88, pp.PUZZLE_PRISM, 2100,
     (0, 5, 11)),
    ("s7 prism", ("room", 6, 0x7A11C0DE, 7, "normal", True), 144, pp.PUZZLE_PRISM, 6000, (0,)),
)


def room_start(stage: int, seed: int, cell: int, difficulty: str,
               solver_only: bool, out: Path) -> Path:
    """Enter the seeded puzzle room itself, as qa_sweep's rime tasks do.

    solver_only retires every hostile but the Prism's penned inmate once, at
    the start: these cases test the solver, and whether the pilot wins the
    guard fight first moved with frame timing (#1107 left the hero pinned at
    1 HP beside a guard it never kills). The Rime case keeps its guards."""
    import test_stage_archetypes as tsa
    pb = tsa.generated_room(stage, seed, local_room=cell, keep_running=True,
                            difficulty=difficulty)
    if solver_only:
        # Only a Prism room has an inmate: elsewhere _prism_inmate_idx is a
        # stale slot, and the rune room's slot-0 guard survived (#1388).
        kind = pb.memory[tsa.addr("_room_puzzle_kind")]
        inmate = (pb.memory[tsa.addr("_prism_inmate_idx")]
                  if kind == pp.PUZZLE_PRISM else 0xFF)
        for i in range(32):
            ep = tsa.addr("_entities") + i * 28
            if i != inmate and pb.memory[ep] == 2 and pb.memory[ep + 1] & 1:
                pb.memory[ep] = pb.memory[ep + 1] = 0
        pb.tick()
    path = out / "start.state"
    with open(path, "wb") as f:
        pb.save_state(f)
    pb.stop(save=False)
    return path


def hero_start(hero: str, stage: int, seed: int, cell: int, out: Path) -> Path:
    """Enter a puzzle room as a given hero, from their own stage state."""
    import test_stage_archetypes as tsa
    env = QuintraPyBoyEnv(ROM)
    env.load_state(STATES / f"quintra-stage-{stage + 1:02d}-entry-{hero}-easy.pyboy")
    tsa.enter_cell(env.pb, tsa.symbol_addresses(ROM), stage, seed, cell)
    path = out / "start.state"
    with open(path, "wb") as f:
        env.pb.save_state(f)
    env.pb.stop(save=False)
    return path


def play(state: Path, room: int, kind: int, limit: int,
         phase: int) -> tuple[bool, str]:
    env = QuintraPyBoyEnv(ROM)
    try:
        env.load_state(state, require_manifest=False)
        for _ in range(phase):
            env.pb.tick()
        seen_locked = False
        for frame in range(limit):
            obs = env.observe()
            puzzle = obs.get("puzzle") or {}
            if obs.get("room") == room and puzzle.get("kind") == kind:
                if puzzle.get("locked"):
                    seen_locked = True
                elif seen_locked:
                    return True, f"solved at frame {frame}"
            env._set_action(controller_action(obs, frame))
            env.pb.tick()
        return False, (f"room {room} still locked after {limit} frames"
                       if seen_locked else f"never reached room {room} locked")
    finally:
        env.pb.stop(save=False)


def main() -> int:
    failed = 0
    for name, start, room, kind, limit, phases in CASES:
        with tempfile.TemporaryDirectory(dir=ROOT / "tmp") as scratch:
            if start[0] == "rime":
                state = rime_start({"kind": "rime", "seed": start[1],
                                    "difficulty": start[2]}, Path(scratch))
            elif start[0] == "hero":
                state = hero_start(*start[1:], Path(scratch))
            else:
                state = room_start(*start[1:], Path(scratch))
            for phase in phases:
                ok, detail = play(state, room, kind, limit, phase)
                tag = f" phase +{phase}" if len(phases) > 1 else ""
                print(f"{'PASS' if ok else 'FAIL'} {name}{tag}: {detail}",
                      flush=True)
                failed += not ok
    print(f"[pilot-puzzle-rooms] {'PASS' if not failed else f'FAIL {failed}'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
