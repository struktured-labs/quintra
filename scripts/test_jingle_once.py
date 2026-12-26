#!/usr/bin/env python3
"""The walk-in jingle plays exactly once per entry (#1769).

Skipping the walk-in picture used to cut the jingle and queue all of it again
for the room, so a skip a second in played the opening twice. Counted here on
the live ROM as the player hears it: every CH1 and CH2 note the jingle's own
code triggers, in order, against the notes of one untouched playing.

- New Game with all five heroes, watching the picture;
- New Game skipped at the first possible frame, through the figure, and past
  its end: the jingle carries on in the room from where it stopped;
- Continue, twice over; Rift Index stage 4; a death, then a new run;
- an attract demo cut by a key, then a new run;
- a reset to the title mid-jingle silences it, and the next run plays one;
- Boss Rush has no walk-in and plays none.
"""
import io
import os
import re
import sys
from pathlib import Path

os.environ["QUINTRA_KEEP_VIGNETTES"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_walkin_jingle as w  # noqa: E402
from test_walkin_jingle import (  # noqa: E402
    CLASS_SELECT, FAIL, IDLE, JSTATE, NOI, PLAYING, ROOM, SCR, TITLE, VIGNETTE,
    Emu, check, sym,
)

BOSS, PL = 7, sym("_player")
NAMES = ("Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine")


def far(name):
    return int(re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)[1], 16)


class Ear(Emu):
    """An Emu that writes down each pulse note jingle.c triggers."""

    def __init__(self, ram=None):
        super().__init__(ram)
        self.notes = []
        play = far("_jingle_play")
        bank, end = play >> 16, far("_jingle_tick") & 0xFFFF
        # jingle.c from its first byte (BANKREF) on. A trigger is
        # `ldh (NR14/NR24), a`.
        sites = 0
        for at in range(far("___func_jingle_play") & 0xFFFF, end + 0x200):
            op, reg = self.m[bank, at], self.m[bank, at + 1]
            if op == 0xE0 and reg in (0x14, 0x19):
                self.pb.hook_register(bank, at, self.note, reg)
                sites += 1
        assert sites >= 2, "the note triggers were not found"

    def note(self, reg):
        env = self.m[0xFF12 if reg == 0x14 else 0xFF17]
        if env >> 4:                         # volume 0 only silences
            self.notes.append((1 if reg == 0x14 else 2, env,
                               self.pb.register_file.A & 7))

    def class_select(self):
        self.tap("start")
        assert self.until(lambda: self.m[SCR] == CLASS_SELECT, 300) >= 0
        self.tick(30)

    def start(self, hero=0):
        self.class_select()
        for _ in range(hero):
            self.tap("down")
            self.tick(4)
        self.notes.clear()
        self.tap("a")

    def settle(self):
        """In the room, jingle over, and two seconds more for a late one."""
        self.until(lambda: self.m[SCR] == ROOM, 900)
        self.tick(30)
        self.until(lambda: self.m[JSTATE] == IDLE, 600)
        for _ in range(120):
            self.m[PL + 2] = self.m[PL + 1]
            self.tick()

    def reset(self):
        for b in ("start", "select", "a", "b"):
            self.pb.button_press(b)
        self.tick(4)
        for b in ("start", "select", "a", "b"):
            self.pb.button_release(b)
        assert self.until(lambda: self.m[SCR] == TITLE, 300) >= 0
        self.tick(30)


def once(e, want, label):
    got, n = e.notes, len(want)
    if got != want:
        repeat = next((k for k in range(1, n + 1) if got[-n:] == want
                       and len(got) == n + k), 0)
        label += (f" (heard {repeat} notes, then all {n} again)" if repeat
                  else f" ({len(got)} notes, want {n}: {got})")
    check(got == want, label)


def main():
    e = Ear()
    assert e.to_title()
    e.start(0)
    e.settle()
    want = list(e.notes)
    leads = [n for n in want if n[0] == 2]
    lines = (w.ROOT / "src/audio/jingle.c").read_text()
    score = lines.split("score[] = {", 1)[1].split("\n};", 1)[0]
    n_pulse = len(re.findall(r"J_(?:LEAD|HARM|TWINK)", score))
    check(len(want) == n_pulse and leads,
          f"Wolfkin's walk-in plays the score's {n_pulse} pulse notes once "
          f"({len(want)})")
    assert want, "heard nothing to compare with"
    e.tick(240)
    save = e.stop_ram()

    for hero in range(1, 5):
        e = Ear()
        assert e.to_title()
        e.start(hero)
        e.settle()
        assert e.m[PL] == hero
        once(e, want, f"New Game, {NAMES[hero]}: one jingle")
        e.pb.stop(save=False)

    # Skips. jingle frame 0 is the picture's frame 8, the first skippable.
    for wait in (0, 4, 20, 45, 70, 110, 140, 150):
        e = Ear()
        assert e.to_title()
        e.start(0)
        assert e.until(lambda: e.m[JSTATE] != IDLE, 400) >= 0
        e.tick(wait)
        button = ("a", "b", "start")[wait % 3]
        e.tap(button)
        check(e.until(lambda: e.m[SCR] == ROOM, 90) >= 0,
              f"skip by {button} {wait} frames in reaches the room")
        e.settle()
        once(e, want, f"skipped {wait} frames in: one jingle")
        e.pb.stop(save=False)

    e = Ear(save)
    for k in range(2):
        assert e.to_title()
        e.notes.clear()
        e.tap("a")
        e.settle()
        once(e, want, f"Continue {k + 1}: one jingle")
        e.reset()
    # A reset mid-jingle.
    for k, wait in enumerate((10, 60)):
        e.start(0)
        assert e.until(lambda: e.m[JSTATE] == PLAYING, 400) >= 0
        e.tick(wait)
        e.reset()
        heard = len(e.notes)
        e.tick(200)
        check(len(e.notes) == heard and e.m[JSTATE] == IDLE,
              f"reset {wait} frames in: the title is not under a jingle "
              f"({len(e.notes) - heard} more notes)")
        e.start(0)
        e.settle()
        once(e, want, "and the run after it plays one")
        e.reset()
    e.pb.stop(save=False)

    # The Rift Index: the code, stage 4, a hero.
    e = Ear()
    assert e.to_title()
    for b in ("up", "right", "down", "left", "right", "up", "left", "down",
              "b", "a"):
        e.tap(b)
        e.tick(4)
    e.tick(60)                   # the grid is drawn behind its veil (#1815)
    e.tap("down")                # one row: stage 4
    e.tick(10)
    e.tap("a")
    assert e.until(lambda: e.m[SCR] == CLASS_SELECT, 300) >= 0, e.m[SCR]
    e.tick(30)
    e.notes.clear()
    e.tap("a")
    e.settle()
    once(e, want, "Rift Index stage 4: one jingle")

    # Death, then a new run.
    e.m[PL + 15] = 0
    e.m[PL + 2] = 0
    for _ in range(40):
        if e.m[SCR] == TITLE:
            break
        e.tick(60)
        if e.m[SCR] != TITLE:
            e.tap("start")
    assert e.m[SCR] == TITLE, e.m[SCR]
    e.tick(30)
    e.start(1)
    e.settle()
    once(e, want, "a new run after a death: one jingle")
    e.pb.stop(save=False)

    # Attract demo, cut by a key, then a real start.
    os.environ["QUINTRA_KEEP_INTRO"] = "1"      # the shim mutes attract
    e = Ear()
    assert e.to_title()
    demo = sym("_attract_demo")
    n = e.until(lambda: e.m[demo] and e.m[SCR] == ROOM, 12000)
    check(n >= 0, "an attract demo runs")
    e.tick(60)
    e.tap("start")
    assert e.until(lambda: e.m[SCR] == TITLE, 300) >= 0
    e.tick(30)
    e.start(0)
    e.settle()
    once(e, want, "a new run after an attract demo: one jingle")
    e.pb.stop(save=False)
    del os.environ["QUINTRA_KEEP_INTRO"]

    e = Ear()
    assert e.to_title()
    e.tap("b")
    assert e.until(lambda: e.m[SCR] == BOSS, 600) >= 0
    e.tick(20)
    e.notes.clear()
    e.tap("a")
    e.settle()
    check(not e.notes, f"Boss Rush: no walk-in, no jingle ({len(e.notes)})")
    e.pb.stop(save=False)

    if FAIL:
        sys.exit(f"[jingle-once] FAIL {len(FAIL)}: {FAIL}")
    print("[jingle-once] PASS one jingle per entry, none doubled, none lost")


if __name__ == "__main__":
    main()
