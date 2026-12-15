"""Read and write a CGB VRAM bank without touching the game's VBK (#1307).

`pb.memory[0x9800]` reads whichever bank the game has selected. Tests used
to select the bank themselves (`pb.memory[0xFF4F] = 1`) and then put 0 back.
That 0 was a guess: if a frame ended mid-upload with VBK=1, the game's next
attribute write landed in the tile map, so a palette number showed up as a
tile (#572's trap, made by the test). That is what turned #1288's CI red.

PyBoy can address a VRAM bank directly (`pb.memory[1, 0x9800]`), so these
helpers never write VBK at all. They are safe even between ticks.

    from quintra_vram import vram, vram_write
    attrs = vram(pb, 1, 0x9800, 0x9814)     # list, [lo, hi)
    tile = vram(pb, 0, 0x9800 + 32 * row)   # one byte
    vram_write(pb, 1, 0x9800, [0] * 20)

`scripts/check_vbk_pokes.py` rejects a test that writes 0xFF4F itself,
unless the line says `# vbk-intent:` and why (a test that models a hardware
state on purpose).
"""

VRAM_LO, VRAM_HI = 0x8000, 0xA000


def _check(bank, lo, hi):
    if bank not in (0, 1):
        raise ValueError(f"VRAM bank {bank!r} is not 0 or 1")
    if not (VRAM_LO <= lo < hi <= VRAM_HI):
        raise ValueError(f"VRAM range {lo:#06x}..{hi:#06x} is outside "
                         f"{VRAM_LO:#06x}..{VRAM_HI:#06x}")


def vram(pb, bank, lo, hi=None):
    """Bank `bank`'s byte at `lo`, or its bytes in [lo, hi) as a list."""
    if hi is None:
        _check(bank, lo, lo + 1)
        return pb.memory[bank, lo]
    _check(bank, lo, hi)
    # PyBoy rejects a banked slice whose end is exactly 0xA000.
    if hi == VRAM_HI:
        head = list(pb.memory[bank, lo:hi - 1]) if hi - 1 > lo else []
        return head + [pb.memory[bank, hi - 1]]
    return list(pb.memory[bank, lo:hi])


def vram_write(pb, bank, addr, data):
    """Write one byte (an int) or a sequence of bytes at `addr` in `bank`."""
    if isinstance(data, int):
        _check(bank, addr, addr + 1)
        pb.memory[bank, addr] = data
        return
    data = list(data)
    if not data:
        return
    _check(bank, addr, addr + len(data))
    for i, value in enumerate(data):
        pb.memory[bank, addr + i] = value
