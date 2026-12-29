#!/usr/bin/env python3
"""The Blood Hydra's curtains (#1766, hydra_volley.c), on the cart.

In each of the four acts, on Normal and Easy, with the hero untouchable:
- the act shows its own mix of bullet-kit styles, and each beat in turn;
- a hero-sized box can walk through every curtain from where the hero stood,
  2 px clear on Normal and 4 on Easy (test_bullet_kit's walk);
- at most 18 hostile shots (12 on Easy), 6 entity slots left by every bullet,
  at most 10 OBJs a line and 40 in all, and most of the bullets are drawn;
- a loop pass stays under 1.10 frames;
- each head fires only its own kind of bullet, and so does its stump, after a
  full warning, never point-blank, and hangs open after it (#1909);
- the same four acts with his fury held up: more bullets, inside the same rules;
- ten clean hits make him furious, five more shut his scales (#1909);
- a batted pearl lands for 10 and throws every head open;
- Bloodtide's omen has no bullets, and none come out of it early;
- every bullet deals 1, and stands off the arena floor by 25 CIELAB.

  uv run --with pyboy python scripts/test_hydra_volley.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_boss_identity as tbi  # noqa: E402
from test_boss_identity import EN, PL, addr, enter_boss  # noqa: E402
from test_bullet_kit import STYLES, hold, kit, put, walkable  # noqa: E402

ENT = 28
LFC, ACT = addr("_loop_frame_counter"), addr("_boss_act")
FORCE, DOOM = addr("_hb_force"), addr("_reach_queue") + 614
HEADS = addr("_reach_queue") + 646           # spawn_reach.h SCRATCH_GOLEM
OBJ_PAL = addr("_palette_obj_shadow")
# Styles the act fires: 0 the Lance's needles, 6 the Bloom's orb (2 its burst;
# 7 the carrier, 5 its burst), 8 the Tusk's pearl, and the heart's own.
WANT = [{0, 2, 6, 8}, {0, 2, 6, 8}, {0, 2, 6, 8}, {0, 5, 7, 8}]
CALM = [{0, 2, 6, 8}, {0, 2, 4, 6, 8}, {0, 2, 6, 8}, {0, 3, 6, 8}]     # Easy's
FLOOR = ((3, 4, 7), (6, 7, 10), (12, 13, 16))           # boss_arena_floor_palette
FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        FAILS.append(what)


CAMERA = addr("_room_camera_x")


def lab(c):
    v = [((u + 0.055) / 1.055) ** 2.4 if u > 0.04045 else u / 12.92 for u in (k / 31 for k in c)]
    x = (0.4124 * v[0] + 0.3576 * v[1] + 0.1805 * v[2]) / 0.95047
    y = 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    z = (0.0193 * v[0] + 0.1192 * v[1] + 0.9505 * v[2]) / 1.08883
    f = lambda t: t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
    return 116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z))


def stands_off(m, pal):
    """The bullet palette's brightest colour against every floor tone."""
    c = [m[OBJ_PAL + pal * 8 + k] for k in range(8)]
    cols = [c[k] | c[k + 1] << 8 for k in (2, 4, 6)]
    cols = [(v & 31, v >> 5 & 31, v >> 10 & 31) for v in cols]
    far = lambda a, b: sum((p - q) ** 2 for p, q in zip(lab(a), lab(b))) ** 0.5
    return max(min(far(k, f) for f in FLOOR) for k in cols)


def fight(easy, stage=7, force=FORCE, want=WANT, spots=((104, 104), (48, 96)), skip=(), deals=1,
          pace=1.10, drawn_min=0.85, each=None):
    """The four acts of a kit boss (test_unnamer_volley and test_briar_volley use it too): `want`
    the styles of each act, `spots` where the hero stands, `skip` the styles
    Easy's lower cap may leave out, `each` called every frame, `pace` the frames a pass may take (one, or
    one an act), `drawn_min` the share of bullets drawn."""
    pb, core = enter_boss(stage, keep_open=True, clock=777, easy=easy)
    m = pb.memory
    m[force] = 0xFF                          # the volleys alone, no Doom
    tag, cap, margin = ("Easy", 12, 4) if easy else ("Normal", 18, 2)
    tag = "Furious" if each else tag
    each = each or (lambda _m: None)
    top = m[core + 23]
    W, H = m[tbi.WORLD_W], m[tbi.WORLD_H]
    for act in range(4):
        m[core + 14] = max(1, top * (100, 70, 45, 20)[act] // 100)
        for _ in range(90):
            hold(m)
            each(m)
            pb.tick()
        # Two places a hero really stands: under the heart and out to a side.
        stuck, walks, seen, born = [], 0, set(), []
        peak = line = shown = drawn = live_n = frames = 0
        spare, first = 32, m[LFC] | m[LFC + 1] << 8
        held, fresh, had = set(kit(m)), set(), set(range(32))
        for spot in spots:
            track, begun = [], None
            for _ in range(1100):
                hold(m)
                each(m)
                put(m, PL + 9, spot[0])
                put(m, PL + 11, spot[1])
                before = m[LFC]
                pb.tick()
                frames += 1
                if m[LFC] == before:
                    continue
                ram = m[EN:EN + 32 * ENT]
                now = kit(m, ram)
                # A pass late: a frame can end in the middle of a spawn.
                for i in fresh & set(now):
                    born.append((now[i][2], now[i][0], now[i][1], ram[i * ENT + 26], now[i][4] & 7))
                hostile = sum(ram[i * ENT] == 1 and ram[i * ENT + 1] & 0x11 == 1
                              for i in range(32))
                peak = max(peak, hostile)
                # Sparks and other shots may use the six slots a bullet leaves,
                # so one that came in the same frame counts as free.
                used = {i for i in range(32) if ram[i * ENT + 1] & 1}
                if set(now) - held:
                    spare = min(spare, 32 - len(used) + len(used - had - set(now)))
                had = used
                fresh, held = set(now) - held, set(now)
                seen |= {v[2] for i, v in now.items() if i not in fresh}
                ends, n, tiles = [0] * 151, 0, 0
                oam = m[0xFE00:0xFEA0]
                for i in range(40):
                    y, x, t, p = oam[i * 4:i * 4 + 4]
                    if 0 < y < 160 and 0 < x < 168:
                        n += 1
                        tiles += (p & 8 and (23 <= t <= 25 or 30 <= t <= 39)) > 0 \
                            or (not p & 8 and 210 <= t <= 213
                                or p & 15 == 0x0A and t < 8) * 0.25       # a pearl
                        if y > 8:
                            ends[y - 9] += 1       # its last line
                # A line holds what ends on it or within the seven below.
                line = max(line, max(sum(ends[r:r + 8]) for r in range(144)))
                shown = max(shown, n)
                cam = m[CAMERA]
                on = sum(-4 < v[0] - cam < 156 and v[1] < 140 for v in now.values())
                live_n += on
                drawn += min(tiles, on)
                if now:
                    if begun is None:
                        begun = spot
                    track.append([(v[0], v[1], v[5] >> 4, v[5] & 15) for v in now.values()])
                if track and (not now or len(track) > 260):
                    if len(track) > 30:
                        walks += 1
                        at = walkable(track, begun, (W, H), margin)
                        if at is not None:
                            stuck.append((spot, len(track), at))
                    track, begun = [], None
        rate = frames / ((m[LFC] | m[LFC + 1] << 8) - first & 0xFFFF)
        name = f"{tag} act {act + 1}"
        check(m[ACT] == act, f"{name}: the act is on")
        check(want[act] <= seen | (set(skip) if easy else set()),
              f"{name}: fires {[STYLES[k] for k in sorted(seen)]}, {len(born)} bullets")
        check(walks >= 4 and not stuck, f"{name}: a hero walks through all {walks} curtains with "
              f"{margin} px to spare (stuck: {stuck})")
        # Normal's shots fly an eighth faster since #1997, so the same volleys
        # hold 6 or 7 on screen at once where main held 8.
        check((6 if tag == "Normal" else 8) <= peak <= cap and spare >= 6, f"{name}: {peak} hostile shots at most, "
              f"{spare} slots left by a bullet")
        check(line <= 10 and shown <= 40, f"{name}: {line} OBJs a line, {shown} in all")
        check(drawn >= drawn_min * live_n, f"{name}: {100 * drawn / max(1, live_n):.0f}% of the bullets drawn")
        check(rate < (pace[act] if isinstance(pace, tuple) else pace), f"{name}: {rate:.3f} frames a pass")
        check(all(b[3] == deals for b in born), f"{name}: every bullet deals {deals}")
        worst = min((stands_off(m, p), p) for p in {b[4] for b in born})
        check(worst[0] >= 25, f"{name}: the dimmest bullet stands {worst[0]:.0f} CIELAB off the floor")
    pb.stop(save=False)


def heads():
    """Every attack comes out of its own head, or of its stump, after a full
    warning with the head (or the glow) showing, never within 24 px of the hero,
    and leaves a living head hanging open. No bite is marked meanwhile."""
    pb, core = enter_boss(7, keep_open=True, clock=777)
    m = pb.memory
    m[FORCE] = 0xFF
    top = m[core + 23]
    att, clock = addr("_hy_att"), addr("_hy_t")
    own = {0: {0}, 1: {6, 7}, 2: {8}}
    root = (88, 108, 128)
    for act in range(4):
        m[core + 14] = max(1, top * (100, 70, 45, 20)[act] // 100)
        for _ in range(90):
            hold(m)
            pb.tick()
        seen, wrong, short, close, gape, bit, held, begun, prev = {}, [], [], [], [], 0, set(kit(m)), 0, 0
        started = 0
        carrier, new, last = -99, set(), -1
        glow = dull = 0
        for f in range(3200):
            hold(m)
            put(m, PL + 9, 104 if f % 1600 < 800 else 40)
            put(m, PL + 11, 104)
            pb.tick()
            now, k = kit(m), m[att] - 1
            state = [m[HEADS + i * 4 + 2] for i in range(3)]
            if k >= 0 and prev != k + 1:
                started, begun = begun, f
                stump = state[k] == 5
            if k >= 0:
                bit += any(s in (2, 3) for s in state)
                if stump and 4 < m[clock] < 20 and f - begun < 32:
                    # The glow: four 8x8 sprites in the head's own colours.
                    tile, pal = (66, 0x0D) if k == 0 else (67, 0x0A)
                    on = sum(m[0xFE02 + i * 4] == tile and m[0xFE03 + i * 4] & 15 == pal
                             and 0 < m[0xFE00 + i * 4] < 160 for i in range(40))
                    glow, dull = glow + (on == 4), dull + (on != 4)
            # A frame late: a frame can end while a bullet is being made.
            for i in new & set(now):
                style = now[i][2]
                if style not in (0, 6, 7, 8):
                    continue
                who = next(h for h, own_styles in own.items() if style in own_styles)
                x, y = now[i][0] + (3 if style == 0 else 7), now[i][1] + (3 if style == 0 else 7)
                near = max(abs(x - m[PL + 9] - 8), abs(y - m[PL + 11] - 12))
                carrier = f if style == 7 else carrier
                if style == 0 and last < 0 and f - carrier < 100:
                    continue                 # a carrier's own needle
                if last != who:
                    wrong.append((f, style, last))
                    continue
                seen[who] = seen.get(who, 0) + 1
                since = f - (started if f - begun < 4 else begun)    # its own attack's
                if since < 30 and f > 40:                # not one begun before
                    short.append(since)
                if near < 20:
                    close.append(near)
            if k < 0 and prev and state[prev - 1] not in (5, 7):
                gape.append((prev - 1, state[prev - 1]))
            last = prev - 1 if k < 0 else k
            new, held, prev = set(now) - held, set(now), k + 1
        name = f"heads, act {act + 1}"
        check(set(seen) == {0, 1, 2} and not wrong, f"{name}: each fires its own kind {seen} {wrong[:3]}")
        check(not short, f"{name}: never before a full warning {short[:3]}")
        check(not close, f"{name}: never point-blank {close[:3]}")
        check(not gape, f"{name}: the head hangs open after it {gape[:3]}")
        check(not bit, f"{name}: no bite lands in a warning ({bit})")
        if act:
            check(glow > 20 and dull <= glow // 10, f"{name}: a stump glows, 16x16, while it warns "
                  f"({glow} frames, {dull} without)")
    pb.stop(save=False)


def furious(m):
    """Hold his fury up, his scales open."""
    m[addr("_hy_fury")], m[addr("_hy_fury_t")] = 1, 200


def fury():
    """#1909: ten hits on him without losing health make him furious, for 15 s at
    least and then until the hero is hurt. Five hits more and every scale snaps
    shut for a moment; a batted pearl's reel is not. Never on Easy."""
    for easy in (False, True):
        pb, core = enter_boss(7, keep_open=True, clock=777, easy=easy)
        m = pb.memory
        m[FORCE] = 0xFF
        rage, guard, streak = addr("_hy_fury"), addr("_hy_guard"), addr("_hy_streak")
        for _ in range(60):
            hold(m)
            pb.tick()

        def hit(n):
            for _ in range(n):
                m[core + 14] -= 1
                for _ in range(4):
                    hold(m)
                    pb.tick()
        hit(9)
        early = m[rage]
        hit(1)
        if easy:
            check(not early and not m[rage], "Easy: he never grows furious")
            pb.stop(save=False)
            continue
        check(not early and m[rage], "ten clean hits make him furious, nine do not")
        hit(5)
        shut = m[guard]
        for _ in range(120):
            hold(m)
            pb.tick()
        check(shut > 60 and not m[guard], f"five more and his scales snap shut ({shut} ticks left), then open")

        def hurt():
            m[PL + 2] -= 1
            for _ in range(3):
                pb.tick()
        hurt()
        still = m[rage]
        for _ in range(900):
            hold(m)
            pb.tick()
        check(still and not m[rage] and not m[streak], "a hurt hero calms him, but not within 15 seconds")
        hit(9)
        hurt()
        hit(9)
        check(not m[rage], "losing health breaks a streak")
        pb.stop(save=False)


def tiles():
    """The heads' and stumps' 28 tiles stay whole through all four acts, a
    Bloodtide and the Pack, which borrows sprite memory."""
    import gen_hydra_heads as gen
    check(gen.OUT.read_text() == gen.header(), "the tiles are scripts/gen_hydra_heads.py's")
    art = sum((gen.head(k, p) for k in gen.HEADS for p in (0, 1)), [])
    stump = gen.small(gen.CAP) + gen.small(gen.STAR) + gen.small(gen.DISC)
    pb, core = enter_boss(7, keep_open=True, clock=777)
    m = pb.memory

    def whole():
        return m[1, 0x8000 + 40 * 16:0x8000 + 64 * 16] == art \
            and m[1, 0x8000 + 65 * 16:0x8000 + 68 * 16] == stump
    top, bad = m[core + 23], 0
    for f in range(4000):
        m[core + 14] = max(1, top * (100, 70, 45, 20)[f // 1000] // 100)
        hold(m)
        pb.tick()
        bad += not whole()
    check(not bad, f"nothing else writes the heads' tiles in 4000 frames ({bad})")
    for _ in range(6):                   # a hit-stop can swallow the press
        pb.button("start")
        pb.tick(40)
        if m[addr("_loop_current_screen")] != 5:
            break
    pb.tick(40)
    opened = m[addr("_loop_current_screen")] != 5
    pb.button("start")
    torn = shown = 0
    for _ in range(240):
        hold(m)
        pb.tick()
        if m[addr("_loop_current_screen")] == 5 and not m[addr("_palette_veil")] \
                and m[0xFF40] & 0x80 and any(40 <= m[0xFE02 + i * 4] < 68 and m[0xFE03 + i * 4] & 8
                                             and 0 < m[0xFE00 + i * 4] < 160 for i in range(40)):
            shown += 1
            torn += not whole()
    check(opened and shown > 60 and not torn, f"nor does the Pack leave them torn ({torn} of {shown} frames)")
    pb.stop(save=False)


def camping():
    """No place where he stops biting. Beside the coil his attacks came so often
    that each began the head's rest anew: one bite in 4000 frames (#1909)."""
    for act in (1, 3):
        pb, core = enter_boss(7, keep_open=True, clock=777)
        m = pb.memory
        m[FORCE] = 0xFF
        top, bites, was = m[core + 23], 0, [0] * 3
        for _ in range(4000):
            m[core + 14] = max(1, top * (100, 70, 45, 20)[act] // 100)
            hold(m)
            put(m, PL + 9, 72)
            put(m, PL + 11, 52)
            pb.tick()
            now = [m[HEADS + i * 4 + 2] for i in range(3)]
            bites += sum(n == 3 and w != 3 for n, w in zip(now, was))
            was = now
        pb.stop(save=False)
        check(bites >= 5, f"act {act + 1}: a hero camping beside the coil is bitten {bites} times in 4000 frames")


def pearl_home():
    """A batted pearl lands for its 10 and throws every living head open."""
    pb, core = enter_boss(7, keep_open=True, clock=777)
    m = pb.memory
    m[FORCE] = 0xFF
    home = None
    for f in range(4000):
        hold(m)
        put(m, PL + 9, 104)
        put(m, PL + 11, 104)
        hp = m[core + 14]
        near = [v for v in kit(m).values() if v[2] == 8
                and max(abs(v[0] - 104), abs(v[1] + 7 - 116)) < 13]
        if near:
            pb.button_press("a")
        pb.tick()
        pb.button_release("a")
        if m[addr("_hy_reel")]:
            pb.tick(3)
            home = hp - m[core + 14], [m[HEADS + i * 4 + 2] for i in range(3)], m[addr("_hy_reel")]
            break
    check(home is not None and home[0] == 10 and home[1] == [7, 7, 7],
          f"a batted pearl lands for 10 and every head hangs open {home}")
    pb.stop(save=False)


def bloodtide():
    pb, core = enter_boss(7, keep_open=True, clock=777)
    m = pb.memory
    m[core + 14] = m[core + 23] * 45 // 100
    for _ in range(900):                          # until the hose is running
        hold(m)
        furious(m)                                # his hose is for a fury
        pb.tick()
        if m[addr("_kit_stream")] > 4 and len(kit(m)) > 3:
            break
    running = m[addr("_kit_stream")]
    m[FORCE] = 1
    omen = most = 0
    for _ in range(420):
        hold(m)
        pb.tick()
        if m[DOOM] == 1:
            omen += 1
            if omen > 2:
                most = max(most, len(kit(m)))
        elif omen:
            break
    check(running and omen > 100 and most == 0,
          f"Bloodtide cuts a running hose ({running} left): {most} bullets in {omen} frames of omen")
    pb.stop(save=False)


def wave_across_acts():
    """A furious fan owes a second wave. If the act changes first, nothing is
    thrown on the new act's row: that made it 15 needles in one line, and the
    game stood still for 25 frames."""
    pb, core = enter_boss(7, keep_open=True)
    m, top = pb.memory, pb.memory[core + 23]
    wave, act = addr("_hy_wave"), addr("_boss_act")
    for _ in range(4000):
        hold(m)
        m[addr("_hy_fury")], m[addr("_hy_fury_t")], m[addr("_hy_streak")] = 1, 200, 10
        m[core + 14] = top
        pb.tick()
        if m[wave] == 1 and m[act] == 0:
            break
    check(m[wave] == 1, "a furious fan owes its second wave")
    m[core + 14] = top * 70 // 100
    seen, line = set(kit(m)), {}
    for f in range(120):
        hold(m)
        pb.tick()
        for i in set(kit(m)) - seen:
            line[f, m[EN + i * 28 + 17]] = line.get((f, m[EN + i * 28 + 17]), 0) + 1
        seen = set(kit(m))
    check(m[act] == 1 and max(line.values(), default=0) <= 2,
          f"an act change drops the wave it still owes: at most {max(line.values(), default=0)} bullets on one line")
    pb.stop(save=False)


def main():
    fight(False)
    fight(True, want=CALM, skip=(0, 5))
    fight(False, want=[{0, 2, 6, 8}, {0, 2, 4, 6, 8}, {0, 2, 6, 8}, {0, 3, 7, 8}], each=furious)
    heads()
    fury()
    tiles()
    camping()
    pearl_home()
    bloodtide()
    wave_across_acts()
    if FAILS:
        print(f"[hydra-volley] FAIL {len(FAILS)}")
        return 1
    print("[hydra-volley] PASS four acts, walkable, inside every budget; no bullets in the omen")
    return 0


if __name__ == "__main__":
    sys.exit(main())
