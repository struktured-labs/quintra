"""Auto-mute Quintra start vignettes in PyBoy tests.

A new run plays the stage 1 foyer vignette on the first room tick. Live-ROM
contracts that only want gameplay after class select would otherwise land on
SCREEN_VIGNETTE. This hook marks every vignette seen (and clears the queued
foyer flag) as soon as run_state exists, between PyBoy frames.

test_stage_vignettes.py sets QUINTRA_KEEP_VIGNETTES=1 to opt out.

It also sets attract_mute at main()'s entry (a PyBoy hook, after crt0 has
cleared WRAM) and every frame after, so the power-on lore intro and the
title-idle attract mode never run under a fixed-frame boot script, and boot
timing matches a build without the intro.
test_attract_mode.py sets QUINTRA_KEEP_INTRO=1 to opt out.

The same write sets bit 1 of attract_mute (ATTRACT_MUTE_EXIT_SKIP), so
scripted routes keep leaving the village and taking Riftwild stage gates on
contact (#282 otherwise holds them on a two-A prompt). test_exit_confirm.py
sets QUINTRA_KEEP_EXIT_CONFIRM=1 to opt out; QUINTRA_KEEP_INTRO=1 also
drops it, since no attract_mute write happens at all.

Rifts are off (#1926): warp_zones_on is cleared every frame, so a test that
changes the run's seed, or counts a dungeon's frames, never meets one it did not
ask for. QUINTRA_RIFTS=1 leaves them as the cart ships them, on. The suite passes
that way too, but for three that change the seed or skip the gate's prompt:
test_miniboss_spawn_reach meets the dial of another seed's plan, and test_town and
test_doors do not wait for a plan made at the door.

Between frames the shim maps WRAM bank 1 at 0xD000 (#527). On a lag frame
VBlank's OAM DMA runs with SVBK = 2 (oam_guard, #512), and a frame can end
inside it: every test read of a 0xD000-0xDFFF variable (loop counter,
current screen, Cinder pools...) then returned bank-2 bytes for one frame.
The game's SVBK is put back before the next frame runs, so emulation is
unchanged. QUINTRA_RAW_SVBK=1 opts out.
stop() never writes <rom>.ram unless the caller passes ram_file=.
A cart copied into a temp dir without its .noi still resolves symbols
from rom/working/quintra.noi in the worktree.

pb.memory reads and writes of 0xD000-0xDFFF always mean WRAM bank 1, even
on a frame that ends inside the #512 OAM guard's bank-2 copy (#725).

No WRAM write happens before main() (#1117). crt0 spends ~68 frames
clearing and copying WRAM, and a between-frame write that lands mid-clear
corrupted a neighbour: when max-Will grew _DATA by 11 bytes, the clear loop
sat on _attract_mute at a frame end and _attract_demo came out 3, so every
boot-scripted run got a different seed. The per-frame writes now wait for
the main() hook (registered even under QUINTRA_KEEP_INTRO=1); load_state
opens the gate too, since a snapshot is past crt0. Without a _main symbol
the gate starts open, as before.

A slower boot deals the same dungeon. The run seed is loop_frame_counter at
the class-select A, and crt0 clears more WRAM for every new variable, so a
harmless change moved the counter by a frame or two and gave every
boot-scripted test another seed. TITLE_CLOCK_AT frames after power-on, with
the title idle, the counter is set to what it read on Dec 25 2026. On that
ROM this writes the value already there. QUINTRA_RAW_CLOCK=1 opts out.

And every test meets the title on the same frame. The boot is the only part
whose length moves, so tick TITLE_UP does not end before the title is up, nor
tick TITLE_RUNS before its clock counts: a slower boot runs its extra frames
inside those two ticks, unseen. From there on the same input meets the same
game, counted from power-on or from the title. The numbers are the frames of
the Dec 25 ROM, where neither waits. Not for the lore intro
(QUINTRA_KEEP_INTRO=1), which has no title there; same opt-out.
"""
import os
import re
from pathlib import Path

try:
    import pyboy as _pyboy_mod
except Exception:
    _pyboy_mod = None

_SVBK = 0xFF70
TITLE_CLOCK_AT, TITLE_CLOCK = 200, 120
TITLE_UP, TITLE_RUNS, BOOT_SLACK = 71, 82, 60
_SCREEN_TITLE = 1


class _BankOneView:
    """pb.memory, except that 0xD000-0xDFFF always means WRAM bank 1 (#725).

    oam_guard.c (#512) maps CGB WRAM bank 2 at 0xD000 for a few hundred
    cycles while it copies the finished OAM build. When an emulated frame
    ends inside that window, a plain read of a 0xD000 variable returns bank
    2's byte: loop_current_screen read 0 (SCREEN_BOOT) and looked like a
    softlock, and a write would land in bank 2 and be lost. The game itself
    never sees bank 2 outside that interrupt-off copy, so tests always mean
    bank 1. Everything else passes straight through.
    """

    __slots__ = ("_m",)

    def __init__(self, inner):
        self._m = inner

    def _bank2(self):
        return (self._m[_SVBK] & 7) == 2

    @staticmethod
    def _in_page(a):
        return isinstance(a, int) and 0xD000 <= a < 0xE000

    def _span(self, key):
        if (isinstance(key, slice) and isinstance(key.start, int)
                and isinstance(key.stop, int) and key.step in (None, 1)
                and key.start < 0xE000 and key.stop > 0xD000):
            return range(key.start, key.stop)
        return None

    def __getitem__(self, key):
        if self._in_page(key) and self._bank2():
            return self._m[1, key]
        span = self._span(key)
        if span is not None and self._bank2():
            return [self._m[1, a] if self._in_page(a) else self._m[a] for a in span]
        return self._m[key]

    def __setitem__(self, key, value):
        if self._in_page(key) and self._bank2():
            self._m[1, key] = value
            return
        span = self._span(key)
        if span is not None and self._bank2():
            vals = list(value) if not isinstance(value, int) else [value] * len(span)
            for a, v in zip(span, vals):
                if self._in_page(a):
                    self._m[1, a] = v
                else:
                    self._m[a] = v
            return
        self._m[key] = value

    def __getattr__(self, name):
        return getattr(self._m, name)


if _pyboy_mod is not None and not getattr(_pyboy_mod, "_quintra_mute_wrapped", False):
    _Orig = _pyboy_mod.PyBoy

    class _PyBoy(_Orig):
        @property
        def memory(self):
            # The base class keeps its own view (a Cython attribute); a
            # plain-Python base would assign it through the setter below.
            view = self.__dict__.get("_quintra_mem")
            raw = self.__dict__.get("_quintra_raw_mem")
            if raw is None:
                raw = _Orig.memory.__get__(self, _Orig)
            if view is None or view._m is not raw:
                view = _BankOneView(raw)
                self.__dict__["_quintra_mem"] = view
            return view

        @memory.setter
        def memory(self, value):
            self.__dict__["_quintra_raw_mem"] = value

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._quintra_muted = os.environ.get("QUINTRA_KEEP_VIGNETTES") == "1"
            self._quintra_syms = None
            rom = args[0] if args else kwargs.get("gamerom") or kwargs.get("filename")
            self._quintra_rom = str(rom) if rom else None
            # Open until a main() hook is in place (#1117).
            self._quintra_ready = True
            self._quintra_frames = 0
            self._quintra_hook_main()

        def _quintra_main_entered(self):
            self._quintra_ready = True
            self._quintra_mute_intro()
            self._quintra_no_rifts()

        def _quintra_hook_main(self):
            try:
                syms = self._quintra_load_syms()
                if syms and syms.get("main") is not None:
                    self.hook_register(0, syms["main"],
                                       lambda _c: self._quintra_main_entered(), None)
                    self._quintra_ready = False
            except Exception:
                return

        def _quintra_find_noi(self, rom):
            """Temp cart copies often omit the .noi next to the .gbc."""
            if rom:
                p = Path(rom).with_suffix(".noi")
                if p.exists():
                    return p
                stem = Path(rom).stem + ".noi"
            else:
                stem = "quintra.noi"
            candidates = []
            here = Path.cwd().resolve()
            for parent in (here, *here.parents):
                candidates.append(parent / "rom" / "working" / stem)
                candidates.append(parent / "rom" / "working" / "quintra.noi")
                if (parent / "src" / "game").is_dir():
                    break
            for c in candidates:
                if c.exists():
                    return c
            return None

        def _quintra_load_syms(self):
            if self._quintra_syms is not None:
                return self._quintra_syms
            rom = self._quintra_rom
            noi_path = self._quintra_find_noi(rom)
            if not noi_path:
                self._quintra_syms = False
                return False
            text = noi_path.read_text()

            def sym(name):
                m = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", text)
                return int(m.group(1), 16) if m else None

            self._quintra_syms = {
                "screen": sym("_loop_current_screen"),
                "seen": (sym("_run_state") or 0) + 60,
                "pending": sym("_room_start_vignette"),
                "mute": sym("_attract_mute"),
                "rifts": sym("_warp_zones_on"),
                "main": sym("_main"),
                "clock": sym("_loop_frame_counter"),
            }
            return self._quintra_syms

        def _quintra_mark_seen(self):
            # Only touch WRAM bank 0 (run_state). loop_current_screen and
            # room_start_vignette live in switchable 0xD000, so a mid-fight
            # SVBK change would make a screen read look like VIGNETTE and
            # inject START, or clobber the wrong byte.
            if os.environ.get("QUINTRA_KEEP_VIGNETTES") == "1":
                return
            if not self._quintra_ready:
                return
            syms = self._quintra_load_syms()
            if not syms or not syms.get("seen"):
                return
            try:
                self.memory[syms["seen"]] = 0xFF
                self.memory[syms["seen"] + 1] = 0xFF
            except Exception:
                return

        def _quintra_no_rifts(self):
            if os.environ.get("QUINTRA_RIFTS") == "1" or not self._quintra_ready:
                return
            syms = self._quintra_load_syms()
            if not syms or not syms.get("rifts"):
                return
            try:
                self.memory[syms["rifts"]] = 0
            except Exception:
                return

        def _quintra_mute_intro(self):
            if os.environ.get("QUINTRA_KEEP_INTRO") == "1":
                return
            if not self._quintra_ready:
                return
            syms = self._quintra_load_syms()
            if not syms or not syms.get("mute"):
                return
            try:
                # Bit 0 mutes the intro/attract; bit 1 lets gates commit
                # on contact (#282, ATTRACT_MUTE_EXIT_SKIP).
                keep_exit = os.environ.get("QUINTRA_KEEP_EXIT_CONFIRM") == "1"
                self.memory[syms["mute"]] = 1 if keep_exit else 3
            except Exception:
                return

        def stop(self, save=True, *args, **kwargs):
            # A bare stop() saves cartridge RAM as <rom>.ram, and every later
            # PyBoy boot of that ROM loads it: a stray suspend record put
            # CONTINUE on the title and broke unrelated tests run after it.
            # Tests that mean to keep SRAM pass ram_file=, so only those save.
            if "ram_file" not in kwargs:
                save = False
            return super().stop(save, *args, **kwargs)

        def _quintra_svbk_restore(self):
            saved = getattr(self, "_quintra_svbk", None)
            if saved is not None:
                self._quintra_svbk = None
                self.memory[0xFF70] = saved

        def _quintra_svbk_bank1(self):
            if os.environ.get("QUINTRA_RAW_SVBK") == "1":
                return
            sv = self.memory[0xFF70]
            if sv & 7 not in (0, 1):
                self._quintra_svbk = sv
                self.memory[0xFF70] = (sv & 0xF8) | 1

        def save_state(self, *args, **kwargs):
            # Snapshot the game's own SVBK, not the between-frame bank 1.
            self._quintra_svbk_restore()
            try:
                return super().save_state(*args, **kwargs)
            finally:
                self._quintra_svbk_bank1()

        def load_state(self, *args, **kwargs):
            self._quintra_svbk = None
            result = super().load_state(*args, **kwargs)
            # A snapshot is past crt0's WRAM clear (#1117), and has a clock
            # of its own.
            self._quintra_ready = True
            self._quintra_frames = TITLE_CLOCK_AT
            self._quintra_svbk_bank1()
            return result

        def _quintra_title_clock(self):
            if not self._quintra_ready or os.environ.get("QUINTRA_RAW_CLOCK") == "1":
                return
            syms = self._quintra_load_syms()
            if (syms and syms.get("clock") and syms.get("screen")
                    and self.memory[syms["screen"]] == _SCREEN_TITLE):
                self.memory[syms["clock"]] = TITLE_CLOCK & 0xFF
                self.memory[syms["clock"] + 1] = TITLE_CLOCK >> 8

        def _quintra_boot_done(self):
            """False while tick TITLE_UP or TITLE_RUNS has to wait."""
            if (self._quintra_frames not in (TITLE_UP, TITLE_RUNS)
                    or os.environ.get("QUINTRA_RAW_CLOCK") == "1"
                    or os.environ.get("QUINTRA_KEEP_INTRO") == "1"):
                return True
            syms = self._quintra_load_syms()
            if not (syms and syms.get("clock") and syms.get("screen")):
                return True
            screen = self.memory[syms["screen"]]
            if self._quintra_frames == TITLE_UP:
                return screen != 0          # 0: SCREEN_BOOT
            return screen != _SCREEN_TITLE or bool(
                self.memory[syms["clock"]] | self.memory[syms["clock"] + 1])

        def _quintra_tick1(self, *rest, **kwargs):
            self._quintra_frames += 1
            for _ in range(BOOT_SLACK):
                self._quintra_svbk_restore()
                result = super().tick(1, *rest, **kwargs)
                self._quintra_svbk_bank1()
                if self._quintra_boot_done():
                    break
                self._quintra_mute_intro()
                self._quintra_no_rifts()
            if self._quintra_frames == TITLE_CLOCK_AT:
                self._quintra_title_clock()
            return result

        def tick(self, *args, **kwargs):
            # Split tick(n) so a boot_room-style tick(90) cannot run
            # run_state_init, the one-frame delay, and the foyer arm in
            # one host call (seen would be cleared then armed unobserved).
            keep_v = os.environ.get("QUINTRA_KEEP_VIGNETTES") == "1"
            count = 1
            rest = args
            if args and isinstance(args[0], int):
                count = args[0]
                rest = args[1:]
            result = None
            raw = keep_v and os.environ.get("QUINTRA_KEEP_INTRO") == "1"
            for _ in range(max(1, count)):
                result = self._quintra_tick1(*rest, **kwargs)
                if raw:
                    continue
                if not keep_v:
                    self._quintra_mark_seen()
                self._quintra_mute_intro()
                self._quintra_no_rifts()
            return result

    _pyboy_mod.PyBoy = _PyBoy
    _pyboy_mod._quintra_mute_wrapped = True
