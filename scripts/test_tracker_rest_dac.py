#!/usr/bin/env python3
"""#1618: tracker rests, music stops and jingles mute the pulse channels
with volume 0 and the DAC on (NRx2 = 0x08 plus a retrigger), as song mode
does since #1603. Writing NRx2 = 0x00 switches the DAC off: a full-scale
step to the analog midpoint and back at the next note, heard as a pop.
Main played 223 of them in 30 s across the nine stage themes.

Runtime: stage 3's theme (the most rests) plays 30 s; CH2's DAC must never
switch off, and at least 10 rests must sound so the check cannot pass on a
theme that never rests. Static: no NR12/NR22 = 0x00 anywhere in src/audio,
and music_stop silences CH3 by level, not by NR30."""
import re
import sys
from pathlib import Path

from make_stage_states import boot_to_stage, select_rom_topology, symbol_addresses

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NR12, NR22, NR52 = 0xFF12, 0xFF17, 0xFF26
SILENT = 0x08
failures = []


def check(ok, what):
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def static_checks():
    offenders = {}
    for path in sorted((ROOT / "src/audio").rglob("*.c")):
        bad = re.findall(r"NR[12]2_REG\s*=\s*(?:\(u8\)\s*)?0(?:[xX]0{1,2})?[uU]?\s*;",
                         path.read_text())
        if bad:
            offenders[str(path.relative_to(ROOT))] = bad
    check(not offenders, f"no audio source writes NR12/NR22 = 0x00 (DAC off): {offenders}")
    stop = re.search(r"void music_stop\(void\) \{(.*?)\n\}", (ROOT / "src/audio/music.c").read_text(), re.S)
    check(stop is not None and "NR30_REG" not in stop.group(1),
          "music_stop mutes CH3 by its level, not by switching its DAC off (NR30)")


def runtime():
    select_rom_topology(ROM)
    pb, _, _ = boot_to_stage(ROM, symbol_addresses(ROM), 2, "normal", 0)
    pl = symbol_addresses(ROM)["_player"]
    m = pb.memory
    seen = prev = False
    offs = rests = 0
    last = None
    try:
        for _ in range(1800):
            m[pl + 2] = m[pl + 1]              # keep the hero alive
            pb.tick()
            nr22 = m[NR22]
            dac = (nr22 & 0xF8) != 0
            if dac:
                seen = True
            if seen and prev and not dac:
                offs += 1
            prev = dac
            if nr22 == SILENT and last not in (None, SILENT):
                rests += 1
            last = nr22
        check(rests >= 10, f"stage 3's theme rests {rests} times in 30 s (want >= 10)")
        check(offs == 0, f"CH2's DAC never switches off through those rests ({offs} switch-offs)")
        check(m[NR52] & 0x02, f"CH2 is still on at the end (NR52 0x{m[NR52]:02X})")
    finally:
        pb.stop(save=False)


def main():
    print("static")
    static_checks()
    print("stage 3 theme, 30 s")
    runtime()
    if failures:
        print(f"[tracker-rest-dac] FAIL {len(failures)}: {failures}")
        return 1
    print("[tracker-rest-dac] PASS tracker rests, stops and jingles keep the pulse DACs on")
    return 0


if __name__ == "__main__":
    sys.exit(main())
