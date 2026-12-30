#!/usr/bin/env python3
"""Expected stat curve for a thorough Normal run (#1268).

The balance sweep's stage states model only the guaranteed build (one boss
relic and Iron Heart a stage), so they cannot show how fast stats actually
climb: kill drops, vaults, boons, shops and villages do that. This model
plays the live sources forward, stage by stage, as a Monte Carlo over the
random ones, and reports each stat as a percent of its cap.

It reads the tuned numbers from the source, not from a copy:
  src/game/stat_curve.h          kill-drop bands, prices, taper bands
  src/game/treasure_guard.c      each class's relic pool
  content/src/items.rs           what each stat item grants
  content/src/classes.rs         class base stats
so test_stat_curve.py fails if a change re-inflates the curve.

Assumptions (estimates):
  kills and boons per stage and the Riftwild leg after each region come from
            sim_stat_drop_curve.py (the ATK/SPD oracle), so both agree.
  VAULTS    hidden vaults found a dungeon (each cell 3/32, at most 4).
  Everything affordable is bought; the coin column says if that held.

Max HP is #1276's (heart sources) and is not modelled here.

    python3 scripts/balance_stat_curve.py              # table, every class
    python3 scripts/balance_stat_curve.py --json out   # median build per stage
"""
from __future__ import annotations

import argparse
import json
import random
import re
import statistics
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import sim_stat_drop_curve as oracle  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STAGES = 9
CLASSES = ("wolfkin", "sauran", "corvin", "picsean", "vespine")
CAP = {"atk": 15, "def": 10, "lck": 10, "spd": 12, "mp": 20, "hp": 16}
VAULTS = 1.5
COIN_SINK = 40   # hearts, antidotes, tools and charts bought a stage
ITEM_IDS = {"IRON_HEART": 10, "SPEED_RING": 11, "POWER_STONE": 12,
            "TOUGH_SKIN": 13, "LUCKY_COIN": 14, "MANA_GEM": 15,
            "WARD_CHARM": 16, "SWIFT_FANG": 17, "HUNTERS_EYE": 18,
            "BLOOD_SIGIL": 19}
# Which boon a player takes from its pair: the first stat a build wants.
BOON_PREF = (13, 16, 14, 15, 10, 22)  # Tough Skin first; a tool last


def vault_orbs() -> tuple[bool, bool]:
    """(hidden vault, Riftwild vault) still pay a weighted stat orb? #1276
    turns both into hearts; read procgen.c rather than assume either way."""
    src = (ROOT / "src/game/procgen.c").read_text()
    call = "pickup_roll_stat_relic()"
    # The Riftwild hoard: from its world-mode vault branch to the wayfarer.
    m = re.search(r"world_mode && world_kind == ZELDA_CELL_VAULT\)(.*?)pickup_spawn_wayfarer",
                  src, re.S)
    if not m:
        raise SystemExit("procgen.c: Riftwild vault branch not found")
    rift = call in m.group(1)
    hidden = src.count(call) - (1 if rift else 0) > 0
    return hidden, rift


def hidden_first_heart() -> bool:
    """#1276 option B: a region's first hidden vault pays a heart container
    in place of its stat item."""
    return "RUN_HIDDEN_HEART_TAKEN()" in (ROOT / "src/game/procgen.c").read_text()


def header_consts(path: Path) -> dict[str, int]:
    out = {}
    for m in re.finditer(r"#define\s+(\w+)\s+\(?(\d+)u?\)?", path.read_text()):
        out[m.group(1)] = int(m.group(2))
    return out


def item_stats() -> dict[int, dict[str, int]]:
    src = (ROOT / "content/src/items.rs").read_text()
    out = {}
    for const, idx in ITEM_IDS.items():
        m = re.search(rf"pub const {const}: Item = Item \{{(.*?)\n\}};", src, re.S)
        if not m:
            raise SystemExit(f"items.rs: no {const}")
        gains = {}
        for s, d in re.findall(r"stat: Stat::(\w+), delta: (-?\d+)", m.group(1)):
            gains[s.lower()] = gains.get(s.lower(), 0) + int(d)
        out[idx] = gains
    return out


def class_bases() -> dict[str, dict[str, int]]:
    src = (ROOT / "content/src/classes.rs").read_text()
    out = {}
    for name in CLASSES:
        m = re.search(rf'name:\s*"{name}".*?BaseStats\s*\{{(.*?)\}}', src, re.S | re.I)
        if not m:
            raise SystemExit(f"classes.rs: no {name}")
        body = m.group(1)
        base = {}
        for key, stat in (("atk", "atk"), ("def", "def"), ("spd", "spd"), ("mp_max", "mp"),
                          ("hp_max", "hp")):
            v = re.search(rf"\b{key}:\s*(\d+)", body)
            base[stat] = int(v.group(1)) if v else 0
        base["lck"] = 0
        out[name] = base
    return out


def boon_pool() -> tuple[int, ...]:
    src = (ROOT / "src/game/pickup_stat_relic.c").read_text()
    m = re.search(r"boon_pool\[\w*\]\s*=\s*\{([^}]*)\}", src)
    if not m:
        raise SystemExit("pickup_stat_relic.c: boon_pool not found")
    return tuple(int(x) for x in m.group(1).split(","))


def orb_iron_heart() -> bool:
    """#1276 zeroes the orb's Iron Heart weight outside Boss Rush."""
    src = (ROOT / "src/game/pickup_stat_relic.c").read_text()
    return not re.search(r"w\[0\]\s*=\s*0\s*;", src)


def class_pools() -> list[tuple[int, int, int]]:
    src = (ROOT / "src/game/treasure_guard.c").read_text()
    m = re.search(r"\{\s*(\{\d+,\d+,\d+\}(?:,\s*\{\d+,\d+,\d+\}){4})\s*\}", src.replace(" ", ""))
    if not m:
        raise SystemExit("treasure_guard.c: class relic pools not found")
    return [tuple(int(x) for x in g) for g in re.findall(r"\{(\d+),(\d+),(\d+)\}", m.group(1))]


class Hero:
    def __init__(self, base, items, k, iron=True):
        self.iron = iron
        self.base = dict(base)
        self.s = dict(base)
        self.items = items
        self.k = k
        self.coins = 0
        self.src = "?"
        self.by_src = {}
        self.hidden_heart_due = False

    def gain(self, idx):
        for stat, d in self.items.get(idx, {}).items():
            if stat in CAP:
                before = self.s[stat]
                self.s[stat] = max(0, min(CAP[stat], self.s[stat] + d))
                key = (self.src, stat)
                self.by_src[key] = self.by_src.get(key, 0) + self.s[stat] - before

    def weighted_orb(self, rng):
        k = self.k
        atk_r = self.s["atk"] - self.base["atk"]
        spd_r = self.s["spd"] - self.base["spd"]
        full, mid, high = k["W_FULL"], k["W_MID"], k["W_HIGH"]
        atk_w = high if atk_r >= k["ATK_HIGH"] else mid if atk_r >= k["ATK_MID"] else full
        spd_w = high if self.s["spd"] >= k["SPD_ABS_HIGH"] else mid if spd_r >= k["SPD_EARNED_MID"] else full
        lck_w = high if self.s["lck"] >= k["LCK_HIGH"] else mid if self.s["lck"] >= k.get("LCK_MID", 99) else full
        def_w = high if self.s["def"] >= k.get("DEF_HIGH", 99) else mid if self.s["def"] >= k.get("DEF_MID", 99) else full
        w = [full] * 10
        if not self.iron:
            w[0] = 0
        w[1] = spd_w
        w[2] = atk_w
        w[3] = def_w
        w[4] = lck_w
        w[6] = min(def_w, lck_w)
        w[8] = lck_w
        w[9] = atk_w
        w[7] = 0 if (atk_w <= high or spd_w <= high) else min(atk_w, spd_w)
        r = rng.randrange(256)
        total = sum(w)
        slot = (r * total) >> 8
        acc = 0
        for i, wi in enumerate(w):
            acc += wi
            if slot < acc:
                return 10 + i
        return 10

    def boon_taper(self, idx):
        """pickup_stat_relic.c boon_tapered(): a relic whose stat is past its
        mid band is offered as BOON_TAPER_ITEM (a Mana Gem) instead."""
        k = self.k
        if "BOON_TAPER_ITEM" not in k:
            return idx
        g = self.items[idx]
        # Lucky Coin and Hunter's Eye (LCK only) taper at BOON_LCK_TAPER;
        # Ward Charm at the DEF or LCK mid band.
        lck_at = k.get("BOON_LCK_TAPER", k["LCK_MID"]) if set(g) == {"lck"} else k["LCK_MID"]
        past = (("def" in g and self.s["def"] >= k["DEF_MID"])
                or ("lck" in g and self.s["lck"] >= lck_at)
                or ("atk" in g and self.s["atk"] >= self.base["atk"] + k["ATK_MID"]))
        return k["BOON_TAPER_ITEM"] if past else idx

    def past_high(self, idx):
        """pickup_relic_past_high(): every stat the relic grants is past its
        high band (or capped)."""
        k = self.k
        g = {st: d for st, d in self.items.get(idx, {}).items() if st in CAP and d > 0}
        if not g:
            return False
        def past(st):
            if self.s[st] >= CAP[st]:
                return True
            if st == "atk":
                return self.s["atk"] >= self.base["atk"] + k["ATK_HIGH"]
            if st == "def":
                return self.s["def"] >= k["DEF_HIGH"]
            if st == "lck":
                return self.s["lck"] >= k["LCK_HIGH"]
            return False
        return all(past(st) for st in g)

    def room_left(self, idx):
        """Eighths of headroom left in the relic's emptiest stat, the C's
        integer test: (cap - stat) * 8 / cap. 0 if it grants nothing."""
        best = 0
        for st, d in self.items.get(idx, {}).items():
            if st in CAP and d > 0:
                best = max(best, (CAP[st] - self.s[st]) * 8 // CAP[st])
        return best

    def class_relic(self, pool, roll):
        """pickup_farfold_relic_for_class(): of the class pool, starting at the
        roll, the relic whose stat has the most room left (#1268). Ties keep
        the roll's order. Iron Heart's room is max-HP headroom."""
        if not self.k.get("steer"):
            return pool[roll % 3]
        best, best_room = pool[roll % 3], -1
        for step in range(3):
            idx = pool[(roll + step) % 3]
            r = self.room_left(idx)
            if r > best_room:
                best, best_room = idx, r
        return best

    def boon_pair(self, pool, a):
        n = len(pool)
        first = self.boon_taper(pool[a % n])
        second = self.boon_taper(pool[(a + 1) % n])
        if first == second:                      # no choice of two equals
            second = self.k["BOON_TAPER_ALT"]    # a Pack tool charge
        return first, second

    def wildcard(self, rng):
        fate = rng.randrange(8)
        if fate == 0:
            if self.s["atk"] < CAP["atk"]:
                self.s["atk"] += 1
                self.by_src[("wildcard", "atk")] = self.by_src.get(("wildcard", "atk"), 0) + 1
            else:
                self.coins += 15
        elif fate == 3:
            self.s["lck"] = min(CAP["lck"], self.s["lck"] + 1)
        elif fate == 1:
            self.coins += 25


def binomial(rng, n, p):
    return sum(rng.random() < p for _ in range(n))


def run_once(cls_i, name, bases, items, pools, k, rng, vaults_pay, boons_pool, iron):
    h = Hero(bases[name], items, k, iron)
    out = []
    orb_p = k["STAT_ORB_DROP_NORMAL"] / 256
    wild_p = k["WILDCARD_DROP_NORMAL"] / 256
    coin_p = k["COIN_DROP_NORMAL"] / 256
    for stage in range(STAGES):
        kills = oracle.expected_combat_kills(stage)
        if stage % 3 == 2:                       # the region's Riftwild leg
            kills += oracle.expected_riftwild_kills(stage // 3)
        h.src = 'kill-orb'
        for _ in range(binomial(rng, kills, orb_p)):
            h.gain(h.weighted_orb(rng))
        h.src = 'wildcard'
        for _ in range(binomial(rng, kills, wild_p)):
            h.wildcard(rng)
        h.coins += binomial(rng, kills, coin_p)
        h.src = 'vault'
        vaults = int(VAULTS) + (rng.random() < VAULTS % 1)
        if stage % 3 == 0:
            h.hidden_heart_due = vaults_pay[2]
        for _ in range(vaults):
            if h.hidden_heart_due:
                h.hidden_heart_due = False
                h.s["hp"] = min(CAP["hp"], h.s["hp"] + 2)
            elif vaults_pay[0]:
                h.gain(h.weighted_orb(rng))
            h.coins += 13
        h.src = 'riftwild'
        if stage % 3 == 2:                       # this region's Riftwild vault
            if vaults_pay[1]:
                h.gain(h.weighted_orb(rng))
            h.coins += 10
        if stage == 0:                           # discovery island Mana Gem
            h.gain(15)
        if stage == 2:                           # Crux: an unweighted orb
            h.gain(10 + rng.randrange(10))
        h.src = 'boon'
        mean = oracle.expected_boons(stage)
        boons = int(mean) + (rng.random() < mean % 1)
        for _ in range(boons):
            pair = h.boon_pair(boons_pool, rng.randrange(len(boons_pool)))
            h.gain(min(pair, key=BOON_PREF.index))
        if stage in (1, 4, 7):                   # #1276: a heart a region
            h.s["hp"] = min(CAP["hp"], h.s["hp"] + 2)
        h.src = 'colossus'
        h.coins += 10                            # Colossus coins
        h.coins = max(0, h.coins - COIN_SINK)
        if stage < STAGES - 1:
            h.gain(h.class_relic(pools[cls_i], rng.randrange(3)))  # Colossus relic
        h.src = 'shop'
        # The dungeon merchant's class relic and build shelf.
        if (stage % k.get("SHOP_RELIC_EVERY", 1) == k.get("SHOP_RELIC_EVERY", 1) - 1
                and h.coins >= k["PRICE_SHOP_RELIC"]):
            h.coins -= k["PRICE_SHOP_RELIC"]
            h.gain(h.class_relic(pools[cls_i], rng.randrange(3)))
        shelf = rng.randrange(6)
        if shelf == 0 and h.coins >= k["PRICE_SHELF_VAMP"]:
            h.coins -= k["PRICE_SHELF_VAMP"]
            h.gain(19)
        elif shelf == 1 and h.coins >= k["PRICE_SHELF_GLASS"]:
            h.coins -= k["PRICE_SHELF_GLASS"]
            h.s["atk"] = min(CAP["atk"], h.s["atk"] + 2)
            h.s["spd"] = min(CAP["spd"], h.s["spd"] + 1)
        h.src = 'village'
        if stage in (2, 5):                      # the village after stages 3 and 6
            for price, idx in ((k["PRICE_VILLAGE_FORGE"], 12),
                               (k["PRICE_VILLAGE_VAMP"], 19),
                               (k["PRICE_VILLAGE_RUNE"], 15)):
                if h.coins >= price:
                    h.coins -= price
                    h.gain(idx)
        out.append(dict(h.s, coins=h.coins))
    out.append(h.by_src)
    return out


def at(values, q):
    """The q-quantile of sorted values; 0.5 is statistics.median's answer."""
    if q == 0.5:
        return statistics.median(values)
    return values[min(len(values) - 1, int(q * len(values)))]


def model(trials=400, seed=1268, root=None, header=None, quantile=0.5):
    """Stats per class after each stage, at `quantile` of the runs (0.5: the median). root: the source tree to read
    (default this one); header: its stat_curve.h, for a tree without one."""
    global ROOT
    saved = ROOT
    if root is not None:
        ROOT = Path(root).resolve()
    try:
        return _model(trials, seed, header, quantile)
    finally:
        ROOT = saved


def _model(trials, seed, header, quantile=0.5):
    k = header_consts(Path(header) if header else ROOT / "src/game/stat_curve.h")
    # Class relics steer by headroom where the C does (#1268), read from it.
    k["steer"] = "pickup_relic_room" in (ROOT / "src/game/treasure_guard.c").read_text()
    items, bases, pools = item_stats(), class_bases(), class_pools()
    boons_pool, iron, pay = boon_pool(), orb_iron_heart(), vault_orbs() + (hidden_first_heart(),)
    rng = random.Random(seed)
    result = {}
    for ci, name in enumerate(CLASSES):
        runs = [run_once(ci, name, bases, items, pools, k, rng, pay, boons_pool, iron) for _ in range(trials)]
        per_stage = []
        for stage in range(STAGES):
            row = {stat: at(sorted(r[stage][stat] for r in runs), quantile) for stat in CAP}
            row["coins"] = statistics.median(r[stage]["coins"] for r in runs)
            row["pct"] = {stat: round(100 * row[stat] / CAP[stat]) for stat in CAP}
            # The headline: mean percent of cap over the combat stats.
            row["pct_combat"] = round(statistics.mean(
                100 * row[s] / CAP[s] for s in ("atk", "def", "lck")))
            per_stage.append(row)
        src = {}
        for r in runs:
            for key, v in r[STAGES].items():
                src[key] = src.get(key, 0) + v / len(runs)
        result[name] = {"base": bases[name], "after_stage": per_stage,
                        "sources": {f"{a}:{b}": round(v, 2) for (a, b), v in sorted(src.items())}}
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--trials", type=int, default=400)
    ap.add_argument("--json", type=Path)
    ap.add_argument("--sources", action="store_true", help="whole-run stat points by source")
    a = ap.parse_args()
    res = model(a.trials)
    print(f"source: vault stat orbs (hidden, Riftwild) {vault_orbs()}, boon pool {boon_pool()}, "
          f"orb Iron Heart {orb_iron_heart()}")
    for name, r in res.items():
        print(f"{name:8} base {r['base']}")
        print("  stage  atk def lck spd  mp  | %atk %def %lck  combat%  coins")
        for s, row in enumerate(r["after_stage"], 1):
            p = row["pct"]
            print(f"  {s:5}  {row['atk']:3.0f} {row['def']:3.0f} {row['lck']:3.0f} "
                  f"{row['spd']:3.0f} {row['mp']:3.0f}  | {p['atk']:4} {p['def']:4} "
                  f"{p['lck']:4}  {row['pct_combat']:6}  {row['coins']:5.0f}")
    if a.sources:
        for name, r in res.items():
            print(name, r["sources"])
    if a.json:
        a.json.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
