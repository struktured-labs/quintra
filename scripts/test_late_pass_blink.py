#!/usr/bin/env python3
"""A floor warning's blink may land a little late; the warning may not.

A loop pass that overruns its frame no longer waits for the next VBlank only
to blink a floor warning (loop_overrun_vblank_flush, palette_bg_commit.c). The
same warnings are run twice from one save state, once as they come and once
with every pass made late, for a floor patch (boss_floor_add) and for the
Frost Wyrm's Doom Strike, on Normal and Easy:

  * the warning lasts the same number of passes and hurts on the same one;
  * a throb step reaches palette RAM at most two late passes after it was
    asked for (and some are put off: without the rule none is);
  * the first colour of a warning, each step of an omen, the strike's flash
    and the way back are never put off, not by one pass;
  * every colour is written in VBlank, and none is lost on a CGB.

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy --with pillow python scripts/test_late_pass_blink.py
"""
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cgb_palette_model import BG, PaletteModel  # noqa: E402
from test_boss_doom import BOSS_ACT, DOOM, hero_at_tile, settle, start_doom  # noqa: E402
from test_boss_identity import EN, PL, ROM, addr, enter_boss  # noqa: E402
from test_enemy_shot_shapes import Caller  # noqa: E402

LATE_MAX = 2
SLOTS = {0: "floor", 2: "safe cells", 4: "crack"}
SHADOW, PENDING = addr("_palette_bg_shadow"), addr("_palette_bg_pending_commit")
EPOCH, PASS_VBL = addr("_g_vbl_epoch"), addr("_loop_pass_vbl")
KIND, PAINTED = addr("_bf_kind"), addr("_bf_painted")
ADD = addr("_boss_floor_add")
HP, IFRAMES, SHIELD = PL + 2, PL + 15, PL + 20
VOID, WARN = 3, 1
OMEN = 1


class Watch:
    """Counts loop passes and, per slot, the passes a colour is owed."""

    def __init__(self, pb):
        self.pb, self.m = pb, pb.memory
        self.model = PaletteModel(pb, ROM.with_suffix(".noi").read_text())
        self.lines = []
        for name, hook in (("_audio_tick", self._end), ("_palette_bg_commit_vblank", self._commit)):
            at = addr(name)
            pb.hook_register(at >> 16, at & 0xFFFF, hook, None)
        self.start(False)

    def start(self, late):
        """Every slot starts settled: palette RAM shows what was asked."""
        self.late, self.passes, self.worst, self.now_late = late, 0, 0, []
        self.owed = dict.fromkeys(SLOTS, 0)
        self.events, self.state, self.marks = [], None, {}
        self.probe, self.prompt = lambda: None, lambda state: True
        self.model.ram[BG] = [self.m[SHADOW + i] for i in range(64)]
        self.lines.clear()

    def _commit(self, _ctx):
        if self.m[PENDING]:
            line = self.m[0xFF44]
            self.lines.append(line)
            if 144 <= line < 150:        # it writes: the next colour is a new one
                self.owed = dict.fromkeys(SLOTS, 0)

    def _end(self, _ctx):
        """The end of a pass's work, before its VBlank wait."""
        self.passes += 1
        for s in SLOTS:
            # Still owed from the pass before: count it, and name it if it was
            # a colour that may not wait.
            differs = self.model.lost([s])
            if differs and self.owed[s]:
                self.worst = max(self.worst, self.owed[s])
                self.now_late += [f"{SLOTS[s]}: {self.marks[s]}"] if s in self.marks else []
            self.owed[s] = self.owed[s] + 1 if differs else 0
            self.marks.pop(s, None)
        got = self.probe()
        if got != self.state:
            if self.state is not None:
                self.events.append((self.passes, got))
            self.state = got
            for s in SLOTS:
                if self.owed[s] and self.prompt(got):
                    self.marks[s] = str(got)
        if self.late:
            self.m[PASS_VBL] = (self.m[EPOCH] - 1) & 0xFF


def saved(pb):
    out = io.BytesIO()
    pb.save_state(out)
    return out


def load(pb, state):
    state.seek(0)
    pb.load_state(state)


def steady(events):
    """An omen's events without the end of its flash: that one keeps real
    frames, not passes (#1902), and comes after the hit."""
    out = []
    for at, state in events:
        seen = state[:2] + state[3:] if len(state) == 4 else state
        if len(state) == 4 and out and out[-1][1] == seen:
            continue
        out.append((at, seen))
    return out


def judge(name, runs, fails):
    (plain, late) = runs
    if steady(plain["events"]) != steady(late["events"]):
        fails.append(f"{name}: the warning moved: {plain['events']} on time, "
                     f"{late['events']} late")
    if late["worst"] > LATE_MAX:
        fails.append(f"{name}: a colour came {late['worst']} late passes late")
    if late["worst"] < 1:
        fails.append(f"{name}: no throb step was put off: each cost a frame")
    for mode, r in zip(("on time", "late"), runs):
        if r["now_late"]:
            fails.append(f"{name}, {mode}: put off a colour that may not wait: {r['now_late']}")
        if not r["lines"] or not all(144 <= y < 150 for y in r["lines"]):
            fails.append(f"{name}, {mode}: colours written on lines {sorted(set(r['lines']))}")
        if r["lost"]:
            fails.append(f"{name}, {mode}: colours lost at the end: {r['lost']}")
    print(f"  {name}: {plain['events']}, the same late; a step waits up to {late['worst']} passes")


def result(w):
    return dict(events=[(n - w.events[0][0], e) for n, e in w.events], worst=w.worst,
                now_late=w.now_late, lines=list(w.lines), lost=w.model.lost(SLOTS))


def patch(pb, w, call, fresh, late, slot_xy):
    """A void patch opens under the hero: warned, live, hurt."""
    load(pb, fresh)
    m = pb.memory
    w.start(late)
    seen = {"hurt": 0}
    crack = SHADOW + 4 * 8
    amber = m[crack:crack + 8]

    def hold():
        for i in range(32):
            e = EN + i * 28
            if m[e] == 1 or (m[e] == 2 and e != pb.core):
                m[e] = m[e + 1] = 0
        hero_at_tile(pb, slot_xy[0] + 1, slot_xy[1] + 1)
        m[HP], m[IFRAMES] = 12, 0
    def probe():
        if 80 <= m[IFRAMES] <= 90:       # the void's own; Caller holds 120
            seen["hurt"] = 1
        if not seen["hurt"]:
            hold()
        return m[PAINTED], int(m[crack:crack + 8] != amber), seen["hurt"]

    w.probe, w.state = probe, "before"
    # The first flare is the warning; the last comes when the patch is gone.
    w.prompt = lambda state: state == (WARN, 1, 0)
    call.call(ADD, (VOID, 1), (slot_xy[0], 1), (slot_xy[1], 1), (3, 1), (3, 1), (60, 1), (30, 1))
    for _ in range(400):
        m[HP] = 12
        pb.tick()
        if not m[KIND]:
            break
    pb.tick(8)
    return result(w)


def doom(pb, w, fresh, late):
    load(pb, fresh)
    m = pb.memory
    w.start(late)
    seen = {"struck": 0}

    def probe():
        if m[HP] < 8:
            seen["struck"] = 1
        hero_at_tile(pb, 8, 13)
        m[IFRAMES] = m[SHIELD] = 0
        if m[DOOM] == OMEN:
            m[HP] = 8
        return m[DOOM], m[DOOM + 26] >> 3 & 3, int(m[DOOM + 17] > 0), seen["struck"]
    w.probe, w.state = probe, "before"
    m[HP] = 8
    start_doom(pb)
    for _ in range(500):
        pb.tick()
        if m[DOOM] == 0:
            break
    pb.tick(8)
    return result(w)


def main():
    fails = []
    for easy in (False, True):
        mode = "Easy" if easy else "Normal"
        pb, pb.core = enter_boss(7, keep_open=True, easy=easy)
        pb.tick(60)
        w, call = Watch(pb), Caller(pb)
        fresh = saved(pb)
        judge(f"floor patch, {mode}",
              [patch(pb, w, call, fresh, late, (5, 11)) for late in (False, True)], fails)
        pb.stop(save=False)
        pb, boss = enter_boss(3, keep_open=True, easy=easy)
        settle(pb, 10)
        pb.memory[boss + 14] = pb.memory[boss + 23] * 3 // 4 - 1
        settle(pb, 60)
        assert pb.memory[BOSS_ACT] == 1
        w = Watch(pb)
        fresh = saved(pb)
        judge(f"Doom Strike, {mode}", [doom(pb, w, fresh, late) for late in (False, True)], fails)
        pb.stop(save=False)
    for f in fails:
        print("FAIL", f)
    print("[late-pass-blink]", "FAIL" if fails else
          "PASS a late pass puts off a blink, never a warning or its hit")
    return bool(fails)


if __name__ == "__main__":
    sys.exit(main())
