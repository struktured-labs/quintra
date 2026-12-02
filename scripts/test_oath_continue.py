#!/usr/bin/env python3
"""#320: battery Continue keeps the newest unlocked Oath Art selected.

Shard Wake (art 0) is known from the start and each Colossus unlocks the next
art, so after N Colossi arts 0..N are legal. The load path used to clamp at
`>= bosses_beaten`, so Continue reset the newest art to Shard Wake. An art
beyond the unlocked range must still fall back to Shard Wake.
"""
import io
import re
from pathlib import Path

from pyboy import PyBoy

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()


def addr(name):
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(f"missing symbol {name}")
    return int(match.group(1), 16)


RS, PL, SCREEN, WARP = map(addr, (
    "_run_state", "_player", "_loop_current_screen", "_title_stage_warp"))
SCREEN_ROOM = 5
RS_BOSSES = 11
PL_OATH = 43
STAGE = 3          # three Colossi down: arts 0..3 unlocked, 3 = STILL WAVE


def press(pb, button, held=4, released=6):
    pb.button_press(button)
    pb.tick(held)
    pb.button_release(button)
    pb.tick(released)


# Read and write cart RAM bank 0 through PyBoy's banked view. Toggling the
# MBC5 RAM-enable register from the host between ticks can land inside
# sram_save_run and disable RAM under it, tearing the one record we wait for.
def sram(pb, at, n=None):
    if n is None:
        return pb.memory[0, 0xA000 + at]
    return bytes(pb.memory[0, 0xA000 + at:0xA000 + at + n])


def sram_put(pb, at, value):
    pb.memory[0, 0xA000 + at] = value


def suspended_battery(oath):
    """Start a stage-warped run, then stamp `oath` into its suspend record."""
    pb = PyBoy(str(ROM), window="null", cgb=True)
    try:
        pb.tick(240)
        press(pb, "start")          # title -> class select
        pb.tick(30)
        pb.memory[WARP] = STAGE
        press(pb, "a")
        for _ in range(300):
            pb.tick()
            if pb.memory[SCREEN] == SCREEN_ROOM:
                break
        assert pb.memory[SCREEN] == SCREEN_ROOM, "warped run never reached a room"
        assert pb.memory[RS + RS_BOSSES] == STAGE, (
            f"warp left bosses_beaten={pb.memory[RS + RS_BOSSES]}")
        sealed = False
        for _ in range(240):
            pb.tick()
            rs_len, pl_len = sram(pb, 3), sram(pb, 4)
            if rs_len <= RS_BOSSES or pl_len <= PL_OATH:
                continue
            n = (rs_len + pl_len) & 0xFF
            body = sram(pb, 5, n)
            sealed = (sram(pb, 0, 2) == b"QS"
                      and body[RS_BOSSES] == STAGE
                      and sram(pb, 5 + n) == (sum(body) & 0xFF))
            if sealed:
                break
        assert sealed, "room entry never committed a suspend record"
        # The Pack writes this byte; stamp it into the committed record and
        # reseal the checksum the way sram_save_run would.
        sram_put(pb, 5 + rs_len + PL_OATH, oath)
        sram_put(pb, 5 + n, sum(sram(pb, 5, n)) & 0xFF)
        battery = io.BytesIO()
        pb.stop(save=True, ram_file=battery)
        battery.seek(0)
        return battery
    except BaseException:
        pb.stop(save=False)
        raise


def continue_oath(battery):
    """Power-cycle into the suspended run and return the selected art."""
    pb = PyBoy(str(ROM), window="null", cgb=True, ram_file=battery)
    try:
        pb.tick(240)
        press(pb, "a")              # title CONTINUE
        for _ in range(120):
            pb.tick()
            if pb.memory[SCREEN] == SCREEN_ROOM:
                break
        assert pb.memory[SCREEN] == SCREEN_ROOM, "Continue did not resume the room"
        assert pb.memory[RS + RS_BOSSES] == STAGE
        return pb.memory[PL + PL_OATH]
    finally:
        pb.stop(save=False)


def main():
    got = continue_oath(suspended_battery(STAGE))
    assert got == STAGE, f"newest art {STAGE} came back as {got} after Continue"
    got = continue_oath(suspended_battery(STAGE - 1))
    assert got == STAGE - 1, f"art {STAGE - 1} came back as {got}"
    got = continue_oath(suspended_battery(STAGE + 1))
    assert got == 0, f"locked art {STAGE + 1} survived Continue as {got}"
    print(f"[oath-continue] PASS newest art {STAGE} survives Continue; "
          f"locked art {STAGE + 1} falls back to Shard Wake")


if __name__ == "__main__":
    main()
