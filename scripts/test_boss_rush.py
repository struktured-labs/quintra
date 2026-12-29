#!/usr/bin/env python3
"""Boss Rush: every fight loads, in order, and the run ends on the results page.

Title B starts a rush with a seeded random hero and kit. The loadout reveal
(SCREEN_BOSS) hands over to the first arena. For each of the nine Colossi
this checks that the arena is the boss room of that stage and holds a giant
Sentinel whose identity is the stage, then simulates the kill exactly as
combat_defeat_enemy() reports it (bosses_beaten++, pending_unseal = 1). The
post-kill beat must return to SCREEN_BOSS (intermission), where A takes a
card. The tenth fight must be Hexa Dragmar (hexa_boss_active), and its kill
must land on the results page, then START returns to the title.

Also checks: the rush never writes the suspend save (SRAM byte 0 unchanged),
the HP floor after each intermission (>= 60% of max on Normal), that a
death in the rush lands on the results page instead of GAME OVER, and the
Records > RIGHT rush page: the best-rush record (SRAM bank 3 at 0xA100) is
written once per rush, ranks a clear above a death, and A there starts a rush.

  uv run --with pyboy python scripts/test_boss_rush.py
"""
import io
import os
import re
import sys
from pathlib import Path

from pyboy import PyBoy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quintra_rush_page as page  # noqa: E402
from test_title_version import font_tiles  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc"))
NOI = ROM.with_suffix(".noi")
if not NOI.exists():
    NOI = ROOT / "rom/working/quintra.noi"
NOI = NOI.read_text()


def sym(name):
    return int(re.search(rf"DEF {name} 0x([0-9A-F]+)", NOI).group(1), 16)


SCR, PL, RS = sym("_loop_current_screen"), sym("_player"), sym("_run_state")
ENT, HEXA_ON = sym("_entities"), sym("_hexa_boss_active")
HEXA_CORE = sym("_hexa_core_entity")
# #813: fight 10 keeps RUSH_FINALE_HP_PCT (boss_rush.c, 35) as the share of
# Hexa's heart, every head's and every hatchling's HP, never as more of them.
# The core's HP is the boss bar: the heart, the heads and a point a hatchling
# of each head's first brood (hexa_heads.c, #1818), the same as its max.
_HB = (ROOT / "src/game/hexa_boss.h").read_text()


def _hb(name):
    return int(re.search(rf"#define {name}\s+(\d+)", _HB).group(1))


RUSH_HEART_HP = _hb("HEXA_HEART_HP") * 35 // 100
RUSH_FINALE_HP = (RUSH_HEART_HP + 5 * (int(re.search(
    r"#define HEXA_HEAD_HP\s+(\d+)", (ROOT / "src/game/hexa_heads.h").read_text()).group(1)) * 35 // 100)
    + _hb("HEXA_BROOD_1") + 2 * _hb("HEXA_BROOD_2") + 2 * _hb("HEXA_BROOD_3"))
HEXA_BROOD_SLOT = sym("_hexa_brood_slot")
# The broods' content HP (src/generated/enemies.c), by enemy id.
_ENC = (ROOT / "src/generated/enemies.c").read_text()
_ENH = (ROOT / "src/generated/enemies.h").read_text()
_HPS = [int(v) for v in re.findall(r"\.hp=(\d+)", _ENC)]
BROOD_BASE_HP = {int(i): _HPS[int(i)] for i in re.findall(
    r"#define ENEMY_\w+\s+(\d+)\s*$", _ENH, re.M)}
IS_BOSS = sym("_procgen_current_room_is_boss")
RUSH_STATE = sym("_rush_state")   # 0 off, else 1 + post-kill countdown (#572)
TITLE, ROOM, BOSS = 1, 5, 7
RS_ROOM, RS_BB, RS_PENDING, RS_WORLD = 1, 11, 12, 17   # run_state offsets
ROOM_COLOSSUS_W_TILES = 28                     # room.h
PL_HP_MAX, PL_HP = 1, 2                        # player offsets
ENT_SIZE, N_ENT = 28, 32
BOSS_ROOMS = [19, 40, 62, 86, 110, 135, 162, 190, 220]
FAIL = []
CLASS_NAMES = ["WOLFKIN", "SAURAN", "CORVIN", "PICSEAN", "VESPINE"]


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


class Emu:
    def __init__(self):
        self.pb = PyBoy(str(ROM), window="null", sound_emulated=False, cgb=True)
        self.m = self.pb.memory

    def tick(self, n=1):
        for _ in range(n):
            self.pb.tick()

    def until(self, pred, limit):
        for i in range(limit):
            if pred():
                return i
            self.tick()
        return limit if pred() else -1

    def tap(self, button, n=3):
        self.pb.button_press(button)
        self.tick(n)
        self.pb.button_release(button)
        self.tick(2)

    def scr(self):
        return self.m[SCR]

    def giant(self):
        """(ai_data[2], hp) of the first live giant Sentinel, else None."""
        for i in range(N_ENT):
            b = ENT + i * ENT_SIZE
            if self.m[b] and (self.m[b + 17 + 3] & 1) and self.m[b + 14]:
                return self.m[b + 17 + 2], self.m[b + 14]
        return None

    # Cart RAM goes through PyBoy's banked view, m[bank, addr], never the MBC
    # registers: poking those changes the cartridge under the game (#550).
    def sram_bytes(self, bank, n=64, addr=0xA000):
        return bytes(self.m[bank, addr + i] for i in range(n))

    def sram_seed0(self, pattern):
        for i, b in enumerate(pattern):
            self.m[0, 0xA000 + i] = b

    def row(self, y, x=0, n=20):
        return [self.m[0x9800 + y * 32 + x + i] for i in range(n)]

    def shows(self, y, x, text):
        return self.row(y, x, len(text)) == font_tiles(text)

    def rec(self):
        """The best-rush record, or None when blank / corrupt."""
        b = list(self.sram_bytes(3, 15, 0xA100))
        if b[0:2] != [ord("R"), ord("B")] or (0x5A + sum(b[:14])) & 0xFF != b[14]:
            return None
        le = lambda o, n: int.from_bytes(bytes(b[o:o + n]), "little")
        return dict(k=b[2], tag=b[3], time=le(4, 2), seed=le(6, 4),
                    tries=le(10, 2), clears=le(12, 2))

    def live_seed(self):
        return int.from_bytes(self.sram_bytes(3, 4, 0xA000 + 35), "little")

    def sram0(self):
        return self.m[0, 0xA000]


def start_rush(e):
    if e.until(lambda: e.scr() == TITLE, 3000) < 0:
        return False
    e.tick(20)
    before = e.sram0()
    e.tap("b")
    if e.until(lambda: e.scr() == BOSS, 600) < 0:
        return False
    check(e.m[RUSH_STATE] != 0, "rush_active set by title B")
    check(e.m[PL + PL_HP] == e.m[PL + PL_HP_MAX], "rush starts at full HP")
    e.tick(10)
    # The build screen's kit panel (#1708): the A mark, then the weapon's
    # name from column 5, all inside the frame (column 19 is its edge).
    check(e.shows(6, 2, "STARTING KIT") and e.shows(7, 1, "A")
          and e.row(7, 5, 1) != font_tiles(" ") and e.row(7, 18, 1) == font_tiles(" "),
          f"reveal: the A weapon heads the kit panel (row7={e.row(7)})")
    e.tap("a")
    return before


def kill_boss(e):
    # combat_defeat_enemy(): the giant leaves the table, the count advances.
    for i in range(N_ENT):
        b = ENT + i * ENT_SIZE
        if e.m[b] and (e.m[b + 17 + 3] & 1):
            e.m[b] = 0
    e.m[RS + RS_BB] = e.m[RS + RS_BB] + 1
    e.m[RS + RS_PENDING] = 1


def full_run():
    e = Emu()
    save_before = start_rush(e)
    check(save_before is not False, "title B -> loadout reveal")
    if save_before is False:
        return
    for k in range(9):
        n = e.until(lambda: e.scr() == ROOM and e.m[IS_BOSS] == 1, 900)
        e.tick(30)
        check(n >= 0, f"boss {k}: arena loaded")
        check(e.m[sym("_boss_hearts_left")] == 2, f"boss {k}: fresh heart allowance")
        check(e.m[RS + RS_ROOM] == BOSS_ROOMS[k],
              f"boss {k}: room_counter {e.m[RS + RS_ROOM]} == {BOSS_ROOMS[k]}")
        check(e.m[RS + RS_BB] == k, f"boss {k}: bosses_beaten {e.m[RS + RS_BB]}")
        g = e.giant()
        check(g is not None and g[0] == k, f"boss {k}: giant identity {g}")
        e.pb.screen.image.save(ROOT / f"tmp/rush_boss_{k}.png") if os.environ.get("RUSH_SHOTS") else None
        if k == 1:
            # The arena's far-east threshold (column 27, rows 8-9) opens
            # into the Riftwild once a campaign Colossus falls. A rush keeps
            # it sealed: walk into it through the whole post-kill beat.
            x = (ROOM_COLOSSUS_W_TILES - 1) * 8 - 18
            e.m[PL + 9], e.m[PL + 10] = x & 0xFF, x >> 8
            e.m[PL + 11], e.m[PL + 12] = 58, 0       # body on rows 8-9
        if k == 8:
            # #1910: 44% of his 220, then the rush's 70% and the hero's share
            # (20% before: 24 to 30 HP, gone in 25 seconds).
            hero = (100, 100, 90, 82, 80)[e.m[PL]]
            check(g[1] == 67 * hero // 100, f"fight 9 The Unnamer's HP {g[1]} == {67 * hero // 100}")
        kill_boss(e)
        if k == 1:
            e.pb.button_press("right")
            n = e.until(lambda: e.scr() != ROOM or e.m[RS + RS_WORLD], 700)
            e.pb.button_release("right")
            check(e.scr() == BOSS and not e.m[RS + RS_WORLD],
                  f"boss {k}: the far-east door stays shut in a rush "
                  f"(screen {e.scr()}, world {e.m[RS + RS_WORLD]})")
        else:
            n = e.until(lambda: e.scr() == BOSS, 400)
        check(n >= 0, f"boss {k}: post-kill beat -> intermission ({n} f)")
        e.tick(10)
        e.m[PL + PL_HP] = 1     # wounded: the intermission must heal to 60%
        e.tap("down")
        e.tap("a")
        e.until(lambda: e.scr() == ROOM, 300)
        hp, hmax = e.m[PL + PL_HP], e.m[PL + PL_HP_MAX]
        check(hp * 5 >= hmax * 3, f"boss {k}: healed to {hp}/{hmax} (>= 60%)")
    n = e.until(lambda: e.scr() == ROOM and e.m[HEXA_ON] == 1, 900)
    check(n >= 0, "fight 10 is Hexa Dragmar")
    e.tick(30)
    core = ENT + e.m[HEXA_CORE] * ENT_SIZE
    check(e.m[core + 14] == RUSH_FINALE_HP and e.m[core + 17 + 6] == RUSH_FINALE_HP,
          f"fight 10 Hexa HP {e.m[core + 14]} / bar max {e.m[core + 17 + 6]} == {RUSH_FINALE_HP}")
    # The first brood carries the rush share of its HP.
    n = e.until(lambda: any(e.m[HEXA_BROOD_SLOT + k] != 0xFF for k in range(3)), 600)
    check(n >= 0, "fight 10 summons a brood")
    if n >= 0:
        slot = next(e.m[HEXA_BROOD_SLOT + k] for k in range(3)
                    if e.m[HEXA_BROOD_SLOT + k] != 0xFF)
        b = ENT + slot * ENT_SIZE
        base = BROOD_BASE_HP[e.m[b + 17]]
        want = max(1, base * 35 // 100)
        check(e.m[b + 14] == want,
              f"fight 10 brood (enemy {e.m[b + 17]}) HP {e.m[b + 14]} == {want} of {base}")
    kill_boss(e)
    n = e.until(lambda: e.scr() == BOSS, 400)
    check(n >= 0, "Hexa kill -> results page")
    e.tick(30)
    e.tap("start")
    check(e.until(lambda: e.scr() == TITLE, 300) >= 0, "results START -> title")
    check(e.m[RUSH_STATE] == 0, "rush_active cleared on exit")
    check(e.sram0() == save_before, "suspend save untouched by the rush")
    rec = e.rec()
    check(rec is not None and rec["k"] == 10 and rec["tries"] == 1
          and rec["clears"] == 1 and rec["seed"] == e.live_seed(),
          f"record after a clear: {rec}")
    # Records points to the rush page; RIGHT opens it; B leaves.
    e.tick(20)
    e.tap("select")
    e.tick(60)
    check(e.shows(0, 6, "RECORDS") and e.shows(17, 0, "A HELP B BACK  RUSH"),
          "main records page points to the rush page")
    e.tap("right")
    e.tick(20)
    check(e.shows(0, 5, "BOSS RUSH") and e.shows(2, 7, "CLEARED"),
          f"rush records page shows the clear: row2={e.row(2)}")
    check(e.shows(12, 1, "RUSHES           1") and e.shows(13, 1, "CLEARS           1"),
          "rush records page counts rushes and clears")
    e.tap("b")
    e.tick(60)
    check(e.scr() == TITLE and e.shows(15, 4, "B  BOSS RUSH"),
          "B on the rush page returns to the title")
    e.pb.stop(save=False)


def death_run():
    e = Emu()
    # A campaign suspend save would sit in SRAM bank 0. Seed a marker so a
    # wipe on the rush death (the campaign's permadeath path) shows up.
    e.until(lambda: e.scr() == TITLE, 3000)
    marker = bytes((0x5A ^ i) for i in range(16))
    e.sram_seed0(marker)
    meta_before = e.sram_bytes(1)
    # SRAM bank 2 is the Riftwild terrain chart (#291); the rush keeps its
    # state in bank 3 and must never write the chart (#572).
    chart_before = e.sram_bytes(2, 160)
    if start_rush(e) is False:
        check(False, "death run: rush start")
        return
    e.until(lambda: e.scr() == ROOM and e.m[IS_BOSS] == 1, 900)
    e.tick(60)
    e.m[PL + PL_HP] = 0
    seen = set()
    for _ in range(900):
        e.tick()
        seen.add(e.scr())
        if e.scr() == BOSS:
            break
    check(e.scr() == BOSS, f"death -> rush results (screens seen {sorted(seen)})")
    check(11 not in seen, "death never shows GAME OVER")
    check(e.sram_bytes(0, 16) == marker,
          "rush death leaves SRAM bank 0 (campaign suspend) untouched")
    check(e.sram_bytes(1) == meta_before,
          "rush death leaves the campaign meta record untouched")
    check(e.sram_bytes(2, 160) == chart_before,
          "rush leaves SRAM bank 2 (Riftwild terrain chart) untouched")
    rec = e.rec()
    check(rec is not None and rec["k"] == 0 and rec["tries"] == 1
          and rec["clears"] == 0 and rec["seed"] == e.live_seed(),
          f"record after a first-fight death: {rec}")
    e.tick(30)
    e.tap("start")
    e.until(lambda: e.scr() == TITLE, 300)
    e.tick(20)
    e.tap("select")
    e.tick(60)
    e.tap("right")
    e.tick(20)
    check(e.shows(2, 7, "0 OF 10") and e.shows(3, 7, "FELL TO") and e.shows(4, 7, "HARKSTONE"),
          f"rush records page shows the death: row4={e.row(4)}")
    e.pb.stop(save=False)


def records_run():
    """A blank cart reads NO RUSH YET; A on that page starts a rush."""
    e = Emu()
    if e.until(lambda: e.scr() == TITLE, 3000) < 0:
        check(False, "records run: title")
        return
    # A blank cart RAM is 0xFF/0x00 garbage depending on the host: wipe the
    # record block to 0xFF so the checksum path, not luck, yields "empty".
    for i in range(16):
        e.m[3, 0xA100 + i] = 0xFF
    e.tick(20)
    e.tap("select")
    e.tick(60)
    e.tap("right")
    e.tick(20)
    check(e.scr() == TITLE and e.shows(5, 5, "NO RUSH YET"),
          f"blank record reads NO RUSH YET: row5={e.row(5)}")
    check(e.shows(16, 3, "A START A RUSH"), "rush records page offers A START")
    e.tap("a")
    check(e.until(lambda: e.scr() == BOSS, 600) >= 0 and e.m[RUSH_STATE] != 0,
          "Records > RIGHT > A starts a rush")
    e.pb.stop(save=False)


def pick_run():
    """The HERO row picks a hero in place, SELECT rerolls, and the record
    says so (#1727)."""
    e = Emu()
    if e.until(lambda: e.scr() == TITLE, 3000) < 0:
        check(False, "pick run: title")
        return
    e.tick(20)
    e.tap("b")
    e.until(lambda: e.scr() == BOSS, 600)
    e.tick(20)
    want = (e.m[PL] + 1) % 5
    page.pick_hero(e.pb, want)
    check(e.scr() == BOSS and e.m[PL] == want, f"PICK: hero is the one picked ({e.m[PL]} == {want})")
    check(e.m[RUSH_STATE] != 0, "PICK: still a rush")
    seed = e.live_seed()
    e.tap("select")
    e.tick(20)
    check(e.scr() == BOSS and e.live_seed() != seed and e.m[PL] == want,
          "REROLL: a new seed, the same hero, the same page")
    e.tap("a")
    n = e.until(lambda: e.scr() == ROOM and e.m[IS_BOSS] == 1, 900)
    check(n >= 0 and e.m[RS + RS_ROOM] == BOSS_ROOMS[0], "PICK: first arena loads")
    e.tick(60)
    e.m[PL + PL_HP] = 0
    e.until(lambda: e.scr() == BOSS, 900)
    e.tick(30)
    rec = e.rec()
    check(rec is not None and rec["tag"] == want | 0x80 | 0x20 | echo_bit(rec["seed"]) and rec["seed"] == e.live_seed(),
          f"the record is tagged hero {want}, PICKED and REROLL: {rec}")
    name = CLASS_NAMES[want]
    check(e.shows(15, 1, name + " PICKED") and e.shows(17, 14, "REROLL"),
          f"the results say so (row 15 {e.row(15)}, row 17 {e.row(17)})")
    e.tap("start")
    e.until(lambda: e.scr() == TITLE, 300)
    e.tick(20)
    e.tap("select")
    e.tick(60)
    e.tap("right")
    e.tick(20)
    check(e.shows(8, 1, "PICKED") and e.shows(8, 13, "REROLL"), "and so does the records page")
    e.pb.stop(save=False)


def echo_bit(seed):
    """RUSH_TAG_ECHO for a seed (seed_brings_echo, #1925)."""
    return 0x10 if (seed >> 13) & 63 < 8 else 0


def echo_run():
    """A rush with the Road Echo is marked, on the results and in Records, and
    still counts."""
    e = Emu()
    if e.until(lambda: e.scr() == TITLE, 3000) < 0:
        check(False, "echo run: title")
        return
    e.tick(20)
    e.tap("b")
    e.until(lambda: e.scr() == BOSS, 600)
    e.tick(20)
    for _ in range(60):
        if echo_bit(e.live_seed()):
            break
        e.tap("select")
        e.tick(20)
    check(echo_bit(e.live_seed()) and e.shows(6, 2, "KIT AND ECHO"), "ECHO: a kit with him, and it says so")
    hero = e.m[PL]
    e.tap("a")
    e.until(lambda: e.scr() == ROOM and e.m[IS_BOSS] == 1, 900)
    e.tick(60)
    e.m[PL + PL_HP] = 0
    e.until(lambda: e.scr() == BOSS, 900)
    e.tick(30)
    rec = e.rec()
    check(rec is not None and rec["tag"] & 0x1F == hero | 0x10 and rec["seed"] == e.live_seed(),
          f"ECHO: the record keeps the rush, and his mark: {rec}")
    check(e.shows(16, 15, "ECHO"), f"ECHO: the results say so {e.row(16)}")
    e.tap("start")
    e.until(lambda: e.scr() == TITLE, 300)
    e.tick(20)
    e.tap("select")
    e.tick(60)
    e.tap("right")
    e.tick(20)
    check(e.shows(7, 18 - 4 - len(CLASS_NAMES[hero]), CLASS_NAMES[hero] + " ECHO"),
          f"ECHO: and so does the records page {e.row(7)}")
    e.pb.stop(save=False)


def random_run():
    """A run rerolled on RANDOM is REROLL, never PICKED (#1734)."""
    e = Emu()
    if e.until(lambda: e.scr() == TITLE, 3000) < 0:
        check(False, "random run: title")
        return
    e.tick(20)
    e.tap("b")
    e.until(lambda: e.scr() == BOSS, 600)
    e.tick(20)
    check(e.shows(13, 7, "RANDOM"), f"the HERO row opens on RANDOM {e.row(13)}")
    # Lock a hero, then let go again: only the final choice counts.
    page.pick_hero(e.pb, (e.m[PL] + 2) % 5)
    page.random_hero(e.pb)
    e.tap("select")
    e.tick(20)
    hero = e.m[PL]
    e.tap("a")
    e.until(lambda: e.scr() == ROOM and e.m[IS_BOSS] == 1, 900)
    e.tick(60)
    check(e.m[PL] == hero, "the hero on the page is the one who fights")
    e.m[PL + PL_HP] = 0
    e.until(lambda: e.scr() == BOSS, 900)
    e.tick(30)
    rec = e.rec()
    check(rec is not None and rec["tag"] == hero | 0x20 | echo_bit(rec["seed"]),
          f"RANDOM: the record is hero {hero} and REROLL, not PICKED: {rec}")
    check(e.row(15, 1, 14) == font_tiles(CLASS_NAMES[hero].ljust(14))
          and e.shows(17, 14, "REROLL"), f"and the results say so {e.row(15)}")
    e.pb.stop(save=False)


def main():
    (ROOT / "tmp").mkdir(exist_ok=True)
    full_run()
    death_run()
    pick_run()
    random_run()
    echo_run()
    records_run()
    if FAIL:
        print(f"\n{len(FAIL)} FAILED")
        sys.exit(1)
    print("\nboss rush: all checks passed")


if __name__ == "__main__":
    main()
