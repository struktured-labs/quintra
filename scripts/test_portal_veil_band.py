#!/usr/bin/env python3
"""A Riftwild portal keeps the hero visible when its veil lands in the HUD band.

The HUD band clip (render/obj_band.h, #760) turns OBJ off from line 135 to
the VBlank and marks the cut in LYC. lcd_veil_up used to record whether
sprites were on from LCDC alone. When a portal rebuild (den stair, hidden
cave stair) happened to raise the veil inside that window it saw sprites off,
OBJ_HIDE then cleared the cut mark, and lcd_veil_down never turned sprites
back on. The hero and every other sprite stayed invisible on the field until
the next cardinal transition. The live dens test hits this naturally on the
DROWNED vault exit at main f168a5ad, but only by timing, so this contract
forces the band cut at every lcd_veil_up and checks each secret's portal.

Live-ROM contract, all three with the cut forced:
  1. Den entry: the DROWNED stair into den room 40.
  2. Den exit: that den's entry stair back to the field.
  3. Hidden cave: the cave stair back to its field.
After each, LCDC has OBJ on and the hero's OAM slots sit on screen.
"""
from pyboy import PyBoy

import test_riftwild_dens as dens

CUT_LYC = 134            # OBJ_BAND_CUT_LYC
LCDC, LYC, OAM = 0xFF40, 0xFF45, 0xFE00
OBJON = 0x02
RS_CAVES = 65            # run_state.rift_caves (test_secret_merchants.py)
CAVE_FIELDS = dens.addr("_secret_cave_fields")
CAVE_TX, CAVE_TY, CAVE_BASE = 16, 13, 48


class BandCut:
    """At lcd_veil_up's entry, put the PPU in the band cut state: OBJ off
    by the band ISR, LYC holding the cut mark for the VBlank restore."""

    def __init__(self, pb):
        self.pb = pb
        self.armed = False
        self.hits = 0
        a = dens.addr("_lcd_veil_up")
        pb.hook_register(a >> 16, a & 0xFFFF, self._hit, None)

    def _hit(self, _ctx):
        if not self.armed:
            return
        self.hits += 1
        m = self.pb.memory
        m[LCDC] = m[LCDC] & ~OBJON & 0xFF
        m[LYC] = CUT_LYC

    def through(self, step):
        self.armed, self.hits = True, 0
        step()
        self.armed = False
        assert self.hits, "the portal raised no veil (test lost its hook)"


def hero_on_screen(pb):
    y, x = pb.memory[OAM], pb.memory[OAM + 1]
    return 16 <= y < 160 and 8 <= x < 168


def assert_visible(pb, where):
    assert pb.memory[LCDC] & OBJON, (
        f"{where}: sprites left off after the portal "
        f"(LCDC={pb.memory[LCDC]:#04x} LYC={pb.memory[LYC]})")
    seen = False
    for _ in range(16):   # step past any i-frame flicker frame
        pb.tick()
        seen = seen or hero_on_screen(pb)
    assert seen, f"{where}: hero OAM off screen {list(pb.memory[OAM:OAM + 4])}"


def main():
    pb = PyBoy(str(dens.ROM), window="null", sound_emulated=False)
    cut = BandCut(pb)
    dens.enter_riftwild(pb)

    # Den entry and exit (DROWNED: the Raft reaches its pond island).
    dens.teleport_field(pb, dens.DROWNED_FIELD)
    dens.calm(pb)
    pb.memory[dens.PL + dens.PL_WAYGEAR] |= dens.RAFT

    def enter_den():
        dens.feet_on(pb, 24, 22)
        dens.tick(pb, 150)
    cut.through(enter_den)
    assert dens.ws(pb) == dens.DEN_BASE + 4, f"den entry went to {dens.ws(pb)}"
    assert_visible(pb, "den entry")

    def leave_den():
        dens.feet_on(pb, 4, 4)
        dens.tick(pb, 150)
    cut.through(leave_den)
    assert dens.ws(pb) == dens.DROWNED_FIELD, f"den exit went to {dens.ws(pb)}"
    assert_visible(pb, "den exit")

    # Hidden cave: open the first cave's mouth, go down, come back up.
    dens.teleport_field(pb, 2)   # any ordinary field stamps the cave table
    field = pb.memory[CAVE_FIELDS]
    pb.memory[dens.RS + RS_CAVES] |= 1 << 3   # RIFT_CAVE_MOUTH(0)
    dens.teleport_field(pb, field)
    dens.calm(pb)
    assert dens.wide_tile(pb, CAVE_TX, CAVE_TY) == dens.PORTAL, "cave mouth shut"
    dens.feet_on(pb, CAVE_TX, CAVE_TY)
    dens.tick(pb, 150)
    assert dens.ws(pb) == CAVE_BASE, f"cave stair went to {dens.ws(pb)}"

    def leave_cave():
        dens.feet_on(pb, 3, 12)
        dens.tick(pb, 150)
    cut.through(leave_cave)
    assert dens.ws(pb) == field, f"cave exit went to {dens.ws(pb)}"
    assert_visible(pb, "cave exit")

    pb.stop(save=False)
    print("[portal-veil-band] den entry, den exit and cave exit keep the hero "
          "visible when the veil lands in the HUD band")


if __name__ == "__main__":
    main()
