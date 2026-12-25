#!/usr/bin/env python3
"""Boss arenas (#1737): safe cells breathe, danger throbs.

* all nine arenas: through the omen the safe palette (BG 2) goes from cyan to
  a soft white and back, twice or more, in small even steps; it never leaves
  the cool side, never turns back between two ends and never moves faster
  than a step every 8 frames; the stage's own crystal colours are back after;
* the Frost Wyrm's real omen on palette RAM as a CGB keeps it
  (cgb_palette_model.py): no colour of the slot is lost at any step;
* the danger floor throbs meanwhile: warm, snapping bright every 32 ticks and
  sinking into red, never two snaps within half a second (it is the whole
  screen);
* boss_floor.c's patches, each kind, warning and live, wear the crack slot
  (live water the crystal slot, churning), which flares every 16 ticks and
  dies back to red; the room's own amber is back when the last patch goes,
  also after a Pack opened over a patch;
* the Pack, opened and closed in the omen, gives the breath back;
* the throat shot that cancels the omen gives the crystal colours back.

Saves tmp/doom-pulse-low.png and -high.png (the two ends of a breath).

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy --with pillow python scripts/test_doom_safe_pulse.py
"""
import re
from pathlib import Path

from cgb_palette_model import PaletteModel
from test_boss_doom import BOSS_ACT, SHELTERS, WM_CHOKE, hero_at_tile, settle, start_doom
from test_boss_identity import ROM, addr, enter_boss
from test_boss_menu_white import (DOOM, DOOM_STATE, DOOM_T, OMEN, menu, pal,
                                  tick, until)
from test_frost_wyrm import WY, bg, fire

ROOT = Path(__file__).resolve().parent.parent
SRC = (ROOT / "src/game/boss_doom.c").read_text()
SAFE, FLOOR = 2, 0
LEN = 150
IDLE_STATE = 0


def ramp():
    top = re.search(r"#define CALM_TOP +BGR555\((.*?)\)\n", SRC).group(1)
    body = SRC[SRC.index("calm[CALM_LEVELS][4] = {"):]
    body = body[:body.index("};")].replace("CALM_TOP", f"BGR555({top})")
    c = [tuple(map(int, m)) for m in
         re.findall(r"BGR555\( *(\d+), *(\d+), *(\d+)\)", body)]
    assert len(c) % 4 == 0 and len(c) >= 16
    return [c[i:i + 4] for i in range(0, len(c), 4)]


def word(c):
    return c[0] | c[1] << 5 | c[2] << 10


RAMP = ramp()
LEVELS = [[word(c) for c in row] for row in RAMP]


def mid_copy(now, rows):
    """`now` is one of `rows` still being copied over another.

    pal() reads palette_bg_shadow, which palette_copy8 fills a byte at a time,
    and a PyBoy tick can end inside that loop: the first bytes are the new
    step's, the rest the old one's. Palette RAM is written later, by the main
    loop in VBlank, from the finished shadow, so the screen never shows it.
    """
    raw = [[b for w in row for b in (w & 255, w >> 8)] for row in [now, *rows]]
    now, rows = raw[0], raw[1:]
    return any(now[:k] == new[:k] and now[k:] == old[k:]
               for k in range(1, 8) for new in rows for old in rows)


class Slot:
    """Reads a slot that must always hold one of `rows`. A copy in flight is
    let through for one tick (read() gives None); a wrong colour never is."""

    def __init__(self, slot, rows, name):
        self.slot, self.rows, self.name, self.torn = slot, rows, name, False

    def read(self, pb):
        now = pal(pb, self.slot)
        if now in self.rows:
            self.torn = False
            return now
        shown = [hex(c) for c in now]
        assert mid_copy(now, self.rows), f"{self.name}: a wrong colour {shown}"
        assert not self.torn, f"{self.name}: half a colour step stayed: {shown}"
        self.torn = True
        return None


def settled(pb, slot, rows, name):
    """The slot holds one of `rows`, now or once a copy in flight is done."""
    s = Slot(slot, rows, name)
    if s.read(pb) is None:
        tick(pb)
        s.read(pb)


def check_ramp():
    """Calm by construction: cool, brighter level by level, small steps."""
    for row in RAMP:
        assert all(r < g <= b for r, g, b in row), f"not a cool colour: {row}"
    for lo, hi in zip(RAMP, RAMP[1:]):
        for a, b in zip(lo, hi):
            assert all(0 <= y - x <= 3 for x, y in zip(a, b)), f"a jump: {a} -> {b}"
    gain = sum(RAMP[-1][2]) - sum(RAMP[0][2])
    assert gain >= 10, f"the breath is too faint to see ({gain})"


def breath(pb, name, step=lambda: None):
    """Watch the slot to the omen's end; return its levels in order."""
    seen, frames, last = [], 0, 0
    slot = Slot(SAFE, LEVELS, f"{name}, the calm slot")
    while pb.memory[DOOM_STATE] == OMEN:
        now = slot.read(pb)
        level = LEVELS.index(now) if now else None
        if level is not None and (not seen or seen[-1] != level):
            assert not seen or abs(level - seen[-1]) == 1, f"{name}: a jump {seen[-1]} -> {level}"
            assert len(seen) < 2 or frames - last >= 7, f"{name}: a step after {frames - last} frames"
            seen.append(level)
            last = frames
        step()
        tick(pb)
        frames += 1
        assert frames < 600, f"{name}: the omen never ended"
    return seen


def bright(colours):
    """Green falls as red burns up, so green carries the throb."""
    return sum(c >> 5 & 31 for c in colours[:3])


def snaps(values):
    """Frames at which the glow jumps back up."""
    return [n for n, (a, b) in enumerate(zip(values, values[1:])) if b > a]


def turns(seen, name):
    top = len(LEVELS) - 1
    for a, b, c in zip(seen, seen[1:], seen[2:]):
        assert a != c or b in (0, top), f"{name}: turned back at {b}: {seen}"
    assert seen.count(top) >= 2 and seen.count(0) >= 2, f"{name}: no full breath: {seen}"


def every_arena():
    for stage in range(9):
        name = f"stage {stage + 1}"
        pb, boss = enter_boss(stage, keep_open=True)
        tick(pb, 90)
        # Act II: the act whose fights run the omen at all.
        pb.memory[boss + 14] = pb.memory[boss + 23] * 3 // 4 - 1
        tick(pb, 60)
        until(pb, lambda: pb.memory[DOOM_STATE] == IDLE_STATE, 400, f"{name}: busy")
        own = pal(pb, SAFE)
        # An omen as boss_doom_begin leaves it, with no safe cell of its own:
        # the palette is under test here, not each boss's own gimmick. The
        # Bogheart, Duskharrow and Sun Golem tick it only in an omen of their
        # own, which their Act II brings within a few seconds.
        floor = pal(pb, FLOOR)
        for i, c in enumerate(floor):
            pb.memory[DOOM + 18 + i * 2], pb.memory[DOOM + 19 + i * 2] = c & 0xFF, c >> 8
        pb.memory[DOOM + 2] = pb.memory[DOOM_T] = LEN
        pb.memory[DOOM + 3] = pb.memory[DOOM + 16] = pb.memory[DOOM + 17] = 0
        pb.memory[DOOM + 26] = 1 | 1 << 3
        pb.memory[DOOM_STATE] = OMEN
        until(pb, lambda: pal(pb, SAFE) in LEVELS, 500, f"{name}: no calm palette")
        glow = []

        def danger():
            f = pal(pb, FLOOR)
            warm = all((c & 31) >= (c >> 5 & 31) for c in f[:3]) or pb.memory[DOOM_T] > 100
            # One cold tick can be a copy in flight (mid_copy), two cannot.
            danger.cold = 0 if warm else danger.cold + 1
            assert danger.cold < 2, (
                f"{name}: the danger floor is not warm: {[hex(c) for c in f]}")
            if warm:
                glow.append(bright(f))
        danger.cold = 0
        seen = breath(pb, name, danger)
        up = snaps(glow)
        assert 3 <= len(up) <= 7, f"{name}: the floor snapped {len(up)} times: {up}"
        assert max(glow[60:]) - min(glow[60:]) >= 12, f"{name}: the throb is too faint"
        turns(seen, name)
        until(pb, lambda: pb.memory[DOOM_STATE] == IDLE_STATE, 400, f"{name}: no end")
        tick(pb, 2)
        assert pal(pb, SAFE) == own, f"{name}: crystal {pal(pb, SAFE)} != {own}"
        print(f"  {name}: levels {''.join(map(str, seen))}, crystal colours back")
        pb.stop(save=False)


def act_two():
    pb, boss = enter_boss(3, keep_open=True)
    settle(pb, 10)
    pb.memory[boss + 14] = pb.memory[boss + 23] * 3 // 4 - 1
    settle(pb, 60)
    assert pb.memory[BOSS_ACT] == 1
    return pb


def real_omen():
    pb = act_two()
    own = pal(pb, SAFE)
    model = PaletteModel(pb, ROM.with_suffix(".noi").read_text())
    start_doom(pb)
    tick(pb, 4)
    shots = {}

    def step():
        hero_at_tile(pb, SHELTERS[1][0], SHELTERS[1][1] + 3)
        lost = model.lost([SAFE, FLOOR])
        step.bad = step.bad + 1 if lost else 0
        # The write waits for the next VBlank: a frame or two, never more.
        assert step.bad <= 3, f"palette RAM lost the colours: {lost}"
        now = pal(pb, SAFE)              # breath() has checked it
        level = LEVELS.index(now) if now in LEVELS else step.level
        step.held = step.held + 1 if level == step.level else 0
        step.level = level
        if pb.memory[DOOM_T] < 120 and step.held == 5:
            shots.setdefault(level, pb.screen.image.copy())
    step.bad = step.held = 0
    step.level = None
    turns(breath(pb, "Frost Wyrm", step), "Frost Wyrm")
    (ROOT / "tmp").mkdir(exist_ok=True)
    shots[0].save(ROOT / "tmp/doom-pulse-low.png")
    shots[len(LEVELS) - 1].save(ROOT / "tmp/doom-pulse-high.png")
    until(pb, lambda: pb.memory[DOOM_STATE] == IDLE_STATE, 200, "no end")
    tick(pb, 8)
    assert pal(pb, SAFE) == own and not model.lost([SAFE]), "crystal not back on a CGB"
    print(f"  Frost Wyrm, CGB palette RAM: nothing lost ({model.dropped} writes in mode 3)")

    # The Pack in the omen.
    settle(pb, 90)
    start_doom(pb)
    tick(pb, 30)
    menu(pb)
    assert pb.memory[DOOM_STATE] == OMEN, "the Pack ended the omen"
    tick(pb, 4)
    settled(pb, SAFE, LEVELS, "no breath after the Pack")
    assert not model.lost([SAFE]), "no breath after the Pack on a CGB"
    assert len(breath(pb, "after the Pack")) >= 4, "the breath stopped after the Pack"
    until(pb, lambda: pb.memory[DOOM_STATE] == IDLE_STATE, 200, "no end")
    tick(pb, 8)
    assert pal(pb, SAFE) == own and not model.lost([SAFE]), "crystal not back after the Pack"

    # The cancel.
    settle(pb, 90)
    start_doom(pb)
    tick(pb, 20)
    choked = []
    fire(pb, 40, lambda p: choked.append(1) if p.memory[WY["mode"]] == WM_CHOKE else None)
    assert choked, "the throat shot did not choke the omen"
    tick(pb, 12)
    assert pb.memory[DOOM_STATE] == IDLE_STATE
    assert pal(pb, SAFE) == own and not model.lost([SAFE]), "crystal not back after the cancel"
    print("  Pack in the omen, and the cancel: breath kept, crystal colours back")
    pb.stop(save=False)


HEAT = [[word(tuple(map(int, c))) for c in re.findall(r"BGR555\( *(\d+), *(\d+), *(\d+)\)", row)]
        for row in re.findall(r"\{ (BGR555.*?) \}",
                              (ROOT / "src/game/boss_floor.c").read_text())]
AMBER = [int(v, 16) for v in re.search(
    r"stage_pal_crack\[4\] = \{(.*?)\}", (ROOT / "src/generated/stages.c").read_text()
).group(1).split(",")]
CRACK = 4
BF = {n: addr(f"_bf_{n}") for n in ("kind", "tx", "ty", "w", "h", "warn", "live", "painted")}
KINDS = {1: "lava", 2: "water", 3: "void", 4: "comet", 5: "wall"}


def patch(pb, kind, live=60):
    """A patch as boss_floor_add leaves it, ten ticks before it opens."""
    for i in range(4):
        pb.memory[BF["painted"] + i] = pb.memory[BF["kind"] + i] = 0
    for n, v in (("tx", 5), ("ty", 11), ("w", 3), ("h", 2), ("warn", 10),
                 ("live", live), ("painted", 1), ("kind", kind)):
        pb.memory[BF[n]] = v


def throbs(pb, name):
    """The crack slot through one patch's life."""
    seen, tiles = [], set()
    slot = Slot(CRACK, [*HEAT, AMBER], f"{name}, the crack slot")
    while pb.memory[BF["kind"]]:
        tick(pb)
        now = slot.read(pb)
        if now in HEAT:
            seen.append(HEAT.index(now))
        if pb.memory[BF["painted"]] == 2:
            tiles.add((bg(pb, 0, 6, 12), bg(pb, 1, 6, 12) & 7))
        elif pb.memory[BF["warn"]] in (6, 7):      # stamped by the flash
            assert bg(pb, 1, 6, 12) & 7 in (CRACK, SAFE), f"{name}: the warning is not hot"
        assert len(seen) < 400, f"{name}: the patch never went"
    steps = [a for a, b in zip(seen, seen[1:] + [9]) if a != b]
    assert all(b == (a + 1) % 4 for a, b in zip(steps, steps[1:])), f"{name}: {steps}"
    assert steps.count(0) >= 2, f"{name}: fewer than two flares: {steps}"
    tick(pb, 3)
    assert pal(pb, CRACK) == AMBER, f"{name}: the room's amber is not back"
    return tiles


def patches():
    assert len(HEAT) == 4 and all(len(r) == 4 for r in HEAT), HEAT
    pb, _boss = enter_boss(7, keep_open=True)     # the Hydra: patches, no lantern
    tick(pb, 60)
    for kind, name in KINDS.items():
        tiles = throbs_after(pb, kind, name)
        want = SAFE if kind == 2 else CRACK
        assert {a for _t, a in tiles} == {want}, f"{name}: live palettes {tiles}"
        if kind == 2:
            assert len(tiles) == 2, f"live water does not churn: {tiles}"
    # The Pack over a live patch, on palette RAM as a CGB keeps it.
    model = PaletteModel(pb, ROM.with_suffix(".noi").read_text())
    patch(pb, 1, live=200)
    tick(pb, 20)
    menu(pb)
    tick(pb, 6)
    settled(pb, CRACK, HEAT, "no throb after the Pack")
    # A step reaches palette RAM in the next VBlank that starts on time: a
    # frame or two late is the write waiting, longer is a colour lost.
    late = worst = 0
    for _ in range(100):
        tick(pb)
        late = late + 1 if model.lost([CRACK]) else 0
        worst = max(worst, late)
    assert worst <= 3, f"a throb step took {worst} frames to reach palette RAM"
    throbs(pb, "after the Pack")
    tick(pb, 2)
    assert not model.lost([CRACK]), "the amber is not back on a CGB"
    pb.stop(save=False)
    print("  patches: five kinds throb hot, water churns, the amber comes back, Pack too "
          f"(a step reaches a CGB within {worst} frames)")


def throbs_after(pb, kind, name):
    patch(pb, kind)
    return throbs(pb, name)


def main():
    check_ramp()
    patches()
    real_omen()
    every_arena()
    print("[doom-safe-pulse] PASS a calm breath over a throbbing floor in all nine arenas, "
          "hot patches, CGB-safe, "
          "kept over the Pack, crystal colours back after the strike and the cancel")


if __name__ == "__main__":
    main()
