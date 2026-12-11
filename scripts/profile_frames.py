#!/usr/bin/env python3
"""Headless statistical CPU profiler for the live ROM.

Arms the DMG timer interrupt (~2 kHz in double speed) and hooks its vector
at 0x0050. Each hit reads the interrupted PC off the stack plus GBDK's
`__current_bank`, and the sample is attributed to the enclosing C symbol
from the linker map. Samples inside `wait_vbl_done` / halt are idle time,
so `busy%` is how much of the frame budget the game actually spends.

This changes timing slightly (an empty GBDK timer ISR runs ~2000x/s), so
use it to rank hotspots, and confirm wins with perf_survey.py, which does
not arm the timer.

    PYTHONPATH=scripts/quintra_sitecustomize uv run --with pyboy \
        python scripts/profile_frames.py [scenario-filter ...] [--top N]

Scenarios are perf_survey.py's (substring filter on the name).
"""
import bisect
import collections
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _profiling_rom():
    """Copy the ROM with RETI at the timer vector (the cart leaves 0x0050
    as 0xFF filler: a live timer IRQ would RST 38 and crash). The vector is
    outside the header checksum, so the copy still boots."""
    src = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc"))
    out = ROOT / "tmp/profile"
    out.mkdir(parents=True, exist_ok=True)
    dst = out / src.name
    data = bytearray(src.read_bytes())
    assert data[0x50] in (0xFF, 0xD9), f"timer vector is live code: {data[0x50]:02X}"
    data[0x50] = 0xD9
    dst.write_bytes(bytes(data))
    for ext in (".noi", ".map"):
        shutil.copyfile(src.with_suffix(ext), dst.with_suffix(ext))
    os.environ["QUINTRA_TEST_ROM"] = str(dst)


_profiling_rom()

import perf_survey  # noqa: E402  (reads QUINTRA_TEST_ROM at import)
from test_will_max import ROM  # noqa: E402

MAP = ROM.with_suffix(".map")
NOI = ROM.with_suffix(".noi")


def load_symbols():
    """(bank, addr) -> name for code symbols. ROM0 symbols are bank 0."""
    syms = []
    for line in NOI.read_text().splitlines():
        m = re.match(r"DEF (\S+) 0x([0-9A-Fa-f]+)", line)
        if not m:
            continue
        name, v = m.group(1), int(m.group(2), 16)
        if name.startswith(("l_", "s_", "b_", ".")) or name.endswith(("_end", "_start")):
            continue
        bank, a = v >> 16, v & 0xFFFF
        if a >= 0x8000:
            continue
        if a < 0x4000:
            bank = 0
        syms.append((bank, a, name))
    syms += _static_symbols(syms)
    syms = sorted(set(syms))
    return syms


def _static_symbols(globals_):
    """Recover file-static functions from each object's .sym table: an area's
    load base is any exported symbol's linked address minus its offset."""
    where = {name: (b, a) for b, a, name in globals_}
    out = []
    for sym in (ROOT / "obj").rglob("*.sym"):
        by_area = collections.defaultdict(list)
        for line in sym.read_text(errors="replace").splitlines():
            m = re.match(r"\s+(\d+)\s+(_\w+)\s+([0-9A-Fa-f]{8})\s+(G?R)\b", line)
            if m:
                by_area[int(m.group(1))].append((m.group(2), int(m.group(3), 16)))
        for entries in by_area.values():
            base = None
            for name, off in entries:
                if name in where:
                    b, a = where[name]
                    base = (b, a - off)
                    break
            if base is None:
                continue
            for name, off in entries:
                if name not in where:
                    a = base[1] + off
                    out.append((0 if a < 0x4000 else base[0], a, name))
    return out


class Profiler:
    def __init__(self, pb):
        self.pb = pb
        self.syms = load_symbols()
        self.keys = [(b, a) for b, a, _ in self.syms]
        self.cur_bank = perf_survey.addr("__current_bank")
        self.hits = collections.Counter()
        self.pcs = collections.Counter()
        self.total = 0
        pb.hook_register(0, 0x0050, self._hit, None)
        self.callers = collections.Counter()
        for func in CALLERS:
            entry = next(((b, a) for b, a, n in self.syms if n == func), None)
            if entry:
                pb.hook_register(entry[0], entry[1], self._call, func)

    def _call(self, func):
        m = self.pb.memory
        sp = self.pb.register_file.SP
        ret = m[sp] | (m[(sp + 1) & 0xFFFF] << 8)
        bank = 0 if ret < 0x4000 else m[self.cur_bank]
        self.callers[(func, self.name_of(bank, ret))] += 1

    def arm(self):
        m = self.pb.memory
        m[0xFF06] = 0x00          # TMA: full 256-count period
        m[0xFF07] = 0x05          # TAC: enable, 262144 Hz input
        m[0xFFFF] = m[0xFFFF] | 0x04

    def name_of(self, bank, pc):
        b = 0 if pc < 0x4000 else bank
        i = bisect.bisect_right(self.keys, (b, pc)) - 1
        if i < 0 or self.syms[i][0] != b:
            return f"?{b:02X}:{pc:04X}"
        return self.syms[i][2]

    def _hit(self, _ctx):
        m = self.pb.memory
        sp = self.pb.register_file.SP
        pc = m[sp] | (m[(sp + 1) & 0xFFFF] << 8)
        bank = 0 if pc < 0x4000 else m[self.cur_bank]
        self.hits[self.name_of(bank, pc)] += 1
        self.pcs[(bank, pc)] += 1
        name = self.hits and self.name_of(bank, pc)
        if name in CALLERS:
            # ISR return address at SP; the leaf's own return just above.
            for depth in (2, 4, 6):
                ret = m[(sp + depth) & 0xFFFF] | (m[(sp + depth + 1) & 0xFFFF] << 8)
                rb = 0 if ret < 0x4000 else m[self.cur_bank]
                who = self.name_of(rb, ret)
                if not who.startswith("?") and who not in CALLERS:
                    self.callers[(name + " (sampled)", who)] += 1
                    break
        self.total += 1

    def caller_report(self):
        for (func, who), n in self.callers.most_common(12):
            print(f"  call {func} <- {who}: {n}")

    def lines(self, func, top=15):
        """Attribute samples inside `func` to C source lines via its .lst."""
        entry = next(((b, a) for b, a, n in self.syms if n == func), None)
        if entry is None:
            print(f"  (no symbol {func})")
            return
        lst = _find_label(func)
        if lst is None:
            print(f"  (no listing for {func})")
            return
        path, label_off = lst
        table = _offset_lines(path, func)
        per = collections.Counter()
        n_in = 0
        for (b, pc), n in self.pcs.items():
            if b != entry[0] or self.name_of(b, pc) != func:
                continue
            off = pc - entry[1] + label_off
            i = bisect.bisect_right(table, (off, chr(0x10FFFF))) - 1
            per[table[i][1] if i >= 0 else "?"] += n
            n_in += n
        print(f"  {func}: {n_in} samples")
        for src, n in per.most_common(top):
            print(f"    {100.0 * n / max(1, n_in):5.1f}%  {src[:110]}")

    def report(self, top=25):
        idle = sum(v for k, v in self.hits.items()
                   if "wait_vbl" in k or "vsync" in k)
        busy = self.total - idle
        print(f"  samples {self.total}  busy {100.0 * busy / max(1, self.total):.1f}%")
        for name, n in self.hits.most_common(top):
            print(f"  {100.0 * n / max(1, self.total):5.1f}%  "
                  f"{100.0 * n / max(1, busy):5.1f}% of busy  {name}")


_LST_CACHE = {}
CALLERS = []


def _find_label(func):
    for lst in (ROOT / "obj").rglob("*.lst"):
        text = _LST_CACHE.get(lst)
        if text is None:
            text = _LST_CACHE[lst] = lst.read_text(errors="replace")
        m = re.search(rf"^\s+([0-9A-F]{{8}})\s+\d+ {re.escape(func)}:", text, re.M)
        if m:
            return lst, int(m.group(1), 16)
    return None


def _offset_lines(path, func):
    """[(offset, 'file:line: code')] for code lines after func's label."""
    out, cur, started = [], "?", False
    for line in _LST_CACHE[path].splitlines():
        c = re.search(r";(src/\S+?:\d+:.*)$", line)
        if c:
            cur = c.group(1).strip()
            continue
        m = re.match(r"^\s+([0-9A-F]{8}) [0-9A-F]{2}", line)
        if m:
            if not started and re.search(rf"\b{re.escape(func)}:", line):
                started = True
            out.append((int(m.group(1), 16), cur))
        elif re.search(rf"^\s+([0-9A-F]{{8}})\s+\d+ {re.escape(func)}:", line):
            started = True
    out.sort()
    return out


def main(argv):
    top = 25
    funcs = []
    while "--lines" in argv:
        k = argv.index("--lines")
        funcs.append(argv[k + 1])
        argv = argv[:k] + argv[k + 2:]
    if "--top" in argv:
        k = argv.index("--top")
        top = int(argv[k + 1])
        argv = argv[:k] + argv[k + 2:]
    while "--callers" in argv:
        k = argv.index("--callers")
        CALLERS.append(argv[k + 1])
        argv = argv[:k] + argv[k + 2:]
    filt = [a.lower() for a in argv]
    real_measure = perf_survey.measure
    for name, fn in perf_survey.SCENARIOS:
        if filt and not any(f in name.lower() for f in filt):
            continue
        state = {}

        def measure(pb, frames, each=None, until=None):
            # Profile only the timed windows; the scenario's settle calls
            # measure() too, and the last call is the one that is returned.
            prof = state.get("p")
            if prof is None or prof.pb is not pb:
                prof = state["p"] = Profiler(pb)
            prof.hits.clear()
            prof.pcs.clear()
            prof.callers.clear()
            prof.total = 0

            def each2(f):
                prof.arm()
                if each:
                    each(f)
            return real_measure(pb, frames, each2, until)

        perf_survey.measure = measure
        try:
            adv = fn()
        finally:
            perf_survey.measure = real_measure
        avg, worst, n = perf_survey.summarize(adv)
        print(f"[profile] {name}: avg {avg} worst0.5s {worst} ({n}f)")
        state["p"].report(top)
        state["p"].caller_report()
        for f in funcs:
            state["p"].lines(f)


if __name__ == "__main__":
    main(sys.argv[1:])
