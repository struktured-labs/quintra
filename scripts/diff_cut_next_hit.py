"""Usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts prlimit --as=12000000000 uv run --with pyboy python scripts/diff_cut_next_hit.py --fuzz 6 --frames 1500

Differential check for #763: cut_next_hit (asm) vs the old C
combat_next_cut_candidate (SHOT_MISSES, exact signed 16-bit), on every call
in the live Claw fixture. --fuzz N: on N of 10 calls, randomize the shot box,
body positions/hitboxes/flags and the giant/Hexa slots at entry, restore on
return."""
import random, re, sys
sys.path.insert(0, "scripts")
import profile_calls as pc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
noi = (ROOT / "rom/working/quintra.noi").read_text()
def sym(n):
    return int(re.search(rf"DEF {n} 0x([0-9A-Fa-f]+)", noi).group(1), 16)

lst = next(ROOT.glob("obj/**/combat_filter.lst")).read_text().splitlines()
def lst_off(label):
    for ln in lst:
        m = re.match(rf"\s+([0-9A-F]{{8}})\s+\d+\s+{re.escape(label)}:", ln)
        if m: return int(m.group(1), 16)
    raise SystemExit(f"no {label}")
anchor = sym("_combat_next_cut_candidate")
bank, base = anchor >> 16, (anchor & 0xFFFF) - lst_off("_combat_next_cut_candidate")
ENTRY = base + lst_off("_cut_next_hit")

ENT = sym("_entities")
SX, SY, SR, SB = (sym(n) for n in ("_shot_sx", "_shot_sy", "_shot_right", "_shot_bottom"))
LBI, HXA, HXC = sym("_large_boss_index"), sym("_hexa_boss_active"), sym("_hexa_core_entity")

fuzz = int(sys.argv[sys.argv.index("--fuzz") + 1]) if "--fuzz" in sys.argv else 0
frames = int(sys.argv[sys.argv.index("--frames") + 1]) if "--frames" in sys.argv else 600
rng = random.Random(763)
pb, ps, step = pc.scenario_claw(0)
m = pb.memory

def g16(a): return m[a] | (m[a + 1] << 8)
def s16(v): v &= 0xFFFF; return v - 0x10000 if v & 0x8000 else v
def p16(a, v): m[a] = v & 0xFF; m[a + 1] = (v >> 8) & 0xFF

def ref(j, skip):
    sx, sy, sr, sb = (s16(g16(a)) for a in (SX, SY, SR, SB))
    while j < 32:
        if j != skip:
            e = ENT + 28 * j
            t, fl = m[e], m[e + 1]
            live = (fl & 1) and ((t == 2 and fl & 4) or (t == 1 and not fl & 0x10))
            if live:
                if t == 2 and (j == m[LBI] or (m[HXA] and j == m[HXC])):
                    return j
                x, y, hb = s16(g16(e + 3)), s16(g16(e + 7)), m[e + 25]
                if sr > x and s16(x + (hb >> 4)) > sx and sb > y and s16(y + (hb & 15)) > sy:
                    return j
        j += 1
    return 0xFF

pending = []
t_entry = [0, 0]
spans = []          # stack of (expected, saved bytes)
stats = {"calls": 0, "hits": 0, "fuzzed": 0, "bad": 0}
ret_hooked = set()

def save(addrs):
    return [(a, m[a]) for a in addrs]

def snap():
    d = {"box": [s16(g16(a)) for a in (SX, SY, SR, SB)], "lbi": m[LBI], "hx": (m[HXA], m[HXC]),
         "svbk": m[0xFF70]}
    for k in range(32):
        e = ENT + 28 * k
        d[k] = (m[e], m[e + 1], s16(g16(e + 3)), s16(g16(e + 7)), m[e + 25])
    return d

def on_entry(_):
    rf = pb.register_file
    j, skip = rf.A, rf.E
    sp = rf.SP
    ret = m[sp] | (m[sp + 1] << 8)
    if ret not in ret_hooked:
        pb.hook_register(0 if ret < 0x4000 else bank, ret, on_ret, None)
        ret_hooked.add(ret)
    isr["hit"] = 0
    if pending:
        stats["stale"] = stats.get("stale", 0) + 1
        pending.clear()
    saved = []
    if fuzz and rng.randrange(10) < fuzz:
        stats["fuzzed"] += 1
        touched = [SX, SX+1, SY, SY+1, SR, SR+1, SB, SB+1, LBI, HXA, HXC]
        for k in range(32):
            e = ENT + 28 * k
            touched += [e, e + 1, e + 3, e + 4, e + 7, e + 8, e + 25]
        saved = save(touched)
        span = rng.choice([40, 300, 0x8000])
        sx = rng.randint(-span, span); sy = rng.randint(-span, span)
        p16(SX, sx); p16(SY, sy)
        p16(SR, sx + rng.randint(-2, 30)); p16(SB, sy + rng.randint(-2, 30))
        for k in range(32):
            e = ENT + 28 * k
            if rng.random() < 0.5:
                p16(e + 3, sx + rng.randint(-40, 40) if span != 0x8000 else rng.randint(-0x8000, 0x7FFF))
                p16(e + 7, sy + rng.randint(-40, 40) if span != 0x8000 else rng.randint(-0x8000, 0x7FFF))
                m[e + 25] = rng.randrange(256)
            if rng.random() < 0.2:
                m[e] = rng.choice([0, 1, 2, 3, 4]); m[e + 1] = rng.randrange(256)
        m[LBI] = rng.choice([255, rng.randrange(32)])
        m[HXA] = rng.choice([0, 0, 1]); m[HXC] = rng.randrange(32)
    pending.append((ref(j, skip), j, skip, saved, snap()))
    t_entry[0] = pb._cycles(); t_entry[1] = ret

def on_ret(_):
    if not pending: return
    exp, j, skip, saved, before = pending.pop()
    got = pb.register_file.A
    stats["calls"] += 1
    spans.append(pb._cycles() - t_entry[0])
    if isr["hit"]:
        stats["isr_during"] = stats.get("isr_during", 0) + 1
        if got != exp: stats["bad_isr"] = stats.get("bad_isr", 0) + 1
    if got != exp and ref(j, skip) == got:
        stats["late_eq"] = stats.get("late_eq", 0) + 1
    stats["hits"] += got != 0xFF
    if got != exp:
        stats["bad"] += 1
        if stats["bad"] <= 10:
            print(f"MISMATCH j={j} skip={skip} asm={got} ref={exp} span={spans[-1]} ret=0x{t_entry[1]:04X} pc=0x{pb.register_file.PC:04X}", flush=True)
            after = snap()
            print("  entry box", before["box"], "lbi", before["lbi"], "hx", before["hx"], "svbk", before["svbk"])
            print("  ret   box", after["box"], "lbi", after["lbi"], "hx", after["hx"], "svbk", after["svbk"])
            if got < 32: print("  slot", got, "entry", before[got], "ret", after[got])
            print("  changed slots", [k for k in range(32) if before[k] != after[k]])
    for a, v in reversed(saved):
        m[a] = v

isr = {"hit": 0}
def on_isr(v):
    if pending: isr["hit"] = v
for vec in (0x40, 0x48, 0x50, 0x58, 0x60):
    try: pb.hook_register(0, vec, on_isr, vec)
    except Exception as ex: print("no hook", hex(vec), ex)
pb.hook_register(bank, ENTRY, on_entry, None)
for _ in range(frames):
    if not pending: step(pb)
    pb.tick()
pb.stop(save=False)
print("[cut-diff]", stats)
spans.sort(); print("ret sites", sorted(hex(r) for r in ret_hooked), "span min/med/max", spans[0], spans[len(spans)//2], spans[-1])
sys.exit(1 if stats["bad"] or stats["calls"] < 100 else 0)
