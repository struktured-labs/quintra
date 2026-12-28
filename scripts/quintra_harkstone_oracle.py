"""Harkstone's oracle (#1468; spec §10's unavoidable-hit audit and route runs).

The oracle searches with the emulator itself. Every DECIDE frames it saves
the state and plays candidate input plans (stand, 8 walks, 8 dodge-dashes,
the A button tapped throughout so the stone hears and answers) for HORIZON
frames, keeping a plan under which the hero loses no HP. It sees everything
RAM holds, so a hit it cannot avoid by any plan it tried is a candidate
unavoidable hit, logged with its source; a hit after a plan it judged safe
would be a sim/real divergence and is logged too.

Each act (I..IV) is held by keeping the stone's HP inside that act's band
(thresholds at 3/4, 1/2, 1/4 of max) for LANDINGS landings.

Route runs (--route rhythm|hush|refraction) fight a whole campaign Normal
Harkstone to the kill on one way to win (§8), with the same search dodging.

usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts uv run --with pyboy \
       python scripts/quintra_harkstone_oracle.py --acts 0 1 2 3 --landings 20 --out X.json
"""
import argparse, io, json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_boss_identity import EN, PL, addr, enter_boss

DIRS = {"N": ("up",), "S": ("down",), "W": ("left",), "E": ("right",),
        "NE": ("up", "right"), "NW": ("up", "left"),
        "SE": ("down", "right"), "SW": ("down", "left")}
BUTTONS = ("up", "down", "left", "right", "a", "b")
# Must outlast the longest commitment. At 40 a plan was judged safe 40 frames
# before a crush that every plan could still leave at 44 and none could at 40:
# a false "unavoidable" hit on main 0f50586be (act IV, frame 1195), moved in by
# a timing shift in shared boss code.
HORIZON = 60
DECIDE = 4
SPLIT = 12


def plan_walk(d):
    def f(i):
        return set(DIRS[d]) | ({"a"} if i % 2 == 0 else set())
    f.name = "walk" + d
    return f


def plan_dash(d):
    # A double tap (room.c: within ~12 frames) lunges with i-frames.
    def f(i):
        on = i < 2 or i >= 4
        return (set(DIRS[d]) if on else set()) | ({"a"} if i % 2 == 0 and i >= 8 else set())
    f.name = "dash" + d
    return f


def plan_stand(i):
    return {"a"} if i % 2 == 0 else set()
plan_stand.name = "stand"

PLANS = [plan_stand] + [plan_walk(d) for d in DIRS] + [plan_dash(d) for d in DIRS]

WELLS = [(2, 5), (11, 3), (21, 8)]       # harkstone.c well_tx/ty (body top-left)


BAIT = [False]
# The audit judges Harkstone's attacks, not the hero's kit: it holds the Will
# level at 0 so no plan casts a MAX. Wolfkin's d-pad + A at full Will is the
# Sword Dive, which flies him 104 px out and back with no steering (~130
# frames in this lagging fight). A 40-frame look launched one that landed in
# the next well's footprint, and every plan after it was crushed: a false
# "unavoidable" hit that a 1-frame timing shift moved in or out (#1607).
# Route runs (run_route) keep the MAX: they time the whole kit.
NO_MAX = [True]
WILL_LEVEL = 48                          # player_state_t offset (player.h)
ROUTE = [None]                           # rhythm | hush | refraction
NO_PYLONS = [False]                      # pure Rhythm/Hush: pylons held down
PYLONS = [(8, 12), (13, 11), (18, 5)]    # harkstone.c pylon_tx/ty (2x2)
ANCHORS = [(24, 48), (96, 32), (176, 72)]  # harkstone.c anchor_x/y (the core)


def hero_xy(m):
    return m[PL + 9] | m[PL + 10] << 8, m[PL + 11] | m[PL + 12] << 8


def steer(m, gx, gy, slack=3):
    px, py = hero_xy(m)
    want = set()
    if px < gx - slack: want.add("right")
    elif px > gx + slack: want.add("left")
    if py < gy - slack: want.add("down")
    elif py > gy + slack: want.add("up")
    return want


def refraction_goal(o, i):
    """Act II on (§8 Refraction). The Lance's lane runs from the core's
    centre along one axis toward the hero (lance_arm), and a tuned pylon
    refracts it if it lies within LANCE_HALF + 8 of that axis, before the
    hero. So: pick a pylon aligned with the live well, tune it with one shot
    (a second would shatter it), then wait 24 px beyond it on that axis,
    holding fire."""
    m = o.m
    w = m[o.WELL]
    if m[o.ACT] < 1 or w >= 3:
        return None
    cx, cy = ANCHORS[w][0] + 12, ANCHORS[w][1] + 12
    best = None
    for k in range(3):
        st = m[o.PYLON + k]
        if st not in (1, 2):
            continue
        px, py = PYLONS[k][0] * 8 + 8, PYLONS[k][1] * 8 + 8
        dx, dy = px - cx, py - cy
        if abs(dx) < 21 and abs(dy) > 24:
            hx, hy = px, py + (24 if dy > 0 else -24)         # vertical lane
            face = "up" if dy > 0 else "down"
        elif abs(dy) < 21 and abs(dx) > 24:
            hx, hy = px + (24 if dx > 0 else -24), py         # horizontal lane
            face = "left" if dx > 0 else "right"
        else:
            continue
        rank = (st != 2, abs(dx) + abs(dy))
        if best is None or rank < best[0]:
            best = (rank, k, st, hx, hy, face)
    if best is None:
        return None
    _, k, st, hx, hy, face = best
    want = steer(m, hx - 8, hy - 12, 2)        # lane_of reads (x+8, y+12)
    if not want and st == 1:
        want = {face} | ({"a"} if i % 8 == 0 else set())   # tune it
    return want


DOOM = addr("_reach_queue") + 614      # boss_doom.c SCRATCH_DOOM: state, T, LEN, N, rects


def doom_goal(m):
    """Prism Cataclysm's omen (#1578): walk into the nearest safe rectangle
    (the empty wells) and wait there; a player reads the calm floor."""
    if m[DOOM] != 1 or not m[DOOM + 3]:
        return None
    px, py = hero_xy(m)
    fx, fy = px + 8, py + 12
    best = None
    for k in range(min(3, m[DOOM + 3])):
        tx, ty, w, h = (m[DOOM + 4 + k * 4 + j] for j in range(4))
        cx, cy = tx * 8 + w * 4, ty * 8 + h * 4
        dist = abs(cx - fx) + abs(cy - fy)
        if best is None or dist < best[0]:
            best = (dist, cx, cy)
    _, cx, cy = best
    return steer(m, cx - 8, cy - 12, 2)


def make_goal(o):
    """Engage like a player: stand just below the live stone, firing up."""
    m = o.m
    seen = [0, 0]                 # this plan's well, and frames since it landed
    def f(i):
        if i == 0:
            seen[:] = m[o.WELL], o.landed
        elif m[o.WELL] != seen[0]:
            seen[:] = m[o.WELL], 0
        else:
            seen[1] += 1
        if ROUTE[0] == "refraction":
            r = refraction_goal(o, i)
            if r is not None:
                return r
        d = doom_goal(m)
        if d is not None:
            return d
        w = m[o.WELL]
        if w >= 3:
            return {"a"} if i % 2 == 0 else set()
        tx, ty = WELLS[w]
        gx, gy = tx * 8 + 16, (ty + 6) * 8 + 2
        if BAIT[0]:
            # Crush bait: wait inside the next well's footprint (the cycle's
            # destination unless the stone answers a full meter).
            # Ripple bait (2): beside that footprint, on an arm of the cross,
            # and there until the Ripple of a landing has run its 32 ticks.
            stay = BAIT[0] == 2 and seen[1] < 45
            tx, ty = WELLS[w if stay else (w + 1) % 3]
            gx, gy = tx * 8 + 16, ty * 8 + 16
            if BAIT[0] == 2:
                gx += 40 if gx < 104 else -40
        px, py = m[PL + 9] | m[PL + 10] << 8, m[PL + 11] | m[PL + 12] << 8
        want = set()
        if px < gx - 3: want.add("right")
        elif px > gx + 3: want.add("left")
        if py < gy - 3: want.add("down")
        elif py > gy + 3: want.add("up")
        if not want and i % 2 == 0:
            want = {"a", "up"}                 # face the stone and fire
        elif i % 2 == 0:
            want.add("a")
        return want
    f.name = "goal"
    return f


class Oracle:
    def __init__(self, pb, boss):
        self.pb, self.m, self.boss = pb, pb.memory, boss
        self.SRC = addr("_hk_hurt_src")
        self.WELL = addr("_hk_well")
        self.ACT = addr("_boss_act")
        self.held = set()
        self.sims = 0
        self.W = addr("_hk_window")
        self.PYLON = addr("_hk_pylon")
        self.goal = make_goal(self)
        self.landed = 99          # live frames since the last landing
        self.avoided, self.threat, self.last_src = {}, None, None

    def press(self, want):
        if ROUTE[0] == "hush" and not self.m[self.W]:
            want = set(want) - {"a"}
        for b in BUTTONS:
            if b in want and b not in self.held:
                self.pb.button_press(b)
            elif b not in want and b in self.held:
                self.pb.button_release(b)
        self.held = set(want)

    def reset_buttons(self):
        for b in BUTTONS:
            self.pb.button_release(b)
        self.held = set()

    def no_max(self):
        if NO_MAX[0]:
            self.m[PL + WILL_LEVEL] = 0

    def pylons_down(self):
        if NO_PYLONS[0]:
            for k in range(3):
                self.m[self.PYLON + k] = 0       # PYLON_DOWN: nothing to refract

    def hp(self):
        return self.m[PL + 2]

    def simulate(self, seq_fn, frames, snap):
        """Play seq_fn from snap: the first frame the hero loses HP, else None."""
        snap.seek(0)
        self.pb.load_state(snap)
        self.reset_buttons()
        hp0 = self.hp()
        for i in range(frames):
            self.m[self.SRC] = 0
            self.press(seq_fn(i))
            self.pylons_down()
            self.no_max()
            self.pb.tick(1, False, False)
            self.sims += 1
            if self.hp() < hp0:
                self.last_src = hit_source(self)
                return i
        return None

    def decide(self, current, offset):
        snap = io.BytesIO()
        self.pb.save_state(snap)
        tried = []
        first = self.simulate(self.goal, HORIZON, snap)
        if first is None:
            snap.seek(0); self.pb.load_state(snap); self.reset_buttons()
            self.threat = None
            return self.goal, 0, True
        tried.append((first, self.goal, 0))
        # A new threat (not the one already being dodged): tally its source.
        if self.threat != self.last_src:
            self.avoided[self.last_src] = self.avoided.get(self.last_src, 0) + 1
        self.threat = self.last_src
        if current is not None and current is not self.goal:
            first = self.simulate(lambda i: current(i + offset), HORIZON, snap)
            if first is None:
                snap.seek(0); self.pb.load_state(snap); self.reset_buttons()
                return current, offset, True
            tried.append((first, current, offset))
        plans = [p for p in PLANS if not (ROUTE[0] == "hush" and p.name.startswith("dash"))]
        for p in plans:
            first = self.simulate(p, HORIZON, snap)
            if first is None:
                snap.seek(0); self.pb.load_state(snap); self.reset_buttons()
                return p, 0, True
            tried.append((first, p, 0))
        # Two-part plans: one for SPLIT frames, then another.
        for p in plans:
            for q in plans:
                seq = (lambda p, q: lambda i: p(i) if i < SPLIT else q(i - SPLIT))(p, q)
                first = self.simulate(seq, HORIZON, snap)
                if first is None:
                    seq.name = p.name + ">" + q.name
                    snap.seek(0); self.pb.load_state(snap); self.reset_buttons()
                    return seq, 0, True
        best = max(tried, key=lambda t: t[0])
        snap.seek(0); self.pb.load_state(snap); self.reset_buttons()
        return best[1], best[2], False


def hit_source(o):
    m = o.m
    src = {1: "crush", 2: "ripple", 3: "lance"}.get(m[o.SRC])
    if src:
        return src
    px, py = m[PL + 9] | m[PL + 10] << 8, m[PL + 11] | m[PL + 12] << 8
    best = None
    for i in range(32):
        e = EN + i * 28
        if m[e] == 1 and m[e + 1] & 1 and not m[e + 1] & 0x10:
            ex, ey = m[e + 3] | m[e + 4] << 8, m[e + 7] | m[e + 8] << 8
            d = abs(ex - px - 4) + abs(ey - py - 4)
            if best is None or d < best[0]:
                best = (d, m[e + 12], m[e + 26])
    return f"shot{best[1]}" if best and best[0] < 24 else "other"


def run_act(o, act, landings, log, blind=False):
    m, boss = o.m, o.boss
    mx = m[boss + 23]
    hi = mx if act == 0 else mx * (4 - act) // 4
    lo = mx * (3 - act) // 4
    m[boss + 14] = hi - 1 if act else hi
    seen = landings_done = frames = 0
    hits = []
    plan, off, safe = None, 0, True
    last_well = m[o.WELL]
    t0 = time.time()
    while landings_done < landings and frames < landings * 400:
        if blind:
            plan, safe = o.goal, False
        elif frames % DECIDE == 0:
            plan, off, safe = o.decide(plan, off)
        hp0 = o.hp()
        m[o.SRC] = 0
        o.press(plan(off))
        o.no_max()
        o.pb.tick(1, False, False)
        off += 1
        frames += 1
        if o.hp() < hp0:
            hits.append(dict(frame=frames, act=m[o.ACT], src=hit_source(o), plan=plan.name,
                             judged_safe=safe, hp_lost=hp0 - o.hp()))
            m[PL + 2] = m[PL + 1]               # refill, keep counting
        if m[boss + 14] < lo + 3:               # stay inside this act
            m[boss + 14] = (lo + hi) // 2
        if m[o.WELL] != last_well:
            last_well = m[o.WELL]
            landings_done += 1
            o.landed = 0
        else:
            o.landed += 1
    avoided, o.avoided = o.avoided, {}
    log.append(dict(act=act, boss_act=m[o.ACT], landings=landings_done, frames=frames,
                    hits=hits, threats_avoided=avoided, wall_s=round(time.time() - t0), sims=o.sims))
    print(f"[oracle] act {act} (boss_act {m[o.ACT]}): {landings_done} landings, "
          f"{frames} frames, {len(hits)} hits "
          f"{[(h['src'], h['judged_safe']) for h in hits]} avoided {log[-1]['threats_avoided']}", flush=True)


def run_route(o, cap, log):
    """A whole campaign fight to the kill on one route; hits are refilled
    (and counted), so the run measures whether the route finishes."""
    m, boss = o.m, o.boss
    NO_MAX[0] = False
    DEAD = addr("_hk_dead")
    frames, hits, chunks = 0, [], 0
    plan, off, safe = None, 0, True
    hp_prev = m[boss + 14]
    acts = set()
    t0 = time.time()
    while frames < cap and not m[DEAD]:
        if frames % DECIDE == 0:
            plan, off, safe = o.decide(plan, off)
        hp0 = o.hp()
        m[o.SRC] = 0
        o.press(plan(off))
        o.pylons_down()
        o.pb.tick(1, False, False)
        off += 1
        frames += 1
        acts.add(m[o.ACT])
        if o.hp() < hp0:
            hits.append(dict(frame=frames, act=m[o.ACT], src=hit_source(o), judged_safe=safe))
            m[PL + 2] = m[PL + 1]
        hp = m[boss + 14]
        if hp_prev - hp >= 8 and not m[o.W]:
            chunks += 1                          # a refracted Lance's chunk
        hp_prev = hp
    log.append(dict(route=ROUTE[0], no_pylons=NO_PYLONS[0], killed=bool(m[DEAD]), frames=frames,
                    minutes=round(frames / 3600, 2), acts_seen=sorted(acts),
                    refractions=chunks, hits=hits, hp_left=m[boss + 14], wall_s=round(time.time() - t0)))
    print(f"[route] {ROUTE[0]}: killed={bool(m[DEAD])} in {frames} frames ({frames / 3600:.1f} min), "
          f"acts {sorted(acts)}, refractions {chunks}, hits {[(h['src'], h['judged_safe']) for h in hits]}, "
          f"hp_left {m[boss + 14]}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--acts", type=int, nargs="+", default=[0, 1, 2, 3])
    ap.add_argument("--landings", type=int, default=20)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--blind", action="store_true", help="control: the goal plan, no search")
    ap.add_argument("--bait", action="store_true", help="goal: wait in the next well's footprint")
    ap.add_argument("--route", choices=("rhythm", "hush", "refraction"))
    ap.add_argument("--cap", type=int, default=54000)
    ap.add_argument("--no-pylons", action="store_true", help="pure route: pylons held down")
    a = ap.parse_args()
    BAIT[0] = a.bait
    pb, boss = enter_boss(0, keep_open=True)
    o = Oracle(pb, boss)
    log = []
    if a.route:
        ROUTE[0] = a.route
        NO_PYLONS[0] = a.no_pylons
        run_route(o, a.cap, log)
        a.out.write_text(json.dumps(log, indent=1))
        pb.stop(save=False)
        return
    for act in a.acts:
        run_act(o, act, a.landings, log, a.blind)
        a.out.write_text(json.dumps(log, indent=1))
    pb.stop(save=False)


if __name__ == "__main__":
    main()
