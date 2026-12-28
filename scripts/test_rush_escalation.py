#!/usr/bin/env python3
"""Boss Rush rallies (src/game/rush_escalate.c), in real rush fights.

Pins, for Briar Crown (fight 2), the Sun Golem (fight 7), the Hydra (fight 8)
and The Unnamer (fight 9):
  * rallies fire at 2/3 and 1/3 HP, ward the boss (HP floor, shot gate),
    raise warned minions, and drop the ward when the minions fall or after
    480 frames;
  * the ward counts the rally's own minions, not a boss's adds of the same
    kind (the Unnamer's Halos);
  * a rally due during a Doom Strike waits for the Doom to end, and a hero on
    the safe cells is untouched through the omen and the strike;
  * a Doom Strike that begins under a ward takes it down with the rally's
    minions (#1712): a hero's shot lands again within a few frames, and the
    Hydra's and The Unnamer's omens break when a tenth of the health is torn
    away. The rally is not fought again;
  * no Rush-only floor closer: the bosses' own (boss bar v2) replace them;
  * the campaign (no rush) never rallies.

  uv run --with pyboy==2.7.0 python scripts/test_rush_escalation.py
"""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quintra_vram import vram  # noqa: E402
from test_boss_rush import (  # noqa: E402
    Emu, start_rush, kill_boss, sym, ENT, ENT_SIZE, N_ENT, PL, IS_BOSS,
    ROOM, BOSS, ROOT,
)

# The state (rush_escalate.h): [0] ward, [7..9] the rally's minion slots + 1.
RUSH_ESC = sym("_rush_esc_state")
WARD = RUSH_ESC + 0
MINION_SLOTS = RUSH_ESC + 7
DOOM = sym("_reach_queue") + 614      # SCRATCH_DOOM: state, ticks, length, rects
DOOM_OMEN, DOOM_RECOVER = 1, 2
ROPE, SUNWHEEL, VOID_HALO = 9, 24, 31
PL_HP_MAX, PL_HP, PL_X, PL_Y, PL_IFRAMES = 1, 2, 9, 11, 15
ENT_PROJECTILE, ENT_ENEMY = 1, 2
BGT_SPIKES, BGPAL_DOOR, BGPAL_CRACK = 31, 3, 4
SHOTS = os.environ.get("RUSH_SHOTS")
FAIL = []


def check(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        FAIL.append(msg)


def reach_fight(k):
    e = Emu()
    if start_rush(e) is False:
        raise RuntimeError("rush did not start")
    for i in range(k + 1):
        if e.until(lambda: e.scr() == ROOM and e.m[IS_BOSS] == 1, 900) < 0:
            raise RuntimeError(f"fight {i} never loaded")
        e.tick(30)
        if i == k:
            # The giant latches its max HP (ai_data[6]) on its first tick.
            _, b = giant(e)
            if e.until(lambda: e.m[b + 23] and e.m[b + 2], 900) < 0:
                raise RuntimeError(f"fight {i}: the giant never ticked")
            # Full damage (FIGHT_SOAK_OFF, fight_relief.h): Normal cuts
            # Colossus hits to a fraction, which hides whether one landed.
            e.m[sym("_colossus_soak_carry")] = 0xFF
            return e
        kill_boss(e)
        e.until(lambda: e.scr() == BOSS, 400)
        e.tick(10)
        e.tap("down")
        e.tap("a")
        e.until(lambda: e.scr() == ROOM, 300)


def giant(e):
    for i in range(N_ENT):
        b = ENT + i * ENT_SIZE
        if e.m[b] == ENT_ENEMY and (e.m[b + 1] & 1) and (e.m[b + 20] & 1):
            return i, b
    raise AssertionError("no giant in the arena")


def s16(lo, hi):
    v = lo | (hi << 8)
    return v - 0x10000 if v & 0x8000 else v


def pos(e, b):
    return s16(e.m[b + 3], e.m[b + 4]), s16(e.m[b + 7], e.m[b + 8])


def put_hero(e, x, y):
    e.m[PL + PL_X], e.m[PL + PL_X + 1] = x & 0xFF, (x >> 8) & 0xFF
    e.m[PL + PL_Y], e.m[PL + PL_Y + 1] = y & 0xFF, (y >> 8) & 0xFF


def heal(e):
    e.m[PL + PL_HP] = e.m[PL + PL_HP_MAX]
    e.m[PL + PL_IFRAMES] = 0


def minions(e, kind):
    out = []
    for i in range(N_ENT):
        b = ENT + i * ENT_SIZE
        if e.m[b] == ENT_ENEMY and (e.m[b + 1] & 1) and e.m[b + 17] == kind:
            out.append(i)
    return out


GOLEM_SCRATCH = sym("_reach_queue") + int(re.search(
    r"SCRATCH_GOLEM\s+\(\(u8 \*\)reach_queue \+ (\d+)\)",
    (ROOT / "src/game/spawn_reach.h").read_text()).group(1))


def rally_slots(e):
    """The entity slots the ward counts."""
    return [v - 1 for v in (e.m[MINION_SLOTS + i] for i in range(3)) if v]


def calm(e, kind=None):
    """Remove enemy shots (and, given a kind, those minions) so only the
    mechanic under test can hurt the hero. In the Golem fight its two huge
    fists (golem_huge.c) are also held at rest."""
    if kind == SUNWHEEL:
        for f in range(2):
            e.m[GOLEM_SCRATCH + f * 5 + 3] = 0   # GH_FS = GH_REST
    for i in range(N_ENT):
        b = ENT + i * ENT_SIZE
        # Type and flags: a slot left EF_ACTIVE is never handed out again.
        if e.m[b] == ENT_PROJECTILE and not (e.m[b + 1] & 0x10):
            e.m[b] = e.m[b + 1] = 0
        elif kind is not None and e.m[b] == ENT_ENEMY and e.m[b + 17] == kind:
            e.m[b] = e.m[b + 1] = 0


def bg_cells(e):
    """{(tx, ty): (tile, attr)} for the 28x17 arena (origin 0,0)."""
    ox, oy = e.m[sym("_room_bg_origin_x")], e.m[sym("_room_bg_origin_y")]
    tiles = vram(e.pb, 0, 0x9800, 0x9C00)
    attrs = vram(e.pb, 1, 0x9800, 0x9C00)
    out = {}
    for y in range(17):
        for x in range(28):
            a = ((oy + y) & 31) * 32 + ((ox + x) & 31)
            out[(x, y)] = (tiles[a], attrs[a])
    return out


def warned(cells):
    return {k for k, (t, a) in cells.items() if a == BGPAL_DOOR and t == BGT_SPIKES}


def burning(cells):
    return {k for k, (t, a) in cells.items() if a == BGPAL_CRACK and t == BGT_SPIKES}


def shot(e, name):
    if SHOTS:
        e.pb.screen.image.save(ROOT / f"tmp/rush_esc_{name}.png")


def rally(e, slot, b, kind, frac, label, kill_minions):
    """Drop the boss under `frac` of its max and walk a rally through."""
    hmax = e.m[b + 23]
    target = hmax - hmax // 3 if frac == 1 else hmax // 3
    put_hero(e, 104, 64)
    # The act turns first (one boss tick), then the rally; a lag frame or two.
    # Held there: The Unnamer takes health back at an act (#1910).
    for _ in range(8):
        e.m[b + 14] = target
        e.tick()
        if e.m[WARD]:
            break
    check(e.m[WARD] == slot + 1, f"{label}: rally {frac} wards the boss (ward={e.m[WARD]})")
    ward_hp = e.m[b + 14]
    e.m[b + 14] = 1
    e.tick(2)
    check(e.m[b + 14] == ward_hp, f"{label}: ward holds HP at {ward_hp} (got {e.m[b + 14]})")
    x0 = pos(e, b)
    e.tick(20)
    check(pos(e, b) == x0 and not rally_slots(e),
          f"{label}: boss holds still for the roar, minions not yet up")
    shot(e, f"{label}_roar{frac}")
    e.tick(30)
    born = rally_slots(e)
    check(set(born) <= set(minions(e, kind)), f"{label}: the ward counts live minions of its kind")
    check(2 <= len(born) <= 3, f"{label}: rally {frac} raised {len(born)} minions (2..3)")
    shot(e, f"{label}_minions{frac}")
    if kill_minions:
        calm(e, kind)
        e.tick(6)
        check(e.m[WARD] == 0, f"{label}: ward drops once the minions fall")
    else:
        n = -1
        for f in range(900):
            heal(e)   # the minions and strikes keep coming meanwhile
            # No hits: each one pauses the fight, and the ward counts ticks
            # (#1828: the crown touches a hero who stands in her way).
            e.m[PL + PL_IFRAMES] = 60
            if e.m[WARD] == 0:
                n = f
                break
            e.tick()
        check(n >= 0, f"{label}: ward times out without the minions ({n} f)")
        calm(e, kind)
    return born


def doom_waits(e, b, label, begin):
    """A rally comes due in the middle of an omen. It waits for the Doom to
    end; the hero on the first safe rectangle is not hurt by the strike."""
    hmax = e.m[b + 23]
    due = hmax - hmax // 3
    check(due + 1 <= hmax - hmax // 4, f"{label}: Act II opens before the first rally is due")
    ok = begin(due + 1)
    check(ok, f"{label}: a Doom Strike begins in the Rush")
    if not ok:
        return
    tx, ty, w, h = (e.m[DOOM + 4 + i] for i in range(4))
    length, omen, early, lost = e.m[DOOM + 2], 0, False, 0
    e.m[PL + PL_HP] = e.m[PL + PL_HP_MAX]
    struck = False
    for _ in range(500):
        e.m[b + 14] = due                  # the rally is due from here on
        put_hero(e, tx * 8 + w * 4 - 8, ty * 8 + h * 4 - 12)
        # Unshielded through the strike frame; what follows it (the Golem's
        # fists land on their shadows) is another attack.
        e.m[PL + PL_IFRAMES] = 60 if struck else 0
        hp = e.m[PL + PL_HP]
        e.tick()
        if not struck:
            lost += max(0, hp - e.m[PL + PL_HP])
        if e.m[DOOM] == DOOM_OMEN:
            omen += 1
        elif e.m[DOOM] == DOOM_RECOVER:
            struck = True
        if e.m[DOOM] and e.m[WARD]:
            early = True
        if not e.m[DOOM]:
            break
    check(struck and not e.m[DOOM], f"{label}: the omen struck and ended")
    check(omen + 8 >= length >= 150, f"{label}: the omen ran unfrozen to its strike ({omen} of {length})")
    check(lost == 0, f"{label}: a hero on the safe cells is not hurt (lost {lost})")
    check(not early, f"{label}: no rally while the Doom runs")
    n = -1
    for f in range(10):
        if e.m[WARD]:
            n = f
            break
        e.m[b + 14] = due
        e.tick()
    check(n >= 0, f"{label}: the rally starts once the Doom is over ({n} f)")


def hero_shot(e, b, dx, dy):
    """A real hero shot on the giant, from the last free slot."""
    x, y = pos(e, b)
    x, y = x + dx, y + dy
    for i in range(N_ENT - 1, -1, -1):
        s = ENT + i * ENT_SIZE
        if e.m[s + 1] & 1:
            continue
        for k in range(ENT_SIZE):
            e.m[s + k] = 0
        for k, v in {1: 0x13, 3: x & 0xFF, 4: (x >> 8) & 0xFF, 7: y & 0xFF,
                     8: (y >> 8) & 0xFF, 14: 1, 16: 30, 20: 0x20, 25: 0xFF, 26: 3}.items():
            e.m[s + k] = v
        e.m[s] = ENT_PROJECTILE
        return


def lands(e, b, tries=3):
    """Does a hero shot hurt the giant now?"""
    for dx, dy in ((8, 8), (16, 40), (8, 32), (16, 24)) * tries:
        heal(e)
        hp = e.m[b + 14]
        hero_shot(e, b, dx, dy)
        for _ in range(4):
            e.tick()
            if e.m[b + 14] < hp:
                return True
    return False


def doom_under_ward(e, slot, b, label, begin, breaks):
    """A Doom comes due while a rally's ward is up and its minions live."""
    hmax = e.m[b + 23]
    put_hero(e, 104, 64)
    # Held there: The Unnamer takes health back at an act (#1910).
    for _ in range(120):
        e.m[b + 14] = hmax - hmax // 3
        e.tick()
        if e.m[WARD] and len(rally_slots(e)) >= 2:
            break
    mine = rally_slots(e)
    check(e.m[WARD] == slot + 1 and len(mine) >= 2, f"{label}: warded, {len(mine)} minions up")
    hp = e.m[b + 14]
    check(not lands(e, b, 1), f"{label}: the ward refuses a hero's shots")
    ok = begin(hp, lambda: e.m[WARD] and len(rally_slots(e)) >= 2)
    check(ok, f"{label}: a Doom Strike begins under the ward")
    if not ok:
        return
    n = e.until(lambda: not e.m[WARD], 6)
    check(n >= 0, f"{label}: the omen takes the ward down ({n} f)")
    up = [i for i in mine if e.m[ENT + i * ENT_SIZE] == ENT_ENEMY and e.m[ENT + i * ENT_SIZE + 1] & 1]
    check(not up and not rally_slots(e), f"{label}: the rally's minions leave with it ({up})")
    check(lands(e, b) and e.m[DOOM] == DOOM_OMEN, f"{label}: a hero's shot hurts it during the omen")
    shot(e, f"{label}_omen")
    if breaks:
        e.m[b + 14] = hp - hmax // 10 - 2
        put_hero(e, 24, 56)
        heal(e)
        full = e.m[PL + PL_HP]
        e.tick(3)
        check(e.m[DOOM] != DOOM_OMEN, f"{label}: a tenth torn away breaks the omen")
        for _ in range(30):
            e.m[PL + PL_IFRAMES] = 0
            calm(e)
            e.tick()
        check(e.m[PL + PL_HP] == full and not e.m[DOOM],
              f"{label}: and nothing strikes ({e.m[PL + PL_HP]} of {full})")
    else:
        for _ in range(300):
            heal(e)
            e.m[b + 14] = hp
            e.tick()
            if not e.m[DOOM]:
                break
        check(not e.m[DOOM], f"{label}: the omen runs to its end")
    again = 0
    for _ in range(60):
        heal(e)
        e.m[b + 14] = hmax // 2 + 4
        e.tick()
        again |= e.m[WARD]
    check(not again and e.m[RUSH_ESC + 1] == 1, f"{label}: the rally is not fought again")


def no_closer(e, b, kind, label):
    """Between the rallies, in Act II: no Rush-only spikes in the floor."""
    hmax = e.m[b + 23]
    seen = 0
    for f in range(600):
        calm(e, kind)
        heal(e)
        e.m[b + 14] = hmax // 2 + 4
        e.tick()
        if f % 10 == 0:
            cells = bg_cells(e)
            seen = max(seen, len(warned(cells)) + len(burning(cells)))
    check(seen == 0, f"{label}: no Rush-only floor closer ({seen} spiked cells)")


def briar():
    e = reach_fight(1)
    slot, b = giant(e)
    check(e.m[b + 19] == 1, "fight 2 is Briar Crown")
    rally(e, slot, b, ROPE, 1, "briar", kill_minions=True)
    rally(e, slot, b, ROPE, 2, "briar", kill_minions=False)
    e.pb.stop(save=False)


def golem():
    since = sym("_sun_state") + int(re.search(
        r"#define SS_SINCE +(\d+)", (ROOT / "src/game/sun_golem.c").read_text()).group(1))

    def judgment(hp, still=None):
        for _ in range(900):
            if still and not still():
                return False
            heal(e)
            e.m[b + 14] = hp
            e.m[since], e.m[since + 1] = 1300 & 0xFF, 1300 >> 8
            e.tick()
            if e.m[DOOM] == DOOM_OMEN:
                return True
        return False

    e = reach_fight(6)
    slot, b = giant(e)
    check(e.m[b + 19] == 6, "fight 7 is the Sun Golem")
    doom_waits(e, b, "golem", judgment)
    e.pb.stop(save=False)
    e = reach_fight(6)
    slot, b = giant(e)
    rally(e, slot, b, SUNWHEEL, 1, "golem", kill_minions=True)
    no_closer(e, b, SUNWHEEL, "golem")
    e.pb.stop(save=False)
    e = reach_fight(6)
    slot, b = giant(e)
    doom_under_ward(e, slot, b, "golem", judgment, breaks=False)
    e.pb.stop(save=False)


def hydra():
    def tide(hp, still):
        for _ in range(300):
            if not still():
                return False
            e.m[sym("_hb_force")] = 1
            heal(e)
            e.m[b + 14] = hp
            e.tick()
            if e.m[DOOM] == DOOM_OMEN:
                return True
        return False

    e = reach_fight(7)
    slot, b = giant(e)
    check(e.m[b + 19] == 7, "fight 8 is the Hydra")
    doom_under_ward(e, slot, b, "hydra", tide, breaks=True)
    e.pb.stop(save=False)


def unnamer():
    def collapse(hp, still=None):
        e.m[sym("_ub_force")] = 1
        for _ in range(900):
            if still and not still():
                return False
            heal(e)
            e.m[b + 14] = hp
            e.tick()
            if e.m[DOOM] == DOOM_OMEN:
                return True
        return False

    e = reach_fight(8)
    slot, b = giant(e)
    check(e.m[b + 19] == 8, "fight 9 is The Unnamer")
    doom_waits(e, b, "unnamer", collapse)
    e.pb.stop(save=False)

    e = reach_fight(8)
    slot, b = giant(e)
    rally(e, slot, b, VOID_HALO, 1, "unnamer", kill_minions=True)
    no_closer(e, b, VOID_HALO, "unnamer")
    # The last rally, with a Halo of the boss's own beside the rally's.
    # Held at the third: the acts it crosses give him health back (#1910).
    for _ in range(120):
        e.m[b + 14] = e.m[b + 23] // 3
        e.tick()
        if e.m[WARD] and len(rally_slots(e)) >= 2:
            break
    mine = rally_slots(e)
    check(len(mine) >= 2, f"unnamer: the second rally raised {len(mine)} Halos")
    free = next(i for i in range(N_ENT - 1, -1, -1)
                if not e.m[ENT + i * ENT_SIZE + 1] & 1)
    for i in range(ENT_SIZE):
        e.m[ENT + free * ENT_SIZE + i] = e.m[ENT + mine[0] * ENT_SIZE + i]
    e.tick(2)
    check(e.m[WARD] and free not in rally_slots(e),
          "unnamer: the ward holds and does not count the boss's own Halo")
    for i in mine:
        e.m[ENT + i * ENT_SIZE] = e.m[ENT + i * ENT_SIZE + 1] = 0
    # His Refusal (#1910) waits for the ward, then clears the stage: not here.
    e.m[sym("_rf_state")] = 0
    e.tick(4)
    check(e.m[WARD] == 0 and free in minions(e, VOID_HALO),
          "unnamer: the ward falls with the rally's Halos, the boss's own still up")
    e.pb.stop(save=False)

    e = reach_fight(8)
    slot, b = giant(e)
    doom_under_ward(e, slot, b, "unnamer", collapse, breaks=True)
    e.pb.stop(save=False)


def campaign():
    """No rush: the same HP drop never rallies or wards."""
    from test_boss_identity import enter_boss
    for stage in (1, 8):
        pb, b = enter_boss(stage, keep_open=True)
        for _ in range(120):
            pb.tick()
        hmax = pb.memory[b + 23]
        pb.memory[b + 14] = hmax - hmax // 3
        seen = 0
        for _ in range(120):
            pb.tick()
            seen |= pb.memory[WARD]
        check(hmax and not seen, f"campaign stage {stage}: no rally outside a rush")
        pb.stop(save=False)


def main():
    which = sys.argv[1:] or ["briar", "golem", "hydra", "unnamer", "campaign"]
    for name in which:
        print(f"[rush-escalation] {name}", flush=True)
        globals()[name]()
    if FAIL:
        print(f"[rush-escalation] FAIL ({len(FAIL)})")
        sys.exit(1)
    print("[rush-escalation] PASS")


if __name__ == "__main__":
    main()
