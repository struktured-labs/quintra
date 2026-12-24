#!/usr/bin/env python3
"""Boss Rush never offers a unique gift twice (#1735).

A B tool (45..48), a weapon (Rift Flail 30, Astral Spear 31) and a
Worldglass relic (Blast Seed 43, Rift Lens 44) come once a rush. The rush
forgot a weapon as soon as another replaced it, and offered the relics to a
full Pack that lost them, so both came round again.

From one save state on the first kill, just before its draft, each case
sets what the hero holds, rolls the draft from many RNG states and reads the
three cards back from the rush's SRAM block:

  1. control: with nothing held, every special turns up, Pack tools included;
  2. each unique gift held: it is on no card, and the Pack tools still are;
  3. the same once it is gone from hand: taken through the real gift page,
     then replaced (a weapon) or out of the Pack (a relic);
  4. a full Pack: no Worldglass relic, which it could not carry;
  5. a unique gift that lands after the draft and before the page opens: its
     card is a relic by the time the page shows it;
  6. a new kit starts clean.

content/src/rush_ref.rs checks the same rule over all 65,536 seeds.

  uv run --with pyboy python scripts/test_rush_gift_unique.py
"""
import io
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_boss_rush as tb  # noqa: E402
from test_boss_rush import (BOSS, IS_BOSS, PL, ROOM, Emu, check, kill_boss,  # noqa: E402
                            start_rush)

PL_WEAPON, PL_INV, PL_WAYGEAR = 21, 24, 44
SAV, SAV_K, SAV_OFFER, SAV_RS, SAV_HAD = 0xA000, 1, 6, 31, 44   # bank 3
UNIQUE = {30: "Rift Flail", 31: "Astral Spear", 43: "Blast Seed", 44: "Rift Lens",
          45: "Boomerang", 46: "Hookshot", 47: "Morningstar", 48: "Bomb Bag"}
TOOLS = {40, 41, 42}
SPECIALS = [30, 31, 45, 46, 47, 48, 40, 41, 42, 43, 44]     # rush_specials[]
ROLLS = 150
FULL = [20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 40, 40, 41, 41, 42, 42]


class Draft:
    def __init__(self):
        self.e = e = Emu()
        self.m = e.m
        self.rng = random.Random(1735)
        assert start_rush(e) is not False, "no rush"
        e.until(lambda: e.scr() == ROOM and e.m[IS_BOSS] == 1, 900)
        e.tick(30)
        self.snap = self.before_next_draft()

    def sav(self, off, n=None):
        b = self.e.sram_bytes(3, n or 1, SAV + off)
        return list(b) if n else b[0]

    def poke(self, off, data):
        for i, b in enumerate(data):
            self.m[3, SAV + off + i] = b

    def hold(self, ids=(), pack=None):
        """The hero with exactly these gifts, and no memory of others."""
        m = self.m
        m[PL + PL_WAYGEAR] = sum(0x10 << (i - 45) for i in ids if i >= 45)
        m[PL + PL_WEAPON] = 20 if 30 in ids else 21 if 31 in ids else m[PL]
        inv = pack if pack is not None else [i for i in ids if i in (43, 44)]
        for j in range(16):
            m[PL + PL_INV + j] = inv[j] if j < len(inv) else 0xFF
        self.poke(SAV_HAD, (0, 0))

    def load(self, snap=None):
        snap = snap or self.snap
        snap.seek(0)
        self.e.pb.load_state(snap)

    def roll(self, k=5):
        self.poke(SAV_K, (k,))
        self.poke(SAV_RS, (self.rng.getrandbits(32) | 1).to_bytes(4, "little"))
        assert self.e.until(lambda: self.sav(SAV_K) == k + 1, 30) >= 0, "the draft did not roll"
        self.e.tick()                           # the block is stored in one go
        return self.sav(SAV_OFFER, 3)

    def many(self, setup, snap=None, n=ROLLS):
        seen = set()
        for _ in range(n):
            self.load(snap)
            setup()
            offer = self.roll()
            check_distinct(offer)
            seen.update(offer)
        return seen

    def page(self):
        e = self.e
        assert e.until(lambda: e.scr() == BOSS, 500) >= 0, "no gift page"
        e.until(lambda: (e.m[0xFF40] & 0x80) and e.row(3, 1, 1) == [96], 90)
        e.tick(10)

    def take(self, gid):
        """Put gid on card 3 of the open page and take it: on to the fight."""
        e = self.e
        self.poke(SAV_OFFER + 2, (gid,))
        e.tap("down")
        e.tap("down")
        e.tick(4)
        e.tap("a")
        assert e.until(lambda: e.scr() == ROOM and e.m[IS_BOSS] == 1, 900) >= 0
        e.tick(30)

    def before_next_draft(self):
        """A snapshot as the kill lands: its draft is a tick or two away. Not
        the last frame before it, which can fall inside the roll, after the
        SRAM block was read: a poke there is overwritten."""
        kill_boss(self.e)
        snap = io.BytesIO()
        self.e.pb.save_state(snap)
        return snap


def check_distinct(offer):
    if len(set(offer)) != 3:
        check(False, f"a draft repeats a card: {offer}")


def main():
    d = Draft()
    m = d.m

    seen = d.many(lambda: d.hold(), n=400)
    check(set(SPECIALS) <= seen, f"control: every special turns up "
          f"(missing {sorted(set(SPECIALS) - seen)})")

    for gid, name in UNIQUE.items():
        seen = d.many(lambda: d.hold([gid]))
        check(gid not in seen, f"{name} ({gid}) held: never offered in {ROLLS} drafts")
        check(TOOLS <= seen, f"{name} held: the Pack tools still are (saw {sorted(seen & TOOLS)})")
    seen = d.many(lambda: d.hold([30, 43, 44, 45, 46, 47, 48]))
    check(not (seen & (set(UNIQUE) - {31})), f"all but the Spear held: none offered "
          f"(saw {sorted(seen & set(UNIQUE))})")

    # Had, then gone from hand.
    for gid, other in ((30, 31), (31, 30), (43, None), (44, None), (47, None)):
        d.load()
        d.hold()
        d.roll(k=3)
        d.page()
        d.take(gid)
        if other:
            kill_boss(d.e)
            d.page()
            d.take(other)
            check(m[PL + PL_WEAPON] == (21 if other == 31 else 20), f"{UNIQUE[other]} replaced it")
        elif gid < 45:
            check(gid in [m[PL + PL_INV + i] for i in range(16)], f"{UNIQUE[gid]} is in the Pack")
        snap = d.before_next_draft()

        def gone():
            for i in range(16):                  # out of the Pack
                if m[PL + PL_INV + i] == gid:
                    m[PL + PL_INV + i] = 0xFF
        seen = d.many(gone, snap)
        bad = seen & ({gid, other} - {None})
        check(not bad, f"{UNIQUE[gid]} taken, then {'swapped' if other else 'played on'}: "
              f"never offered again (saw {sorted(bad)})")

    seen = d.many(lambda: d.hold(pack=FULL))
    check(not (seen & {43, 44}), f"full Pack: no relic it cannot carry (saw {sorted(seen & {43, 44})})")
    check(TOOLS <= seen, "full Pack: the Pack tools stay in the draft")

    # Owned between the draft and the page.
    for gid in (31, 43, 47):
        d.load()
        d.hold()
        first = d.roll()
        d.poke(SAV_OFFER + 2, (gid,))
        if gid >= 45:
            m[PL + PL_WAYGEAR] |= 0x10 << (gid - 45)
        elif gid == 31:
            m[PL + PL_WEAPON] = 21
        else:
            m[PL + PL_INV] = gid
        d.page()
        offer = d.sav(SAV_OFFER, 3)
        check(offer[:2] == first[:2] and gid not in offer and 20 <= offer[2] <= 29
              and len(set(offer)) == 3,
              f"{UNIQUE[gid]} gained before the page: card 3 is a relic ({offer})")
    d.e.pb.stop(save=False)

    # A new kit forgets the last one's gifts.
    e = Emu()
    assert e.until(lambda: e.scr() == tb.TITLE, 3000) >= 0
    e.tick(20)
    e.tap("b")
    e.until(lambda: e.scr() == BOSS, 600)
    e.tick(40)
    for i in (0, 1):
        e.m[3, SAV + SAV_HAD + i] = 0xFF
    e.tap("select")                              # reroll the kit
    e.tick(60)
    had = int.from_bytes(e.sram_bytes(3, 2, SAV + SAV_HAD), "little")
    kit = sum(1 << SPECIALS.index(i) for i in range(45, 49)
              if e.m[PL + PL_WAYGEAR] & (0x10 << (i - 45)))
    kit |= {20: 1, 21: 2}.get(e.m[PL + PL_WEAPON], 0)
    check(had & ~kit == 0, f"a rerolled kit starts clean (had {had:#05x}, kit {kit:#05x})")
    e.pb.stop(save=False)

    if tb.FAIL:
        print(f"\n{len(tb.FAIL)} FAILED: " + " | ".join(tb.FAIL)[:400])
        sys.exit(1)
    print("\nrush gift unique: all checks passed")


if __name__ == "__main__":
    main()
