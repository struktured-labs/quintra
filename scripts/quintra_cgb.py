"""Read CGB palette RAM without disturbing the cartridge.

The port has one index register for the game and the test. A PyBoy frame can
end while the game is halfway through writing a colour; a test that moves the
index then and leaves it sends the rest of that write to the wrong place, and
the colour stays wrong for good. Always put the index back.
"""
from contextlib import contextmanager

BG_INDEX, OBJ_INDEX = 0xFF68, 0xFF6A


@contextmanager
def palette_index_kept(pb, obj=False):
    port = OBJ_INDEX if obj else BG_INDEX
    saved = pb.memory[port] & 0xBF        # bit 6 reads as 1 and is not stored
    try:
        yield port
    finally:
        pb.memory[port] = saved


def cgb_bytes(pb, first, count, obj=False):
    """`count` bytes of BG (or OBJ) palette RAM from byte `first`."""
    out = []
    with palette_index_kept(pb, obj) as port:
        for i in range(first, first + count):
            pb.memory[port] = i
            out.append(pb.memory[port + 1])
    return out


def palette_words(pb, slot, obj=False):
    """The four colours of one palette slot as BGR555 words."""
    raw = cgb_bytes(pb, slot * 8, 8, obj)
    return [raw[i] | raw[i + 1] << 8 for i in range(0, 8, 2)]
