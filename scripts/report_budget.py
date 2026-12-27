#!/usr/bin/env python3
"""Small, deterministic ROM/home-bank budget gate for conference builds."""
import re, sys
from pathlib import Path

stem = Path(sys.argv[1] if len(sys.argv) > 1 else "rom/working/quintra")
rom = stem.with_suffix(".gbc").read_bytes()
text = stem.with_suffix(".map").read_text()
areas = []
for m in re.finditer(r"^(_CODE|_HOME|_GSINIT|_GSFINAL|_INITIALIZER|_LIT|_BASE)\s+([0-9A-Fa-f]{8})\s+([0-9A-Fa-f]{8})\s+=", text, re.M):
    areas.append((m.group(1), int(m.group(2), 16), int(m.group(3), 16)))
home_end = max((addr + size for _, addr, size in areas), default=0)
headroom = 0x4000 - home_end
banks = len(rom) // 0x4000
fixed = {
    int(m.group(1)): 0x4000 - int(m.group(2), 16)
    for m in re.finditer(r"^_CODE_(\d+)\s+[0-9A-Fa-f]{8}\s+([0-9A-Fa-f]{8})\s+=", text, re.M)
}
enemy_match = re.search(r"#define N_ENEMIES\s+(\d+)", Path("src/generated/enemies.h").read_text())
stage_match = re.search(r"#define N_STAGES\s+(\d+)", Path("src/generated/stages.h").read_text())
enemies = int(enemy_match.group(1)) if enemy_match else "?"
stages = int(stage_match.group(1)) if stage_match else "?"
print(f"[budget] ROM={len(rom)//1024} KiB ({banks} banks), home_end=0x{home_end:04X}, home_headroom={headroom} bytes")
print("[budget] switchable headroom: " + ", ".join(
    f"bank {bank}={free} bytes" for bank, free in sorted(fixed.items())))
# WRAM: the stack grows down from 0xE000 into what the linker left
# (scripts/check_rom_layout.py gates the same number against its floor).
wram_end = max((int(m.group(2), 16) + int(m.group(3), 16) for m in re.finditer(
    r"^(_DATA|_BSS|_INITIALIZED|_HEAP)\s+([0-9A-Fa-f]{8})\s+([0-9A-Fa-f]{8})\s+=",
    text, re.M)), default=0)
layout_src = (Path(__file__).resolve().parent / "check_rom_layout.py").read_text()
floor_match = re.search(r"^STACK_RESERVE_FLOOR\s*=\s*(\d+)", layout_src, re.M)
stack_floor = int(floor_match.group(1)) if floor_match else 384
# The bank-0 floor, from the link-time guard (#1465), so the two agree.
home_match = re.search(r"^HOME_RESERVE_FLOOR\s*=\s*(\d+)", layout_src, re.M)
if not home_match:
    raise SystemExit("[budget] FAIL: check_rom_layout.py has no HOME_RESERVE_FLOOR")
home_floor = int(home_match.group(1))
stack_reserve = 0xE000 - wram_end
print(f"[budget] WRAM ends 0x{wram_end:04X}: stack reserve {stack_reserve} bytes, "
      f"{stack_reserve - stack_floor} above the {stack_floor}-byte floor")
print(f"[budget] gameplay caps: 32 entities, {enemies} enemies, boss HP <=255, {stages} stage themes")
if headroom < home_floor:
    raise SystemExit(f"[budget] FAIL: less than {home_floor} bytes remain in always-mapped bank 0")
if wram_end and stack_reserve < stack_floor:
    raise SystemExit(f"[budget] FAIL: stack reserve {stack_reserve} is under the {stack_floor}-byte floor")
if banks > 128:
    raise SystemExit("[budget] FAIL: ROM grew beyond the 2 MiB (128-bank) image")
if fixed and min(fixed.values()) < 256:
    raise SystemExit("[budget] FAIL: a fixed switchable bank has less than 256 bytes free")
print("[budget] OK")
