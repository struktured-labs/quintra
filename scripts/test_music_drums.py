#!/usr/bin/env python3
"""The CH4 drum kit and grooves are a kit, not one hammer (#1456).

Carmelo, Dec 16: "hammering sound for the drums is meh ... drums prob need
work across the board". Before #1456 every hit was one noise colour (the
soft hit only flipped NR43's 7-bit width bit), each boss's kick and snare
masks together covered all eight eighths (0x55/0xAA, 0x69/0x96, ...), and
the boss envelope (0x82) rang ~250 ms over 100 ms rows: measured, a boss
theme's CH4 never fell below -20 dB. Now music_fx.c plays short frame
programs (a kick's falling clock, a snare's body then crack, hard cuts).

Static, no ROM. From src/audio/music_fx.c and the variant tables:

  * every drum program ends (DR_CUT or DR_END) within DR_LEN;
  * kicks and toms fall into low noise: last clock shift >= 5 for a kick,
    >= 4 for a tom, and never the 7-bit width bit (a bright buzz);
  * hats and the crash stay high (clock shift <= 1); every snare's crack
    is brighter than its body;
  * every groove: kick and snare never share an eighth, and together leave
    at least two eighths free for hats (the old masks covered all 8);
  * the grooves stay distinct within each table, and a stage, boss and
    Riftwild track all set a kit byte with only the defined bits;
  * every piece exploration can play decays one envelope step a volume
    (#192's surf hiss); the open hat and crash are kept to a boss, a crowd
    or a dense section;
  * the cut is volume 0 with the DAC on (NR42 0x08), not a DAC switch-off,
    and music_tick advances a running program every frame.

The dynamic check (which piece the cart starts each row; CH4 loudness and
timbre classes, base vs this branch) is the render tooling named in #1456.

usage: python3 scripts/test_music_drums.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FX = (ROOT / "src/audio/music_fx.c").read_text()
DATA = (ROOT / "src/audio/music_data.c").read_text()
RIFT = (ROOT / "src/audio/music_riftwild_score.c").read_text()
ENGINE = (ROOT / "src/audio/music.c").read_text()
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}")
    if not ok:
        failures.append(what)


def programs() -> dict[str, list[int]]:
    names = re.search(r"enum \{\s*(DR_KICK_PUNCH.*?)DR_COUNT", FX, re.S).group(1)
    names = [n.strip() for n in names.replace("\n", " ").split(",") if n.strip()]
    body = re.search(r"drum_program\[DR_COUNT\]\[DR_LEN\] = \{(.*?)\n\};", FX, re.S).group(1)
    body = re.sub(r"//[^\n]*", "", body)
    rows = re.findall(r"\{([^}]*)\}", body)
    consts = {"DR_KEEP": 0xFF, "DR_CUT": 0x00, "DR_END": 0xFE}
    out = {}
    for name, row in zip(names, rows):
        out[name] = [consts[v.strip()] if v.strip() in consts else int(v.strip(), 0)
                     for v in row.split(",")]
    assert len(out) == len(names) == len(rows), (names, len(rows))
    return out


def steps(prog: list[int]) -> tuple[list[int], bool]:
    """The NR43 values a program sounds, and whether it terminates."""
    polys = []
    for i in range(0, len(prog), 2):
        env = prog[i]
        if env in (0x00, 0xFE):
            return polys, True
        polys.append(prog[i + 1])
    return polys, False


def variant_drums(src: str, table: str) -> list[tuple[int, int, int]]:
    i = src.index(f"static const music_variant_t {table}")
    j = src.index("};", i)
    return [tuple(int(v, 0) for v in m)
            for m in re.findall(r",(0x[0-9A-Fa-f]+),(0x[0-9A-Fa-f]+),(0x[0-9A-Fa-f]+) \},",
                                src[i:j])]


def single_drums(src: str, name: str) -> tuple[int, int, int]:
    i = src.index(f"static const music_variant_t {name} = {{")
    j = src.index("};", i)
    vals = re.findall(r"0x[0-9A-Fa-f]+|\b\d+\b", src[i:j].split("\n", 1)[1])
    return tuple(int(v, 0) for v in vals[-3:])


def main() -> int:
    progs = programs()
    shift = lambda p: p >> 4
    for name, prog in progs.items():
        polys, ends = steps(prog)
        check(ends and len(prog) == 10, f"{name} ends within DR_LEN")
        if name.startswith("DR_KICK"):
            check(shift(polys[-1]) >= 5 and not any(p & 0x08 for p in polys),
                  f"{name} falls into low 15-bit noise ({[hex(p) for p in polys]})")
            check(all(shift(b) >= shift(a) for a, b in zip(polys, polys[1:])),
                  f"{name}'s clock only falls")
        if name.startswith("DR_TOM"):
            check(shift(polys[-1]) >= 4 and not any(p & 0x08 for p in polys),
                  f"{name} ends low ({[hex(p) for p in polys]})")
        if name.startswith("DR_HAT") or name == "DR_CRASH":
            check(shift(polys[-1]) <= 1, f"{name} stays bright ({[hex(p) for p in polys]})")
        if name.startswith("DR_SNARE") and name != "DR_SNARE_GHOST":
            check(shift(polys[1]) < shift(polys[0]),
                  f"{name}'s crack is brighter than its body ({[hex(p) for p in polys]})")

    tables = {"stage": variant_drums(DATA, "stage_music"),
              "boss": variant_drums(DATA, "boss_music")}
    tables["riftwild"] = [single_drums(RIFT, n) for n in ("riftwild_music", "hollow_music", "den_music")]
    check(len(tables["stage"]) == 9 and len(tables["boss"]) == 9, "9 stage and 9 boss grooves read")
    for label, rows in tables.items():
        for n, (kit, kick, snare) in enumerate(rows):
            free = 8 - bin(kick | snare).count("1")
            check(kick & snare == 0 and free >= 2 and kick & 1,
                  f"{label} {n}: kick {kick:#04x} / snare {snare:#04x} share no eighth, "
                  f"kick on the downbeat, {free} eighths free for hats")
            check(kit & 0x80 == 0, f"{label} {n}: kit {kit:#04x} uses only bits 0-6")
        grooves = [(k, s) for _, k, s in rows]
        check(len(set(grooves)) == len(grooves), f"{label} grooves are distinct")

    # #192 (test_crystal_drum_hiss, live): an exploration 15-bit hit must
    # decay one envelope step a volume. The open hat and crash ring longer,
    # so play_percussion keeps them to a boss, a crowd or a dense section.
    for name, prog in progs.items():
        envs = [prog[i] for i in range(0, len(prog), 2) if prog[i] not in (0x00, 0xFE, 0xFF)]
        polys, _ = steps(prog)
        if name in ("DR_HAT_OPEN", "DR_CRASH"):
            continue
        check(all((e & 0x07) <= 1 for e in envs) or all(p & 0x08 for p in polys),
              f"{name} decays one envelope step a volume ({[hex(e) for e in envs]})")
    body = FX.split("static void play_percussion(u8 boss) {")[1]
    check("drum_hit((heavy || dense) ? DR_CRASH : KIT_KICK());" in body
          and "&& (heavy || dense)) {\n            drum_hit(DR_HAT_OPEN);" in body,
          "the crash and the open hat play only under a boss, a crowd or a dense section")
    check("NR42_REG = 0x08;" in FX and "NR42_REG = 0x00;" not in FX,
          "a cut is volume 0 with the DAC on, never a DAC switch-off")
    check("if (music_drum_hold) music_fx_drum_frame();" in ENGINE,
          "music_tick advances a running drum program every frame")
    check("sfx_music_ch4_clear()" in FX.split("void music_fx_drum_frame(void) BANKED {")[1][:300],
          "a running program yields CH4 to an SFX at once")
    print(f"{'FAIL' if failures else 'PASS'} test_music_drums "
          f"({len(failures)} failure{'s' if len(failures) != 1 else ''})")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
