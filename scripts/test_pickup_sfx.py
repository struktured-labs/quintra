#!/usr/bin/env python3
"""Each pickup type and each menu action has its own sound (#1296).

The coin's B5 -> E6 chirp used to stand in for menu confirms, page exits,
puzzle pedestals and more, so a playtester heard "coin" all over the game.
Now SFX_COIN is for money only.

Live (PyBoy): hooks on the three SFX entry points (_sfx_play, the banked
_sfx_play_reward and _sfx_play_cue) record which voice each action fires.
- Menus: title START and class-select A confirm; the class cursor ticks;
  class-select B cancels. None of them plays the coin.
- Pickups through the real collision path: a coin plays SFX_COIN; a heart
  SFX_HEART; an MP wisp the magic reward; an Iron Heart SFX_CUE_HEART_UP;
  the Boomerang key tool SFX_CUE_KEY; a plain relic the relic reward. Only
  the coin plays SFX_COIN, and each voice reaches CH1's registers.
Static: no SFX_COIN call outside pickup.c's two coin sites, and the puzzle
pedestals (churn, crux, rime, ferry) play SFX_CUE_STEP.
"""
import re
import sys
from pathlib import Path

from pyboy import PyBoy

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()
ENT = 28   # entity_t bytes
DEBUG = bool(__import__("os").environ.get("PICKUP_SFX_DEBUG"))


def addr(name):
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(f"missing symbol {name}")
    return int(match.group(1), 16)


def enum(header, first):
    """{name: value} of the anonymous enum whose first member is `first`."""
    text = (ROOT / header).read_text()
    body = text[text.index(first):].split("};", 1)[0]
    out, n = {}, 0
    for raw in body.splitlines():
        line = raw.split("//", 1)[0].strip().rstrip(",")
        if not line:
            continue
        if "=" in line:
            name, value = (p.strip() for p in line.split("=", 1))
            n = int(value, 0)
        else:
            name = line
        out[name] = n
        n += 1
    return out


SFX = enum("src/audio/sfx.h", "SFX_FIRE = 0")
REWARD = enum("src/audio/sfx.h", "SFX_REWARD_RELIC = 0")
CUE = enum("src/audio/sfx.h", "SFX_CUE_HEART_UP = 0")
PL, EN, SCREEN, DIRECTOR_KIND = map(addr, (
    "_player", "_entities", "_loop_current_screen", "_room_encounter_kind"))


def item_index(item_id):
    src = (ROOT / "src/generated/items.c").read_text()
    table = src[src.index("const item_def_t items"):]
    ids = [int(x) for x in re.findall(r"\.id=(\d+)", table)]
    return ids.index(item_id)


IRON_HEART = item_index(20)   # ITEM_ID_IRON_HEART (pickup.h)
BOOMERANG = item_index(45)    # KEY_ITEM_FIRST (player.h)
PLAIN_RELIC = item_index(21)  # a stat relic: neither a heart nor a key


def static_contract():
    hits = []
    for path in sorted((ROOT / "src").rglob("*.c")):
        for n, line in enumerate(path.read_text().splitlines(), 1):
            if "sfx_play(SFX_COIN)" in line:
                hits.append(f"{path.relative_to(ROOT)}:{n}")
    assert len(hits) == 2 and all(h.startswith("src/game/pickup.c:") for h in hits), (
        "SFX_COIN must play only at pickup.c's two coin sites", hits)
    pickup = (ROOT / "src/game/pickup.c").read_text()
    for kind in ("PICKUP_COIN_1", "PICKUP_COIN_5"):
        arm = pickup.split(f"case {kind}:", 1)[1].split("break;", 1)[0]
        assert "sfx_play(SFX_COIN)" in arm, f"{kind} lost its coin sound"
    for room in ("churn_room.c", "crux_tick.c", "rime_room.c", "ferry_room.c"):
        src = (ROOT / "src/game" / room).read_text()
        assert "sfx_play_cue(SFX_CUE_STEP)" in src, f"{room}: pedestal step voice"
    cue = (ROOT / "src/audio/cue_sfx.c").read_text()
    assert "NR2" not in cue and "NR3" not in cue, "a cue wrote the music channels"
    assert "if (sfx_melody_locked()) return;" in cue, "a cue cuts a fanfare"


class Recorder:
    def __init__(self, pb):
        self.pb, self.seen = pb, []
        for label, sym in (("play", "_sfx_play"), ("reward", "_sfx_play_reward"),
                           ("cue", "_sfx_play_cue")):
            a = addr(sym)
            pb.hook_register(a >> 16, a & 0xFFFF, self.hit, label)

    def hit(self, label):
        # sfx_play takes its id in A. A BANKED call arrives through the bank
        # trampoline with A = the bank and the argument on the stack at SP+6.
        if label == "play":
            arg = self.pb.register_file.A
        else:
            arg = self.pb.memory[self.pb.register_file.SP + 6]
        self.seen.append((label, arg))

    def take(self):
        out, self.seen = self.seen, []
        return out


def press(pb, button, held=4, released=4):
    pb.button_press(button)
    for _ in range(held):
        pb.tick()
    pb.button_release(button)
    for _ in range(released):
        pb.tick()


def put16(pb, address, pixels):
    pb.memory[address] = pixels & 0xFF
    pb.memory[address + 1] = (pixels >> 8) & 0xFF


def settle(pb, frames=120):
    """Let any entry or clear melody release CH1: rewards defer to it."""
    for _ in range(frames):
        pb.memory[DIRECTOR_KIND] = 0
        pb.memory[PL + 15] = 120
        pb.tick()


def collect(pb, rec, kind, item=0, prep=None, frames=4):
    """Drop one pickup under the hero; return the voices it fired."""
    settle(pb)
    for i in range(32 * ENT):
        pb.memory[EN + i] = 0
    e = EN + 31 * ENT
    px = pb.memory[PL + 9] | (pb.memory[PL + 10] << 8)
    py = pb.memory[PL + 11] | (pb.memory[PL + 12] << 8)
    if prep:
        prep()
    rec.take()
    pb.memory[e] = 3
    pb.memory[e + 1] = 3
    put16(pb, e + 3, px + 4)
    put16(pb, e + 7, py + 8)
    pb.memory[e + 14] = 1
    pb.memory[e + 16] = 240
    pb.memory[e + 17] = kind
    pb.memory[e + 18] = item
    pb.memory[e + 25] = 0x66
    regs = []
    for _ in range(frames):
        pb.memory[PL + 15] = 120
        pb.tick()
        regs.append(tuple(pb.memory[0xFF10 + k] for k in range(5)))
    assert pb.memory[e] == 0, f"pickup kind {kind} (item {item}) was not collected"
    return rec.take(), regs


def main():
    static_contract()
    pb = PyBoy(str(ROM), window="null", cgb=True)
    try:
        rec = Recorder(pb)
        for _ in range(240):
            pb.tick()
        # Title START -> class select: a menu confirm, not the coin.
        rec.take()
        press(pb, "start")
        for _ in range(30):
            pb.tick()
        title = rec.take()
        assert ("cue", CUE["SFX_CUE_CONFIRM"]) in title, ("title START", title)
        # Class select: the cursor ticks, B cancels back to the title.
        press(pb, "down")
        assert rec.take() == [("cue", CUE["SFX_CUE_CURSOR"])], "class cursor"
        press(pb, "up")
        rec.take()
        press(pb, "b")
        for _ in range(30):
            pb.tick()
        assert ("cue", CUE["SFX_CUE_CANCEL"]) in rec.take(), "class-select cancel"
        press(pb, "start")
        for _ in range(30):
            pb.tick()
        rec.take()
        press(pb, "a")
        for _ in range(80):
            pb.tick()
        menu = rec.take()
        assert ("cue", CUE["SFX_CUE_CONFIRM"]) in menu, ("class confirm", menu)
        assert pb.memory[SCREEN] == 5, "the run did not start"
        settle(pb, 60)

        coin = ("play", SFX["SFX_COIN"])
        cases = []

        def hurt():
            pb.memory[PL + 1] = 8
            pb.memory[PL + 2] = 6

        def low_mp():
            pb.memory[PL + 3] = 4
            pb.memory[PL + 4] = 2

        def coins():
            pb.memory[PL + 15] = 120

        tier = addr("_room_appearance_tier")

        def no_tier_rise(then=None):
            # A gear-tier rise (1/3/6 relics) plays its own three-note
            # fanfare with a melody lock, muting any pickup voice that
            # frame. Pin the shown tier at the top so these pickups are
            # heard as themselves (the equip ping that plays instead is
            # overwritten by the pickup voice later in the same frame).
            def prep():
                pb.memory[tier] = 3
                if then:
                    then()
            return prep

        # The last column is the voice's own CH1 envelope (NR12), read back
        # the frame it plays (or the next): proof the voice was heard, not just called.
        for label, kind, item, prep, want, nr12 in (
            ("coin", 1, 0, coins, coin, None),
            ("heart", 0, 0, hurt, ("play", SFX["SFX_HEART"]), 0x93),
            ("MP wisp", 6, 0, low_mp, ("reward", REWARD["SFX_REWARD_MAGIC"]), 0xA3),
            ("Iron Heart", 3, IRON_HEART, no_tier_rise(hurt),
             ("cue", CUE["SFX_CUE_HEART_UP"]), 0xB4),
            ("Boomerang", 3, BOOMERANG, no_tier_rise(),
             ("cue", CUE["SFX_CUE_KEY"]), 0xA2),
            ("stat relic", 3, PLAIN_RELIC, no_tier_rise(),
             ("reward", REWARD["SFX_REWARD_RELIC"]), 0xD4),
        ):
            fired, regs = collect(pb, rec, kind, item, prep)
            assert want in fired, f"{label}: expected {want}, fired {fired}"
            if label != "coin":
                assert coin not in fired, f"{label} played the coin sound: {fired}"
            if nr12 is not None:
                # The pinned tier makes the first relic a tier drop, whose
                # art reload can push the voice into the next frame.
                heard = next((r for r in regs[:2] if r[2] == nr12), None)
                assert heard, (
                    f"{label}: CH1 envelopes {[hex(r[2]) for r in regs[:2]]}, "
                    f"never its own {nr12:#04x}: another voice took the pulse",
                    fired)
                regs = [heard]
            cases.append((label, want, regs[0][:3]))
            if DEBUG:
                print(label, fired, regs)
        voices = [w for _, w, _ in cases]
        assert len(set(voices)) == len(voices), ("two pickup types share a voice", cases)
        for label, want, nr in cases:
            print(f"[pickup-sfx] {label:<11} {want[0]}:{want[1]}  NR10-12={nr}")
        print("[pickup-sfx] PASS: menus and six pickup types each fire their own voice; "
              "only the coin plays SFX_COIN")
    finally:
        pb.stop(save=False)


if __name__ == "__main__":
    sys.exit(main())
