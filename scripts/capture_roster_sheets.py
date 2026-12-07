#!/usr/bin/env python3
"""Headless sprite-audit contact sheets, one PNG per roster.

Every sprite is drawn by the real cartridge. Bodies are created by calling
the ROM's own banked spawners (enemy_spawn, pickup_spawn_item, ...) through
a one-shot CPU detour at input_poll's entry, so tile/palette/AI init is the
game's, not a Python re-implementation. Captures start from the prebuilt
per-stage save states in tmp/stage-states/, so each stage's room-entry art
loads are the real ones.

Crops are fixed windows anchored on the entity's world position (so a body
that jumps between frames shows as a shifted crop), deduplicated by OAM
signature (tile, attr, offset of every OBJ inside the window), and drawn at
4x nearest-neighbour. "neutral" crops repaint every BG palette to one flat
grey so transparency / colour-0 boxes are unambiguous.

Usage:
  QUINTRA_TEST_ROM=tmp/audit/rom/quintra.gbc \
  PYTHONPATH=scripts/quintra_sitecustomize:scripts \
  uv run -q --with pyboy --with pillow --with numpy \
      python scripts/capture_roster_sheets.py [roster ...]
Rosters: heroes monsters bosses npcs items projectiles (default: all).
Outputs: tmp/audit/<roster>.png (+ tmp/audit/work/ logs).
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from pyboy import PyBoy

ROOT = Path(__file__).resolve().parent.parent
ROM = Path(os.environ.get("QUINTRA_TEST_ROM", ROOT / "rom/working/quintra.gbc"))
if not ROM.is_absolute():
    ROM = ROOT / ROM
NOI = ROM.with_suffix(".noi").read_text()
STATES = ROOT / "tmp/stage-states"
OUT = Path(os.environ.get("QUINTRA_AUDIT_OUT", ROOT / "tmp/audit"))
WORK = OUT / "work"
SCALE = 4
CLASSES = ("wolfkin", "sauran", "corvin", "picsean", "vespine")
NEUTRAL = (0x13, 0x13, 0x15)        # RGB555 components: flat grey-blue
SKIP_ENEMIES = {40, 42, 43}         # basilisks: audited separately


def addr(name):
    m = re.search(rf"DEF {re.escape(name)} 0x([0-9A-Fa-f]+)", NOI)
    if not m:
        raise RuntimeError(f"missing symbol {name}")
    return int(m.group(1), 16)


PLAYER = addr("_player")
ENTITIES = addr("_entities")
RUN_STATE = addr("_run_state")
CAM_X, CAM_Y = addr("_room_camera_x"), addr("_room_camera_y")
SCREEN = addr("_loop_current_screen")
HOOK = addr("_input_poll")
BCALL = addr("___sdcc_bcall_ehl")
ENT = 28


def font(size=12):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


class Emu:
    """PyBoy session with a queue of native banked calls."""

    def __init__(self, state: Path | None):
        self.pb = PyBoy(str(ROM), window="null", cgb=True,
                        sound_emulated=False)
        if state is not None:
            with open(state, "rb") as f:
                self.pb.load_state(f)
        self.queue = []
        self.busy = None
        self.results = []
        self.neutral = False
        self.pb.hook_register(0, HOOK, self._hook, None)

    # ---- native banked calls -------------------------------------------
    def _hook(self, _ctx):
        rf = self.pb.register_file
        if self.busy is not None:
            nbytes = self.busy
            self.results.append(rf.A)
            rf.SP = (rf.SP + nbytes) & 0xFFFF
            self.busy = None
            return
        if not self.queue:
            return
        sym, args = self.queue.pop(0)
        target = addr(sym)
        blob = bytearray()
        for value, size in args:
            blob += (value & ((1 << (8 * size)) - 1)).to_bytes(size, "little")
        sp = rf.SP - len(blob)
        for i, b in enumerate(blob):
            self.pb.memory[sp + i] = b
        sp -= 2
        self.pb.memory[sp] = HOOK & 0xFF
        self.pb.memory[sp + 1] = HOOK >> 8
        rf.SP = sp
        rf.E = target >> 16
        rf.HL = target & 0xFFFF
        rf.PC = BCALL
        self.busy = len(blob)

    def call(self, sym, *args, ticks=3):
        """Queue `sym(args)`; args are (value, size) pairs. Returns A."""
        n = len(self.results)
        self.queue.append((sym, args))
        for _ in range(600):
            self.tick(1)
            if len(self.results) > n:
                break
        self.call_wait = _
        if ticks:
            self.tick(ticks)
        return self.results[n] if len(self.results) > n else None

    def spawn_enemy(self, eid, tx, ty):
        return self.call("_enemy_spawn", (eid, 1), (tx, 1), (ty, 1), ticks=0)

    # ---- helpers ---------------------------------------------------------
    def m(self, a):
        return self.pb.memory[a]

    def r16(self, a):
        v = self.pb.memory[a] | (self.pb.memory[a + 1] << 8)
        return v - 0x10000 if v & 0x8000 else v

    def w16(self, a, v):
        self.pb.memory[a] = v & 0xFF
        self.pb.memory[a + 1] = (v >> 8) & 0xFF

    def paint_neutral(self):
        mem = self.pb.memory
        r, g, b = NEUTRAL
        c = r | (g << 5) | (b << 10)
        mem[0xFF68] = 0x80
        for _ in range(32):
            mem[0xFF69] = c & 0xFF
            mem[0xFF69] = c >> 8

    def tick(self, n=1, keepalive=None):
        for _ in range(n):
            if keepalive:
                keepalive(self)
            if self.neutral:
                self.paint_neutral()
            self.pb.tick(1, True)

    def screen(self):
        return self.pb.screen.image.convert("RGB").copy()

    def oam(self):
        tall = bool(self.m(0xFF40) & 0x04)
        out = []
        for i in range(40):
            y, x, t, a = (self.m(0xFE00 + i * 4 + k) for k in range(4))
            if y == 0 or y >= 160 or x == 0 or x >= 168:
                continue
            out.append((i, x - 8, y - 16, t, a, 16 if tall else 8))
        return out

    def entity(self, i):
        e = ENTITIES + i * ENT
        return [self.m(e + k) for k in range(ENT)]

    def ent_world(self, i):
        e = ENTITIES + i * ENT
        return self.r16(e + 3), self.r16(e + 7)

    def ent_screen(self, i):
        x, y = self.ent_world(i)
        return x - self.m(CAM_X), y - self.m(CAM_Y)

    def player_screen(self):
        return (self.r16(PLAYER + 9) - self.m(CAM_X),
                self.r16(PLAYER + 11) - self.m(CAM_Y))

    def kill_types(self, types=(1, 2, 3, 4), keep=()):
        for i in range(32):
            if i in keep:
                continue
            e = ENTITIES + i * ENT
            if self.m(e) in types:
                for k in range(ENT):
                    self.pb.memory[e + k] = 0

    def stop(self):
        self.pb.stop(save=False)


def state_path(kind, stage=None, cls="wolfkin"):
    if kind == "village":
        return STATES / f"quintra-village-after-stage-{stage:02d}-{cls}.pyboy"
    if kind == "riftwild":
        return STATES / f"quintra-riftwild-after-stage-{stage:02d}-{cls}.pyboy"
    return STATES / f"quintra-stage-{stage:02d}-{kind}-{cls}.pyboy"


def crop(img, x, y, w, h, fill=(255, 0, 255)):
    """Crop with out-of-screen padding."""
    out = Image.new("RGB", (w, h), fill)
    if x >= 160 or y >= 144 or x + w <= 0 or y + h <= 0:
        return out
    out.paste(img.crop((max(0, x), max(0, y),
                        min(160, x + w), min(144, y + h))),
              (max(0, -x), max(0, -y)))
    return out


def oam_signature(oam, x, y, w, h, exclude=()):
    sig = []
    for i, ox, oy, t, a, th in oam:
        if i in exclude:
            continue
        if ox + 8 > x and ox < x + w and oy + th > y and oy < y + h:
            sig.append((ox - x, oy - y, t, a))
    return tuple(sorted(sig))


class Sheet:
    """Rows of labelled 4x crops."""

    def __init__(self, title):
        self.title = title
        self.rows = []   # (label, [(img, caption)])

    def add(self, label, cells):
        if cells:
            self.rows.append((label, cells))

    def save(self, path: Path, max_cols=10):
        f, fs = font(14), font(11)
        label_w = 190
        rows = []
        for label, cells in self.rows:
            for k in range(0, len(cells), max_cols):
                rows.append((label if k == 0 else "", cells[k:k + max_cols]))
        cw = [max(im.width for im, _ in cs) * SCALE + 8 for _, cs in rows]
        heights = [max(im.height for im, _ in cs) * SCALE + 22 for _, cs in rows]
        W = max(label_w + w * len(cs) for w, (_, cs) in zip(cw, rows)) + 8
        H = 30 + sum(heights)
        sheet = Image.new("RGB", (W, H), (24, 24, 28))
        d = ImageDraw.Draw(sheet)
        d.text((8, 6), self.title, fill=(255, 255, 200), font=font(16))
        y = 30
        spans = []   # (label, y0, y1) for the per-row crops below
        for (label, cells), h, cell_w in zip(rows, heights, cw):
            if label:
                spans.append([label, y, y + h])
            elif spans:
                spans[-1][2] = y + h
            d.line((0, y, W, y), fill=(60, 60, 70))
            for li, line in enumerate(label.split("\n")):
                d.text((6, y + 4 + li * 15), line, fill=(230, 230, 230), font=f)
            x = label_w
            for im, cap in cells:
                big = im.resize((im.width * SCALE, im.height * SCALE),
                                Image.NEAREST)
                sheet.paste(big, (x, y + 4))
                d.text((x, y + 6 + big.height), cap, fill=(170, 200, 255),
                       font=fs)
                x += cell_w
            y += h
        sheet.save(path)
        print("wrote", path, sheet.size)
        # One PNG per labelled row as well, so a single sprite can be
        # reviewed without opening an 11k-pixel sheet.
        rows_dir = path.parent / (path.stem + "_rows")
        rows_dir.mkdir(parents=True, exist_ok=True)
        for k, (label, y0, y1) in enumerate(spans):
            slug = re.sub(r"[^a-z0-9]+", "_", label.split("\n")[0].lower()).strip("_")
            sheet.crop((0, y0, W, y1)).save(rows_dir / f"{k:02d}_{slug}.png")


def collect(emu, anchor_fn, frames, win, every=1, maxn=8, exclude_fn=None,
            keepalive=None, stop_fn=None, full=False):
    """Tick `frames` times; keep a crop per unique pixel content.

    The LCD image returned after a tick was drawn from the OAM that was
    live *before* that tick's VBlank DMA, so the presence test uses the
    pre-tick OAM and anchor. Dedupe is on crop pixels (several bodies
    animate by streaming new pixels into a fixed OBJ tile).
    """
    dx, dy, w, h = win
    seen, cells = set(), []
    for f in range(frames):
        a = anchor_fn(emu)
        exc = exclude_fn(emu) if exclude_fn else ()
        oam = emu.oam()
        emu.tick(1, keepalive)
        if stop_fn and stop_fn(emu):
            break
        if f % every or a is None:
            continue
        x, y = a[0] + dx, a[1] + dy
        sig = oam_signature(oam, x, y, w, h, exc)
        if not sig and not full:
            continue
        im = crop(emu.screen(), x, y, w, h)
        key = im.tobytes()
        if key in seen:
            continue
        seen.add(key)
        flip = "".join(sorted({"X" if t[3] & 0x20 else "" for t in sig}
                              | {"Y" if t[3] & 0x40 else "" for t in sig}))
        cells.append((im, f"f{f}{' flip' + flip if flip else ''}"))
        if len(cells) >= maxn:
            break
    return cells


def player_slots(emu):
    """OAM slots overlapping the player's 16x16 body."""
    px, py = emu.player_screen()
    return {i for i, ox, oy, t, a, th in emu.oam()
            if px - 2 <= ox <= px + 10 and py - 2 <= oy <= py + 10}


def keep_player_safe(emu):
    emu.pb.memory[PLAYER + 2] = emu.m(PLAYER + 1)   # hp = hp_max
    emu.pb.memory[PLAYER + 15] = 200                # iframes


def compact_arena(emu):
    """Compact, obstacle-free court with camera at (0, 0)."""
    mem = emu.pb.memory
    mem[addr("_procgen_current_room_is_large")] = 0
    mem[addr("_room_world_width")] = 160
    mem[addr("_room_world_height")] = 136
    mem[CAM_X] = mem[CAM_Y] = 0
    mem[0xFF43] = mem[0xFF42] = 0
    tm = addr("_room_tilemap")
    for i in range(20 * 17):
        mem[tm + i] = 1


# ---------------------------------------------------------------------------
# monsters
# ---------------------------------------------------------------------------
STAGE_POOLS = [
    [0, 30, 12, 9, 13, 33, 2], [12, 2, 4, 9, 13, 29, 36, 39],
    [11, 6, 4, 14, 25, 15, 40, 39, 41], [5, 28, 3, 6, 10, 16, 32, 35, 36],
    [12, 5, 6, 15, 17, 26, 32, 38, 41], [7, 5, 11, 19, 22, 27, 32, 35, 37, 44],
    [4, 7, 18, 20, 21, 24, 32, 36, 42, 37], [7, 11, 8, 20, 21, 23, 32, 35, 37, 38],
    [11, 15, 19, 20, 21, 31, 32, 43, 35, 44],
]
STAGE_NAMES = ("Crystal", "Verdant", "Ember", "Frost", "Mire", "Shadow",
               "Golden", "Bloodmoon", "Void")


def enemy_names():
    src = (ROOT / "src/generated/enemies.c").read_text()
    return {int(i): n for i, n in re.findall(r'\{ \.id=(\d+), \.name="([^"]+)"', src)}


def first_home(eid):
    for s, pool in enumerate(STAGE_POOLS):
        if eid in pool:
            return s
    return 0


def capture_monster(emu, eid, log):
    """Spawn one enemy natively, sample it with the player left then right."""
    emu.kill_types((1, 2, 4))
    compact_arena(emu)
    emu.w16(PLAYER + 9, 136)
    emu.w16(PLAYER + 11, 64)
    idx = emu.spawn_enemy(eid, 5, 6)
    if idx is None or idx >= 32:
        log.write(f"enemy {eid}: spawn refused ({idx})\n")
        return [], None
    ent = emu.entity(idx)
    log.write(f"enemy {eid}: waited {emu.call_wait} slot {idx} tile {ent[12]} pal {ent[13]} "
              f"hp {ent[14]} hitbox {ent[25]:#x} ai {ent[17:25]}\n")

    def alive(e):
        b = e.entity(idx)
        return b[0] == 2 and (b[1] & 1) and b[17] == eid

    def anchor(e):
        return e.ent_screen(idx) if alive(e) else None

    def keep(e):
        keep_player_safe(e)
        e.kill_types((1, 2, 4), keep=(idx,))   # shots/FX go to their roster
        # pin the body near the middle so it stays inside the crop/court
        x, y = e.ent_world(idx)
        # (stays clear of fixed room OBJ fixtures: Ember's bolt marker and
        # Golden's ware frame sit right of x=80)
        if not (24 <= x <= 56 and 24 <= y <= 80):
            base = ENTITIES + idx * ENT
            e.w16(base + 3, 40)
            e.w16(base + 7, 48)

    win = (-8, -8, 32, 32)
    if eid in (33, 34, 38, 37, 1, 4, 6, 8, 14):
        win = (-16, -16, 48, 48)
    cells = collect(emu, anchor, 200, win, every=2, maxn=7,
                    exclude_fn=player_slots, keepalive=keep)
    emu.w16(PLAYER + 9, 16)
    emu.w16(PLAYER + 11, 64)
    cells += collect(emu, anchor, 200, win, every=2, maxn=5,
                     exclude_fn=player_slots, keepalive=keep)
    return cells, ent


def roster_monsters():
    names = enemy_names()
    sheet = Sheet("monsters - native enemy_spawn in each stage's court "
                  "(neutral BG; crop 32x32 at entity x-8,y-8, 48x48 for big bodies; first run = player right of it, then player left)")
    ctx = Sheet("monsters - natural context: court/entry rooms as the game "
                "spawned them (no poking)")
    log = open(WORK / "monsters.log", "w")
    done = set()
    natural = set()
    for stage, pool in enumerate(STAGE_POOLS):
        for kind in ("court", "entry"):
            emu = Emu(state_path(kind, stage + 1))
            emu.tick(20)
            ents = {}
            for i in range(32):
                b = emu.entity(i)
                if b[0] == 2 and b[1] & 1:
                    ents.setdefault(b[17], i)
            ctx.add(f"S{stage + 1} {STAGE_NAMES[stage]} {kind}\n"
                    f"ids {sorted(ents)}", [(emu.screen(), "t+20")])
            # natural-spawn control crops (same neutral BG treatment)
            emu.neutral = True
            for eid, i in sorted(ents.items()):
                if eid in natural or eid in SKIP_ENEMIES:
                    continue
                # walk the camera to it: park the hero 40px away (safe)
                wx, wy = emu.ent_world(i)
                emu.w16(PLAYER + 9, wx + (40 if wx < 120 else -40))
                emu.w16(PLAYER + 11, wy)
                emu.tick(24, keep_player_safe)
                if emu.entity(i)[0] != 2:
                    continue
                natural.add(eid)
                big = eid in (33, 34, 38, 37, 1, 4, 6, 8, 14)
                win = (-16, -16, 48, 48) if big else (-8, -8, 32, 32)
                cells = collect(emu, lambda e, i=i: e.ent_screen(i)
                                if e.entity(i)[0] == 2 else None, 120, win,
                                every=2, maxn=6, exclude_fn=player_slots,
                                keepalive=keep_player_safe)
                b = emu.entity(i)
                sheet.add(f"NATURAL #{eid} {names.get(eid, '?')}\n"
                          f"S{stage + 1} {kind} (game spawn)\n"
                          f"tile {b[12]} pal {b[13]}", cells)
            emu.stop()
        emu = Emu(state_path("court", stage + 1))
        emu.tick(4)
        emu.neutral = True
        extra = [1, 34] if stage == 0 else []
        for eid in pool + extra:
            if eid in SKIP_ENEMIES:
                continue
            home = eid in done
            if home and eid != 44:
                continue
            cells, ent = capture_monster(emu, eid, log)
            tag = f"#{eid} {names.get(eid, '?')}\nS{stage + 1} {STAGE_NAMES[stage]}"
            if ent:
                tag += f"\ntile {ent[12]} pal {ent[13]}"
            if home:
                tag += "\n(repeat)"
            sheet.add(tag, cells)
            done.add(eid)
            log.flush()
        emu.stop()
    log.close()
    sheet.save(OUT / "monsters.png", max_cols=10)
    ctx.save(OUT / "monsters_context.png", max_cols=2)


# ---------------------------------------------------------------------------
# heroes
# ---------------------------------------------------------------------------
def hold(emu, buttons, frames, cb=None):
    for b in buttons:
        emu.pb.button_press(b)
    out = []
    for f in range(frames):
        emu.tick(1, keep_player_safe_noflash)
        if cb:
            r = cb(emu, f)
            if r:
                out.append(r)
    for b in buttons:
        emu.pb.button_release(b)
    return out


def keep_player_safe_noflash(emu):
    emu.pb.memory[PLAYER + 2] = emu.m(PLAYER + 1)


def hero_capture(emu, label_cells, buttons, frames, maxn, caption, every=1,
                 win=(-12, -12, 40, 40), enemy_slots=True):
    seen = set()
    cells = []

    def cb(e, f):
        if f % every or len(cells) >= maxn:
            return None
        px, py = e.player_screen()
        x, y = px + win[0], py + win[1]
        sig = oam_signature(e.oam(), x, y, win[2], win[3])
        if not sig or sig in seen:
            return None
        seen.add(sig)
        cells.append((crop(e.screen(), x, y, win[2], win[3]),
                      f"{caption} f{f}"))
        return True

    hold(emu, buttons, frames, cb)
    return cells


def roster_heroes():
    sheet = Sheet("heroes - live player in a compact court, neutral BG "
                  "(crop 40x40 at player x-12,y-12)")
    log = open(WORK / "heroes.log", "w")
    for cid, cls in enumerate(CLASSES):
        emu = Emu(state_path("court", 1, cls))
        emu.tick(4)
        emu.kill_types((1, 2, 3, 4))
        compact_arena(emu)
        emu.neutral = True
        emu.w16(PLAYER + 9, 72)
        emu.w16(PLAYER + 11, 60)
        emu.tick(40, keep_player_safe_noflash)
        # four facings: tap each direction then idle
        idle = []
        for d in ("down", "left", "up", "right"):
            emu.w16(PLAYER + 9, 72)
            emu.w16(PLAYER + 11, 60)
            hold(emu, [d], 2)
            emu.tick(20, keep_player_safe_noflash)
            px, py = emu.player_screen()
            idle.append((crop(emu.screen(), px - 12, py - 12, 40, 40),
                         f"idle {d}"))
        sheet.add(f"{cls}\nidle facings", idle)
        # walk cycles (dedupe by OAM signature)
        for d in ("down", "left", "up", "right"):
            emu.w16(PLAYER + 9, 72 if d != "right" else 40)
            emu.w16(PLAYER + 11, 60 if d != "down" else 30)
            if d == "left":
                emu.w16(PLAYER + 9, 120)
            if d == "up":
                emu.w16(PLAYER + 11, 100)
            emu.tick(10, keep_player_safe_noflash)
            cells = hero_capture(emu, None, [d], 48, 6, f"walk {d}")
            sheet.add(f"{cls}\nwalk {d}", cells)
        # attack poses (A) facing right and down
        for d in ("right", "down"):
            emu.kill_types((1, 4))
            emu.w16(PLAYER + 9, 40 if d == "right" else 72)
            emu.w16(PLAYER + 11, 60 if d == "right" else 30)
            hold(emu, [d], 2)
            emu.tick(30, keep_player_safe_noflash)
            emu.pb.memory[PLAYER + 42] = 0     # no MAX: plain primary
            cells = hero_capture(emu, None, ["a"], 24, 6, f"A {d}",
                                 win=(-20, -20, 56, 56))
            sheet.add(f"{cls}\nattack (A) {d}", cells)
            emu.tick(40, keep_player_safe_noflash)
        # hurt pose: drop iframes and touch an enemy body
        emu.kill_types((1, 2, 4))
        emu.w16(PLAYER + 9, 72)
        emu.w16(PLAYER + 11, 60)
        emu.pb.memory[PLAYER + 15] = 0
        idx = emu.spawn_enemy(0, 9, 7)
        hurt = hero_capture(emu, None, [], 40, 4, "hurt",
                            win=(-12, -12, 40, 40))
        emu.kill_types((1, 2, 4))
        sheet.add(f"{cls}\nhurt (contact)", hurt)
        emu.tick(90, keep_player_safe)
        # MAX: full Will + A+right
        emu.kill_types((1, 2, 4))
        emu.w16(PLAYER + 9, 40)
        emu.w16(PLAYER + 11, 60)
        hold(emu, ["right"], 2)
        emu.tick(10, keep_player_safe_noflash)
        try:
            emu.pb.memory[addr("_picsean_vortex_slow_charge")] = 0
        except RuntimeError:
            pass
        emu.pb.memory[PLAYER + 42] = 90
        emu.pb.memory[PLAYER + 48] = 1
        emu.tick(2, keep_player_safe_noflash)
        cells = hero_capture(emu, None, ["right", "a"], 60, 10, "MAX",
                             every=3, win=(-32, -28, 80, 72))
        sheet.add(f"{cls}\nWill MAX (A+right)", cells)
        emu.tick(120, keep_player_safe_noflash)
        # Spirit Convergence (ascended form): full MP + A+B
        emu.kill_types((1, 2, 4))
        emu.pb.memory[PLAYER + 4] = emu.m(PLAYER + 3)
        emu.pb.memory[PLAYER + 42] = 0
        emu.w16(PLAYER + 9, 72)
        emu.w16(PLAYER + 11, 60)
        emu.tick(4, keep_player_safe_noflash)
        cells = hero_capture(emu, None, ["a", "b"], 30, 4, "A+B",
                             every=2, win=(-20, -20, 56, 56))
        cells += hero_capture(emu, None, ["right"], 40, 4, "asc walk",
                              every=2, win=(-12, -12, 40, 40))
        cells += hero_capture(emu, None, ["down"], 40, 4, "asc walk",
                              every=2, win=(-12, -12, 40, 40))
        log.write(f"{cls}: mp {emu.m(PLAYER + 4)}/{emu.m(PLAYER + 3)}\n")
        sheet.add(f"{cls}\nA+B oath /\nconvergence (full MP)", cells)
        emu.stop()
    log.close()
    sheet.save(OUT / "heroes.png", max_cols=10)


# ---------------------------------------------------------------------------
# bosses / minibosses: full LCD frames from the boss & sanctuary checkpoints
# ---------------------------------------------------------------------------
def roster_bosses():
    sheet = Sheet("minibosses & bosses - full LCD from the real boss / court "
                  "checkpoints (unique frames over ~6 s; HP poked for phases)")
    log = open(WORK / "bosses.log", "w")
    for stage in range(1, 10):
        emu = Emu(state_path("boss", stage))
        cells = []
        seen = set()
        giants = []
        for f in range(360):
            emu.tick(1, keep_player_safe)
            if f == 5:
                giants = [i for i in range(32) if emu.entity(i)[0] == 2
                          and emu.entity(i)[1] & 1]
                log.write(f"stage {stage}: enemies {[(i, emu.entity(i)[12], emu.entity(i)[14], emu.entity(i)[17:22]) for i in giants]}\n")
            if f in (150, 250) and giants:
                # push the weak point under each phase threshold
                for i in giants:
                    b = ENTITIES + i * ENT
                    emu.pb.memory[b + 14] = max(1, emu.m(b + 14) // 2)
            if f % 30 == 0:
                img = emu.screen()
                h = hash(img.tobytes())
                if h not in seen:
                    seen.add(h)
                    cells.append((img, f"f{f}"))
        sheet.add(f"S{stage} {STAGE_NAMES[stage - 1]}\nColossus", cells[:8])
        emu.stop()
    # minibosses: sanctuary checkpoints sit before the boss; minibosses are
    # in the court checkpoint rooms when the procgen put them there.
    for stage in range(1, 10):
        for kind in ("sanctuary",):
            emu = Emu(state_path(kind, stage))
            emu.tick(30, keep_player_safe)
            cells = [(emu.screen(), kind)]
            emu.stop()
            sheet.add(f"S{stage} {kind}", cells)
    log.close()
    sheet.save(OUT / "bosses.png", max_cols=8)


# ---------------------------------------------------------------------------
# npcs
# ---------------------------------------------------------------------------
def roster_npcs():
    sheet = Sheet("npcs - village / Riftwild residents as the game placed them "
                  "(crop 40x40 at entity x-12,y-12) + full screens")
    log = open(WORK / "npcs.log", "w")
    sources = [("village", 3), ("village", 6)] + [("riftwild", s) for s in (1, 4, 8)]
    for kind, stage in sources:
        emu = Emu(state_path(kind, stage))
        emu.tick(30, keep_player_safe)
        sheet.add(f"{kind} after S{stage}\nfull screen", [(emu.screen(), "screen")])
        cells = []
        for i in range(32):
            b = emu.entity(i)
            if b[0] in (2, 3) and b[1] & 1:
                log.write(f"{kind}{stage} slot {i} type {b[0]} tile {b[12]} pal {b[13]} kind {b[17]} ai {b[17:25]} at {emu.ent_screen(i)}\n")
                if b[0] == 3 and b[17] in (7, 8, 9, 10, 12, 15, 17, 18, 21, 23):
                    frames = collect(emu, lambda e, i=i: e.ent_screen(i), 60,
                                     (-12, -12, 40, 40), every=4, maxn=3,
                                     exclude_fn=player_slots,
                                     keepalive=keep_player_safe)
                    cells += [(im, f"k{b[17]} t{b[12]} {c}") for im, c in frames]
        sheet.add(f"{kind} after S{stage}\nresidents\n(k=pickup kind,\nt=tile)", cells)
        emu.stop()
    # dungeon/visual NPC spawners in a neutral court
    emu = Emu(state_path("court", 1))
    emu.tick(4)
    emu.neutral = True
    for sym in ("_pickup_spawn_villager", "_pickup_spawn_merchant",
                "_pickup_spawn_smith", "_pickup_spawn_apothecary",
                "_pickup_spawn_cartographer", "_pickup_spawn_waykeeper"):
        emu.kill_types((1, 2, 3, 4))
        compact_arena(emu)
        emu.w16(PLAYER + 9, 130)
        emu.w16(PLAYER + 11, 100)
        idx = emu.call(sym, (64, 2), (56, 2))
        if idx is None or idx >= 32:
            log.write(f"{sym}: spawn refused {idx}\n")
            continue
        b = emu.entity(idx)
        log.write(f"{sym}: slot {idx} tile {b[12]} pal {b[13]}\n")
        frames = collect(emu, lambda e: e.ent_screen(idx), 90,
                         (-12, -12, 40, 40), every=3, maxn=4,
                         exclude_fn=player_slots, keepalive=keep_player_safe)
        sheet.add(f"{sym[14:]}\n(dungeon court,\nstage 1 art)\ntile {b[12]} pal {b[13]}",
                  frames)
    emu.stop()
    log.close()
    sheet.save(OUT / "npcs.png", max_cols=6)


# ---------------------------------------------------------------------------
# items & pickups
# ---------------------------------------------------------------------------
def roster_items():
    sheet = Sheet("items & pickups - native pickup_spawn* in a stage-1 court, "
                  "neutral BG (crop 24x24 at x-4,y-4)")
    log = open(WORK / "items.log", "w")
    n_items = len(re.findall(r'\.name\s*=', (ROOT / "src/generated/items.c").read_text()))
    item_names = re.findall(r'\.name\s*=\s*"([^"]*)"', (ROOT / "src/generated/items.c").read_text())
    emu = Emu(state_path("court", 1))
    emu.tick(4)
    emu.neutral = True

    def grab_many(spawns, label, win=(-4, -4, 24, 24), frames=40):
        cells = []
        for sym, args, cap in spawns:
            emu.kill_types((1, 2, 3, 4))
            compact_arena(emu)
            emu.w16(PLAYER + 9, 136)
            emu.w16(PLAYER + 11, 110)
            idx = emu.call(sym, *args)
            if idx is None or idx >= 32:
                log.write(f"{cap}: refused {idx}\n")
                continue
            b = emu.entity(idx)
            log.write(f"{cap}: slot {idx} type {b[0]} tile {b[12]} pal {b[13]} ai {b[17:25]}\n")
            got = collect(emu, lambda e: e.ent_screen(idx), frames, win,
                          every=2, maxn=2, exclude_fn=player_slots,
                          keepalive=keep_player_safe)
            cells += [(im, f"{cap}") for im, _ in got]
        sheet.add(label, cells)

    kinds = [(0, "heart"), (1, "coin1"), (2, "coin5"), (6, "mp"),
             (11, "rift sigil"), (14, "surge"), (24, "wildcard"),
             (26, "antidote"), (27, "powerup"), (28, "roulette")]
    grab_many([("_pickup_spawn", ((k, 1), (64, 2), (56, 2)), n) for k, n in kinds],
              "pickup_spawn(kind)")
    rows = []
    for i in range(n_items):
        rows.append(("_pickup_spawn_item", ((i, 1), (64, 2), (56, 2)),
                     f"{i} {item_names[i][:10] if i < len(item_names) else ''}"))
    for k in range(0, len(rows), 10):
        grab_many(rows[k:k + 10], f"pickup_spawn_item\n{k}..{k + 9}")
    grab_many([("_pickup_spawn_weapon", ((w, 1), (64, 2), (56, 2)), f"weapon {w}")
               for w in range(8)], "pickup_spawn_weapon")
    grab_many([("_pickup_spawn_waygear", ((g, 1), (64, 2), (56, 2)), f"gear {g}")
               for g in range(6)], "pickup_spawn_waygear")
    emu.stop()
    log.close()
    sheet.save(OUT / "items_pickups.png", max_cols=10)


# ---------------------------------------------------------------------------
# projectiles & fx
# ---------------------------------------------------------------------------
def roster_projectiles():
    sheet = Sheet("projectiles & fx - player primaries per class, enemy shots, "
                  "impacts (neutral BG; crop 16x16 at x-4,y-4 of each live shot/FX, only once >=18px from the hero)")
    log = open(WORK / "projectiles.log", "w")

    def proj_cells(emu, frames, types=(1, 4), maxn=10, keep=None):
        """Crop live shots/FX once they are clear of the hero's body.

        Uses the pre-tick OAM (the one the returned LCD frame was drawn
        from) and dedupes on (type, tile, palette, crop pixels).
        """
        seen = set()
        cells = []
        for f in range(frames):
            live = []
            px, py = emu.player_screen()
            for i in range(32):
                b = emu.entity(i)
                if b[0] not in types or not (b[1] & 1):
                    continue
                x, y = emu.ent_screen(i)
                if not (4 <= x < 150 and 4 <= y < 130):
                    continue
                if abs(x - px) < 18 and abs(y - py) < 18:
                    continue
                live.append((i, x, y, b))
            oam = emu.oam()
            emu.tick(1, keep or keep_player_safe_noflash)
            if not live:
                continue
            img = emu.screen()
            for i, x, y, b in live:
                if not oam_signature(oam, x - 4, y - 4, 16, 16):
                    continue
                im = crop(img, x - 4, y - 4, 16, 16)
                key = (b[0], b[12], b[13], im.tobytes())
                if key in seen:
                    continue
                seen.add(key)
                kind = "shot" if b[0] == 1 else "fx"
                cells.append((im, f"{kind} t{b[12]} p{b[13]}"))
                log.write(f"f{f} slot {i} type {b[0]} tile {b[12]} pal {b[13]} ai {b[17:25]}\n")
                if len(cells) >= maxn:
                    return cells
        return cells

    for cid, cls in enumerate(CLASSES):
        emu = Emu(state_path("court", 1, cls))
        emu.tick(4)
        emu.kill_types((1, 2, 3, 4))
        compact_arena(emu)
        emu.neutral = True
        emu.w16(PLAYER + 9, 24)
        emu.w16(PLAYER + 11, 60)
        hold(emu, ["right"], 2)
        emu.tick(20)
        # a target to produce impact FX (Skeleton, far right of the lane)
        t = emu.spawn_enemy(3, 16, 7)
        log.write(f"{cls}: target slot {t}\n")
        emu.pb.memory[PLAYER + 42] = 0
        emu.pb.button_press("a")
        cells = proj_cells(emu, 90, keep=lambda e: (keep_player_safe_noflash(e),
                                                   e.pb.memory.__setitem__(PLAYER + 42, 0)))
        emu.pb.button_release("a")
        sheet.add(f"{cls}\nprimary (A) right\n+ hits on Skeleton", cells)
        emu.stop()

    # enemy shots from shooters in their own stages
    shooters = [(1, [0, 2]), (3, [4, 6, 41]), (4, [5, 10, 35]),
                (6, [7, 19, 22]), (8, [8, 20, 23]), (9, [31, 21])]
    for stage, ids in shooters:
        emu = Emu(state_path("court", stage))
        emu.tick(4)
        emu.kill_types((1, 2, 3, 4))
        compact_arena(emu)
        emu.neutral = True
        emu.w16(PLAYER + 9, 130)
        emu.w16(PLAYER + 11, 64)
        for eid in ids:
            emu.spawn_enemy(eid, 4 + 3 * ids.index(eid), 4 + 4 * ids.index(eid))
        cells = proj_cells(emu, 300, types=(1, 4), maxn=14,
                           keep=keep_player_safe)
        sheet.add(f"enemy shots S{stage}\nids {ids}", cells)
        emu.stop()
    log.close()
    sheet.save(OUT / "projectiles_fx.png", max_cols=14)


ROSTERS = {
    "heroes": roster_heroes, "monsters": roster_monsters,
    "bosses": roster_bosses, "npcs": roster_npcs,
    "items": roster_items, "projectiles": roster_projectiles,
}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    names = sys.argv[1:] or list(ROSTERS)
    for n in names:
        ROSTERS[n]()


if __name__ == "__main__":
    main()
