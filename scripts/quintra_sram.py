"""Battery SRAM access for PyBoy tests that cannot corrupt a save (#550).

Never poke the MBC registers to reach cart RAM from a test. Writing 0x0A to
0x0000, reading 0xA000.., then writing 0 back disables cart RAM under the
game: if the game is mid-way through a suspend save (room entry can
straddle a frame boundary), the rest of the record is lost. Writing 0x4000
also switches the RAM bank under the game.

PyBoy's banked view, pb.memory[bank, addr], reads and writes cart RAM
directly, ignoring the enable and bank registers, and leaves the game's
own mapping alone. A slice ending at 0xC000 raises, so whole-bank reads
stop at 0xBFFF and add the last byte.
"""

SRAM_START = 0xA000
SRAM_LAST = 0xBFFF
SRAM_BANK_SIZE = 0x2000
SRAM_BANKS = 4
SUSPEND_BANK = 0
META_BANK = 1


def sram_bank(pb, bank=SUSPEND_BANK):
    """All 8 KiB of one cart RAM bank, as bytes."""
    m = pb.memory
    return bytes(m[bank, SRAM_START:SRAM_LAST]) + bytes((m[bank, SRAM_LAST],))


def sram_battery(pb):
    """The whole 32 KiB battery, bank 0 first (the .sav layout)."""
    return b"".join(sram_bank(pb, bank) for bank in range(SRAM_BANKS))


def sram_read(pb, bank, addr, length=1):
    """`length` bytes from `addr` (0xA000..0xBFFF) in `bank`."""
    if not (SRAM_START <= addr and addr + length - 1 <= SRAM_LAST):
        raise ValueError(f"cart RAM read out of range: {addr:#x}+{length}")
    m = pb.memory
    return bytes(m[bank, addr + i] for i in range(length))


def sram_byte(pb, bank, addr):
    return pb.memory[bank, addr]


def sram_u16(pb, bank, addr):
    m = pb.memory
    return m[bank, addr] | (m[bank, addr + 1] << 8)


def sram_write(pb, bank, addr, data):
    """Write bytes (or one int) at `addr` in `bank`."""
    if isinstance(data, int):
        data = bytes((data,))
    if not (SRAM_START <= addr and addr + len(data) - 1 <= SRAM_LAST):
        raise ValueError(f"cart RAM write out of range: {addr:#x}+{len(data)}")
    m = pb.memory
    for i, b in enumerate(data):
        m[bank, addr + i] = b


def suspend_complete(data):
    """True when `data` (bank 0 bytes) holds a whole, checksummed suspend
    record: "QS", version, run/player lengths, payload, sum & 0xFF."""
    if len(data) < 5 or data[:2] != b"QS":
        return False
    n = data[3] + data[4]
    end = 5 + n
    if end >= len(data):
        return False
    # sram_save_run writes the header first and the payload a byte at a
    # time, so a frame boundary can land mid-write. Over zero-filled SRAM
    # that partial record (header, zero payload, zero sum) checksums. A real
    # record is never all zero (hp_max > 0), so it is not complete yet.
    if not any(data[5:end]):
        return False
    return sum(data[5:end]) & 0xFF == data[end]
