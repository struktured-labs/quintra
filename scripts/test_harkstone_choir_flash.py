#!/usr/bin/env python3
"""#2081: in Harkstone's Choir (Act III) only the real stone reacts to a hit.

Carmelo (beta261): "they all turn yellow sometimes", so every copy looked
hurtable. The three stones shared BG palettes 5 (armour) and 6 (visor), and
the hit flash (boss_flash.c) whitens both, so a hit lit the echoes too. Now
an echo draws every cell in BG 6, which takes the armour's colours in the
Choir (the window's gold and the tells light all three, so colour never
tells which stone is real), and the hit's white goes to BG 5 alone.

Per copy, on the live ROM, with the core's punish window held open:
  - each echo's cells all use BG 6; the real stone keeps its art (BG 5/6);
  - a direct shot and a splash blast on each echo take no HP, flash
    nothing, and the shot is spent (the armour's "no effect");
  - the same shot and blast on the real stone take HP and flash BG 5 only,
    so the echo checks are not vacuous, and BG 6 (the echoes) never goes
    white. The white is read from palette RAM (boss_flash.c, #1738).

usage: PYTHONPATH=scripts/quintra_sitecustomize:scripts \\
       uv run --with pyboy python scripts/test_harkstone_choir_flash.py
"""
from test_boss_identity import EN, PL, addr, enter_boss, put16
from quintra_harkstone import HK_WINDOW, PUNISH_TICKS
from test_harkstone import BODY_ATTR, BODY_MAP, HK, WELLS, bg

PROJ_AUX_SPLASH = 0xF2
ACT = addr("_boss_act")
FLASH = 0x7FFF


def flashed(pb, slot):
    """BG slot's colour 2 is white in palette RAM. boss_flash.c writes its
    white there and never to the shadows; colour 2 is never white otherwise
    (not in the window's gold, the closing blink or the attack tells)."""
    pb.memory[0xFF68] = slot * 8 + 4
    lo = pb.memory[0xFF69]
    pb.memory[0xFF68] = slot * 8 + 5
    return (lo | pb.memory[0xFF69] << 8) == FLASH


def hold(pb, boss, top):
    pb.memory[PL + 15] = 255                 # i-frames: the probe must not die
    pb.memory[PL + 2] = max(pb.memory[PL + 2], 8)
    if pb.memory[boss + 14] < top // 4 + 10:  # stay in Act III
        pb.memory[boss + 14] = top // 2 - 2
    pb.memory[HK_WINDOW] = PUNISH_TICKS
    # The Crystal volley's tell (ai_data[7] = 8) flashes the stone too: hold
    # the volley off so only a hit sets the flash byte (test_harkstone_feedback).
    pb.memory[boss + 18] = 150
    en = addr("_entities")
    for i in range(32):                      # no hostile shots
        e = en + i * 28
        if pb.memory[e] == 1 and not pb.memory[e + 1] & 0x10:
            pb.memory[e] = pb.memory[e + 1] = 0
    pb.tick()
    pb.memory[HK_WINDOW] = PUNISH_TICKS


def free_slot(pb):
    for i in range(31, -1, -1):
        if not pb.memory[EN + i * 28 + 1] & 0x01:
            return EN + i * 28
    raise AssertionError("no free entity slot")


def plant(pb, w, splash):
    """A plain hero shot flying up into well w's stone from just below it
    (test_harkstone_feedback's), or a splash burst on its middle."""
    tx, ty = WELLS[w]
    e = free_slot(pb)
    for k in range(28):
        pb.memory[e + k] = 0
    if splash:
        put16(pb, e + 3, tx * 8 + HK * 4 - 4)
        put16(pb, e + 7, ty * 8 + HK * 4 - 4)
        pb.memory[e + 13] = 4
        pb.memory[e + 14] = 8               # hp (pierce)
        pb.memory[e + 16] = 3               # one sweep armed
        pb.memory[e + 22] = 0xFF            # ai_data[5]: no slot avoided
        pb.memory[e + 23] = PROJ_AUX_SPLASH
        pb.memory[e + 24] = 1               # freshly spawned
        pb.memory[e + 25] = 0xFF
        flags = 0x11                        # EF_ACTIVE | EF_PLAYER_PROJ
    else:
        put16(pb, e + 3, tx * 8 + HK * 4 - 2)
        put16(pb, e + 7, ty * 8 + HK * 8 - 4)
        pb.memory[e + 11] = 0xFE            # vy -2
        pb.memory[e + 14] = 1
        pb.memory[e + 16] = 30
        pb.memory[e + 25] = 0x44
        flags = 0x17                        # active, alive, on screen, player
    pb.memory[e + 26] = 4
    pb.memory[e + 1] = flags                # last: the entity goes live
    pb.memory[e] = 1                        # ENT_PROJECTILE
    return e


def echo_palettes(pb, real):
    """Cells whose palette is wrong: echoes all BG 6, the real one its art."""
    bad = []
    for k in range(3):
        tx, ty = WELLS[k]
        for i, t in enumerate(BODY_MAP):
            if not t:
                continue
            a = bg(pb, 1, tx + i % HK, ty + i // HK)
            want = BODY_ATTR[i] if k == real else (BODY_ATTR[i] & 0xF8) | 6
            if a != want:
                bad.append((k, i, hex(a), hex(want)))
    return bad


def strike(pb, boss, top, w, splash):
    """Fire at well w; (HP lost, BG 5 flashed, BG 6 flashed, shot spent),
    or None if the core jumped mid-measure."""
    real = pb.memory[boss + 15]
    for _ in range(50):                      # refill the Colossus guard
        hold(pb, boss, top)
    if pb.memory[boss + 15] != real:
        return None
    e = plant(pb, w, splash)
    lost, f5, f6, spent = 0, False, False, False
    for _ in range(30):
        hp = pb.memory[boss + 14]
        hold(pb, boss, top)
        if pb.memory[boss + 14] < hp:
            lost += hp - pb.memory[boss + 14]
        f5 |= flashed(pb, 5)
        f6 |= flashed(pb, 6)
        spent |= not pb.memory[e + 1] & 0x01 or pb.memory[e] != 1
    if pb.memory[boss + 15] != real:
        return None
    return lost, f5, f6, spent


def main():
    pb, boss = enter_boss(0, keep_open=True, authored_hp=220)
    top = pb.memory[boss + 23]
    pb.memory[boss + 14] = top // 2 - 2
    for _ in range(4):
        hold(pb, boss, top)
    assert pb.memory[ACT] == 2, f"act {pb.memory[ACT]} at 1/2 HP, want 2 (Act III)"
    # The stunner, then a landing: every stone stands complete.
    for _ in range(80):
        hold(pb, boss, top)
    for _ in range(200):
        hold(pb, boss, top)
        if pb.memory[boss + 10] > 20 and not echo_palettes(pb, pb.memory[boss + 15]):
            break
    real = pb.memory[boss + 15]
    bad = echo_palettes(pb, real)
    assert not bad, f"Choir palettes (well, cell, attr, want): {bad[:6]}"
    results = {}
    for splash in (False, True):
        for role in ("real", "echo+1", "echo+2"):
            for _ in range(6):
                real = pb.memory[boss + 15]
                w = (real + {"real": 0, "echo+1": 1, "echo+2": 2}[role]) % 3
                r = strike(pb, boss, top, w, splash)
                if r is not None:
                    break
            else:
                raise AssertionError(f"the core never held still for {role}")
            assert not echo_palettes(pb, pb.memory[boss + 15]), "Choir palettes drifted"
            results[("splash" if splash else "shot", role)] = r
    pb.stop(save=False)
    for (kind, role), (lost, f5, f6, spent) in results.items():
        assert not f6, f"{kind} on the {role} stone flashed BG 6: the echoes lit up"
        if role == "real":
            assert lost > 0, f"{kind} on the open real stone took no HP (the test is vacuous)"
            assert f5, f"{kind} on the real stone did not flash it"
        else:
            assert lost == 0, f"{kind} on an echo took {lost} HP"
            assert not f5, f"{kind} on an echo flashed the real stone"
            assert spent, f"{kind} on an echo was not spent (no armour reaction)"
    print("[harkstone] PASS #2081 Choir: echoes all BG 6; shot and splash on each "
          "echo take 0 HP and flash nothing; on the real stone "
          + ", ".join(f"{k} {results[(k, 'real')][0]} HP" for k in ("shot", "splash"))
          + " and only BG 5 flashes")


if __name__ == "__main__":
    main()
