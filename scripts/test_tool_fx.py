#!/usr/bin/env python3
"""#2059: the B tools show their hero's element, and a proc shows at impact.

Carmelo threw the Boomerang as Wolfkin and saw no fire at all (#2052 had only
recoloured the tool, and the rider waits behind the tool's Stop). Each hero,
and Solmar carrying Picsean's magic, uses each tool with test_tool_riders'
drivers (the same courts and uses). Checked on the OAM, every frame:

  trail  while the tool is out, the hero's element spark is drawn: the spell
         tile of that element in its palette, from VRAM bank 1
         (Wolfkin flame on OBJ 4, Sauran spark on 5, Corvin wisp and Picsean
         shard on 1, Vespine mote on 7), for every tool;
  burst  on any frame a rider procs (tool_rider_procs rises), the impact star
         in the element's palette is drawn within its 10-frame life, and
         tool_fx_bursts counted it by the next tick; when the rider waits
         behind the tool's Stop (Boomerang, Hookshot) the status icon is drawn
         in those frames too, not when the Stop runs out (at least once per
         hero: status_effect skips an icon when entity slots run low, as for
         every status pop; the star itself must show for every proc). ("Within its life":
         these courts put hero, tool, chain and body on one line, and the
         10-per-line cap shows a crowded line's plain FX round robin. A
         star hidden every frame of its life because its lines held 10
         other OBJ is out-ranked by design, #1038: it is not counted lost,
         but no more than a quarter of a run's bursts may go that way.) Every hero must show at
         least one burst, and one queued icon, over its tools.
  budget no more than TOOL_FX_SPARKS (2) trail sparks are ever alive.

    PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
        uv run --with "pyboy==2.7.0" --with pillow python scripts/test_tool_fx.py
"""
import sys

import test_tool_riders as tr
from test_will_max import addr, boot
from test_will_b_weapons import AUX_BOOM, AUX_HOOK, E, P

ENTITY_SIZE = tr.ENTITY_SIZE
ENT_FX = 4
CY = addr("_room_camera_y")
HID = addr("_oam_cap_hid_y")   # y of each OBJ the line cap hid this build
try:                             # a cart without #2059 has no counter: its
    BURSTS = addr("_tool_fx_bursts")   # OAM checks fail instead
except RuntimeError:
    BURSTS = None


def bursts_now(pb):
    return pb.memory[BURSTS] if BURSTS is not None else 0


IMPACT = 33                                  # SPR_FX_IMPACT, VRAM bank 0
TAG = 0xD2                                   # TOOL_FX_TAG
SPARK = {0: (161, 4), 1: (163, 5), 2: (170, 1), 3: (167, 1), 4: (171, 7)}
NAMES = tr.NAMES


def oam(pb):
    for i in range(40):
        o = 0xFE00 + i * 4
        if pb.memory[o]:
            yield pb.memory[o + 2], pb.memory[o + 3]


class FxWatch(tr.Watch):
    """test_tool_riders' watcher, plus the element cue on the OAM."""
    element = 0
    queued_tool = False

    def __init__(self, pb, slots, aux):
        super().__init__(pb, slots, aux)
        self.trail = 0
        self.frames = 0
        self.max_sparks = 0
        self.procs = pb.memory[addr("_tool_rider_procs")]
        self.bursts = bursts_now(pb)
        self.pending = []          # [frames left, icon tile, got star, got icon, had room, star alive]
        self.proc_events = self.burst_seen = self.icon_want = self.icon_seen = 0
        self.stars = set()
        self.outranked = 0         # star hidden every frame, its rows always full
        self.burst_count_miss = 0
        self.owed = self.owed_prev = 0  # bursts counted minus procs seen
        FxWatch.last = self

    def star_room(self, pb, pal):
        """Our burst star is alive and hidden, yet its rows had room: fewer
        than 10 OBJ drawn on each of its 8 lines. (Shots outrank plain FX on
        a full line by design, #1038; that is not a lost burst.)"""
        m = pb.memory
        cy = m[CY] | m[CY + 1] << 8
        lines = [0] * 176
        for i in range(40):
            y = m[0xFE00 + i * 4]
            if 0 < y < 160:
                for line in range(y, y + 8):
                    lines[line] += 1
        room, alive = False, set()
        for k in range(32):
            e = E + k * ENTITY_SIZE
            if (m[e] == ENT_FX and m[e + 1] & 1 and m[e + 12] == IMPACT
                    and m[e + 13] == pal):
                alive.add(k)
                y = (m[e + 7] | m[e + 8] << 8) - cy + 16
                # OAM is built a frame behind: a star's spawn frame shows
                # the rows without it, so count from its second frame.
                # ...and the cap hid nothing that outranks FX (a shot or a
                # body: attr bit 4 clear) on its rows, which means it judged
                # the line full.
                if (k in self.stars and 0 < y < 160
                        and max(lines[y:y + 8]) < 10
                        and not any(abs(m[HID + i] - y) < 8
                                    and not m[0xFE00 + i * 4 + 3] & 0x10
                                    for i in range(40) if m[HID + i])):
                    room = True
        self.stars = alive
        self.star_alive = bool(alive)
        return room

    def look(self):
        super().look()
        pb = self.pb
        tile, pal = SPARK[self.element]
        self.frames += 1
        drawn = list(oam(pb))
        if any(t == tile and (a & 0x0F) == (pal | 8) for t, a in drawn):
            self.trail += 1
        sparks = sum(1 for k in range(32)
                     if pb.memory[E + k * ENTITY_SIZE] == ENT_FX
                     and pb.memory[E + k * ENTITY_SIZE + 1] & 1
                     and pb.memory[E + k * ENTITY_SIZE + 17 + 5] == TAG)
        self.max_sparks = max(self.max_sparks, sparks)
        procs = pb.memory[addr("_tool_rider_procs")]
        bursts = bursts_now(pb)
        if procs < self.procs:     # the driver reset the counters: all new
            self.procs = 0
        # The burst is counted in the proc's own game frame, but a PyBoy
        # tick can end between the roll and the burst: allow one tick.
        self.owed += (bursts - self.bursts) & 0xFF
        if self.owed_prev < 0 and self.owed < 0:
            self.burst_count_miss += 1
            self.owed = 0
        if procs != self.procs:
            new = procs - self.procs
            self.owed -= new
            kind = pb.memory[addr("_tool_rider_last")]
            for _ in range(new):
                self.proc_events += 1
                icon = (223 + kind) if self.queued_tool else None
                if icon:
                    self.icon_want += 1
                self.pending.append([10, icon, False, False, False, False])
        self.procs, self.bursts = procs, bursts
        self.owed_prev = self.owed
        room = self.star_room(pb, pal)
        for p in self.pending:
            if room:
                p[4] = True
            if self.star_alive:
                p[5] = True
            if not p[2] and any(t == IMPACT and (a & 0x0F) == pal for t, a in drawn):
                p[2] = True
            if p[1] and not p[3] and any(t == p[1] and a & 8 for t, a in drawn):
                p[3] = True
            p[0] -= 1
        for p in [p for p in self.pending if p[0] <= 0 or (p[2] and (p[3] or not p[1]))]:
            self.burst_seen += p[2]
            self.outranked += not p[2] and not p[4] and p[5]
            self.icon_seen += p[3]
            self.pending.remove(p)


def main() -> int:
    tr.Watch = FxWatch                       # the drivers build their watcher by name
    fails = []
    heroes = [(c, c, NAMES[c]) for c in range(5)] + [(0, 3, "Solmar (Picsean magic)")]
    for class_id, magic, name in heroes:
        pb = boot(class_id)
        try:
            if name.startswith("Solmar"):
                pb.memory[P + tr.SOLMAR] = 0x80 | magic
            FxWatch.element = magic
            procs = bursts = icons_want = icons = 0
            for tool, run in tr.TOOLS:
                FxWatch.queued_tool = tool in ("Boomerang", "Hookshot")
                run(pb)
                w = FxWatch.last
                print(f"[tool-fx] {name:24} {tool:11} trail {w.trail:4}/{w.frames:<4} "
                      f"procs {w.proc_events:2} bursts drawn {w.burst_seen:2} "
                      f"(+{w.outranked} on a line full of shots) "
                      f"icons {w.icon_seen}/{w.icon_want} sparks<= {w.max_sparks}")
                tag = f"{name} {tool}"
                if not w.trail:
                    fails.append(f"{tag}: the element spark was never drawn")
                if w.max_sparks > 2:
                    fails.append(f"{tag}: {w.max_sparks} trail sparks alive (cap 2)")
                if BURSTS is not None and w.burst_count_miss:
                    fails.append(f"{tag}: {w.burst_count_miss} procs without a burst that frame")
                if w.burst_seen + w.outranked < w.proc_events:
                    fails.append(f"{tag}: {w.proc_events - w.burst_seen - w.outranked} of {w.proc_events} "
                                 "procs drew no impact star in the element's palette "
                                 "though its lines had room")
                if 4 * w.outranked > w.proc_events:
                    fails.append(f"{tag}: {w.outranked} of {w.proc_events} bursts lost to "
                                 "full lines (at most a quarter)")
                procs += w.proc_events
                bursts += w.burst_seen
                icons_want += w.icon_want
                icons += w.icon_seen
            if not bursts:
                fails.append(f"{name}: no proc burst was ever drawn")
            if not icons_want:
                fails.append(f"{name}: the Boomerang and Hookshot never procced (no icon checked)")
            elif not icons:
                fails.append(f"{name}: no queued rider ever drew its icon at impact")
        finally:
            pb.stop(save=False)
    if fails:
        print("[tool-fx] FAIL", fails)
        return 1
    print("[tool-fx] PASS every tool draws its hero's element; every proc draws its burst at impact")
    return 0


if __name__ == "__main__":
    sys.exit(main())
