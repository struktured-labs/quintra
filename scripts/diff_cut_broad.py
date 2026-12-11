"""Usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts prlimit --as=12000000000 uv run --with pyboy python scripts/diff_cut_broad.py [--frames N] [--jitter] [--class C]

Exactness check for #763's broad phase. A cutting shot in list mode is the
old full walk from its first candidate on (combat_scan_listed drops the list
there), so it is exact iff the first slot it acts on (combat_scan_one), or none, is
the first slot the full walk accepts when the shot starts. This hooks
combat_scan_listed's entry, computes that slot with a Python model of
cut_next_hit (the model diff_cut_next_hit.py checks against the asm), and
compares it with the shot's first combat_scan_one. --jitter moves the ring of foes a
few pixels every frame so slots cross the union box's edges."""
import random, re, sys
sys.path.insert(0, "scripts")
import profile_calls as pc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
noi = (ROOT / "rom/working/quintra.noi").read_text()
def sym(n):
    return int(re.search(rf"DEF {n} 0x([0-9A-Fa-f]+)", noi).group(1), 16)

def addr_in(lst_name, anchor_sym, label):
    lst = next(ROOT.glob(f"obj/**/{lst_name}")).read_text().splitlines()
    def off(lab):
        for ln in lst:
            m = re.match(rf"\s+([0-9A-F]{{8}})\s+\d+\s+{re.escape(lab)}:", ln)
            if m: return int(m.group(1), 16)
        raise SystemExit(f"no {lab} in {lst_name}")
    a = sym(anchor_sym)
    return a >> 16, (a & 0xFFFF) - off(anchor_sym) + off(label)

CUT_BANK, CUT = addr_in("combat_filter.lst", "_combat_next_cut_candidate", "_cut_next_hit")
SL_BANK, SL = addr_in("combat.lst", "_combat_resolve", "_combat_scan_listed")
ENT = sym("_entities")
SX, SY, SR, SB = (sym(n) for n in ("_shot_sx", "_shot_sy", "_shot_right", "_shot_bottom"))
LBI, HXA, HXC = sym("_large_boss_index"), sym("_hexa_boss_active"), sym("_hexa_core_entity")

args = sys.argv
frames = int(args[args.index("--frames") + 1]) if "--frames" in args else 900
cls = int(args[args.index("--class") + 1]) if "--class" in args else 0
jitter = "--jitter" in args
fuzz = "--fuzz" in args
rng = random.Random(763)
pb, ps, step = pc.scenario_claw(cls)
m = pb.memory
def g16(a): return m[a] | (m[a + 1] << 8)
def s16(v): v &= 0xFFFF; return v - 0x10000 if v & 0x8000 else v
def p16(a, v): m[a] = v & 0xFF; m[a + 1] = (v >> 8) & 0xFF

def ref_first():
    sx, sy, sr, sb = (s16(g16(a)) for a in (SX, SY, SR, SB))
    for j in range(32):
        e = ENT + 28 * j
        t, fl = m[e], m[e + 1]
        if not ((fl & 1) and ((t == 2 and fl & 4) or (t == 1 and not fl & 0x10))):
            continue
        if t == 2 and (j == m[LBI] or (m[HXA] and j == m[HXC])):
            return j
        x, y, hb = s16(g16(e + 3)), s16(g16(e + 7)), m[e + 25]
        if sr > x and s16(x + (hb >> 4)) > sx and sb > y and s16(y + (hb & 15)) > sy:
            return j
    return 0xFF

SO_BANK, SO = addr_in("combat.lst", "_combat_resolve", "_combat_scan_one")
RP = addr_in("combat.lst", "_combat_resolve", "_combat_resolve_player_shot")
RO = addr_in("combat.lst", "_combat_resolve", "_combat_resolve_ordinary")

st = {"shots": 0, "with_hit": 0, "bad": 0, "walks": 0, "broad_walks": 0}
pend = []          # [expected first slot] for the listed shot in progress

def settle(_=None):
    if pend:
        exp = pend.pop()
        if exp != 0xFF:
            st["bad"] += 1
            if st["bad"] <= 10:
                e = ENT + 28 * exp
                print(f"MISS: full walk accepts {exp}, the shot acted on none; slot t={m[e]} fl={m[e+1]:#x} lbi={m[LBI]} hx={m[HXA]},{m[HXC]}", flush=True)

seen = {}
def on_listed(_):
    st["shots"] += 1
    pend.append(ref_first())
    sp = pb.register_file.SP
    n = m[sp + 6]; lp = g16(sp + 4)
    if n != 0xFF:
        st["list_mode"] = st.get("list_mode", 0) + 1
        for k in range(min(n, 8)):
            e = ENT + 28 * m[lp + k]
            key = "listed_shot" if m[e] == 1 else ("listed_offscreen" if not m[e + 1] & 4 else "listed_body")
            st[key] = st.get(key, 0) + 1
    else:
        st["list_off"] = st.get("list_off", 0) + 1
    seen["snap"] = ([s16(g16(a)) for a in (SX, SY, SR, SB)], pb.register_file.A,
                    "n", n, "list", [m[lp + k] for k in range(min(n, 8))] if n != 0xFF else "off",
                    "boss", (m[LBI], m[HXA], m[HXC]), "broad-boss", seen.get("lbi"))

# combat_scan_one(shot DE, i A, ej, j, giant_hits): ej at SP+2, j at SP+4.
def on_scan_one(_):
    if not pend: return
    sp = pb.register_file.SP
    j, ej = m[sp + 4], g16(sp + 2)
    if ej != ENT + 28 * j:
        raise SystemExit(f"combat_scan_one args moved: j={j} ej={ej:#x}")
    exp = pend.pop()
    st["with_hit"] += 1
    if j != exp:
        st["bad"] += 1
        if st["bad"] <= 10:
            rf = pb.register_file
            def d(k):
                if k > 31: return "-"
                e = ENT + 28 * k
                return f"t={m[e]} fl={m[e+1]:#x} x={s16(g16(e+3))} y={s16(g16(e+7))} hb={m[e+25]:#x}"
            print(f"MISMATCH: first slot acted on {j}, full walk accepts {exp}; now ref={ref_first()} shot i={rf.A} box={[s16(g16(a)) for a in (SX, SY, SR, SB)]}"
                  f"\n   acted {d(j)}\n   ref {d(exp)}\n   listed-entry snapshot {seen.get('snap')}", flush=True)

def on_cut(_):
    if pb.register_file.E == 0xFF: st["broad_walks"] += 1
    else: st["walks"] += 1

pb.hook_register(RP[0], RP[1], settle, None)
pb.hook_register(RO[0], RO[1], settle, None)
pb.hook_register(SL_BANK, SL, on_listed, None)
pb.hook_register(SO_BANK, SO, on_scan_one, None)
pb.hook_register(CUT_BANK, CUT, on_cut, None)
# Jitter moves the foes at combat_cut_broad's entry: the game never moves a
# body between the broad pass and the shots' walks, so a tick boundary
# (which can fall mid-pass) is the wrong place.
ring = [k for k in range(32) if m[ENT + 28 * k] == 2]
home = {k: (s16(g16(ENT + 28 * k + 3)), s16(g16(ENT + 28 * k + 7))) for k in ring}
def on_broad(_):
    for k in ring:
        if m[ENT + 28 * k] == 2:
            hx, hy = home[k]
            p16(ENT + 28 * k + 3, hx + rng.randint(-14, 14))
            p16(ENT + 28 * k + 7, hy + rng.randint(-14, 14))
# --fuzz, also at the broad entry: hostile shots and cloned foes (on or off
# screen) near the blade, and a body standing in as the giant or the Hexa
# core. The fixture rewrites its own foes' flags at every tick, which can
# fall mid-pass, so the fuzz never touches those: it only adds bodies, and
# removes them again at combat_reset_shot_box (the end of combat_resolve).
import collections
hook_sites = collections.Counter()      # (hook, return address): once a pass
PX = sym("_player")
undo = []
added = []
def on_fuzz(_):
    px, py = s16(g16(PX + 3)), s16(g16(PX + 7))
    free = [k for k in range(32) if not m[ENT + 28 * k + 1] & 1]
    rng.shuffle(free)
    for k in free[:rng.randint(0, 4)]:
        e = ENT + 28 * k
        if rng.random() < 0.5:            # hostile shot
            for o in range(28): m[e + o] = 0
            m[e], m[e + 1], m[e + 14] = 1, 0x03, 1
        else:                             # clone of a foe, maybe off screen
            src = ENT + 28 * rng.choice(ring)
            for o in range(28): m[e + o] = m[src + o]
            m[e + 1] = 0x03 | rng.choice([0, 0x04])
        p16(e + 3, px + rng.randint(-36, 36)); p16(e + 7, py + rng.randint(-36, 36))
        m[e + 25] = rng.randrange(256)
        added.append(k)
    undo.extend([(LBI, m[LBI]), (HXA, m[HXA]), (HXC, m[HXC])])
    bodies = [k for k in range(32) if m[ENT + 28 * k] == 2 and m[ENT + 28 * k + 1] & 1]
    r = rng.random()
    if bodies and r < 0.15: m[LBI] = rng.choice(bodies)
    elif bodies and r < 0.25: m[HXA], m[HXC] = 1, rng.choice(bodies)
def on_reset(_):
    hook_sites[("reset", hex(g16(pb.register_file.SP)))] += 1
    while undo:
        a, v = undo.pop()
        m[a] = v
    while added:
        e = ENT + 28 * added.pop()
        if m[e] in (1, 2): m[e], m[e + 1] = 0, 0     # not a slot the game reused
def on_broad_all(_):
    rf = pb.register_file
    hook_sites[("broad", hex(g16(rf.SP)))] += 1
    settle()                            # the last shot of the previous pass
    if jitter: on_broad(_)
    if fuzz: on_fuzz(_)
    seen["lbi"] = (m[LBI], m[HXA], m[HXC])
b = sym("_combat_cut_broad")
pb.hook_register(b >> 16, b & 0xFFFF, on_broad_all, None)
if fuzz:
    rs = sym("_combat_reset_shot_box")
    pb.hook_register(rs >> 16, rs & 0xFFFF, on_reset, None)
for f in range(frames):
    step(pb)
    pb.tick()
pb.stop(save=False)
settle()
print("hook sites", dict(hook_sites))
print("[cut-broad]", st)
sys.exit(1 if st["bad"] or st["shots"] < 100 or st["broad_walks"] < 50 or st["with_hit"] < 50 else 0)
