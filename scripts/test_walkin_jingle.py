#!/usr/bin/env python3
"""Walk-in ditty (#435): New Game and Continue both play it, audibly.

New Game (Crystal Caverns foyer vignette):
  * the ditty starts while the vignette is on screen and already visible
    (not during the black art load),
  * it really makes sound: PyBoy's mixed APU output is loud while it plays,
    and the lead (CH2), harmony/twinkle (CH1), bass (CH3) and drums (CH4)
    all receive the ditty's envelopes,
  * it runs to the end (~2.4 s) and the stage music is frozen meanwhile,
  * stage 1 music then starts and its sequencer advances.

Continue (title A with a suspend save):
  * the ditty waits through the room load, starts on the room reveal,
    plays to the end, and the stage music resumes after it.

Also checks the APU writes are WasmBoy-safe in the only way a test can: the
ditty source never reads an APU or palette data port.
"""
import io
import os
import re
import sys
from pathlib import Path

os.environ["QUINTRA_KEEP_VIGNETTES"] = "1"
from pyboy import PyBoy  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc"))
NOI = ROM.with_suffix(".noi")
if not NOI.exists():
    NOI = ROOT / "rom/working/quintra.noi"
NOI = NOI.read_text()


def sym(name):
    return int(re.search(rf"DEF {name} 0x([0-9A-F]+)", NOI).group(1), 16)


SCR = sym("_loop_current_screen")
TRACK, ROW = sym("_music_track_id"), sym("_music_row")
JSTATE, JSTEP, JPLAYS = sym("_jingle_state"), sym("_jingle_step"), sym("_jingle_plays")
TITLE, CLASS_SELECT, INTRO, ROOM, VIGNETTE = 1, 2, 4, 5, 6
IDLE, PLAYING, WAITING = 0, 1, 2
JINGLE_END = 24
WAVE_SHAPE = sym("_music_wave_shape")
_table = (ROOT / "src/audio/music_data.c").read_text()
_table = _table[_table.index("wave_shape[MUSIC_WAVE_COUNT]"):]
_table = _table[:_table.index("};")]
WAVES = [bytes(int(v, 16) for v in re.findall(r"0x([0-9A-Fa-f]{2})", row))
         for row in re.findall(r"\{([^{}]*)\}", _table)]
NR11, NR12, NR22, NR32, NR42 = 0xFF11, 0xFF12, 0xFF17, 0xFF1C, 0xFF21
FAIL = []


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


class Emu:
    def __init__(self, ram=None):
        kw = {"ram_file": io.BytesIO(ram)} if ram is not None else {}
        self.pb = PyBoy(str(ROM), window="null", sound_emulated=True,
                        cgb=True, **kw)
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

    def to_title(self):
        for _ in range(4000):
            s = self.m[SCR]
            if s == TITLE:
                self.tick(30)
                return True
            if s == INTRO:
                self.tick(20)
                self.tap("start")
            else:
                self.tick()
        return False

    def loudness(self):
        a = self.pb.sound.ndarray
        return int(abs(a.astype("int16")).max()) if len(a) else 0

    def lit_pixels(self):
        img = self.pb.screen.image.convert("L")
        return sum(1 for p in img.getdata() if p > 24)

    def stop_ram(self):
        buf = io.BytesIO()
        self.pb.stop(save=True, ram_file=buf)
        return buf.getvalue()


def watch(e, label, start_screen, track=None, press=None):
    """Follow one ditty from its start to its end; return when it ended."""
    plays0 = e.m[JPLAYS]
    n = e.until(lambda: e.m[JSTATE] == PLAYING, 900)
    check(n >= 0, f"{label}: ditty starts")
    if n < 0:
        return
    check(e.m[JPLAYS] == (plays0 + 1) & 0xFF, f"{label}: one ditty started")
    check(e.m[JSTEP] == 0, f"{label}: ditty starts on its first step (step {e.m[JSTEP]})")
    check(e.m[SCR] == start_screen,
          f"{label}: ditty starts on screen {start_screen} (screen {e.m[SCR]})")
    lit = e.lit_pixels()
    check(lit > 2000, f"{label}: picture visible when the ditty starts ({lit} lit px)")
    seen = {NR11: set(), NR12: set(), NR22: set(), NR32: set(), NR42: set()}
    loud, frames, row_moves, rows = 0, 0, 0, e.m[ROW]
    track_ok = True
    while e.m[JSTATE] == PLAYING and frames < 400:
        if press and frames % 2 == 0:
            e.pb.button_press(press)
        elif press:
            e.pb.button_release(press)
        e.tick()
        if track is not None and e.m[JSTATE] == PLAYING and e.m[TRACK] != track:
            track_ok = False
        frames += 1
        for r in seen:
            seen[r].add(e.m[r])
        loud = max(loud, e.loudness())
        if e.m[JSTATE] == PLAYING and e.m[ROW] != rows:
            row_moves += 1
            rows = e.m[ROW]
    check(e.m[JSTATE] == IDLE and e.m[JSTEP] == JINGLE_END,
          f"{label}: ditty plays to the end (step {e.m[JSTEP]}, {frames} frames)")
    check(130 <= frames <= 160, f"{label}: ditty lasts ~2.4 s ({frames} frames)")
    check(loud >= 35, f"{label}: ditty is audible (peak sample {loud})")
    if track is not None:
        check(track_ok, f"{label}: track {track} stays loaded under the ditty")
    if track is not None:
        # Continue picks the stage track (and its wave) under the ditty; the
        # deferred wave must be the one in wave RAM once the ditty ends.
        wave = bytes(e.m[0xFF30 + i] for i in range(16))
        want = WAVES[e.m[WAVE_SHAPE]]
        check(wave == want, f"{label}: track wave {e.m[WAVE_SHAPE]} restored ({wave.hex()})")
    check({0xD4, 0xF5} <= seen[NR22], f"{label}: CH2 lead cadence envelopes {sorted(seen[NR22])}")
    check({0xA4, 0xB5} <= seen[NR12], f"{label}: CH1 harmony envelopes {sorted(seen[NR12])}")
    check(any(v & 0xC0 == 0x00 for v in seen[NR11]), f"{label}: CH1 12.5% twinkle")
    check(any(v & 0x60 == 0x20 for v in seen[NR32]), f"{label}: CH3 bass at full level")
    check({0xA5, 0x93} <= seen[NR42], f"{label}: CH4 crash envelopes {sorted(seen[NR42])}")
    check(row_moves == 0, f"{label}: stage music frozen under the ditty ({row_moves} row moves)")


def music_running(e, label):
    e.until(lambda: e.m[SCR] == ROOM, 400)
    e.tick(30)
    r0 = e.m[ROW]
    e.tick(120)
    check(e.m[TRACK] == 0 and e.m[ROW] != r0,
          f"{label}: stage 1 music after the ditty (track {e.m[TRACK]}, row {r0}->{e.m[ROW]})")


def main():
    for name in ("src/audio/jingle.c", "src/audio/audio.c"):
        code = re.sub(r"//[^\n]*", "", (ROOT / name).read_text())
        reads = [m.group(0) for m in re.finditer(r"\b(?:NR\d\d|[BO]CPD)_REG\b(?!\s*=[^=])", code)]
        check(not reads, f"{name} never reads an APU or palette data port {reads}")

    e = Emu()
    check(e.to_title(), "new game: reached the title")
    e.tap("start")
    check(e.until(lambda: e.m[SCR] == CLASS_SELECT, 300) >= 0, "new game: class select")
    e.tick(30)
    e.tap("a")
    check(e.until(lambda: e.m[SCR] == VIGNETTE, 200) >= 0, "new game: foyer vignette")
    watch(e, "new game", VIGNETTE)
    music_running(e, "new game")
    e.tick(240)               # the first room writes the suspend save
    ram = e.stop_ram()

    e = Emu(ram)
    check(e.to_title(), "continue: reached the title")
    e.tap("a")
    check(e.until(lambda: e.m[SCR] == ROOM, 200) >= 0, "continue: room")
    watch(e, "continue", ROOM, track=0)
    music_running(e, "continue")
    e.pb.stop(save=False)

    # A player mashing A skips the vignette on its first skippable frame,
    # the same frame the ditty starts: it must still play in full.
    e = Emu()
    check(e.to_title(), "skip: reached the title")
    e.tap("start")
    check(e.until(lambda: e.m[SCR] == CLASS_SELECT, 300) >= 0, "skip: class select")
    e.tick(30)
    e.tap("a")
    check(e.until(lambda: e.m[SCR] == VIGNETTE, 200) >= 0, "skip: foyer vignette")
    plays0 = e.m[JPLAYS]
    for i in range(400):
        if e.m[SCR] == ROOM:
            break
        if i % 2 == 0:
            e.pb.button_press("a")
        else:
            e.pb.button_release("a")
        e.tick()
    e.pb.button_release("a")
    check(e.m[SCR] == ROOM and e.m[JPLAYS] == plays0 + 1,
          f"skip: vignette skipped after the ditty began (plays {e.m[JPLAYS] - plays0})")
    # The room load blanks the LCD (no VBlank, no audio): the cut ditty
    # waits and replays in full on the room reveal.
    watch(e, "skip", ROOM)
    music_running(e, "skip")
    e.pb.stop(save=False)

    if FAIL:
        print(f"[walkin-jingle] FAIL {len(FAIL)} check(s)")
        sys.exit(1)
    print("[walkin-jingle] PASS New Game and Continue ditty audible, timed, music waits")


if __name__ == "__main__":
    main()
