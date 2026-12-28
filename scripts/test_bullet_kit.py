#!/usr/bin/env python3
"""The shared bullet kit (#1766, bullet_kit.h), on the cart.

- Every style flies straight at its own speed, needles at 2.25 px a frame, and
  shows its own tile from OBJ bank 1; stars, diamonds, blades and bolts
  animate, needles and shards point along their path.
- An orb bursts into shards; a carrier fires needles on the way and ends in a
  ring.
- The pearl: a press of A on time sends it back for 10 damage, whichever hero
  presses it, and nobody is hurt. Too early, no press or A held down: it hits.
  A blade never cuts it, Thorn Mirror bats it, and the Soul Link lets its
  return through. Holding A never bats; a second press inside 20 passes is lost.
- Duskharrow's four acts: each volley's bullets are recorded with the hero
  untouchable, and a hero-sized box can then walk through them from where the
  hero stood without a touch, with a margin on Normal and a wider one on Easy.
- Budgets in the fight: never over 18 hostile shots (12 on Easy), 6 entity
  slots stay free, at most 10 OBJs a line and 40 in all, and a loop pass
  stays under 1.06 frames with the curtains up.
- Shadow Keep's shooters throw a fan on Normal, single shots on Easy; its
  mini-boss and summoned bodies never do, and no shard closes a ring's gap.

  uv run --with pyboy python scripts/test_bullet_kit.py
"""
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_boss_identity as tbi  # noqa: E402
from test_boss_identity import EN, PL, addr, enter_boss  # noqa: E402
from test_enemy_shot_shapes import Caller  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MIRROR = 9                     # magic.h SPELL_THORN_MIRROR
MARK, BATTED, ENT = 0xD1, 0xD2, 28
STYLES = ["needle", "bolt", "shard", "blade", "diamond", "star", "orb", "carrier", "pearl"]
SPEED = [2.25, 2.0, 1.5, 1.5, 1.25, 1.0, 0.625, 0.625, 1.0]
FAILS = []
ROOM_BODY = 8                  # entity.h EF_ROOM_BODY
LFC, ACT = addr("_loop_frame_counter"), addr("_boss_act")
DUSK = {k: addr(k) for k in ("_kit_stream", "_dk_mode")}


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        FAILS.append(what)


def put(m, a, v):
    m[a], m[a + 1] = v & 0xFF, v >> 8 & 0xFF


def kit(m, ram=None):
    """slot -> (x, y, style, tile, palette) of every live kit bullet. `ram`:
    the entity table, when the caller has already read it."""
    e, out = ram or m[EN:EN + 32 * ENT], {}
    for i, b in enumerate(range(0, 32 * ENT, ENT)):
        if e[b] == 1 and e[b + 1] & 0x91 == 0x81 and e[b + 23] == MARK:
            out[i] = (e[b + 3] + e[b + 2] / 256, e[b + 7] + e[b + 6] / 256,
                      e[b + 15], e[b + 12], e[b + 13], e[b + 25])
    return out


def arena(easy=False):
    pb, core = enter_boss(5, keep_open=True, clock=777, easy=easy)
    return pb, core


def hold(m):
    m[PL + 15] = 120               # i-frames
    m[PL + 2] = m[PL + 1]


def quiet(pb, core, frames=1):
    """The reaper neither fires nor warps."""
    m = pb.memory
    for _ in range(frames):
        m[core + 18] = 200
        m[core + 10] = 200
        m[DUSK["_kit_stream"]] = 0
        hold(m)
        pb.tick()


def wipe(m):
    for i in kit(m):
        for k in range(ENT):
            m[EN + i * ENT + k] = 0


def styles():
    pb, core = arena()
    m = pb.memory
    quiet(pb, core, 30)
    call = Caller(pb)
    shot, ready = addr("_kit_shot"), addr("_kit_ready")
    call.call(ready)
    tiles = {}
    for k, name in enumerate(STYLES):
        wipe(m)
        # east (8), from the middle
        call.call(shot, (60, 1), (70, 1), (8, 1), (k, 1))
        got = [v for v in kit(m).values() if v[2] == k]
        if not got:
            check(False, f"{name}: one bullet")
            continue
        x0, y0 = got[0][:2]
        seen, a = {(got[0][3], got[0][4] & 0x60)}, m[LFC]
        for _ in range(24):
            quiet(pb, core)
            now = [v for v in kit(m).values() if v[2] == k]
            if now:
                seen.add((now[0][3], now[0][4] & 0x60))
                x1, y1 = now[0][:2]
        n = (m[LFC] - a) & 0xFF
        v = (x1 - x0) / n
        check(abs(v - SPEED[k]) < 0.14 * SPEED[k] and abs(y1 - y0) < 1,
              f"{name}: {v:.2f} px a pass, straight")
        tiles[name] = seen
        check((len(seen) > 1) == (name in ("bolt", "blade", "diamond", "star", "pearl")),
              f"{name}: {len(seen)} frames of animation")
        t = m[1, 0x8000 + got[0][3] * 16: 0x8000 + got[0][3] * 16 + 16]
        check(got[0][4] & 8 and any(t) or k >= 6, f"{name}: its tile is loaded in bank 1")
    small = [min(t)[0] for n, t in tiles.items() if n not in ("orb", "carrier", "pearl")]
    check(len(set(small)) == 6, f"six shapes, six tiles ({small})")
    # The two that point: eight headings, eight looks.
    for k in (0, 2):
        looks = set()
        for d in range(8):
            wipe(m)
            call.call(shot, (80, 1), (70, 1), (d * 4, 1), (k, 1))
            looks |= {(v[3], v[4]) for v in kit(m).values()}
        check(len(looks) == 8, f"{STYLES[k]}: {len(looks)} looks for eight headings")
    # What the big ones turn into.
    for k, want in ((6, {2}), (7, {0, 5})):
        wipe(m)
        call.call(shot, (100, 1), (70, 1), (8, 1), (k, 1))
        turned, most = set(), 0
        for _ in range(110):
            quiet(pb, core)
            now = kit(m)
            turned |= {v[2] for v in now.values()} - {k}
            most = max(most, sum(v[2] != k for v in now.values()))
        check(turned == want and most >= 5,
              f"{STYLES[k]}: turns into {[STYLES[t] for t in turned]}, {most} at once")
    pb.stop(save=False)


# ---- the walk -------------------------------------------------------------
HURT = (5, 9, 6, 6)          # the hero's hurtbox inside the sprite


def walkable(track, start, world, margin, wall=None):
    """Can a box walk 1 px a pass through `track` (a list of bullet boxes per
    pass) from start, never within `margin` px of one? Positions on a 2 px
    grid, two passes a step. The first dozen passes are free: a bullet may be
    born beside the hero. `wall`: a body (x0, y0, x1, y1) the feet stay off.

    A row of the grid is one integer, a bit a position, so a step is a few
    shifts instead of a visit to every position."""
    ox, oy = start[0] & 1, start[1] & 1
    x0, x1 = 8 + ox, world[0] - 24         # the first and last place in reach
    y0, y1 = 8 + oy, world[1] - 24
    cols, rows = (x1 - x0) // 2 + 1, (y1 - y0) // 2 + 1
    full = (1 << cols) - 1
    # The start may lie outside the reach: one step brings it in, or never.
    live = [0] * rows
    for dx in (0, 2, -2):
        for dy in (0, 2, -2):
            c, r = (start[0] + dx - x0) // 2, (start[1] + dy - y0) // 2
            if 0 <= c < cols and 0 <= r < rows:
                live[r] |= 1 << c
    first = True
    for t in range(0, len(track) - 1, 2):
        if not first:
            wide = [(v | v << 1 | v >> 1) & full for v in live]
            live = [wide[r] | (wide[r - 1] if r else 0) | (wide[r + 1] if r + 1 < rows else 0)
                    for r in range(rows)]
        first = False
        # Boxes of places closed this step, each an open interval both ways.
        shut = []
        if wall:
            shut.append((wall[0] - 14, wall[1] - 16, wall[2] - 2, wall[3] - 8))
        if t >= 12:
            hw, hh = HURT[2] + 2 * margin, HURT[3] + 2 * margin
            # nx + HURT[0] - margin lies strictly between bx - hw and bx + bw.
            shut += [(bx - hw - HURT[0] + margin, by - hh - HURT[1] + margin,
                      bx + bw - HURT[0] + margin, by + bh - HURT[1] + margin)
                     for bx, by, bw, bh in track[t] + track[t + 1]]
        for lx, ly, hx, hy in shut:
            c0 = max(0, math.floor((lx - x0) / 2) + 1)
            c1 = min(cols - 1, math.ceil((hx - x0) / 2) - 1)
            r0 = max(0, math.floor((ly - y0) / 2) + 1)
            r1 = min(rows - 1, math.ceil((hy - y0) / 2) - 1)
            if c0 > c1:
                continue
            clear = ~(((1 << (c1 - c0 + 1)) - 1) << c0)
            for r in range(r0, r1 + 1):
                live[r] &= clear
        if not any(live):
            return t
    return None


def fight(easy):
    pb, core = arena(easy)
    m = pb.memory
    tag = "Easy" if easy else "Normal"
    top = m[core + 23]
    W, H = m[tbi.WORLD_W], m[tbi.WORLD_H]
    cap = 12 if easy else 18
    margin = 4 if easy else 2
    peak = line = shown = 0
    low_free, spare, held = 32, 32, set()
    seen = set()
    for act in range(4):
        m[core + 14] = max(1, top * (100, 70, 45, 20)[act] // 100)
        track, passes, frames, walks, stuck = [], m[LFC] | m[LFC + 1] << 8, 0, 0, []
        start = None
        for f in range(1500):
            hold(m)
            # Stand where a volley must come past: mid-floor, off the reaper.
            before = m[LFC]
            pb.tick()
            frames += 1
            if m[LFC] == before:
                continue
            now = kit(m)
            seen |= {v[2] for v in now.values()}
            hostile = sum(m[EN + i * ENT] == 1 and m[EN + i * ENT + 1] & 0x11 == 1 for i in range(32))
            peak = max(peak, hostile)
            # A bullet leaves six slots free. Sparks and hero shots may then use
            # them, so one that came in the same frame counts as free.
            used = {i for i in range(32) if m[EN + i * ENT + 1] & 1}
            if now:
                low_free = min(low_free, 32 - len(used))
            if set(now) - held:
                spare = min(spare, 32 - len(used) + len(used - held - set(now)))
            held = used
            rows = [0] * 144
            n = 0
            for i in range(40):
                y, x = m[0xFE00 + i * 4], m[0xFE01 + i * 4]
                if 0 < y < 160 and 0 < x < 168:
                    n += 1
                    for r in range(max(0, y - 16), min(144, y - 8)):
                        rows[r] += 1
            line, shown = max(line, max(rows)), max(shown, n)
            if now and m[DUSK["_dk_mode"]] == 0:
                if start is None:
                    start = (m[PL + 9] & ~1, m[PL + 11] & ~1)
                track.append([(v[0], v[1], v[5] >> 4, v[5] & 15) for v in now.values()])
            elif track:
                if len(track) > 30:
                    walks += 1
                    at = walkable(track, start, (W, H), margin)
                    if at is not None:
                        stuck.append((len(track), at))
                track, start = [], None
        rate = frames / ((m[LFC] | m[LFC + 1] << 8) - passes & 0xFFFF)
        check(m[ACT] == act or act == 0, f"{tag}: act {act + 1} ({m[ACT] + 1})")
        check(walks >= 2 and not stuck,
              f"{tag} act {act + 1}: a hero walks through all {walks} curtains "
              f"with {margin} px to spare (stuck: {stuck})")
        check(rate < 1.06, f"{tag} act {act + 1}: {rate:.3f} frames a pass")
    check(8 <= peak <= cap, f"{tag}: at most {peak} hostile shots at once (cap {cap})")
    check(spare >= 6 and low_free >= 1, f"{tag}: every bullet leaves {spare} entity slots free "
          f"(at least {low_free} after everything else)")
    check(line <= 10 and shown <= 40, f"{tag}: {line} OBJs a line, {shown} in all")
    check(len(seen) >= (6 if not easy else 5), f"{tag}: the fight showed {[STYLES[s] for s in sorted(seen)]}")
    pb.stop(save=False)


def echo(pb, core, call, at=(60, 70)):
    """The Colossus's body fires slot 20 in an ordinary room: the shards."""
    m = pb.memory
    m[addr("_procgen_current_room_is_boss")] = 0
    b = EN + 20 * ENT
    for k, v in {0: 1, 1: 3, 3: at[0], 7: at[1], 12: 208, 13: 3, 14: 1, 16: 110, 25: 0x66, 26: 1}.items():
        m[b + k] = v
    call.call(addr("_kit_echo"), (20, 1), ((core - EN) // ENT, 1))
    return kit(m)


def keep(easy):
    """An ordinary room's shot (the boss flag down): kit_echo's pair, for a
    body the room was built with and for no other."""
    pb, core = arena(easy)
    m = pb.memory
    quiet(pb, core, 30)
    wipe(m)
    tag, call = "Easy" if easy else "Normal", Caller(pb)
    m[core + 1] &= 0xFF ^ ROOM_BODY
    got = echo(pb, core, call)
    check(not got, f"Shadow Keep, {tag}: a summoned body's shot stays single ({len(got)} shards)")
    wipe(m)
    m[core + 1] |= ROOM_BODY
    got = [v[2] for v in echo(pb, core, call).values()]
    check(got == ([] if easy else [2, 2]),
          f"Shadow Keep, {tag}: a shot brings {len(got)} shards")
    pb.stop(save=False)


def gaps():
    """A hero in a ring's gap keeps it: from every side the two shards leave
    at least 20 degrees each way of the line to the hero, and the narrowest
    ring an ordinary monster fires, eight shots, has 22 each way."""
    pb, core = arena()
    m = pb.memory
    quiet(pb, core, 30)
    m[core + 1] |= ROOM_BODY
    sx, sy, near, call = 104, 72, 180.0, Caller(pb)
    for k in range(32):
        a = math.radians(k * 11.25)
        wipe(m)
        put(m, PL + 9, int(sx + 3 + 44 * math.sin(a)) - 8)
        put(m, PL + 11, int(sy + 3 - 44 * math.cos(a)) - 8)
        # The shards alone: not the stage's third-shot needle or room volley.
        for name, v in (("_kit_beat", 0), ("_kit_caster", 0), ("_kit_wait", 99)):
            m[addr(name)] = v
        # Nor the reaper's own needles: 32 sides outlast one hold of his clocks.
        quiet(pb, core)
        first = echo(pb, core, call, (sx, sy))
        quiet(pb, core, 12)
        last = kit(m)
        dx, dy = m[PL + 9] + 8 - sx - 3, m[PL + 11] + 8 - sy - 3
        line = math.atan2(dx, -dy)
        both = [i for i in first if i in last]
        if len(both) != 2:
            check(False, f"from side {k}: {len(both)} shards flew")
            break
        for i in both:
            h = math.atan2(last[i][0] - first[i][0], first[i][1] - last[i][1])
            off = abs((math.degrees(h - line) + 180) % 360 - 180)
            near = min(near, off)
    check(near >= 20, f"no shard comes nearer than {near:.0f} degrees to the hero's line, all round")
    pb.stop(save=False)


def warden():
    """The Keep's mini-boss: its ring of eight and its fan fire as written."""
    import test_late_minibosses as late
    pb = late.boot(5)
    m = pb.memory
    e = late.warden_of(pb)
    late.drop_escorts(pb, e)
    hp, most, shards, volleys, last = m[e + 14], 0, 0, 0, 0
    for _ in range(1500):
        hold(m)
        m[PL + 2], m[e + 14] = m[PL + 1], hp
        pb.tick()
        n = len(late.enemy_shots(pb))
        shards = max(shards, len(kit(m)))
        volleys += n > last
        most, last = max(most, n), n
    check(volleys >= 3 and most >= 8, f"the Gloam Reaver fired {volleys} volleys, up to {most} shots")
    check(shards == 0, f"its volleys bring no shards ({shards})")
    pb.stop(save=False)


def bat(hero, press=None, hold=False, link=False, mirror=False, presses=1, answer=None):
    """One pearl from the east at a hero standing still. press: the distance
    between centres at which A goes down. (pearl batted, hero hurt, damage).
    answer: what kit_bat_answer (bullet_home.c) says instead of its own."""
    pb, core = enter_boss(5, keep_open=True, clock=777, hero=hero)
    m = pb.memory
    if answer is not None:
        # Same bank as its caller; the .noi gives a plain symbol's bank too.
        ask = addr("_kit_bat_answer")
        for k, byte in enumerate((0x3E, answer, 0xC9)):      # ld a, answer; ret
            m[ask >> 16, (ask & 0xFFFF) + k] = byte
    check(m[PL] == hero, f"hero {hero} is in the arena")
    quiet(pb, core, 30)
    call = Caller(pb)
    call.call(addr("_kit_ready"))
    for i in range(32):
        if m[EN + i * ENT] == 1:
            m[EN + i * ENT] = m[EN + i * ENT + 1] = 0
    if hold:
        pb.button_press("a")
    call.call(addr("_kit_shot"), (118, 1), (92, 1), (24, 1), (8, 1))
    m[addr("_colossus_soak_carry")] = 0xFF
    batted = hurt = False
    drop, last, downs, wait = 0, m[core + 14], 0, 0
    m[PL + 2] = m[PL + 1]
    for _ in range(120):
        m[core + 18] = m[core + 10] = 200
        m[DUSK["_kit_stream"]] = 0
        m[PL + 15] = 0
        m[PL + 9], m[PL + 11] = 60, 80
        m[addr("_boss_link_active")] = int(link)
        if mirror:
            m[addr("_magic_ward_kind")], m[addr("_magic_ward_ticks")] = MIRROR, 60
        ring = [EN + i * ENT for i in range(32)
                if m[EN + i * ENT] == 1 and m[EN + i * ENT + 23] in (MARK, BATTED)]
        for p in ring:
            back = m[p + 23] == BATTED
            batted |= back
            if press and not back and downs < presses and wait == 0 and m[p + 3] - 60 <= press:
                pb.button_press("a")
                downs, wait = downs + 1, 8
        if wait:
            wait -= 1
            if wait == 5 and not hold:
                pb.button_release("a")
        hp = m[PL + 2]
        pb.tick()
        hurt |= m[PL + 2] < hp
        m[PL + 2] = m[PL + 1]
        if m[core + 14] < last:
            drop = max(drop, last - m[core + 14])
        last = m[core + 14]
    if answer:
        # Sent back is spent: it does not hang at the boss and ask every pass.
        check(not any(m[p + 23] == BATTED for p in ring), "pearl, sent back: its shot is spent")
    pb.stop(save=False)
    return batted, hurt, drop


def pearls():
    # A boss may take the batted pearl on its guard (#1904, #1910).
    got = bat(0, press=16, answer=0)
    check(got == (True, False, 10), f"pearl, the boss answers 0: it lands {got}")
    got = bat(0, press=16, answer=1)
    check(got == (True, False, 0), f"pearl, the boss answers 1: sent back, no damage {got}")
    names = ("Wolfkin", "Sauran", "Corvin", "Picsean", "Vespine")
    for hero, name in enumerate(names):
        got = bat(hero, press=16)
        check(got == (True, False, 10), f"pearl, {name} on time: batted, unhurt, 10 off the boss {got}")
        got = bat(hero, hold=True)
        check(not got[0] and got[1], f"pearl, {name} holding A: it hits {got[:2]}")
    got = bat(0)
    check(not got[0] and got[1], f"pearl, no press: it hits {got[:2]}")
    got = bat(0, press=40)
    check(not got[0] and got[1], f"pearl, 26 px too early: it hits {got[:2]}")
    got = bat(0, press=34, presses=2)
    check(not got[0] and got[1], f"pearl, early and again 8 frames on: it hits {got[:2]}")
    got = bat(0, press=16, link=True)
    check(got == (True, False, 10), f"pearl, through the Soul Link: {got}")
    got = bat(4, mirror=True)
    check(got[0] and not got[1], f"pearl, Thorn Mirror bats it: {got[:2]}")


def main():
    src = (ROOT / "src/game/bullet_kit.h").read_text()
    assert int(re.search(r"#define KIT_CAP\s+(\d+)u", src).group(1)) == 18
    styles()
    pearls()
    keep(False)
    keep(True)
    gaps()
    warden()
    fight(False)
    fight(True)
    if FAILS:
        print(f"[bullet-kit] FAIL {len(FAILS)}")
        return 1
    print("[bullet-kit] PASS styles, bursts, four acts walkable and inside every budget")
    return 0


if __name__ == "__main__":
    sys.exit(main())
