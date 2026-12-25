#!/usr/bin/env python3
"""Who uses the cartridge: every function and table with its size, by file.

Reads a finished build (`make`): obj/**/*.{o,sym,asm}, the .noi and the .gbc.

  python3 scripts/rom_inventory.py                 # totals, the largest files
  python3 scripts/rom_inventory.py --dead          # what nothing reaches
  python3 scripts/rom_inventory.py --twins         # equal bytes, stored twice
  python3 scripts/rom_inventory.py --flips         # tiles that differ by a flip

A symbol is live when a reference chain leads to it from main, an interrupt
handler, or start-up code. References are read from the compiler's assembly.
"""
import argparse
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LABEL = re.compile(r"^([A-Za-z_.][\w.$]*)::?$")
WORD = re.compile(r"[A-Za-z_][\w$]*")
CODE = re.compile(r"^_(CODE(_\d+)?|HOME|GSINIT|GSFINAL|INITIALIZER|LIT)$")


class Sym:
    __slots__ = ("file", "name", "bank", "addr", "size", "refs", "code", "data", "area")

    def __repr__(self):
        return f"{self.file}:{self.name}"


def load(root=ROOT, name="quintra"):
    """(symbols, slack): every ROM symbol, with its bytes and references."""
    rom = (root / f"rom/working/{name}.gbc").read_bytes()
    noi = {}
    for line in (root / f"rom/working/{name}.noi").read_text().splitlines():
        part = line.split()
        if len(part) == 3 and part[0] == "DEF":
            noi[part[1]] = int(part[2], 16)
    out = []
    for obj in sorted((root / "obj").rglob("*.o")):
        rel = str(obj.relative_to(root / "obj"))[:-2]
        areas = []
        sizes = {}
        for line in obj.read_text(errors="replace").splitlines():
            if line.startswith("A "):
                f = line.split()
                areas.append(f[1])
                sizes[f[1]] = int(f[3], 16)
        syms = defaultdict(list)
        for line in obj.with_suffix(".sym").read_text(errors="replace").splitlines():
            f = re.match(r"^\s*([0-9A-F]+)\s+(\S+)\s+([0-9A-F]{8})\s+(\w*R)\s*$", line)
            if f and int(f[1], 16) < len(areas) and not f[2][0].isdigit():
                syms[areas[int(f[1], 16)]].append((int(f[3], 16), f[2], "G" in f[4]))
        # What each label's text mentions, from the assembly.
        refs, code, cur = defaultdict(set), set(), None
        area = "_CODE"
        for line in obj.with_suffix(".asm").read_text(errors="replace").splitlines():
            t = line.split(";")[0].rstrip()
            if t.strip().startswith(".area"):
                area = t.split()[1]
                cur = "<" + area + ">"
                continue
            m = LABEL.match(t)
            if m and not t[0].isdigit():
                cur = m[1]
                continue
            if cur is None or t.strip().startswith((".globl", ".module", ".optsdcc")) or "=" in t:
                continue
            refs[cur].update(WORD.findall(t))
            if t.startswith("\t") and not t.strip().startswith("."):
                code.add(cur)
        for area, found in syms.items():
            if not CODE.match(area):
                continue
            found.sort()
            base = None
            for off, sym, glob in found:
                if glob and sym in noi:
                    base = noi[sym] - off
                    break
            for k, (off, sym, glob) in enumerate(found):
                s = Sym()
                s.file, s.name, s.area = rel, sym, area
                s.size = (found[k + 1][0] if k + 1 < len(found) else sizes[area]) - off
                s.addr = None if base is None else base + off
                s.bank = int(area[6:]) if area.startswith("_CODE_") else 0
                s.refs, s.code = refs.get(sym, set()), sym in code
                s.data = b""
                if s.addr is not None:
                    low = s.addr & 0xFFFF
                    at = low if low < 0x4000 else s.bank * 0x4000 + low - 0x4000
                    s.data = rom[at:at + s.size]
                out.append(s)
        for area in ("_HOME", "_GSINIT", "_GSFINAL", "_INITIALIZER", "_CODE"):
            s = Sym()
            s.file, s.name, s.area, s.bank, s.addr, s.size = rel, f"<{area}>", area, 0, None, 0
            s.refs, s.code, s.data = refs.get(s.name, set()), True, b""
            out.append(s)
    return out


def live(syms):
    glob, local = defaultdict(list), defaultdict(list)
    for s in syms:
        glob[s.name].append(s)
        local[(s.file, s.name)].append(s)
    seen, todo = set(), [s for s in syms if s.name.startswith("<") or s.name == "_main"]
    while todo:
        s = todo.pop()
        if id(s) in seen:
            continue
        seen.add(id(s))
        for r in s.refs:
            r = "_" + r[2:] if r.startswith("b_") else r
            todo += local.get((s.file, r)) or glob.get(r, [])
    return seen


KINDS = (("music", ("src/audio/songs/",)), ("sound code", ("src/audio/",)))


def kind(s):
    for k, starts in KINDS:
        if s.file.startswith(starts):
            return k
    if s.code:
        return "code"
    art = "render/" in s.file or re.search(r"art|tiles|_gen|pal|gfx|sheet|frame|glyph", s.file + s.name)
    return "art" if art else "tables"


def flip(t, h, v):
    rows = [t[i:i + 2] for i in range(0, 16, 2)]
    if v:
        rows = rows[::-1]
    if h:
        rows = [bytes(int(f"{b:08b}"[::-1], 2) for b in r) for r in rows]
    return b"".join(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--dead", action="store_true")
    ap.add_argument("--twins", action="store_true")
    ap.add_argument("--flips", action="store_true")
    ap.add_argument("--top", type=int, default=30)
    a = ap.parse_args()
    syms = [s for s in load(a.root.resolve())]
    if a.dead:
        ok = live(syms)
        dead = sorted((s for s in syms if id(s) not in ok and s.size), key=lambda s: -s.size)
        print(f"{sum(s.size for s in dead)} bytes in {len(dead)} symbols nothing reaches")
        for s in dead:
            print(f"{s.size:6} bank {s.bank:2} {s.file}  {s.name}")
        return 0
    if a.twins:
        by = defaultdict(list)
        for s in syms:
            if s.size >= 12 and s.data:
                by[s.data].append(s)
        rows = sorted(((len(d) * (len(v) - 1), v) for d, v in by.items() if len(v) > 1), key=lambda r: -r[0])
        print(f"{sum(r[0] for r in rows)} bytes stored more than once")
        for n, v in rows:
            print(f"{n:6} " + " = ".join(f"{s.bank}:{Path(s.file).name}:{s.name}" for s in v[:6]) + f" x{len(v)}")
        return 0
    if a.flips:
        rows = []
        for s in syms:
            if s.code or s.size < 32 or s.size % 16 or kind(s) != "art" or not s.data:
                continue
            tiles, seen, same, flipped = [s.data[i:i + 16] for i in range(0, s.size, 16)], set(), 0, 0
            for t in tiles:
                if t in seen:
                    same += 1
                elif any(flip(t, h, v) in seen for h, v in ((1, 0), (0, 1), (1, 1))):
                    flipped += 1
                seen.add(t)
            if same + flipped:
                rows.append(((same + flipped) * 16, same, flipped, len(tiles), s))
        rows.sort(key=lambda r: -r[0])
        print(f"{sum(r[0] for r in rows)} bytes of repeated or flipped tiles inside one table")
        for n, same, flipped, all_, s in rows:
            print(f"{n:6} {same} same, {flipped} flipped of {all_}  bank {s.bank} {s.file} {s.name}")
        return 0
    total = Counter()
    files = defaultdict(Counter)
    banks = defaultdict(Counter)
    for s in syms:
        total[kind(s)] += s.size
        files[s.file][kind(s)] += s.size
        banks[s.bank][kind(s)] += s.size
    print("total " + ", ".join(f"{k} {n}" for k, n in total.most_common()))
    for f, c in sorted(files.items(), key=lambda r: -sum(r[1].values()))[:a.top]:
        print(f"{sum(c.values()):7} {f}  " + ", ".join(f"{k} {n}" for k, n in c.most_common()))
    for b, c in sorted(banks.items()):
        print(f"bank {b:2} {sum(c.values()):6}  " + ", ".join(f"{k} {n}" for k, n in c.most_common()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
