"""Input keyed to loop passes, not frames (#1075).

A test that presses buttons on frame numbers plays a different game on a
faster or slower ROM: the same frame lands on a different loop pass. A hook
on room_tick's entry instead sets its keys (A) and pressed (E) arguments
and the input globals from a pass counter, so every ROM plays the same
game pass for pass and only the frames it takes differ. Used by
test_arena_frame_time and test_oam_post_defeat.

    drive = PassInput(pb, rom, on_pass=fn)   # fn(n) runs at each pass entry
    ... pb.tick() ...                        # drive.n = passes entered
"""
import re

J_RIGHT, J_LEFT, J_UP, J_DOWN, J_A = 0x01, 0x02, 0x04, 0x08, 0x10
DIRS = (J_LEFT, J_UP, J_RIGHT, J_DOWN)


def default_keys(n):
    """Walk the four directions 45 passes each; A held 3 passes in 8."""
    return DIRS[(n // 45) % 4] | (J_A if n % 8 < 3 else 0)


class PassInput:
    def __init__(self, pb, rom, on_pass=None, keys=default_keys):
        noi = rom.with_suffix(".noi").read_text()

        def sym(name):
            m = re.search(rf"^DEF {name} 0x([0-9A-Fa-f]+)$", noi, re.M)
            v = int(m.group(1), 16)
            return v >> 16, v & 0xFFFF

        self.pb, self.keys_of, self.on_pass = pb, keys, on_pass
        self.k_addr = sym("_input_keys")[1]
        self.p_addr = sym("_input_pressed")[1]
        self.v_addr = sym("_input_prev")[1]
        self.n, self.prev = 0, 0
        bank, addr = sym("_room_tick")
        pb.hook_register(bank, addr, self._enter, None)

    def _enter(self, _):
        n, mem = self.n, self.pb.memory
        keys = self.keys_of(n) & 0xFF
        pressed = keys & ~self.prev & 0xFF
        mem[self.k_addr], mem[self.p_addr] = keys, pressed
        mem[self.v_addr] = self.prev
        self.prev = keys
        if self.on_pass:
            self.on_pass(n)
        # sdcccall(1): room_tick(u8 keys, u8 pressed) takes keys in A and
        # pressed in E; input_poll has already loaded them from the pad.
        self.pb.register_file.A = keys
        self.pb.register_file.E = pressed
        self.n = n + 1
