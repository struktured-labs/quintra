"""Call a BANKED ROM function from a PyBoy hook, the way compiled code does.

GBDK compiles a call to a BANKED function as: push the arguments, then
`ld e, #bank; ld hl, #func; call ___sdcc_bcall_ehl`. The trampoline saves
the current ROM bank, switches, calls func and switches back. The caller
then drops its arguments (`add sp, #n`).

banked_call arms a one-shot hook at `at` (a bank-local address the game
reaches every frame, e.g. room_draw's entry) that builds that frame on the
game's own stack: the hooked PC as the final return address, the argument
bytes, then a bank-0 `add sp, #n; ret` stub as the trampoline's return
address. Execution resumes in the trampoline, runs the function, drops the
arguments in the stub, and returns to `at`, which then runs as it would
have. The function's return value (A) is recorded when the stub runs.

Only u8 arguments are supported (each one byte, in order, as SDCC lays
them out for a BANKED callee).
"""
from __future__ import annotations

import re
from pathlib import Path


def noi_symbols(rom_path):
    noi = Path(rom_path).with_suffix(".noi").read_text()
    return {m.group(1): int(m.group(2), 16)
            for m in re.finditer(r"DEF (\S+) 0x([0-9A-Fa-f]+)", noi)}


def _find_drop_stub(pb, n):
    """A bank-0 `add sp, #n; ret` (E8 nn C9) the cartridge already holds."""
    for a in range(0x0100, 0x3FFD):
        if (pb.memory[a], pb.memory[a + 1], pb.memory[a + 2]) == (0xE8, n, 0xC9):
            return a
    raise RuntimeError(f"no bank-0 'add sp, #{n}; ret' stub")


class BankedCall:
    def __init__(self, pb, rom_path, func, args, at):
        sym = noi_symbols(rom_path)
        self.pb, self.args = pb, bytes(args)
        self.func = sym[f"_{func}"]
        self.tramp = sym["___sdcc_bcall_ehl"]
        self.at = sym[f"_{at}"]
        self.stub = _find_drop_stub(pb, len(self.args)) if self.args else None
        self.done, self.result, self.armed = False, None, False
        self.args_sp = None

    def _fire(self, _):
        if self.armed or self.done:
            return
        self.armed = True
        pb, rf, m = self.pb, self.pb.register_file, self.pb.memory
        sp = rf.SP
        here = rf.PC
        # The final return: back to the hooked instruction.
        sp -= 2; m[sp], m[sp + 1] = here & 0xFF, here >> 8
        # The arguments, first at the lowest address.
        sp -= len(self.args)
        for k, b in enumerate(self.args):
            m[sp + k] = b
        # The trampoline returns into the drop stub (or straight back).
        ret = self.stub if self.args else here
        sp -= 2; m[sp], m[sp + 1] = ret & 0xFF, ret >> 8
        rf.SP = sp
        # The stub runs with SP at the arguments (the trampoline popped its
        # return address): only that visit is this call's return.
        self.args_sp = sp + 2
        rf.E = self.func >> 16
        rf.HL = self.func & 0xFFFF
        rf.PC = self.tramp
        if self.stub is not None:
            pb.hook_register(0, self.stub, self._returned, None)

    def _returned(self, _):
        # The stub is a shared epilogue: other code returns through it too.
        if self.done or self.pb.register_file.SP != self.args_sp:
            return
        self.result = self.pb.register_file.A
        self.done = True

    def run(self, max_ticks=10):
        bank, addr = self.at >> 16, self.at & 0xFFFF
        self.pb.hook_register(bank, addr, self._fire, None)
        try:
            for _ in range(max_ticks):
                self.pb.tick()
                if self.done:
                    break
        finally:
            self.pb.hook_deregister(bank, addr)
            if self.stub is not None and self.armed:
                self.pb.hook_deregister(0, self.stub)
        if not self.done:
            raise RuntimeError("the banked call never returned")
        return self.result
