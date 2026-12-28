#!/usr/bin/env python3
"""DOWN and B held for two seconds on the title lead to Solmar's duel (#1915).

On the cartridge, in either order and a few frames apart, as a thumb does it:
  * once he is unlocked, 120 frames open class select for the duel and 110 do
    not; letting go early starts nothing, Boss Rush least of all;
  * B alone is still Boss Rush, UP and B still the Rift Index;
  * while he is locked DOWN changes nothing: B with it is Boss Rush at once,
    and no hint is up;
  * the hint, a spark and an arrow left of "B  BOSS RUSH", is up once he is
    unlocked and blinks;
  * with DOWN held a tap of B is still Boss Rush, and A does what it does alone;
  * backing out of class select drops the duel.

usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
       uv run --with pyboy --with pillow --with numpy python scripts/test_duel_entry.py
"""
import sys

from quintra_tmp import tmp_path
from test_title_stage_warp import BOSS, CLASS_SELECT, SCREEN, TITLE, boot, index_up, symbol, ticks, watch

UNLOCK, PENDING, READY = symbol("solmar_session_unlock"), symbol("duel_pending"), symbol("title_duel")
HINT = 0x9800 + 15 * 32 + 1
fails = []


def ok(cond, what):
    if not cond:
        fails.append(what)


def title(unlocked=True):
    pb = boot()
    if unlocked:
        # As the ten-second hold leaves it, then the title once more.
        pb.memory[UNLOCK] = 1
        pb.button("start")
        ticks(pb, 90)
        ok(pb.memory[SCREEN] == CLASS_SELECT, "no way off the title to come back")
        for _ in range(4):
            if pb.memory[SCREEN] == TITLE:
                break
            pb.button("b")
            ticks(pb, 90)
    ok(pb.memory[SCREEN] == TITLE, "not on the title")
    ok(pb.memory[READY] == unlocked, f"unlocked {unlocked}: the title thinks {pb.memory[READY]}")
    return pb


def hold(pb, order, gap, frames):
    seen = set()
    for k in order:
        pb.button_press(k)
        if k != order[-1]:
            seen |= watch(pb, gap)
    seen |= watch(pb, frames)
    return seen


def main():
    for order in (("down", "b"), ("b", "down")):
        for gap in (1, 5):
            for frames, opens in ((110, False), (124, True)):
                pb = title()
                hold(pb, order, gap, frames)
                for k in order:
                    pb.button_release(k)
                watch(pb, 60)
                what = f"{'+'.join(order)}, {gap} apart, {frames} frames"
                ok(pb.memory[SCREEN] == (CLASS_SELECT if opens else TITLE), f"{what}: screen {pb.memory[SCREEN]}")
                ok(pb.memory[PENDING] == opens, f"{what}: duel pending {pb.memory[PENDING]}")
                if opens:
                    for _ in range(4):
                        if pb.memory[SCREEN] == TITLE:
                            break
                        pb.button("b")
                        ticks(pb, 90)
                    ok(pb.memory[SCREEN] == TITLE and not pb.memory[PENDING], "backing out keeps the duel")
                pb.stop(save=False)
    for unlocked, keys, what in ((True, ("b",), "B alone"), (False, ("down", "b"), "DOWN and B, locked")):
        pb = title(unlocked)
        seen = hold(pb, keys, 2, 60)
        ok(BOSS in seen, f"{what}: no Boss Rush, {seen}")
        pb.stop(save=False)
    # A thumb resting on DOWN: a tap of B is still Boss Rush, a tap of A still A's.
    pb = title()
    pb.button_press("down")
    ticks(pb, 20)
    pb.button_press("b")
    ticks(pb, 6)
    pb.button_release("b")
    ok(BOSS in watch(pb, 60), "DOWN held, B tapped: no Boss Rush")
    pb.stop(save=False)
    seen = []
    for down in (False, True):
        pb = title()
        if down:
            pb.button_press("down")
            ticks(pb, 20)
        pb.button_press("a")
        ticks(pb, 6)
        pb.button_release("a")
        seen.append(watch(pb, 60))
        pb.stop(save=False)
    ok(seen[0] == seen[1], f"A alone shows {seen[0]}, with DOWN held {seen[1]}")
    pb = title()
    hold(pb, ("up", "b"), 2, 126)
    ticks(pb, 40)                              # it opens behind the veil
    ok(index_up(pb), "UP and B: no Rift Index")
    pb.stop(save=False)
    for unlocked in (False, True):
        pb = title(unlocked)
        looks = set()
        for _ in range(200):
            pb.tick()
            looks.add((pb.memory[0, HINT], pb.memory[0, HINT + 1], pb.memory[1, HINT] & 8))
        ok(len(looks) == (2 if unlocked else 1) and all(bool(a) == unlocked for *_, a in looks),
           f"unlocked {unlocked}: the hint is {looks}")
        pb.screen.image.convert("RGB").resize((480, 432), 0).save(tmp_path(f"duel_title_{int(unlocked)}.png"))
        pb.stop(save=False)
    for f in fails:
        print("  FAIL", f)
    print(f"[duel-entry] {'FAIL' if fails else 'PASS'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
