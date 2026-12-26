#!/usr/bin/env python3
"""Hexa Dragmar's heads can be shot down (#1818).

Spec: docs/superpowers/specs/2026-12-25-hexa-heads.md. The whole fight, on the
cart, with planted shots; every head is missed once, then shot down:
  * a shut head takes nothing: the shot flies on, with a clink;
  * its brood cleared, the challenger opens: the arena's shots are gone, it
    hangs a cell low on palette 6 in the heart's colours, with stars and the
    arrow, while the shut heart is stone; nothing new starts;
  * open, it takes 3 a hit at most, off the bar too, flashes and jolts up; the
    other heads still refuse;
  * missed, it wakes with its wounds, and the turn passes on; each of the five
    opens again, with half a brood;
  * shot down, it wears its broken face, exactly, for the rest of the fight; it
    never fires, summons or hurts again, and the bar never rises;
  * the acts come with 1 and 3 heads out, the heart opens with 5, not before;
  * nothing else on the map breaks, through floor marks, coils and a Pack visit;
  * the Breath opens the nearest standing head, its damage stays, and a head
    that is out has no lane; no curtain comes from it;
  * a new fight starts with every head whole.

Saves tmp/hexa-heads-*.png.
Run: PYTHONPATH=scripts/quintra_sitecustomize \\
     uv run --with pyboy --with pillow python scripts/test_hexa_heads.py
"""
import re
from pathlib import Path

import test_hexa_breath as B
import test_hexa_carapace as C
import test_hexa_dragmar as h
from test_hexa_body_art_and_contrast import EXPORT, bg_pal

ROOT = Path(__file__).resolve().parent.parent
HH = (ROOT / "src/game/hexa_heads.h").read_text()
HP0 = int(re.search(r"#define HEXA_HEAD_HP (\d+)", HH).group(1))
OPEN_T = int(re.search(r"#define HEXA_OPEN_TICKS (\d+)", HH).group(1))
READY, HEAD_T = h.addr("_hexa_open_ready"), h.addr("_hexa_head_t")
CLINKS, FLASH = h.addr("_hexa_clinks"), h.addr("_boss_flash_t")
CURTAIN, SRC = h.addr("_hexa_curtain_on"), h.addr("_hc_from")
NAMES = ["Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine"]
BROODS = [h._define(f"HEXA_BROOD_{k}") for k in (1, 2, 2, 3, 3)]
X, Y = B.HEAD_X, B.HEAD_Y
NONE = 0xFF
PARK = (84, 152)
CELLS, OFS = C.rows("hexa_open_art", "hexa_open_cells", 8), C.rows("hexa_open_art", "hexa_open_ofs", 1)
KO_MAP, KO_AT = C.rows("hexa_ko_art", "hexa_ko_map", 2), C.rows("hexa_ko_art", "hexa_ko_origin", 2)
KO_IDS, KO_OFS = C.rows("hexa_ko_art", "hexa_ko_ids", 2), C.rows("hexa_ko_art", "hexa_ko_tile_ofs", 1)
KO_TILES = C.rows("hexa_ko_art", "hexa_ko_tiles", 16)
SPARK = int(re.search(r"#define SPR_FX_IMPACT\s+(\d+)", (ROOT / "src/render/tiles.h").read_text()).group(1))
SHOTS = ROOT / "tmp"


class Fight:
    def __init__(self):
        self.pb = h.qualified_sanctum()
        self.m = self.pb.memory
        self.core = h.EN + self.m[h.HEXA_CORE] * h.ENTITY
        self.m[B.FORCE] = 0xFF               # the Breath has its own part
        self.bar = self.m[self.core + 14]
        self.hero = PARK
        self.summoned = []

    def tick(self, n=1):
        for _ in range(n):
            h.set_hero(self.pb, *self.hero)
            h.hold_safe(self.pb)
            self.pb.tick()

    def hp(self, i):
        return self.m[h.HEAD_HP_AT + i]

    def out(self):
        return [i for i in range(5) if self.m[h.LIMB_STATE + i] == h.OUT]

    def picture(self, i):
        """'idle', 'up' or 'low': which one of head i's pictures is on screen."""
        a = [tuple(self.m[b, 0x9800 + y * 32 + x] for b in (0, 1))
             for x, y, *_ in CELLS[OFS[i][0]:OFS[i + 1][0]]]
        for k, name in enumerate(("idle", "up", "low")):
            if a == [c[2 + 2 * k:4 + 2 * k] for c in CELLS[OFS[i][0]:OFS[i + 1][0]]]:
                return name
        return None

    def broken(self, i):
        """What is wrong with head i's broken face."""
        bad = []
        for k in range(36):
            x, y = KO_AT[i][0] + k % 6, KO_AT[i][1] + k // 6
            want = KO_MAP[i * 36 + k]
            want = C.FLOOR if want[0] == 0xFF else want
            got = tuple(self.m[b, 0x9800 + y * 32 + x] for b in (0, 1))
            if got != want and not (got[0] == want[0] and got[1] & 0x68 == want[1] & 0x68 and got[1] & 7 == 4):
                bad.append(((x, y), got, want))
        for t in range(KO_OFS[i][0], KO_OFS[i + 1][0]):
            vid, bank = KO_IDS[t]
            if C.tile_at(self.m, bank, vid) != bytes(KO_TILES[t]):
                bad.append(f"tile {vid} of bank {bank}")
        return bad

    def clear_brood(self, foe):
        """Shoot foe's hatchlings as they come until it opens; how many came."""
        m, seen, came = self.m, {}, 0
        for f in range(9000):
            if m[h.HEAD_OPEN] != NONE:
                assert m[h.HEAD_OPEN] == foe, f"{NAMES[foe]}'s brood opened {NAMES[m[h.HEAD_OPEN]]}"
                return came
            for k in range(h.CAP):
                s = m[h.BROOD_SLOT + k]
                e = h.EN + s * h.ENTITY
                if s == NONE:
                    seen.pop(k, None)
                    continue
                if m[e] != 2 or not m[e + 1] & 1:
                    continue
                if seen.get(k) != s:
                    seen[k] = s
                    came += 1
                    kind = h.BROOD_EID.index(m[e + 17])
                    assert kind == foe, f"{NAMES[kind]}'s hatchling in {NAMES[foe]}'s turn"
                if f % 5 == 0:
                    h.plant_shot(self.pb, m[e + 3] + 4, m[e + 7] + 4)
            self.tick()
            assert m[h.HEART] == 0, "the heart opened with a head standing"
            self.check_bar()
        raise AssertionError(f"{NAMES[foe]} never opened ({came} hatchlings, owed {m[h.OWED]})")

    def check_bar(self):
        now = self.m[self.core + 14]
        assert now <= self.bar, f"the bar rose {self.bar} -> {now}"
        self.bar = now

    def challenger(self):
        """The head whose turn comes next."""
        for _ in range(1200):
            if self.m[h.SPOT] < 5 and self.m[h.OWED]:
                return self.m[h.SPOT]
            self.tick()
            self.check_bar()
        raise AssertionError("no head took a turn")

    def stand_by(self, i):
        self.hero = (min(max(X[i] - 8, 8), 224), Y[i] + 34 if Y[i] < 120 else Y[i] - 60)


def refuses(f, who, why):
    m = f.m
    for i in who:
        f.tick(16)
        hp, bar, clinks = f.hp(i), m[f.core + 14], m[CLINKS]
        s = h.plant_shot(f.pb, X[i] - 4, Y[i] - 4)
        f.tick(3)
        assert f.hp(i) == hp and m[f.core + 14] == bar, f"{why}: {NAMES[i]}'s armour took damage"
        assert m[h.EN + s * h.ENTITY + 1] & 1, f"{why}: {NAMES[i]} ate the shot"
        assert m[CLINKS] != clinks, f"{why}: no clink on {NAMES[i]}"
        m[h.EN + s * h.ENTITY] = m[h.EN + s * h.ENTITY + 1] = 0


def check_open(f, i, first):
    m, pb = f.m, f.pb
    f.stand_by(i)
    for _ in range(300):
        if m[READY]:
            break
        f.tick()
    assert m[READY], f"{NAMES[i]} opened but was never drawn"
    f.tick(2)
    assert f.picture(i) == "low", f"{NAMES[i]} open shows {f.picture(i)}"
    assert not B.hostile_shots(pb), "shots in the air as a head opens"
    assert m[CURTAIN] == 0 and m[h.AREA_PHASE] == 0, "an attack runs over the opening"
    for x, y, a in C.rows("hexa_open_art", "hexa_open_heart", 3):
        assert m[1, 0x9800 + y * 32 + x] & 7 == 5, "the shut heart glows with the open head"
    lit = set()
    for _ in range(50):
        f.tick()
        lit.add(tuple(bg_pal(pb, 6)))
    assert tuple(EXPORT[6]) in lit and any(c[3] == 0x7FFF for c in lit), "the open head does not beat"
    f.tick(20)                               # the camera has come
    seen, arrow = 0, 0
    for _ in range(40):
        f.tick()
        o = [tuple(m[0xFE00 + k * 4 + n] for n in range(4)) for k in range(4, 10)]
        seen += sum(s[2] == SPARK and s[3] == 5 and 0 < s[0] < 160 for s in o) >= 2
        arrow += any(s[2] == 255 and s[3] & 0x9F == 7 and 0 < s[0] < 160 for s in o)
    assert seen >= 25 and arrow >= 35, f"{NAMES[i]} open: stars on {seen}, arrow on {arrow} of 40 frames"
    if first:
        pb.screen.image.save(SHOTS / f"hexa-heads-open-{i}.png")


def shoot(f, i, dmg=255):
    """One planted shot at the open head: what it took off it and off the bar."""
    m = f.m
    hp, bar = f.hp(i), m[f.core + 14]
    assert h.plant_shot(f.pb, X[i] - 4, Y[i], dmg) is not None
    f.tick(3)
    f.bar = m[f.core + 14]
    return hp - f.hp(i), bar - m[f.core + 14]


def fires(m, i):
    """Shots tagged as head i's (enemy_hexa.c spawn_ang)."""
    return [s for s in range(32) if m[h.EN + s * h.ENTITY] == 1 and m[h.EN + s * h.ENTITY + 1] & 1
            and not m[h.EN + s * h.ENTITY + 1] & B.PLAYER_SHOT
            and m[h.EN + s * h.ENTITY + 22] & 0x87 == 0x80 | i and m[h.EN + s * h.ENTITY + 23] != 0xD1]


def whole_fight():
    f = Fight()
    m, pb = f.m, f.pb
    try:
        total = h.HEART_HP + 5 * HP0 + sum(BROODS)
        assert m[f.core + 14] == m[f.core + 23] == m[h.FIGHT_MAX] == total <= 255, (
            f"bar {m[f.core + 14]} of {m[f.core + 23]}, want {total}")
        refuses(f, range(5), "shut")
        order, came, waits = [], [], []
        for turn in range(5):                # round one: every head is missed
            i = f.challenger()
            order.append(i)
            came.append(f.clear_brood(i))
            check_open(f, i, True)
            if turn == 0:
                refuses(f, [k for k in range(5) if k != i][:2], "one is open")
                f.tick(4)
            got = shoot(f, i)
            assert got == (3, 3), f"{NAMES[i]} open took {got} from a 255 shot, want 3 and 3"
            assert m[FLASH], "a hit on the open head does not flash"
            up = False
            for _ in range(12):
                f.tick()
                up = up or f.picture(i) == "up"
            assert up and f.picture(i) == "low", f"hit, it did not jolt up and drop ({up}, {f.picture(i)})"
            t = 0
            while m[h.HEAD_OPEN] != NONE:
                f.tick()
                t += 1
                assert t < 2 * OPEN_T, f"{NAMES[i]} never woke"
            waits.append(t)
            assert f.hp(i) == HP0 - 3, f"{NAMES[i]} healed to {f.hp(i)}"
            assert m[h.LIMB_STATE + i] != h.OUT and not f.out(), "a missed head went out"
            for _ in range(60):
                f.tick()
                bad = C.map_faults(m)
                if not bad:
                    break
            assert not bad, f"after {NAMES[i]} woke: {bad[:4]}"
            refuses(f, [i], "awake again")
        assert order == h.RING and came == BROODS, f"round one: {order}, broods {came}"
        assert m[h.PHASE] == 0, "an act began with no head out"
        # Round two: down they go.
        acts = []
        for turn in range(5):
            i = f.challenger()
            assert i == h.RING[turn], f"{NAMES[i]}'s turn, want {NAMES[h.RING[turn]]}"
            n = f.clear_brood(i)
            assert n == (BROODS[turn] + 1) // 2, f"{NAMES[i]}'s second brood is {n}"
            check_open(f, i, False)
            hits = 0
            while f.hp(i):
                assert m[h.HEART] == 0, "the heart opened early"
                shoot(f, i, 3)
                hits += 1
                if turn == 0 and hits == 2:
                    pb.screen.image.save(SHOTS / "hexa-heads-hit.png")
            for _ in range(80):
                f.tick()
                if not m[h.HEADS_BUSY]:
                    break
            assert f.out() == sorted(h.RING[:turn + 1]), f"out: {f.out()}"
            f.bar = m[f.core + 14] if turn == 4 else f.bar
            f.tick(6)
            for k in f.out():
                assert not f.broken(k), f"{NAMES[k]}'s broken face after {turn + 1}: {f.broken(k)[:3]}"
            pb.screen.image.save(SHOTS / f"hexa-heads-out-{i}.png")
            acts.append((m[h.PHASE], m[h.HEART]))
            if turn == 4:
                break
            # It is silent, and its box does not hurt.
            loud = 0
            f.hero = PARK
            for _ in range(400):
                f.tick()
                f.check_bar()
                loud += len(fires(m, i))
                assert m[CURTAIN] != 2 or not (0x35 >> m[h.addr("_hexa_curtain_n")] & 1) or m[SRC + 1] not in f.out(), (
                    f"a curtain from {NAMES[m[SRC + 1]]}, which is out")
            assert not loud, f"{NAMES[i]} is out and fired"
            assert not C.map_faults(m), f"with {turn + 1} out: {C.map_faults(m)[:4]}"
        assert acts == [(1, 0), (1, 0), (2, 0), (2, 0), (2, 1)], f"(act, heart) by heads out: {acts}"
        assert m[f.core + 14] == h.HEART_HP, f"the open heart has {m[f.core + 14]}"
        assert (m[f.core + 3], m[f.core + 7]) == (120, 113), "the core is not on the heart"
        # No contact on a broken head, no turn, no shot; the map holds.
        heads_quiet(f)
        for b in ("start", "select"):
            h.press(pb, b)
            for _ in range(120):
                pb.tick()
            h.press(pb, b)
            for _ in range(300):
                f.tick()
                if m[h.SCREEN] == h.SCREEN_ROOM and m[h.addr("_palette_veil")] == 0:
                    break
            f.tick(10)
            for k in range(5):
                assert not f.broken(k), f"after {b}: {NAMES[k]} {f.broken(k)[:3]}"
        print(f"  rounds {order}: broods {came}, open {min(waits)}-{max(waits)} frames; all five out, "
              f"(act, heart) {acts}")
    finally:
        pb.stop(save=False)


def heads_quiet(f):
    m = f.m
    for i in range(5):
        f.hero = (X[i] - 8, Y[i] - 12)
        hurt = 0
        for _ in range(60):
            h.set_hero(f.pb, *f.hero)
            for s in B.hostile_shots(f.pb):
                m[h.EN + s * h.ENTITY + 1] = 0
            m[h.PL + 2], m[h.PL + 15] = m[h.PL + 1], 0
            f.pb.tick()
            hurt += m[h.PL + 2] < m[h.PL + 1] and m[h.AREA_PHASE] != 2
            assert m[h.SPOT] == NONE, "a head took a turn with the heart open"
        assert not hurt, f"{NAMES[i]} is out and hurt to touch"
    f.hero = PARK
    worst = []
    for k in range(900):                     # coils and marks pass over them
        f.tick()
        if k % 6 == 0:
            worst = max(worst, C.map_faults(m), key=len)
        assert not any(fires(m, i) for i in range(5)), "a head that is out fired"
    assert not worst, f"the floor broke round the broken heads: {worst[:4]}"


def breath():
    """The omen opens the nearest standing head; one that is out has no lane."""
    f = Fight()
    m, pb = f.m, f.pb
    try:
        B.run(pb, 60, (5, 8))
        B.begin(pb, (5, 8))
        assert m[h.HEAD_OPEN] == 0 == m[h.SPOT], f"open {m[h.HEAD_OPEN]}, spot {m[h.SPOT]}"
        B.run(pb, 30, (5, 8))
        assert f.picture(0) == "low", f"in the omen it shows {f.picture(0)}"
        hits = 0
        while m[B.LANE]:
            h.plant_shot(pb, X[0] - 4, Y[0], 3)
            B.run(pb, 3, (5, 8))
            hits += 1
        assert hits == 3, f"the lane shut after {hits} hits"
        assert f.hp(0) == HP0 - 9, f"the Breath's damage did not stay: {f.hp(0)}"
        B.run(pb, 30, (5, 8))
        for x, y, a in C.rows("hexa_open_art", "hexa_open_heart", 3):
            assert m[1, 0x9800 + y * 32 + x] & 7 == 5, "the wider calm tinted the heart"
        B.strike(pb, (5, 8), 5)
        B.sanctum_restored(pb, "a felled lane")
        assert m[h.HEAD_OPEN] == NONE and f.picture(0) == "idle", "the head stayed open after the strike"
        # Shot down in the omen.
        B.begin(pb, (5, 8))
        for _ in range(12):
            if h.OUT == m[h.LIMB_STATE]:
                break
            h.plant_shot(pb, X[0] - 4, Y[0], 3)
            B.run(pb, 4, (5, 8))
        B.run(pb, 12, (5, 8))
        assert f.out() == [0] and not f.broken(0), f"out {f.out()}, {f.broken(0)[:3]}"
        assert m[h.PHASE] == 0, "the act changed inside the omen"
        assert B.strike(pb, (5, 8), 5) == 5, "struck beside the head just shot down"
        B.sanctum_restored(pb, "a head out")
        assert m[h.PHASE] == 1, "no second act after it"
        # Now its lane is shut from the start.
        B.begin(pb, (5, 8))
        assert m[B.LANE] == 0 and m[h.HEAD_OPEN] == NONE, "a head that is out opened"
        assert B.strike(pb, (5, 8), 5) == 5, "struck beside a head that is out"
        print(f"  the Breath: its head opens, {hits} hits shut the lane and stay; out, it has none")
    finally:
        pb.stop(save=False)


def main():
    SHOTS.mkdir(exist_ok=True)
    whole_fight()
    breath()
    f = Fight()
    try:
        assert [f.hp(i) for i in range(5)] == [HP0] * 5 and not f.out() and f.m[h.HEART] == 0
    finally:
        f.pb.stop(save=False)
    print("[hexa-heads] PASS armoured, open, out: every head, twice")


if __name__ == "__main__":
    main()
