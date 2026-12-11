#!/usr/bin/env python3
"""Live-ROM contract (#213): a hit shatters the hero's Stop.

Normal's post-hit grace (30 frames) is shorter than a hostile Stop (14 ticks,
112 frames), so a frozen hero used to be hit again during 79% of Stops in the
#212 sweep. Now:

  * a Stop-carrying hit still applies Stop (the applying hit does not shatter
    its own freeze);
  * the next hit, once the grace is over, ends the Stop;
  * that shattering hit rolls no status, even a guaranteed Stop shot, so a
    Stop can never chain into a fresh Stop.

It also measures #213 item 1 at the source: ordinary (unflagged) Fold Star
shots must land Stop at the authored Normal rate, 21% (42% before #661). The #212 sweep's lower
numbers come from its nearest-body attribution, not from skipped procs.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pyboy import PyBoy  # noqa: E402
from test_boss_identity import EN, PL, ROM, addr  # noqa: E402

SCREEN = addr("_loop_current_screen")
STATUS_KIND = addr("_player_status_kind")
TITLE, CLASS_SELECT, ROOM = 1, 2, 5
ENTITY_SIZE = 28
QSTATUS_NONE, QSTATUS_STOP = 0, 4
FOLD_STAR = 11
PROC_SAMPLES = 200


def tick(pb, n=1):
    for _ in range(n):
        pb.tick()


def until(pb, pred, limit):
    for _ in range(limit):
        if pred():
            return True
        pb.tick()
    return pred()


def tap(pb, button):
    pb.button_press(button)
    tick(pb, 4)
    pb.button_release(button)
    tick(pb, 6)


def start_run():
    pb = PyBoy(str(ROM), window="null", cgb=True, sound_emulated=False)
    assert until(pb, lambda: pb.memory[SCREEN] == TITLE, 3000), "no title"
    tick(pb, 30)
    tap(pb, "start")
    assert until(pb, lambda: pb.memory[SCREEN] == CLASS_SELECT, 300), "no class select"
    tick(pb, 20)
    tap(pb, "a")
    assert until(pb, lambda: pb.memory[SCREEN] == ROOM, 1500), "no room"
    tick(pb, 90)
    return pb


def clear_entities(pb):
    for i in range(32 * ENTITY_SIZE):
        pb.memory[EN + i] = 0


def put_fix8(pb, address, value):
    pb.memory[address] = 0
    pb.memory[address + 1] = value & 0xFF


def stop_shot(pb, flagged=True):
    """A Stop hostile shot on top of the hero (slot 0). Flagged = 100%."""
    clear_entities(pb)
    px = pb.memory[PL + 9] | (pb.memory[PL + 10] << 8)
    py = pb.memory[PL + 11] | (pb.memory[PL + 12] << 8)
    a = EN
    pb.memory[a] = 1                     # ENT_PROJECTILE
    pb.memory[a + 1] = 3                 # active hostile
    put_fix8(pb, a + 2, px + 5)
    put_fix8(pb, a + 6, py + 9)
    pb.memory[a + 14] = 1
    pb.memory[a + 16] = 20
    # Flagged shots carry their status at 100%; an ordinary Fold Star shot
    # carries its enemy id + 1 and rolls the authored chance.
    pb.memory[a + 17 + 5] = (0x80 | QSTATUS_STOP) if flagged else FOLD_STAR + 1
    pb.memory[a + 25] = 0x77
    pb.memory[a + 26] = 1


def hit(pb, label, flagged=True):
    pb.memory[PL + 15] = 0               # grace over
    pb.memory[PL + 2] = 12               # plenty of health
    before = pb.memory[PL + 2]
    stop_shot(pb, flagged)
    for _ in range(30):
        pb.tick()
        if pb.memory[PL + 2] != before:
            break
    assert pb.memory[PL + 2] < before, f"{label}: the shot never landed"
    tick(pb, 2)
    return pb.memory[STATUS_KIND]


def main():
    pb = start_run()
    try:
        kind = hit(pb, "first hit")
        assert kind == QSTATUS_STOP, f"the Stop shot did not Stop the hero (status {kind})"
        kind = hit(pb, "hit while Stopped")
        assert kind == QSTATUS_NONE, (
            f"a hit on a Stopped hero left status {kind}; Stop should shatter "
            "and the shattering hit should not re-apply it")
        kind = hit(pb, "hit after the shatter")
        assert kind == QSTATUS_STOP, f"Stop shots stopped working after a shatter ({kind})"

        landed = 0
        for n in range(PROC_SAMPLES):
            pb.memory[STATUS_KIND] = QSTATUS_NONE
            if hit(pb, f"proc sample {n}", flagged=False) == QSTATUS_STOP:
                landed += 1
        rate = 100 * landed / PROC_SAMPLES
        # 21% design (#661 halved Stop's 42%); 200 samples give a 2.9-point
        # standard deviation.
        assert 10 <= rate <= 32, f"ordinary Fold Star shots Stop {rate:.0f}% of hits, design 21%"
    finally:
        pb.stop(save=False)
    print("[stop-shatter] PASS Stop lands, the next hit shatters it without "
          f"re-rolling, a later shot can Stop again; ordinary proc {rate:.0f}% (design 42)")


if __name__ == "__main__":
    main()
