#!/usr/bin/env python3
"""Show-day proof for one demo station (ROM + battery save).

Everything runs through the cartridge's real title CONTINUE path:

1. cold boot -> A resumes the expected stage, hero and difficulty
2. play 5 s, pull the power (SRAM written back, as Pocket/MiSTer do) and
   CONTINUE again into the same run
3. a real combat death reaches GAME OVER and wipes the suspend (permadeath):
   a cold boot offers no CONTINUE, and START still begins a clean run
4. restoring the station's pristine save resumes the identical run again
   (same suspend record, room, HP, hero and difficulty) -- the operator's
   recovery after a visitor dies

Used by make_demo_kit.py; also runnable on its own:
    python scripts/demo_station_check.py --rom R.gbc --sav S.sav \
        --stage 8 --class-id 1 --difficulty easy
"""
from __future__ import annotations

import argparse
import io
import json
import re
import sys
from pathlib import Path

from pyboy import PyBoy

SRAM_SIZE = 32 * 1024
SCREEN_TITLE, SCREEN_ROOM, SCREEN_GAMEOVER = 1, 5, 11
SUSPEND_BYTES = 256


class StationError(RuntimeError):
    pass


def _symbols(rom: Path) -> dict[str, int]:
    noi = rom.with_suffix(".noi").read_text()
    found = {}
    for name in ("_run_state", "_player", "_entities", "_loop_current_screen"):
        match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", noi)
        if not match:
            raise StationError(f"missing symbol {name}")
        found[name] = int(match.group(1), 16)
    return found


def _press(pb: PyBoy, button: str) -> None:
    pb.button_press(button)
    pb.tick(4)
    pb.button_release(button)
    pb.tick(4)


def _boot(rom: Path, sram: bytes) -> PyBoy:
    return PyBoy(str(rom), window="null", cgb=True, sound_emulated=False,
                 ram_file=io.BytesIO(sram))


def _power_off(pb: PyBoy) -> bytes:
    out = io.BytesIO()
    pb.stop(save=True, ram_file=out)
    return out.getvalue()[:SRAM_SIZE]


def _continue(pb: PyBoy, sym: dict[str, int]) -> bool:
    pb.tick(240)
    if pb.memory[sym["_loop_current_screen"]] != SCREEN_TITLE:
        return False
    _press(pb, "a")
    for _ in range(420):
        pb.tick()
        if pb.memory[sym["_loop_current_screen"]] == SCREEN_ROOM:
            pb.tick(60)
            return True
    return False


def _observe(pb: PyBoy, sym: dict[str, int]) -> dict:
    rs, pl = sym["_run_state"], sym["_player"]
    return {
        "screen": pb.memory[sym["_loop_current_screen"]],
        "room": pb.memory[rs + 1],
        "stage": pb.memory[rs + 11] + 1,
        "difficulty": "easy" if pb.memory[rs + 26] else "normal",
        "class_id": pb.memory[pl],
        "hp": pb.memory[pl + 2],
    }


def _suspend(pb: PyBoy) -> bytes:
    pb.memory[0x0000] = 0x0A
    pb.memory[0x4000] = 0
    record = bytes(pb.memory[0xA000:0xA000 + SUSPEND_BYTES])
    pb.memory[0x0000] = 0
    return record


def _put_fix8(pb: PyBoy, address: int, pixels: int) -> None:
    raw = pixels << 8
    for i in range(4):
        pb.memory[address + i] = (raw >> (i * 8)) & 0xFF


def _die(pb: PyBoy, sym: dict[str, int]) -> bool:
    """Land a fatal hostile projectile through combat (as test_gameover)."""
    pl, en = sym["_player"], sym["_entities"]
    pb.memory[pl + 2] = 1
    for _ in range(20):
        px = pb.memory[pl + 9] | (pb.memory[pl + 10] << 8)
        py = pb.memory[pl + 11] | (pb.memory[pl + 12] << 8)
        slot = next((en + i * 28 for i in range(32)
                     if not (pb.memory[en + i * 28 + 1] & 1)), None)
        if slot is None:
            pb.tick(10)
            continue
        for i in range(28):
            pb.memory[slot + i] = 0
        pb.memory[slot] = 1            # ENT_PROJECTILE
        pb.memory[slot + 1] = 3        # active + alive, hostile
        _put_fix8(pb, slot + 2, px + 5)
        _put_fix8(pb, slot + 6, py + 9)
        pb.memory[slot + 14] = 1
        pb.memory[slot + 16] = 20
        pb.memory[slot + 25] = 0x77
        pb.memory[slot + 26] = 4
        for _ in range(30):
            pb.memory[pl + 15] = 0     # no i-frames: the hit must land
            pb.tick()
            if pb.memory[pl + 2] == 0:
                break
        if pb.memory[pl + 2] == 0:
            break
    for _ in range(400):
        pb.tick()
        if pb.memory[sym["_loop_current_screen"]] == SCREEN_GAMEOVER:
            pb.tick(150)
            return True
    return False


def check_station(rom: Path, sram: bytes, stage: int, class_id: int,
                  difficulty: str) -> dict:
    """Raise StationError unless the save survives the four show scenarios."""
    sym = _symbols(rom)
    pristine = sram[:SRAM_SIZE]
    if len(pristine) != SRAM_SIZE or pristine[:2] != b"QS":
        raise StationError("save is not a 32 KiB image with a QS suspend")
    expect = {"screen": SCREEN_ROOM, "stage": stage, "class_id": class_id,
              "difficulty": difficulty}

    def require(step: str, ok: bool, observed: dict) -> None:
        bad = [key for key, value in expect.items() if observed[key] != value]
        if observed["hp"] == 0:
            bad.append("hp")
        if not ok or bad:
            raise StationError(f"{step}: {bad or 'no room'} observed={observed}")

    pb = _boot(rom, pristine)
    ok = _continue(pb, sym)
    first = _observe(pb, sym)
    require("cold CONTINUE", ok, first)
    first_suspend = _suspend(pb)
    pb.tick(300)
    after = _power_off(pb)

    pb = _boot(rom, after)
    ok = _continue(pb, sym)
    require("power-cycle CONTINUE", ok, _observe(pb, sym))
    if not _die(pb, sym):
        raise StationError("fatal hit never reached GAME OVER")
    dead = _power_off(pb)
    if dead[0] == ord("Q"):
        raise StationError("death left a valid suspend record")

    pb = _boot(rom, dead)
    pb.tick(240)
    _press(pb, "a")
    pb.tick(60)
    if pb.memory[sym["_loop_current_screen"]] != SCREEN_TITLE:
        raise StationError("a dead station still offered CONTINUE")
    _press(pb, "start")
    pb.tick(30)
    _press(pb, "a")
    for _ in range(240):
        pb.tick()
        if pb.memory[sym["_loop_current_screen"]] == SCREEN_ROOM:
            break
    fresh = pb.memory[sym["_loop_current_screen"]]
    pb.stop(save=False)
    if fresh != SCREEN_ROOM:
        raise StationError("START after a death did not begin a new run")

    pb = _boot(rom, pristine)
    ok = _continue(pb, sym)
    again = _observe(pb, sym)
    restored_suspend = _suspend(pb)
    pb.stop(save=False)
    require("restored CONTINUE", ok, again)
    if again != first or restored_suspend != first_suspend:
        raise StationError(f"restored save resumed differently: {again} vs {first}")
    return {"resume": first, "power_cycle": True, "death_wipes": True,
            "restore": True}


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--sav", type=Path, required=True)
    parser.add_argument("--stage", type=int, required=True)
    parser.add_argument("--class-id", type=int, required=True)
    parser.add_argument("--difficulty", choices=("easy", "normal"), required=True)
    args = parser.parse_args()
    try:
        result = check_station(args.rom, args.sav.read_bytes(), args.stage,
                               args.class_id, args.difficulty)
    except StationError as exc:
        print(f"[station] FAIL {args.sav.name}: {exc}")
        return 1
    print(f"[station] PASS {args.sav.name}: {json.dumps(result['resume'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
