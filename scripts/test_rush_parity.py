#!/usr/bin/env python3
"""Boss Rush C <-> Rust parity: the cargo power-curve tests model the real cart.

content/src/rush_ref.rs re-implements the rush's seeded draws (hero, kit,
draft offers) and its between-fight rules (ATK floor, heal) so cargo can sweep
every seed. That is only worth something if the model is the cart. This boots
the ROM, plays a rush always taking the top card (policy "First", at 1 HP
after each kill), and diffs, at every boss door, the hero's stats, weapon, key
tools, relics and the three offers against
`cargo run --example rush_dump -- door <seed>`. A PICK run checks every
hero of one seed, Easy, and rerolls on the build screen (#1727).

A mismatch means the C changed its RNG call order or a rule without the
reference: update content/src/rush_ref.rs in the same change.

  uv run --with pyboy python scripts/test_rush_parity.py
"""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quintra_rush_page as page  # noqa: E402
from test_boss_rush import (  # noqa: E402
    BOSS, Emu, IS_BOSS, PL, PL_HP, ROOM, ROOT, TITLE, check, kill_boss, sym, FAIL,
)

HEXA_ON = sym("_hexa_boss_active")
# player_state_t offsets (src/game/player.h)
P = dict(class_=0, hp_max=1, hp=2, mp_max=3, atk=5, def_=6, spd=7, lck=8)
P_WEAPON, P_INV, P_WAYGEAR = 21, 24, 44
IDX_FLAIL, IDX_SPEAR = 20, 21
# rush_sav_t offsets (src/game/boss_rush.c): offer[3] at 6
SAV_OFFER = 6


def rust_doors(seed, pick=None, easy=False):
    args = ["cargo", "run", "-q", "--release", "-p", "quintra-game-content",
            "--example", "rush_dump", "--", "door", f"{seed:08X}"]
    if pick is not None:
        args += [str(pick), str(int(easy))]
    out = subprocess.run(args, cwd=ROOT, check=True, capture_output=True, text=True).stdout
    return [json.loads(line) for line in out.splitlines() if line.strip()]


def cart_hero(e):
    m, b = e.m, PL
    w = m[b + P_WEAPON]
    inv = sorted(x for x in (m[b + P_INV + i] for i in range(16)) if x != 0xFF)
    return {
        "class": m[b + P["class_"]], "hp_max": m[b + P["hp_max"]],
        "mp_max": m[b + P["mp_max"]], "atk": m[b + P["atk"]],
        "def": m[b + P["def_"]], "spd": m[b + P["spd"]], "lck": m[b + P["lck"]],
        "weapon": 1 if w == IDX_FLAIL else 2 if w == IDX_SPEAR else 0,
        "keys": m[b + P_WAYGEAR] >> 4, "inventory": inv,
    }


def live_seed(e):
    """rush_sav_t.seed (offset 35) in SRAM bank 3."""
    return int.from_bytes(e.sram_bytes(3, 4, 0xA000 + 35), "little")


def cart_offers(e):
    return list(e.sram_bytes(3, 3, 0xA000 + SAV_OFFER))


def same(tag, cart, ref):
    keys = [k for k in ref if k not in ("k", "offers")]
    diff = {k: (cart[k], ref[k]) for k in keys if cart[k] != ref[k]}
    check(not diff, f"{tag}: cart == rust" + (f"  diff(cart, rust)={diff}" if diff else ""))


def first_policy_run():
    e = Emu()
    if e.until(lambda: e.scr() == TITLE, 3000) < 0:
        check(False, "parity: title")
        return
    e.tick(20)
    e.tap("b")
    e.until(lambda: e.scr() == BOSS, 600)
    e.tick(20)
    seed = live_seed(e)
    ref = rust_doors(seed)
    print(f"seed {seed:08X}: class {ref[0]['class']}", flush=True)
    same("reveal kit", cart_hero(e), ref[0])
    e.tap("a")
    for k in range(1, 10):
        e.until(lambda: e.scr() == ROOM and e.m[IS_BOSS] == 1, 900)
        e.tick(30)
        kill_boss(e)
        if e.until(lambda: e.scr() == BOSS, 400) < 0:
            check(False, f"door {k}: no intermission")
            return
        e.tick(10)
        check(cart_offers(e) == ref[k]["offers"],
              f"door {k}: offers cart {cart_offers(e)} rust {ref[k]['offers']}")
        e.m[PL + PL_HP] = 1
        e.tap("a")
        e.until(lambda: e.scr() == ROOM, 300)
        same(f"door {k}", cart_hero(e), ref[k])
    check(e.until(lambda: e.scr() == ROOM and e.m[HEXA_ON] == 1, 900) >= 0,
          "parity run reaches Hexa Dragmar")
    e.pb.stop(save=False)


def pick_run():
    e = Emu()
    e.until(lambda: e.scr() == TITLE, 3000)
    e.tick(20)
    e.tap("b")
    e.until(lambda: e.scr() == BOSS, 600)
    e.tick(20)
    dealt, kit = e.m[PL], cart_hero(e)
    for step in range(1, 5):
        want = (dealt + step) % 5
        page.pick_hero(e.pb, want)
        same(f"PICK class {want} kit", cart_hero(e), rust_doors(live_seed(e), pick=want)[0])
    page.pick_hero(e.pb, dealt)
    check(cart_hero(e) == kit, "the dealt hero by name: the dealt kit, to the byte")
    page.random_hero(e.pb)
    check(cart_hero(e) == kit, "back on RANDOM: the dealt run")
    for roll in range(6):
        e.tap("select")
        e.tick(15)
        same(f"RANDOM reroll {roll}", cart_hero(e), rust_doors(live_seed(e))[0])
    page.pick_hero(e.pb, 1)
    page.toggle_mode(e.pb)
    same("PICK class 1 on Easy", cart_hero(e), rust_doors(live_seed(e), pick=1, easy=True)[0])
    for roll in range(3):
        e.tap("select")
        e.tick(15)
        same(f"REROLL {roll}", cart_hero(e), rust_doors(live_seed(e), pick=1, easy=True)[0])
    e.pb.stop(save=False)


def main():
    first_policy_run()
    pick_run()
    if FAIL:
        # The suite log keeps only the last line: name what failed there.
        print(f"\n{len(FAIL)} FAILED: " + " | ".join(FAIL)[:600])
        sys.exit(1)
    print("\nrush parity: cart matches content/src/rush_ref.rs")


if __name__ == "__main__":
    main()
