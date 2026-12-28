#!/usr/bin/env python3
"""The mGBA balance bot answers the Doom Strike and Briar's Bramble Creep (#1623).

The PyBoy pilot learned both in #1621 (test_pilot_doom.py). This runs the
bot's own Lua (walkable through can_step, kiln_hot and the DoomPilot table,
lifted out of scripts/quintra_balance_bot.lua) under lupa against a live
ROM, closed loop: every frame DoomPilot.filter's keys press the PyBoy pad.

  1. Doom Strike omen on Harkstone, Kiln King and Briar Crown, from a cell
     7+ steps from shelter (the scenarios of test_pilot_doom.py). The bot's
     own plan holds A. Control: unfiltered, the hero is struck (10 -> 2 HP).
     Bot: it is spared by a real strike (not a cancel), on a cell in from the
     rect's edge, never pressing a pad that does not move it (the statue box
     under Harkstone's stone), and standing on the cell with no key held
     (the plan's keys there cost boss wins on rbm-train-2).
  2. Bramble Creep on the hero in a corner. The bot's plan pushes toward the
     band's wall, stabbing. Control: the feet are on live thorn. Bot: off
     the twigs by the warning's end, never on live thorn.
  3. ROM-free: an omen is believed only in a boss room that is not Hexa's,
     with every field one boss_doom_begin_len writes (stale bytes at
     reach_queue+614 are not an omen); bands only while Briar's hedge is
     live; both launchers pass the addresses; the frame loop calls the
     filter; and the whole bot still compiles under Lua 5.4 (the main chunk
     is at the 200-local limit).

usage: PYTHONPATH=scripts/quintra_sitecustomize \\
       uv run --with pyboy --with lupa python scripts/test_bot_doom_shelter.py
"""
import io
import sys
from pathlib import Path

from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import test_pilot_doom as P  # noqa: E402
from test_boss_identity import PL, addr  # noqa: E402

BOT = (ROOT / "scripts/quintra_balance_bot.lua").read_text()
KEY_A, KEY_B = 0x01, 0x02
KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN = 0x10, 0x20, 0x40, 0x80
PYBOY_BUTTONS = ((KEY_A, "a"), (KEY_B, "b"), (KEY_RIGHT, "right"),
                 (KEY_LEFT, "left"), (KEY_UP, "up"), (KEY_DOWN, "down"))
WALL_KEY = (KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT)      # bb_side N, S, W, E
ENV = {
    "QUINTRA_REACH_QUEUE_ADDR": "_reach_queue",
    "QUINTRA_BOSS_ROOM_ADDR": "_procgen_current_room_is_boss",
    "QUINTRA_HEXA_ACTIVE_ADDR": "_hexa_boss_active",
    "QUINTRA_LARGE_BOSS_ADDR": "_large_boss_index",
    "QUINTRA_BB_PHASE_ADDR": "_bb_phase",
    "QUINTRA_BB_SIDE_ADDR": "_bb_side",
    "QUINTRA_SERPENT_TAIL_ADDR": "_serpent_tail_active",
    "QUINTRA_KILN_ON_ADDR": "_kiln_on",
    "QUINTRA_KILN_TX_ADDR": "_kiln_tx",
    "QUINTRA_KILN_TY_ADDR": "_kiln_ty",
}
check = P.check
ATTR_DRY = 0x08         # briar_bar.c: a warned band's twig (floor palette, bank 1)


def chunk(start, end):
    a = BOT.index(start)
    return BOT[a:BOT.index(end, a)]


class Bot:
    """The bot's walk model and DoomPilot under lupa, reading `mem`."""

    def __init__(self, mem, env, mutate=None):
        self.mem = mem
        lua = self.lua = LuaRuntime(unpack_returned_tuples=True)
        g = lua.globals()
        g.read8 = lambda a: mem[int(a) & 0xFFFF]
        g.ENVV = lua.table_from({k: str(v) for k, v in env.items()})
        lua.execute(f"""
            emu = {{ read8 = function(_, a) return read8(a) end }}
            os.getenv = function(k) return ENVV[k] end
            KEY_A, KEY_B, KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN =
                {KEY_A}, {KEY_B}, {KEY_RIGHT}, {KEY_LEFT}, {KEY_UP}, {KEY_DOWN}
            CARD_DX, CARD_DY = {{0, 1, 0, -1}}, {{-1, 0, 1, 0}}
            CARD_KEYS = {{KEY_UP, KEY_RIGHT, KEY_DOWN, KEY_LEFT}}
            CLASS, RS, WX, WB = 0, 0, 0, 0
            QUINTRA_ARENA_W, QUINTRA_ARENA_H = 160, 136
        """)
        g.EN = env.get("EN", 0)
        g.TM = env.get("TM", 0)
        g.WW = env.get("WW", 0)
        g.WH = env.get("WH", 0)
        lua.execute(chunk("function walkable(tile)", "-- Stock headless mGBA"))
        lua.execute(chunk("function world_body_walkable(cx, cy)",
                          "-- #1480: the kiln's door is in its south face"))
        lua.execute(chunk("tile_cache, tile_cache_w, tile_cache_h = {}, -1, -1",
                          "-- Player shots originate"))
        lua.execute("KILN_ON = tonumber(os.getenv('QUINTRA_KILN_ON_ADDR') or '') or 0\n"
                    "KILN_TX = tonumber(os.getenv('QUINTRA_KILN_TX_ADDR') or '') or 0\n"
                    "KILN_TY = tonumber(os.getenv('QUINTRA_KILN_TY_ADDR') or '') or 0")
        if mutate:
            lua.execute(mutate)

    def keys(self, keys, frame):
        g = self.lua.globals()
        m = self.mem
        if g.WW:
            g.QUINTRA_ARENA_W = m[g.WW] or 160
            g.QUINTRA_ARENA_H = m[g.WH] or 136
        self.lua.execute("tile_cache = {}")
        px = m[PL + 9] | m[PL + 10] << 8
        py = m[PL + 11] | m[PL + 12] << 8
        px -= 0x10000 if px >= 0x8000 else 0
        py -= 0x10000 if py >= 0x8000 else 0
        return int(g.DoomPilot.filter(px, py, keys, frame)), (px, py)


def live_env():
    env = {k: addr(v) for k, v in ENV.items()}
    env.update(EN=addr("_entities"), TM=addr("_room_tilemap"),
               WW=addr("_room_world_width"), WH=addr("_room_world_height"))
    return env


class Pad:
    def __init__(self, pb):
        self.pb, self.held = pb, 0

    def set(self, keys):
        for bit, name in PYBOY_BUTTONS:
            if keys & bit and not self.held & bit:
                self.pb.button_press(name)
            elif self.held & bit and not keys & bit:
                self.pb.button_release(name)
        self.held = keys & 0xF3


def feet(pose):
    return ((pose[0] + 8) & 0xFF) >> 3, ((pose[1] + 12) & 0xFF) >> 3


MUTATE = None   # set by a mutation harness: Lua run after the bot loads


def omen_case(name, setup, keep):
    for bot in (False, True):
        pb, boss = setup()
        try:
            env = P.env_for(pb)
            obs = env.observe()
            start = P.far_cell(obs)
            P.hero_at_cell(pb, start)
            reach = P.rpc.doom_safe_cells(obs)
            deepest = max(d for _, d in reach.values())
            b, pad = Bot(pb.memory, live_env(), MUTATE), Pad(pb)
            rects = obs["doom"]["rects"]
            stall = longest = idle = 0
            last = at_strike = keys = None
            for n in range(400):
                keep(pb, boss)
                pb.memory[P.HP] = 10
                pb.memory[P.IFRAMES] = 120
                keys, pose = b.keys(KEY_A, n)
                if not bot:
                    keys = 0
                stall = stall + 1 if keys & 0xF0 and pose == last else 0
                longest = max(longest, stall)
                # No pad at all while still outside every safe rect: a guard
                # that over-blocks (a turn read as a dash) stands the hero
                # still on the way.
                idle += not keys & 0xF0 and P.depth_of(feet(pose), rects) < 0
                last, at_strike = pose, (feet(pose), keys)
                pad.set(keys)
                pb.tick(1, render=False, sound=False)
                if pb.memory[P.DOOM] != 1:
                    break
            else:
                raise AssertionError(f"{name}: the omen never struck")
            assert pb.memory[P.DOOM] == 2 and pb.memory[P.DOOM + 1] == P.RECOVER, (
                f"{name}: the omen ended without a strike")
            hp = pb.memory[P.HP]
            if not bot:
                check(hp == 2, f"{name}: control, a hero standing at {start} is struck (hp {hp})")
                continue
            cell, last_keys = at_strike
            check(hp == 10, f"{name}: the bot from {start} is spared (hp {hp})")
            check(longest <= P.STALL_MAX,
                  f"{name}: no pad held against a wall (longest {longest} frames)")
            check(idle == 0, f"{name}: no frame without a pad before shelter ({idle})")
            check(P.depth_of(cell, rects) >= min(deepest, 1),
                  f"{name}: it stands in from the edge at {cell} "
                  f"(depth {P.depth_of(cell, rects)}, deepest {deepest})")
            check(last_keys == 0,
                  f"{name}: on the safe cell it stands with no key held (keys {last_keys:#x})")
        finally:
            pb.stop(save=False)


def bramble_case():
    import test_briar_bar as T
    from test_briar_crown import vram_cell
    f = T.Fight()
    pb, boss = f.pb, f.boss
    side_addr, phase_addr = addr("_bb_side"), addr("_bb_phase")
    try:
        f.hero = (40, 100)
        hp = f.set_act(3)            # #1726: the creep is Act IV's
        f.full_growth(hp)
        snap = io.BytesIO()
        pb.save_state(snap)
        for spot in P.BRAMBLE_SPOTS:
            for bot in (False, True):
                snap.seek(0)
                pb.load_state(snap)
                f.hero = spot
                f.tick(hp=hp)
                f.hero = None
                b, pad = Bot(pb.memory, live_env(), MUTATE), Pad(pb)
                b.keys(0, 0)                     # the bot sees the walls idle
                pb.memory[T.CREEP_T] = 1         # the creep starts on the hero
                on_thorn = live = 0
                at = None
                out_at_live = on_twig = None
                for n in range(1, 2 * 48 + T.HOLD + 200):
                    pb.memory[P.HP] = 10
                    pb.memory[boss + 14] = hp
                    # Act IV grows two walls at once. This case is about one
                    # band and the plan that pushes into it, so drop the other.
                    pb.memory[phase_addr + 1] = 0
                    T.clear_shots(pb, boss)
                    ph = pb.memory[T.PHASE]
                    # The fight's plan: toward the band's wall, stabbing.
                    k = 0 if pb.memory[phase_addr] else 1
                    stab = KEY_A if n % 12 < 3 else 0
                    want = WALL_KEY[pb.memory[side_addr + k] & 3] | stab if ph else 0
                    keys, pose = b.keys(want, n)
                    pad.set(keys if bot else want)
                    was = ph
                    pb.tick(1, render=False, sound=False)
                    ph = pb.memory[T.PHASE]
                    t, a = vram_cell(pb, feet((pb.memory[PL + 9] | pb.memory[PL + 10] << 8,
                                               pb.memory[PL + 11] | pb.memory[PL + 12] << 8)))
                    before, at = at, (pb.memory[PL + 9], pb.memory[PL + 11])
                    if was == 1 and ph == 1:
                        # The last warning frame wins. Twigs are painted on bare
                        # floor only (a corner cell under the hedge stays
                        # hedge), so this is the strictest check VRAM allows.
                        on_twig = a == ATTR_DRY
                    if ph in (2, 3):
                        if out_at_live is None:
                            out_at_live = not on_twig
                        live += 1
                        # The thorns are the twig tiles gone live. Buds, roses
                        # and the stretched neck (#1726) share the attribute.
                        # Only where it can bite: the body's throw (#1785) tries
                        # its landing spots, and one may lie on thorn for a
                        # frame or two: under fresh i-frames, or (#1828, a
                        # free throw) with the hero not yet at rest.
                        on_thorn += (a == T.ATTR_LIVE and 9 <= t <= 11
                                     and pb.memory[PL + 15] < 50 and at == before)
                    if live and ph == 0:
                        break
                    if n == 60 and not live and ph == 0:
                        raise AssertionError("no Bramble Creep started")
                who = "bot" if bot else "control"
                check(live > 0, f"bramble {spot} ({who}): the thorns went live")
                if bot:
                    check(on_thorn == 0, f"bramble {spot}: the bot's feet were on live "
                          f"thorn {on_thorn} frames")
                    check(bool(out_at_live), f"bramble {spot}: the bot left the band in "
                          f"its warning, before the thorns went live")
                else:
                    check(on_thorn > 0, f"bramble {spot}: control, the fight's plan puts "
                          f"the feet on live thorn ({on_thorn} frames; on a twig as the "
                          f"warning ended: {not out_at_live})")
    finally:
        pb.stop(save=False)


def rom_free_gates():
    class Mem(dict):
        def __getitem__(self, k):
            return self.get(k, 0)
    mem = Mem()
    env = {"QUINTRA_REACH_QUEUE_ADDR": 0xD000, "QUINTRA_BOSS_ROOM_ADDR": 0xC000,
           "QUINTRA_HEXA_ACTIVE_ADDR": 0xC001, "QUINTRA_BB_PHASE_ADDR": 0xC010,
           "QUINTRA_BB_SIDE_ADDR": 0xC012, "QUINTRA_SERPENT_TAIL_ADDR": 0xC014,
           "WW": 0xC002, "WH": 0xC003}
    b = Bot(mem, env)
    omen = b.lua.globals().DoomPilot.omen
    base = 0xD000 + 614
    for k, v in enumerate((1, 150, 150, 1, 4, 5, 3, 3)):
        mem[base + k] = v
    check(omen() is None, "an omen is not believed outside a boss room")
    mem[0xC000] = 1
    got = omen()
    check(got is not None and got["left"] == 150
          and [got["rects"][1][i] for i in range(1, 5)] == [4, 5, 3, 3],
          "an omen in a boss room is read: 150 ticks, rect (4, 5, 3, 3)")
    for k, v, what in ((2, 1, "a length no omen has"), (1, 0, "no ticks left"),
                       (1, 151, "more ticks left than its length"),
                       (3, 4, "four rects"), (6, 0xF0, "a rect wider than 7"),
                       (4, 30, "a rect past the room")):
        keep = mem[base + k]
        mem[base + k] = v
        check(omen() is None, f"stale bytes at reach_queue+614 are no omen: {what}")
        mem[base + k] = keep
    mem[0xC001] = 1
    check(omen() is None, "no omen in Hexa's sanctum (its coil shares the bytes)")
    mem[0xC001] = 0
    boxes = b.lua.globals().DoomPilot.thorn_boxes
    mem[0xC010] = 1
    check(len(boxes(40, 40)) == 0, "no band without Briar's live hedge (a fall mid-creep)")
    mem[0xC014] = 1
    check(len(boxes(40, 40)) == 1, "a warned band with the hedge live")
    # A re-press of a direction let go within TAP_PASSES frames is the
    # cart's dodge-dash: through an omen it is dropped, and it is let through
    # once the window has passed, or with no omen and no band.
    lua = b.lua
    lua.execute("DoomPilot.doom_pad = function() return DP_NEXT end")
    g = lua.globals()
    taps = []
    for frame, want, nxt in ((1, KEY_RIGHT, KEY_RIGHT), (2, 0, 0), (3, KEY_RIGHT, KEY_RIGHT),
                             (4, KEY_RIGHT, KEY_RIGHT), (19, KEY_RIGHT, KEY_RIGHT)):
        g.DP_NEXT = nxt
        mem[0xC010] = 0
        taps.append(int(g.DoomPilot.filter(40, 40, want, frame)) & 0xF0)
    check(taps == [KEY_RIGHT, 0, 0, 0, KEY_RIGHT],
          f"through an omen a re-press within the dash window is dropped: {taps}")
    # room.c taps on the last FRESH press: a turn in between is a new tap.
    turn = []
    for frame, k in ((40, KEY_LEFT), (41, KEY_UP), (42, KEY_LEFT), (43, KEY_UP | KEY_LEFT)):
        g.DP_NEXT = k
        turn.append(int(g.DoomPilot.filter(40, 40, 0, frame)) & 0xF0)
    check(turn == [KEY_LEFT, KEY_UP, KEY_LEFT, KEY_UP | KEY_LEFT],
          f"through an omen a turn (L, U, L) costs no frame: {turn}")
    g.DP_NEXT = KEY_RIGHT
    held = int(g.DoomPilot.filter(40, 40, KEY_A | KEY_B, 60))
    check(held == KEY_RIGHT | KEY_B,
          f"walking to shelter, B stays held (a ward) and A is let go: {held:#x}")
    g.DP_NEXT = None
    out = [int(g.DoomPilot.filter(40, 40, k, f)) & 0xF0
           for f, k in ((80, KEY_LEFT), (81, 0), (82, KEY_LEFT))]
    check(out == [KEY_LEFT, 0, KEY_LEFT], f"with no omen the bot's own dash goes through: {out}")
    for f in ("scripts/run_balance_bot.sh", "scripts/balance_sweep.py"):
        text = (ROOT / f).read_text()
        missing = [k for k in ENV if k.startswith("QUINTRA_") and "KILN" not in k
                   and k not in text]
        check(not missing, f"{f} passes the DoomPilot addresses {missing or ''}")
    check("keys = QuintraPearl.filter(px, py, DoomPilot.filter(px, py, keys, frames))" in BOT
          and "doom_shelter_keys" not in BOT,
          "the bot's frame loop runs DoomPilot.filter on its final keys")
    import lupa.lua54 as l54
    err = l54.LuaRuntime().eval(
        'function(s) local f, e = load(s, "bot"); return e end')(BOT)
    check(err is None, f"the bot compiles under Lua 5.4 (200-local limit): {err}")


def main():
    rom_free_gates()
    omen_case("Harkstone", P.harkstone, P.harkstone_keep)
    omen_case("Kiln King", P.kiln, P.kiln_keep)
    omen_case("Briar Crown", P.briar, P.briar_keep)
    bramble_case()
    print(f"test_bot_doom_shelter: {'FAIL' if P.failures else 'PASS'} "
          f"({P.failures} failure(s))")
    return 1 if P.failures else 0


if __name__ == "__main__":
    sys.exit(main())
