#!/usr/bin/env python3
"""Headless inclusive-time call profiler for the room loop (#527).

PC sampling once per pb.tick() is phase-locked to a lagging loop, and an
exclusive-time profiler stamped only on function entry charges static
(unhooked) code to whichever hooked function ran last. This one does
neither. It hooks the entry of every function the compiler emitted (from
obj/**/*.asm "; Function" markers + rom/working/quintra.noi) AND the real
return address read off the stack at entry, so every activation gets its
true inclusive time.

Time is PyBoy's own cycle counter (140448 per frame in CGB double
speed); LY and DIV read from a hook are not reliable mid-frame clocks.

    PYTHONPATH=scripts/quintra_sitecustomize prlimit --as=12000000000 \
        uv run --with pyboy \
        python scripts/profile_calls.py boss 2 [--frames 300] [--top 40]

The scenario names are the ones scripts/perf_survey.py uses: "boss N"
(0-based stage) runs that survey's phase-2 boss setup; "maxwill N"
(class id) its max-Will art over eight foes; "crowd N" N crawlers; "claw N"
#763's Hornet ring; "court N" (class id) the stage-9 court room 194 with its
18 hostiles (#1194, court_frame_time.py's fixture).
"""
import argparse
import collections
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = Path(__file__).resolve().parent.parent
NOI = ROOT / "rom/working/quintra.noi"
CALL_OPS = (0xCD, 0xC4, 0xCC, 0xD4, 0xDC)
RST_OPS = (0xC7, 0xCF, 0xD7, 0xDF, 0xE7, 0xEF, 0xF7, 0xFF)
# PyBoy keeps one breakpoint waiting at a time, and a hook on this leaf fires
# for ever in Briar Crown's room (#1843). Its time counts as its caller's.
UNHOOKABLE = {"room_tile_walkable"}
MAX_DEPTH = 64                     # shadow-stack frames kept
MAX_RET_HOOKS = 4096               # distinct return sites hooked
CYCLES_PER_FRAME = 140448          # CGB double speed, PyBoy _cycles()


def code_symbols():
    names = set()
    for asm in (ROOT / "obj").rglob("*.asm"):
        for line in asm.read_text(errors="replace").splitlines():
            if line.startswith("; Function "):
                names.add(line.split()[2])
    addrs = {}
    for line in NOI.read_text().splitlines():
        m = re.match(r"DEF _(\S+) 0x([0-9A-Fa-f]+)$", line)
        if m and m.group(1) in names - UNHOOKABLE:
            v = int(m.group(2), 16)
            bank, a = v >> 16, v & 0xFFFF
            if a < 0x8000:
                addrs[m.group(1)] = (0 if a < 0x4000 else bank, a)
    return addrs


class Profiler:
    def __init__(self, pb):
        self.pb = pb
        self.frame = 0
        self.stack = []             # [name, t_entry, sp_entry, child_time]
        self.incl = collections.Counter()
        self.excl = collections.Counter()
        self.calls = collections.Counter()
        self.edges = collections.Counter()   # (parent, child) -> incl
        self.hooked = {}            # (bank, addr) -> set of roles
        self.entry_name = {}
        self.ret_hooks = set()
        self.dropped = 0
        self.active = False

    # -- clock ---------------------------------------------------------
    def now(self):
        return self.pb._cycles()

    # -- hooks ---------------------------------------------------------
    def install(self, syms):
        for name, (bank, a) in syms.items():
            self.entry_name[(bank, a)] = name
            self._hook(bank, a, "entry")

    def _hook(self, bank, a, role):
        key = (bank, a)
        roles = self.hooked.get(key)
        if roles is None:
            try:
                self.pb.hook_register(bank, a, self._dispatch, key)
            except ValueError:      # the harness already hooks it
                self.hooked[key] = set()
                return
            self.hooked[key] = {role}
        else:
            roles.add(role)

    def _dispatch(self, key):
        if not self.active:
            return
        roles = self.hooked[key]
        sp = self.pb.register_file.SP
        t = self.now()
        if "ret" in roles:
            self._pop_to(sp, t)
        if "entry" in roles:
            self._enter(self.entry_name[key], sp, t)

    def _enter(self, name, sp, t):
        mem = self.pb.memory
        ret = mem[sp] | (mem[(sp + 1) & 0xFFFF] << 8)
        if 3 <= ret < 0x8000:
            # Hook a return address only where a call really left it: after
            # a 3-byte CALL, or after the RST that GBDK's banked trampoline
            # uses (it resumes at an RST 20h site). A tail-jumped or
            # interrupt-entered function has data at [SP]; hooking that would
            # patch a breakpoint into ROM data and let the game run wild.
            bank = 0 if ret < 0x4000 else mem[0xFF90]
            prev3, prev1 = mem[bank, ret - 3], mem[bank, ret - 1]
            called = prev3 in CALL_OPS or prev1 in RST_OPS
            if called and len(self.ret_hooks) < MAX_RET_HOOKS \
                    and "ret" not in self.hooked.get((bank, ret), ()):
                self.ret_hooks.add((bank, ret))
                self._hook(bank, ret, "ret")
        if len(self.stack) >= MAX_DEPTH:
            # Frames that never saw their return: drop the oldest rather
            # than grow without bound.
            del self.stack[0]
            self.dropped += 1
        self.stack.append([name, t, sp, 0])

    def _pop_to(self, sp, t):
        # Returned frames are those whose entry SP is below the current SP.
        while self.stack and self.stack[-1][2] < sp:
            name, t0, _, child = self.stack.pop()
            dt = t - t0
            self.calls[name] += 1
            if not any(f[0] == name for f in self.stack):
                self.incl[name] += dt
            self.excl[name] += dt - child
            if self.stack:
                self.stack[-1][3] += dt
                self.edges[(self.stack[-1][0], name)] += dt

    def tick(self):
        self.pb.tick()
        self.frame += 1


LST_INSN = re.compile(r"^\s+([0-9A-F]{8}) (?:[0-9A-Fr]{2}\s?)+\s*\[\s*(\d+)(?:/\s*\d+)?\]\s+\d+\s+(.*)$")


def function_lines(func):
    """Basic blocks [bank, addr, cycles, {c_line: cycles}] of one function, from
    its compiler listing; addresses rebased on the linked symbol."""
    noi = {}
    for line in NOI.read_text().splitlines():
        m = re.match(r"DEF _(\S+) 0x([0-9A-Fa-f]+)$", line)
        if m:
            noi[m.group(1)] = int(m.group(2), 16)
    for lst in (ROOT / "obj").rglob("*.lst"):
        text = lst.read_text(errors="replace").splitlines()
        label = [i for i, l in enumerate(text)
                 if re.search(rf"\s_{func}::?\s*$", l)]
        if not label:
            continue
        # Rebase on this function's own symbol, or (static) on any global
        # function of the same listing: one code area per file.
        anchor = None
        for j, l in enumerate(text):
            m = re.search(r"\s_(\w+)::\s*$", l)
            is_code = any("; Function " in t for t in text[max(0, j - 4):j])
            if m and is_code and m.group(1) in noi \
                    and (anchor is None or m.group(1) == func):
                anchor = (j, m.group(1))
        j, name = anchor
        v = noi[name]
        bank, base = v >> 16, v & 0xFFFF
        if base < 0x4000:
            bank = 0
        area0 = base - int(text[j].split()[0], 16)
        i = label[0]
        # Basic blocks: a new block starts at a local label and after any
        # jump, call or return, so one hook per block counts all of it.
        out, cline, leader = [], "?", True
        for l in text[i + 1:]:
            if "; Function " in l:
                break
            if ";src/" in l:
                cline = l.split(";src/", 1)[1].strip()[:90]
                continue
            if re.search(r"\d+\$:\s*$", l):
                leader = True
                continue
            m = LST_INSN.match(l)
            if not m:
                continue
            addr, cyc = area0 + int(m.group(1), 16), int(m.group(2))
            if leader or not out:
                out.append([bank, addr, cyc, {cline: cyc}])
            else:
                blk = out[-1]
                blk[2] += cyc
                blk[3][cline] = blk[3].get(cline, 0) + cyc
            op = m.group(3).split()[0] if m.group(3).split() else ""
            leader = op in ("jr", "jp", "call", "ret", "reti", "rst")
        return out
    raise SystemExit(f"no listing for {func}")


def scenario_boss(stage):
    from test_will_max import PLAYER, put16
    from test_boss_identity import enter_boss
    import perf_survey as ps
    pb, boss = enter_boss(stage, keep_open=True)
    put16(pb, PLAYER + 9, 72)
    put16(pb, PLAYER + 11, 104)
    pb.memory[boss + 14] = pb.memory[boss + 23] >> 1
    ps.measure(pb, 120)
    return pb, ps


def scenario_claw(class_id):
    """#763's fixture: 10 Hornets (hp held at 250, AI held) ringed in blade
    reach, A tapped every 6 frames. Returns a per-frame step for the loop."""
    import math
    from test_will_max import PLAYER, boot, clear_arena, put16, addr
    from test_wolfkin_longsword import spawn_foe
    import perf_survey as ps
    hold = addr("_room_continue_hold")
    pb = boot(class_id)
    clear_arena(pb)
    cx, cy = 80 + 8, 72 + 8
    foes = [spawn_foe(pb, cx + round(24 * math.cos(k * math.pi / 5)) - 4,
                      cy + round(24 * math.sin(k * math.pi / 5)) - 4, hp=250)
            for k in range(10)]
    state = {"f": 0}

    def step(pb):
        f = state["f"]
        state["f"] = f + 1
        pb.memory[hold] = 200
        pb.memory[PLAYER + 15] = 120          # i-frames: contact can't end it
        for e in foes:
            pb.memory[e] = 2
            pb.memory[e + 1] |= 0x07
            pb.memory[e + 14] = 250
        if f % 6 == 0:
            pb.button_press("a")
        elif f % 6 == 2:
            pb.button_release("a")

    for _ in range(60):
        step(pb)
        pb.tick()
    return pb, ps, step


def scenario_maxwill(class_id):
    """perf_survey's "max-Will <hero> +8 foes": eight foes, the MAX art
    fired, then profiled from the art's first frame (#925)."""
    import perf_survey as ps
    from test_will_max import clear_arena
    from test_will_max_v2 import arm, press_max
    pb = ps.boot(class_id, clock=ps.BOOT_CLOCK)
    clear_arena(pb)
    ps.crowd(pb, 8, x0=40, y0=24)
    pb.tick(10)
    arm(pb)
    if not press_max(pb):
        raise RuntimeError("MAX did not fire")
    return pb, ps


def scenario_crowd(n):
    """perf_survey's crowd scenarios: n crawlers, no input (#925)."""
    import perf_survey as ps
    from test_will_max import clear_arena
    pb = ps.boot(0, clock=ps.BOOT_CLOCK)
    clear_arena(pb)
    ps.crowd(pb, n)
    pb.tick(30)
    return pb, ps


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["boss", "claw", "maxwill", "crowd", "court"])
    ap.add_argument("arg", type=int)
    ap.add_argument("--frames", type=int, default=300)
    ap.add_argument("--top", type=int, default=40)
    ap.add_argument("--lines", default="",
                    help="comma list: per-C-line cycle cost of these functions")
    ap.add_argument("--children", default="room_tick,room_draw,entity_update_all,entity_draw_all")
    a = ap.parse_args(argv)

    if a.kind == "claw":
        pb, ps, step = scenario_claw(a.arg)
    elif a.kind == "court":
        pb, ps, step = scenario_court(a.arg)
    elif a.kind == "crowd":
        pb, ps = scenario_crowd(a.arg)
        step = ps.keep_alive
    elif a.kind == "maxwill":
        pb, ps = scenario_maxwill(a.arg)
        step = ps.keep_alive
    else:
        pb, ps = scenario_boss(a.arg)
        step = ps.keep_alive
    if a.lines:
        return line_mode(pb, ps, a, step)
    prof = Profiler(pb)
    prof.install(code_symbols())
    l0 = ps.loops(pb)
    prof.active = True
    for _ in range(a.frames):
        step(pb)
        prof.tick()
    prof.active = False
    loops = (ps.loops(pb) - l0) & 0xFFFF
    pb.stop(save=False)

    total = a.frames * CYCLES_PER_FRAME
    print(f"[profile] {a.kind} {a.arg}: {a.frames} frames, "
          f"{loops} loops = {60.0 * loops / a.frames:.1f} fps "
          f"(return sites {len(prof.ret_hooks)}, unreturned frames dropped "
          f"{prof.dropped})")
    print(f"{'function':40s} {'incl%':>7s} {'excl%':>7s} {'calls/loop':>10s}")
    for name, v in prof.incl.most_common(a.top):
        print(f"{name:40s} {100 * v / total:7.2f} {100 * prof.excl[name] / total:7.2f} "
              f"{prof.calls[name] / max(1, loops):10.2f}")
    print("\n-- top exclusive --")
    for name, v in prof.excl.most_common(a.top):
        print(f"{name:40s} {100 * v / total:7.2f}  calls/loop {prof.calls[name] / max(1, loops):.2f}")
    for parent in a.children.split(","):
        kids = [(c, v) for (p, c), v in prof.edges.items() if p == parent]
        kids.sort(key=lambda kv: -kv[1])
        print(f"\n-- children of {parent} (incl% of all frames) --")
        for c, v in kids[:20]:
            print(f"  {c:38s} {100 * v / total:7.2f}")


def scenario_court(class_id):
    """#1194: the stage-9 court, room 194, with its 18 hostiles; the hero
    held on its arrival spot (court_frame_time.py's fixture), turning and
    firing by frame. Returns a per-frame step for the loop."""
    import types
    from pathlib import Path as _P
    import court_frame_time as cft
    from quintra_pass_input import default_keys
    pb, addrs = cft.enter_court(_P(NOI).with_suffix(".gbc").resolve(), class_id)
    mem, pl, lfc = pb.memory, addrs["_player"], addrs["_loop_frame_counter"]
    home = bytes(mem[pl + 9:pl + 13])
    names = {0x01: "right", 0x02: "left", 0x04: "up", 0x08: "down", 0x10: "a"}
    state = {"f": 0, "held": 0}

    def step(pb):
        f = state["f"]
        state["f"] = f + 1
        cft.hold_hero(mem, pl, home)
        keys = default_keys(f)
        for bit, name in names.items():
            if keys & bit and not state["held"] & bit:
                pb.button_press(name)
            elif state["held"] & bit and not keys & bit:
                pb.button_release(name)
        state["held"] = keys

    ps = types.SimpleNamespace(loops=lambda pb: mem[lfc] | mem[lfc + 1] << 8)
    for _ in range(60):
        step(pb)
        pb.tick()
    return pb, ps, step


def line_mode(pb, ps, a, step):
    hits = collections.Counter()
    insns = {}
    for func in a.lines.split(","):
        for bank, addr, cyc, split in function_lines(func):
            key = (bank, addr)
            insns[key] = {f"{func}: {c}": v for c, v in split.items()}
            try:
                pb.hook_register(bank, addr, hits.update, (key,))
            except ValueError:
                pass
    l0 = ps.loops(pb)
    for _ in range(a.frames):
        step(pb)
        pb.tick()
    loops = (ps.loops(pb) - l0) & 0xFFFF
    pb.stop(save=False)
    # Listing cycles are T-states; in CGB double speed a frame is 140448.
    per_line = collections.Counter()
    for key, n in hits.items():
        for cline, cyc in insns[key].items():
            per_line[cline] += n * cyc
    total = a.frames * CYCLES_PER_FRAME
    print(f"[lines] {a.frames} frames, {loops} loops = {60.0 * loops / a.frames:.1f} fps")
    print(f"[lines] {a.lines}: {100 * sum(per_line.values()) / total:.2f}% of all frames")
    for cline, c in per_line.most_common(a.top):
        print(f"{100 * c / total:6.2f}%  {cline}")


if __name__ == "__main__":
    main(sys.argv[1:])
