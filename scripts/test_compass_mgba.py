#!/usr/bin/env python3
"""The Compass opened out of play in mGBA shows the hero, whole (#1975).

A CGB answers 0xFF to a plain VRAM read while it draws the screen. The Compass
copied the hero's tiles out of VRAM that way, so on a TV the hero in the current
room was a block of garbage. PyBoy hands out the real bytes at any time and
showed nothing wrong; mGBA answers as the machine does.

From the native checkpoints of make_mgba_states.py (rooms, courts, sanctuaries,
boss fights, Riftwild fields and villages of every stage, played into):

  * the hero's node and the YOU mark are that hero's art, in the gear on show,
    also for Solmar (his bit is set in a checkpoint) and the crested tiers, and
    every other time with all the heroes' play tiles overwritten beforehand;
  * they wear that hero's colours;
  * in a dungeon every other icon on show (rooms, GOAL, BOSS, LOOT, the SHOP
    coin, the letters) holds the Compass's art, not the HUD's or the room's;
  * the Riftwild chart's mountain and reed art is the field's.

usage: python3 scripts/test_compass_mgba.py [--states DIR] [--mgba BIN]
           [--shots DIR] [--champion NAME ...]
DIR defaults to tmp/mgba-states-smoke, which `make mgba-state-smoke` fills.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import gen_gear_art
import gen_map_hero_icons as icons

ROOT = Path(__file__).resolve().parent.parent
HEROES = ("wolfkin", "sauran", "corvin", "picsean", "vespine", "solmar")
PL_SOLMAR, SOLMAR_BIT = 52, 0x80
BIG_HERE, HERE = 110, 50


def art():
    """{(hero, tier): 64 bytes} of the native front view, from the art sources."""
    source = "".join((ROOT / "src/render" / f).read_text() for f in ("sprites_gen.c", "solmar_art.c"))
    tops = [bytes(int(v, 16) for v in re.findall(r"0x(..)", line))
            for line in gen_gear_art.build().splitlines() if "0x" in line]
    out = {}
    for h, hero in enumerate(HEROES):
        name = "solmar_idle" if hero == "solmar" else f"sprite_class_{hero}"
        body = re.search(r"const u8 " + name + r"\[64\] = \{([^}]+)", source)[1]
        feet = bytes(int(v, 16) for v in re.findall(r"0x(..)", body))[32:]
        for tier in range(4):
            out[hero, tier] = tops[h * 27 + max(0, tier - 1) * 9] + feet
    return out


def atlas():
    """{tile: 16 bytes}, what the Compass atlas puts in each of its slots."""
    slot = {m[1]: int(m[2]) for m in re.finditer(r"#define (BGT_\w+)\s+(\d+)", (ROOT / "src/render/tiles.h").read_text())}
    text = (ROOT / "src/render/tiles_map.c").read_text()
    data = {m[1]: bytes(int(v, 16) for v in re.findall(r"0x(..)", m[2]))
            for m in re.finditer(r"u8 (\w+)\[\d*\] = \{(.*?)\};", text, re.S)}
    out = {}
    for name, n, table in re.findall(r"set_bkg_data\((\w+),\s*(\d+), (\w+)\)", text):
        for k in range(int(n)):
            out[slot[name] + k] = data[table][k * 16:k * 16 + 16]
    for own in (HERE, *range(BIG_HERE, BIG_HERE + 4)):      # the hero's, checked by themselves
        del out[own]
    assert len(out) > 40 and len(out[127]) == 16, "the atlas could not be read"
    return out


def mini(hero):
    return bytes(icons.encode(icons.mini(hero)))


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--rom", type=Path, default=ROOT / "rom/working/quintra.gbc")
    p.add_argument("--states", type=Path, default=ROOT / "tmp/mgba-states-smoke")
    p.add_argument("--mgba", default=os.environ.get("QUINTRA_MGBA_BIN", "mgba-headless"))
    p.add_argument("--shots", type=Path)
    p.add_argument("--champion", action="append")
    a = p.parse_args()
    noi = dict(re.findall(r"DEF (\S+) 0x([0-9A-Fa-f]+)", a.rom.with_suffix(".noi").read_text()))
    at = lambda name: int(noi["_" + name], 16)
    records = [r for r in json.loads((a.states / "manifest.json").read_text())["states"]
               if not a.champion or r["champion"] in a.champion]
    jobs = []
    for n, r in enumerate(records):
        def job(solmar, tier, tag):
            shot = "-"
            if a.shots:
                a.shots.mkdir(parents=True, exist_ok=True)
                shot = str((a.shots / f"{Path(r['file']).stem}{tag}.png").resolve())
            # Open it at a different moment of the frame and the fight each time.
            jobs.append((r, solmar, tier, f"{(a.states / r['file']).resolve()} {solmar} {tier} {n * 7 % 23} {shot}"))
        job(0, 9, "")
        if n % 3 == 0:
            job(1, 9, "-solmar")
        job(n // 2 % 2, n % 4, f"-tier{n % 4}")
    out = a.states / ".compass.txt"
    listing = a.states / ".compass-list.txt"
    listing.write_text("".join(j[3] + "\n" for j in jobs))
    out.unlink(missing_ok=True)
    env = dict(os.environ, C_OUT=str(out.resolve()), C_LIST=str(listing.resolve()), C_SCREEN=str(at("loop_current_screen")),
               C_PLAYER=str(at("player")), C_TIER=str(at("room_appearance_tier")), C_VEIL=str(at("palette_veil")),
               C_SOLMAR_AT=str(at("player") + PL_SOLMAR), C_SOLMAR_BIT=str(SOLMAR_BIT))
    # mGBA stays up after its script, so the marker ends the run, not its exit.
    from make_mgba_states import wait_for_marker
    log = a.states / ".compass.log"
    with log.open("wb") as f:
        proc = subprocess.Popen([a.mgba, str(a.rom), "--script", str(ROOT / "scripts/compass_mgba.lua"), "-l", "127"],
                                env=env, stdout=f, stderr=subprocess.STDOUT)
        text = wait_for_marker(proc, out, "DONE\n", 60 + 2 * len(jobs), log)
    want, icons_of = art(), atlas()
    bad, seen, colours = [], {}, {}
    for (r, solmar, tier, line), got in zip(jobs, text.splitlines()):
        where = f"{r['file']}{' as Solmar' if solmar else ''}{f' tier {tier}' if tier != 9 else ''}"
        rest = got[len(line) + 1:].split()
        if rest[0] != "OPEN":
            bad.append(f"{where}: the Compass did not open ({' '.join(rest)})")
            continue
        shown, big, small, chart, pal, rows, tiles, field = int(rest[1]), *map(bytes.fromhex, rest[2:])
        hero = "solmar" if solmar else r["champion"]
        seen[hero, shown] = seen.get((hero, shown), 0) + 1
        if big != want[hero, shown]:
            wrong = sum(x != y for x, y in zip(big, want[hero, shown]))
            bad.append(f"{where}: the hero's node is not {hero} in tier {shown} ({wrong} of 64 bytes, "
                       f"{big.count(255)} of them 0xFF)")
        if small != mini(hero):
            bad.append(f"{where}: the YOU mark is not {hero}'s")
        if r["checkpoint"] not in ("riftwild", "village"):
            spoilt = sorted(t for t in set(rows) & set(icons_of) if tiles[t * 16:t * 16 + 16] != icons_of[t])
            if spoilt:
                bad.append(f"{where}: icons on show with other art in their tiles: {spoilt}")
        colours.setdefault((hero, shown), set()).add(pal)
        if r["world_mode"] and chart != field:
            bad.append(f"{where}: {sum(x != y for x, y in zip(chart, field))} of 32 bytes of the chart's "
                       "mountain and reeds are not the field's")
    for key, pals in colours.items():
        if len(pals) != 1:
            bad.append(f"{key}: worn in {len(pals)} colour sets: {sorted(x.hex() for x in pals)}")
    for b in bad[:40]:
        print("FAIL", b)
    print(f"[compass-mgba] {'PASS' if not bad else f'FAIL ({len(bad)})'} {len(jobs)} Compasses opened out of play; "
          f"heroes and tiers seen: {', '.join(f'{h} {t}: {n}' for (h, t), n in sorted(seen.items()))}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
