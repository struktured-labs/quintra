#!/usr/bin/env python3
"""Build cold-resumable demo stations for Analogue Pocket, MiSTer and EverDrive GB.

Every station is the same ROM plus a battery save named to match. Each one is
proven headlessly through the cartridge's real CONTINUE path, including a
power cycle and the death-then-restore recovery an operator uses on show day
(scripts/demo_station_check.py).
"""
from __future__ import annotations

import argparse
import io
import json
import shutil
from pathlib import Path

from pyboy import PyBoy

from make_pocket_test_saves import (
    POCKET_TRAILER,
    PLAYER_STATE_SIZE,
    RUN_STATE_SIZE,
    SCREEN_ROOM,
    extract_payload,
    press,
    rom_version,
    sha256,
    sha256_bytes,
    suspend_sram,
    symbol_address,
    verify_resume,
)
from test_shop_surge import PL as SHOP_PLAYER
from test_shop_surge import ROM as SHOP_ROM
from test_shop_surge import boot_shop, shop_wares
from demo_station_check import check_station


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ROM = ROOT / "rom/working/quintra.gbc"
DEFAULT_STATES = ROOT / "tmp/stage-states"
DEFAULT_OUT = ROOT / "builds/quintra-demo-kit"
WARE_BOOMERANG = 18


# (station, checkpoint, champion, difficulty, stage). QDEMO 2 (the merchant)
# is built separately from a live shop fixture and inserted second.
CURRICULUM_STATIONS = (
    ("QDEMO 1 FIRST ROOM", "entry", "wolfkin", "normal", 1),
    ("QDEMO 3 CRYSTAL BOSS", "boss", "wolfkin", "normal", 1),
    ("QDEMO 4 RIFTWILD", "riftwild", "wolfkin", "normal", 1),
    # Late-game stream stations: Bloodmoon on Easy with Sauran's shield.
    ("QDEMO 8 BLOODMOON SAURAN EASY", "entry", "sauran", "easy", 8),
    ("QDEMO 8B BLOODMOON BOSS SAURAN EASY", "boss", "sauran", "easy", 8),
)


def curriculum_record(manifest: dict, checkpoint: str, champion: str = "wolfkin",
                      difficulty: str = "normal", stage: int = 1) -> dict:
    matches = [
        record for record in manifest["states"]
        if record["champion"] == champion
        and record["difficulty"] == difficulty
        and record["checkpoint"] == checkpoint
        and (record.get("after_stage", record["stage"]) == stage)
    ]
    if len(matches) != 1:
        raise RuntimeError(
            f"expected one stage-{stage} {champion} {difficulty} {checkpoint}, "
            f"found {len(matches)}")
    return matches[0]


def prove_station(rom: Path, name: str, sram: bytes) -> dict:
    """Death/power-cycle/restore proof, expecting what the suspend encodes."""
    payload = sram[5:]
    run, player = payload[:RUN_STATE_SIZE], payload[RUN_STATE_SIZE:]
    try:
        return check_station(rom, sram, stage=run[11] + 1, class_id=player[0],
                             difficulty="easy" if run[26] else "normal")
    except Exception as exc:
        raise RuntimeError(f"{name}: {exc}") from exc


def merchant_payload(rom: Path) -> tuple[bytes, bytes]:
    if rom != SHOP_ROM.resolve():
        raise RuntimeError("merchant fixture requires rom/working/quintra.gbc")
    pyboy = boot_shop(36)
    try:
        assert WARE_BOOMERANG in shop_wares(pyboy)
        pyboy.memory[SHOP_PLAYER + 2] = pyboy.memory[SHOP_PLAYER + 1]
        pyboy.memory[SHOP_PLAYER + 4] = pyboy.memory[SHOP_PLAYER + 3]
        pyboy.memory[SHOP_PLAYER + 16] = 99
        pyboy.memory[SHOP_PLAYER + 17] = 0
        pyboy.memory[SHOP_PLAYER + 19] = 80
        run = bytes(pyboy.memory[symbol_address(rom, "_run_state") + i]
                    for i in range(RUN_STATE_SIZE))
        player = bytes(pyboy.memory[SHOP_PLAYER + i]
                       for i in range(PLAYER_STATE_SIZE))
        return run, player
    finally:
        pyboy.stop(save=False)


def verify_merchant(rom: Path, sram: bytes) -> None:
    screen = symbol_address(rom, "_loop_current_screen")
    player = symbol_address(rom, "_player")
    entities = symbol_address(rom, "_entities")
    pyboy = PyBoy(str(rom), window="null", cgb=True, ram_file=io.BytesIO(sram))
    try:
        pyboy.tick(240)
        press(pyboy, "a")
        for _ in range(360):
            pyboy.tick()
            if pyboy.memory[screen] == SCREEN_ROOM:
                break
        pyboy.tick(120)
        wares = {
            pyboy.memory[entities + i * 28 + 18]
            for i in range(32)
            if pyboy.memory[entities + i * 28] == 3
            and pyboy.memory[entities + i * 28 + 17] == 4
        }
        assert pyboy.memory[screen] == SCREEN_ROOM
        assert WARE_BOOMERANG in wares, f"resumed merchant stock was {sorted(wares)}"
        assert pyboy.memory[player + 16] >= 30
    finally:
        pyboy.stop(save=False)


def write_pair(out: Path, rom: Path, name: str, sram: bytes) -> dict:
    relative = Path("Quintra Demo")
    rom_dir = out / "Assets/gbc/common" / relative
    save_dir = out / "Saves/gbc/common" / relative
    # MiSTer: ROMs under games/GBC, raw 32 KiB saves matched by file name.
    mister_rom_dir = out / "MiSTer/games/GBC" / relative
    mister_save_dir = out / "MiSTer/saves/GBC"
    # EverDrive GB: raw 32 KiB .srm keyed by ROM file name
    # (scripts/test_sram_garbage_boot.py). Which folder the cart's OS reads
    # saves from depends on the OS version, so the checklist has the operator
    # find it on the card; the kit only pairs the names.
    everdrive_rom_dir = out / "EverDrive" / relative
    everdrive_save_dir = out / "EverDrive/srm"
    # Untouched raw copies for show-day recovery after a death or START.
    pristine_dir = out / "pristine-saves"
    for folder in (rom_dir, save_dir, mister_rom_dir, mister_save_dir,
                   everdrive_rom_dir, everdrive_save_dir, pristine_dir):
        folder.mkdir(parents=True, exist_ok=True)
    rom_path = rom_dir / f"{name}.gbc"
    save_path = save_dir / f"{name}.sav"
    shutil.copyfile(rom, rom_path)
    save_path.write_bytes(sram + POCKET_TRAILER)
    shutil.copyfile(rom, mister_rom_dir / f"{name}.gbc")
    (mister_save_dir / f"{name}.sav").write_bytes(sram)
    shutil.copyfile(rom, everdrive_rom_dir / f"{name}.gbc")
    (everdrive_save_dir / f"{name}.srm").write_bytes(sram)
    (pristine_dir / f"{name}.sav").write_bytes(sram)
    return {
        "name": name,
        "rom": str(rom_path.relative_to(out)),
        "save": str(save_path.relative_to(out)),
        "rom_sha256": sha256(rom_path),
        "save_sha256": sha256(save_path),
        "sram_sha256": sha256_bytes(sram),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, default=DEFAULT_ROM)
    parser.add_argument("--states", type=Path, default=DEFAULT_STATES)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    rom = args.rom.resolve()
    states = args.states.resolve()
    out = args.out.resolve()
    manifest = json.loads((states / "manifest.json").read_text())
    if manifest["rom_sha256"] != sha256(rom):
        raise RuntimeError("checkpoint manifest does not match the demo ROM")

    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    run_address = symbol_address(rom, "_run_state")
    player_address = symbol_address(rom, "_player")
    screen_address = symbol_address(rom, "_loop_current_screen")
    stations = []
    for name, checkpoint, champion, difficulty, stage in CURRICULUM_STATIONS:
        record = curriculum_record(manifest, checkpoint, champion, difficulty, stage)
        state = states / record["file"]
        if sha256(state) != record["sha256"]:
            raise RuntimeError(f"checkpoint hash mismatch: {state}")
        run, player = extract_payload(rom, state, run_address, player_address)
        sram = suspend_sram(run, player)
        verify_resume(rom, sram, run_address, player_address, screen_address, record)
        proof = prove_station(rom, name, sram)
        stations.append({**write_pair(out, rom, name, sram), "resume": proof["resume"]})
        print(f"[demo-kit] {name}: CONTINUE, power cycle, death, restore ok")

    run, player = merchant_payload(rom)
    merchant_sram = suspend_sram(run, player)
    verify_merchant(rom, merchant_sram)
    proof = prove_station(rom, "QDEMO 2 BOOMERANG SHOP", merchant_sram)
    stations.insert(1, {**write_pair(
        out, rom, "QDEMO 2 BOOMERANG SHOP", merchant_sram), "resume": proof["resume"]})

    version = rom_version(rom)
    digest = sha256(rom)
    (out / "DEMO-RUNBOOK.txt").write_text(
        f"Quintra {version} demo kit\n"
        f"ROM SHA-256: {digest}\n\n"
        "Pocket: copy Assets and Saves to the SD root. MiSTer: copy\n"
        "MiSTer/games and MiSTer/saves under /media/fat (keep file names).\n"
        "EverDrive GB: ROMs from EverDrive/Quintra Demo, raw saves from\n"
        "EverDrive/srm into the folder where the card already keeps .srm\n"
        "files (keep file names).\n"
        "Launch a QDEMO ROM, press B to skip the intro, then A for CONTINUE.\n"
        "START at the title deliberately erases that station.\n"
        "CONTINUE shows a blank screen for up to ~2 s while the room\n"
        "rebuilds (longest on stage 8); do not press anything.\n"
        "After a death the station has no CONTINUE: copy its file from\n"
        "pristine-saves/ back over the save (Pocket saves also need the\n"
        "16-byte trailer: reuse the kit's Saves/ copy instead).\n\n"
        "Recommended flow:\n"
        "  1 FIRST ROOM       fresh Wolfkin combat and dash\n"
        "  2 BOOMERANG SHOP   buy the 30-coin Boomerang, then press B\n"
        "  3 CRYSTAL BOSS     high-contrast first Colossus\n"
        "  4 RIFTWILD         open-world traversal and theme\n"
        "  8 BLOODMOON        stage 8 on Easy with Sauran's shield\n"
        "  8B BLOODMOON BOSS  stage 8 boss door, same run\n\n"
        "Pitch: A new Game Boy Color roguelike with five monster heroes,\n"
        "procedural Zelda-like dungeons, and bullet-hell Colossi.\n\n"
        "Controls: D-pad move/aim; A primary; B hero power/boomerang;\n"
        "A+B Oath Art; double-tap D-pad dash; START Pack; SELECT Compass.\n"
    )
    output = {
        "version": version,
        "rom_sha256": digest,
        "format": "Analogue Pocket + MiSTer + EverDrive GB mirrored ROM/battery-save demo kit",
        "stations": stations,
    }
    (out / "manifest.json").write_text(json.dumps(output, indent=2) + "\n")
    print(f"[demo-kit] PASS {len(stations)} cold-resumable stations in {out}")


if __name__ == "__main__":
    main()
