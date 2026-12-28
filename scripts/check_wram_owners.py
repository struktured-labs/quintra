#!/usr/bin/env python3
"""Link gate: every byte lent out of the spawn flood's queue has a named owner.

spawn_reach.h's `//@` table says which bytes of reach_queue are lent, when they
are live, to whom, and which modules may name them. From the listings of the
build just linked:

  1. a module that names reach_queue has a row, and every offset it names lies
     in one of its rows (offset 0 alone is also the plain base of an index);
  2. rows that are live at the same "when" do not overlap, and none runs past
     the 680 bytes;
  3. every module of a row still names the queue: a stale row hides a free byte.

Prints the owners, so a lane looking for room sees what is taken and when.
Whether two "whens" can really never meet is what the text above the table
argues and what check_queue_leases.py and the tests prove.

usage: check_wram_owners.py OBJDIR [SRCDIR] [--list]
"""
import collections
import os
import re
import sys

QUEUE_BYTES = 680
ROW = re.compile(r"^//@\s*(\d+)\.\.(\d+)\s+(\S+)\s+(.+?)\s\s*((?:(?:game|render|audio)/\w+\s*)+)$")
REF = re.compile(r"_reach_queue\b\s*(?:\+\s*\(?(0x[0-9a-fA-F]+|\d+)\)?)?(?:\s*([-+])\s*(\d+))?")


def table(src):
    rows = []
    for line in open(os.path.join(src, "game/spawn_reach.h")):
        if not line.startswith("//@"):
            continue
        m = ROW.match(line.rstrip())
        if not m:
            raise SystemExit(f"[wram-owners] FAIL cannot read this row: {line.strip()}")
        rows.append((int(m[1]), int(m[2]), m[3], m[4].strip(), m[5].split()))
    return rows


def references(objdir):
    refs = collections.defaultdict(set)
    root = os.path.join(objdir, "src")
    for dirpath, _, files in os.walk(root):
        for f in files:
            if not f.endswith(".lst"):
                continue
            path = os.path.join(dirpath, f)
            mod = os.path.relpath(path, root)[:-4]
            for line in open(path, errors="replace"):
                code = line[32:].split(";")[0]
                if "_reach_queue" not in code or ".globl" in code or ".ds" in code:
                    continue
                for m in REF.finditer(code):
                    n = int(m[1], 0) if m[1] else 0
                    if m[2]:
                        n += int(m[3]) if m[2] == "+" else -int(m[3])
                    refs[mod].add(n)
    return refs


def main(argv):
    args = [a for a in argv[1:] if a != "--list"]
    if not args:
        print(__doc__)
        return 2
    rows = table(args[1] if len(args) > 1 else "src")
    refs = references(args[0])
    bad = []
    for lo, hi, when, owner, _mods in rows:
        if not 0 <= lo <= hi < QUEUE_BYTES:
            bad.append(f"{owner} ({lo}..{hi}) is not inside the {QUEUE_BYTES} bytes")
    for i, a in enumerate(rows):
        for b in rows[i + 1:]:
            if a[2] == b[2] and a[0] <= b[1] and b[0] <= a[1]:
                bad.append(f"{a[3]} ({a[0]}..{a[1]}) and {b[3]} ({b[0]}..{b[1]}) overlap, both live in {a[2]}")
    for mod, offs in sorted(refs.items()):
        mine = [r for r in rows if mod in r[4]]
        if not mine:
            bad.append(f"{mod} names bytes {sorted(offs)[:6]} of reach_queue and has no row in spawn_reach.h: "
                       "say when they are live and why no other owner is")
            continue
        for n in sorted(offs):
            if n and not any(r[0] <= n <= r[1] for r in mine):
                owners = ", ".join(sorted({f"{r[3]} ({r[2]})" for r in rows if r[0] <= n <= r[1]})) or "nobody"
                bad.append(f"{mod} names byte {n}, which belongs to {owners}")
    for lo, hi, when, owner, mods in rows:
        for mod in mods:
            if mod not in refs:
                bad.append(f"{owner} ({lo}..{hi}): {mod} no longer names the queue, drop it from the row")
    for b in bad:
        print(f"[wram-owners] FAIL {b}")
    if bad:
        return 1
    print(f"[wram-owners] OK: {len(rows)} leases of reach_queue, {len(refs)} modules, each byte with its owner")
    if "--list" in argv:
        for lo, hi, when, owner, _mods in sorted(rows):
            print(f"[wram-owners]   {lo:3}..{hi:3}  {when:12} {owner}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
