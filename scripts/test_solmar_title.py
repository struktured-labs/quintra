#!/usr/bin/env python3
"""UP, A and B held for ten seconds on the title unlock Solmar (#1930).

On the cartridge, the buttons going down a few frames apart as a thumb does it,
with and without a suspended run:
  * 600 frames with all three down unlock him and 590 do not, whichever of the
    three is first; nothing else happens meanwhile, not the Rift Index (UP and
    B), nor CONTINUE (A), Boss Rush (B) or a demo;
  * letting any one go early does nothing, and neither do the two still held;
  * A joining a Rift Index hold stops it, and the ten seconds start there;
  * A alone still continues the run, tapped or held, and UP with A does not;
  * at the unlock: one chime, low and soft; the page warms and settles; words;
  * he is on class select and in Boss Rush then, no save is written, and the
    buttons still down do nothing.

  PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
      uv run --with pyboy --with pillow --with numpy python scripts/test_solmar_title.py
"""
import itertools
import re

import numpy as np

import test_title_stage_warp as T
from test_solmar import hold_title, let_go
from test_title_stage_warp import (BOSS, CLASS_SELECT, ROOM, ROOT, SCREEN, TITLE, boot,
                                   index_up, press, symbol, ticks, until, watch)

UNLOCK, VISIBLE = symbol("solmar_session_unlock"), symbol("solmar_visible")
WORDS = [0 if c == " " else ord(c) - 54 for c in "SOLMAR WAKES"]
ORDERS = list(itertools.permutations(("up", "a", "b")))


def suspended():
    pb = boot()
    T.new_run(pb)
    ram = bytes(pb.memory[b, 0xA000 + i] for b in range(4) for i in range(0x2000))
    pb.stop(save=False)
    return ram


def words(pb):
    return list(pb.memory[0x9800 + 14 * 32 + 4:0x9800 + 14 * 32 + 16])


def holds(ram):
    for name, save in (("new cart", None), ("a run to continue", ram)):
        for order in ORDERS:
            for gap in (1, 5):
                for frames, wakes in ((590, False), (600, True)):
                    pb = boot(save) if save else boot()
                    seen = set()
                    for k in order:
                        pb.button_press(k)
                        if k != order[-1]:
                            seen |= watch(pb, gap)
                    seen |= watch(pb, frames)
                    what = f"{name}, {'+'.join(order)}, {gap} apart, {frames} frames"
                    assert seen == {TITLE}, f"{what}: {seen}"
                    let_go(pb)
                    assert watch(pb, 60) == {TITLE}, f"{what}: letting go did something"
                    assert pb.memory[UNLOCK] == wakes, f"{what}: unlocked {pb.memory[UNLOCK]}"
                    pb.stop(save=False)


def early(ram):
    for first in ("up", "a", "b"):
        pb = boot(ram)
        clean = T.title_page(pb)
        hold_title(pb, 580)
        let_go(pb, first)
        assert watch(pb, 700) == {TITLE}, f"{first} let go: the two still held did something"
        let_go(pb)
        assert watch(pb, 60) == {TITLE} and not pb.memory[UNLOCK], f"{first} let go early"
        assert T.title_page(pb) == clean, "a dropped hold left something on the title"
        press(pb, "a")
        until(pb, ROOM)
        pb.stop(save=False)
    # A joins the Rift Index's hold, before and after its words.
    for lead in (15, 100):
        pb = boot(ram)
        T.both(pb, lead)
        pb.button_press("a")
        assert watch(pb, 580) == {TITLE} and not pb.memory[UNLOCK], f"A after {lead} frames of UP and B"
        assert words(pb) != [0 if c == " " else ord(c) - 54 for c in "KEEP HOLDING"], "KEEP HOLDING stayed"
        assert watch(pb, 30) == {TITLE} and pb.memory[UNLOCK], "the ten seconds start with A"
        pb.stop(save=False)


def a_alone(ram):
    for hold in (2, 30):
        pb = boot(ram)
        pb.button_press("a")
        ticks(pb, hold)
        pb.button_release("a")
        until(pb, ROOM)
        pb.stop(save=False)
    pb = boot(ram)
    pb.button_press("up")
    ticks(pb, 5)
    pb.button_press("a")
    assert watch(pb, 90) == {TITLE}, "UP with A started something"
    let_go(pb, "a")
    assert watch(pb, 60) == {TITLE}, "letting that A go started something"
    let_go(pb)
    press(pb, "start", 8)                       # and the title still answers
    until(pb, CLASS_SELECT, 60)
    pb.stop(save=False)


def demo():
    limit = int(re.search(r"define ATTRACT_TITLE_IDLE\s+(\d+)", "".join(
        p.read_text() for p in (ROOT / "src/game").glob("*.h")))[1])
    pb = boot()
    mute, playing = symbol("attract_mute"), symbol("attract_demo")
    press(pb, "left", 1)
    for n in range(limit + 600):
        if n == limit - 40:
            hold_title(pb, 0)
        pb.memory[mute] = 0
        pb.tick()
        assert not pb.memory[playing] and pb.memory[SCREEN] == TITLE, f"a demo cut in at {n}"
    assert pb.memory[UNLOCK], "held through the demo's hour, and not unlocked"
    pb.stop(save=False)


def wakes(ram):
    pb = boot(ram)
    m, chimes = pb.memory, []
    at = symbol("sfx_play_will_bank")
    pb.hook_register(at >> 16, at & 0xFFFF, lambda _c: chimes.append(1), None)
    before = bytes(m[b, 0xA000 + i] for b in range(4) for i in range(0x2000))
    shadow = symbol("palette_bg_shadow")
    ground = lambda: m[shadow] | m[shadow + 1] << 8  # noqa: E731
    dark = ground()
    hold_title(pb, 580)
    assert not chimes and ground() == dark
    warm, sound = [], []
    for f in range(120):
        m[0xFF25] = 0x11                        # the chime's channel alone
        pb.tick()
        warm.append(ground())
        if m[UNLOCK]:
            sound.append(pb.sound.ndarray.copy().astype(float).mean(axis=1))
        if len(sound) == 6:
            pb.screen.image.save(ROOT / "tmp/solmar-title.png")
    assert len(chimes) == 1, f"{len(chimes)} chimes"
    bright = max(warm, key=lambda c: (c & 31) + (c >> 5 & 31))
    assert (bright & 31) >= 14 and (bright >> 10 & 31) == 0, f"the page did not warm: {bright:#x}"
    assert warm[-1] == dark, "the page stayed warm"
    assert words(pb) == WORDS, f"no words: {words(pb)}"
    a = np.concatenate(sound)[:48000]
    a -= a.mean()
    p = np.abs(np.fft.rfft(a * np.hanning(len(a)))) ** 2
    hz = np.fft.rfftfreq(len(a), 1 / 48000)
    top, high = hz[60:][p[60:].argmax()], p[hz > 2000].sum() / p[hz > 40].sum()
    assert np.ptp(a) > 4 and top < 700 and high < 0.2, f"the chime: {top:.0f} Hz, {high:.0%} above 2 kHz"
    # Still down: nothing more, and not twice.
    assert watch(pb, 700) == {TITLE} and len(chimes) == 1, "the held buttons went on"
    let_go(pb)
    ticks(pb, 10)
    assert bytes(m[b, 0xA000 + i] for b in range(4) for i in range(0x2000)) == before, "a save was written"
    press(pb, "start", 8)
    until(pb, CLASS_SELECT, 60)
    ticks(pb, 60)
    assert m[VISIBLE], "he is not on class select"
    press(pb, "b", 8)
    until(pb, TITLE, 300)
    ticks(pb, 30)
    press(pb, "b", 3)
    until(pb, BOSS, 600)
    ticks(pb, 20)
    import quintra_rush_page as page
    assert page.rush(m, page.R_HEROES) == 6, "Boss Rush does not offer him"
    pb.stop(save=False)
    # Power off and on: locked again.
    pb = boot(ram)
    assert not pb.memory[UNLOCK] and not index_up(pb)
    pb.stop(save=False)
    print(f"  the chime: loudest at {top:.0f} Hz, {high:.0%} above 2 kHz")


def main():
    (ROOT / "tmp").mkdir(exist_ok=True)
    ram = suspended()
    wakes(ram)
    a_alone(ram)
    early(ram)
    demo()
    holds(ram)
    print("[solmar-title] PASS ten seconds of UP, A and B, in any order, and nothing else")


if __name__ == "__main__":
    main()
