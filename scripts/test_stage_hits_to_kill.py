#!/usr/bin/env python3
"""#2104: an ordinary enemy never gets easier to kill from one stage to the next.

STAGE_HP_QUARTERS had stage 2 (Verdant Hollow) at 1/2 while stage 1 was at
3/4 plus a Normal-only +1, so every Verdant Hollow body had less HP than the
same species in Crystal Caverns. Carmelo's Vespine (beta261) one-shot 100% of
stage 2's ordinary enemies after 1.84 hits a kill in stage 1.

This models enemy_curve_room_body (enemy_curve.c) from the source tree's own
numbers, no ROM needed:
  src/game/stat_curve.h     STAGE_HP_QUARTERS
  content/src/enemies.rs    species HP and weakness
  content/src/stages.rs     each stage's enemy pool
  content/src/classes.rs    class base ATK and starter weapon
  content/src/items.rs      weapon damage
and a primary hit as combat_shot_hit.c lands it: weapon damage + ATK, then
+half (and +1 for Vespine) on an elemental weakness. Crits, Surge and forms
are left out: they scale both stages alike.

Checks, on Normal, for every hero and in both skirmish and non-skirmish rooms:
 1. Per species at base stats: hits-to-kill never falls from a stage to the
    next over stages 1-6 (the ramp up to Shadow Keep's 2.25x peak; stages 7-8
    step down on purpose, because the late hit floor makes their rooms cost
    hearts, see stat_curve.h).
 2. Pool-weighted at base stats, stage 2 is on par with stage 1: at least
    POOL_PAR of stage 1's mean hits-to-kill (stage 2's pool has no 30-HP
    Shard Crab or Facet Ram, so a per-species match leaves it a shade under).
 3. For a hero who grew in stage 1 (the balance model's median ATK after
    stage 1, balance_stat_curve.py), at most ONE_SHOT_MAX of stage 2's pool
    dies to one primary hit. The old table one-shot 83% of it.
On main before #2104 checks 1 and 3 fail at stage 1 -> 2 for every hero.
"""
from __future__ import annotations

import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import balance_stat_curve as bsc  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CLASSES = bsc.CLASSES
CLASS_ELEMENT = (1, 4, 8, 2, 16)        # room.c class_element
VESPINE = 4
RAMP_STAGES = 6                          # stages 1..6 must not fall
POOL_PAR = 0.95
ONE_SHOT_MAX = 1 / 3


def quarters(header: Path | None = None) -> list[int]:
    src = (header or ROOT / "src/game/stat_curve.h").read_text()
    m = re.search(r"#define\s+STAGE_HP_QUARTERS\s*\{([^}]*)\}", src)
    if not m:
        raise SystemExit("stat_curve.h: no STAGE_HP_QUARTERS")
    q = [int(v) for v in m.group(1).split(",")]
    assert len(q) == 9, q
    return q


def enemy_ids() -> dict[str, int]:
    src = (ROOT / "content/src/ids.rs").read_text()
    return {n: int(v) for n, v in
            re.findall(r"pub const (ENEMY_\w+):\s*EnemyId = EnemyId::new\((\d+)\)", src)}


def enemy_stats() -> dict[int, tuple[int, int]]:
    """enemy id -> (hp, weakness)."""
    ids = enemy_ids()
    src = (ROOT / "content/src/enemies.rs").read_text()
    out = {}
    for m in re.finditer(r"pub const \w+: Enemy = Enemy \{(.*?)\n\};", src, re.S):
        body = m.group(1)
        eid = re.search(r"\bid:\s*(ENEMY_\w+)", body)
        hp = re.search(r"\bhp:\s*(\d+)", body)
        wk = re.search(r"\bweakness:\s*(0x[0-9a-fA-F]+|\d+)", body)
        if eid and hp and wk:
            out[ids[eid.group(1)]] = (int(hp.group(1)), int(wk.group(1), 0))
    return out


def stage_pools() -> list[list[tuple[int, int]]]:
    src = (ROOT / "content/src/stages.rs").read_text()
    pools = [[(int(a), int(b)) for a, b in re.findall(r"\((\d+),\s*(\d+)\)", p)]
             for p in re.findall(r"enemy_pool:\s*&\[(.*?)\]", src, re.S)]
    assert len(pools) == 9, len(pools)
    return pools


def class_weapons() -> dict[str, tuple[int, int]]:
    """class -> (base ATK, starter weapon damage)."""
    ids = {n: int(v) for n, v in re.findall(
        r"pub const (ITEM_\w+):\s*ItemId = ItemId::new\((\d+)\)",
        (ROOT / "content/src/ids.rs").read_text())}
    items = (ROOT / "content/src/items.rs").read_text()
    weapon_dmg = {}
    for m in re.finditer(r"pub const \w+: Item = Item \{(.*?)\n\};", items, re.S):
        iid = re.search(r"\bid:\s*(ITEM_\w+)", m.group(1))
        dmg = re.search(r"ItemKind::Weapon \{[^}]*\bdamage:\s*(\d+)", m.group(1))
        if iid and dmg:
            weapon_dmg[ids[iid.group(1)]] = int(dmg.group(1))
    classes = (ROOT / "content/src/classes.rs").read_text()
    bases = bsc.class_bases()
    out = {}
    for name in CLASSES:
        m = re.search(rf'name:\s*"{name}".*?starter_weapon:\s*(ITEM_\w+)', classes, re.S | re.I)
        if not m:
            raise SystemExit(f"classes.rs: no starter weapon for {name}")
        out[name] = (bases[name]["atk"], weapon_dmg[ids[m.group(1)]])
    return out


def curve_hp(base: int, stage: int, q: list[int], skirmish: bool) -> int:
    """enemy_curve_room_body on Normal; stage is 0-based (bosses_beaten)."""
    hp = max(1, min(255, (base * q[min(stage, 8)] + 2) >> 2))
    hp += 1 + (stage >> 1)
    if stage == 0:
        hp += 1
    if not skirmish:
        hp += 1
    return min(255, hp)


def hit(ci: int, atk: int, weapon: int, weakness: int) -> int:
    dmg = weapon + atk
    if CLASS_ELEMENT[ci] & weakness:
        dmg += (dmg + 1) >> 1
        if ci == VESPINE:
            dmg += 1
    return max(1, dmg)


def hits(ci, atk, weapon, eid, stage, q, skirmish, stats):
    base, weak = stats[eid]
    return math.ceil(curve_hp(base, stage, q, skirmish) / hit(ci, atk, weapon, weak))


def pool_mean(ci, atk, weapon, stage, q, skirmish, stats, pools):
    pool = pools[stage]
    total = sum(w for _, w in pool)
    return sum(w * hits(ci, atk, weapon, e, stage, q, skirmish, stats)
               for e, w in pool) / total


def one_shot_share(ci, atk, weapon, stage, q, skirmish, stats, pools):
    pool = pools[stage]
    return sum(w for e, w in pool
               if hits(ci, atk, weapon, e, stage, q, skirmish, stats) == 1) / sum(w for _, w in pool)


def check(q, verbose=True):
    stats, pools, weapons = enemy_stats(), stage_pools(), class_weapons()
    grown = {n: r["after_stage"][0]["atk"] for n, r in bsc.model(200).items()}
    species = sorted({e for p in pools for e, _ in p})
    bad = []
    for ci, name in enumerate(CLASSES):
        atk, weapon = weapons[name]
        for skirmish in (True, False):
            tag = "skirmish" if skirmish else "room"
            for eid in species:
                row = [hits(ci, atk, weapon, eid, s, q, skirmish, stats) for s in range(9)]
                for s in range(RAMP_STAGES - 1):
                    if row[s + 1] < row[s]:
                        bad.append(f"{name} {tag} enemy {eid}: hits {row[:RAMP_STAGES]} "
                                   f"fall at stage {s + 1} -> {s + 2}")
            s1 = pool_mean(ci, atk, weapon, 0, q, skirmish, stats, pools)
            s2 = pool_mean(ci, atk, weapon, 1, q, skirmish, stats, pools)
            g = round(grown[name])
            shot = one_shot_share(ci, g, weapon, 1, q, skirmish, stats, pools)
            if verbose:
                print(f"  {name:8} {tag:8} base ATK {atk}: stage 1 {s1:.2f} hits, "
                      f"stage 2 {s2:.2f}   stage 2 @ATK {g}: {100 * shot:.0f}% one-shot")
            if s2 < POOL_PAR * s1:
                bad.append(f"{name} {tag}: stage 2 pool {s2:.2f} hits < "
                           f"{POOL_PAR} x stage 1 {s1:.2f}")
            if shot > ONE_SHOT_MAX:
                bad.append(f"{name} {tag}: {100 * shot:.0f}% of stage 2 dies in one hit "
                           f"at ATK {g}")
    return bad


def main():
    q = quarters()
    print(f"  STAGE_HP_QUARTERS {q}")
    bad = check(q)
    assert not bad, "\n".join(bad[:20]) + (f"\n... {len(bad)} in all" if len(bad) > 20 else "")
    print("[stage-hits] PASS hits-to-kill never falls stage to stage (#2104)")


if __name__ == "__main__":
    main()
