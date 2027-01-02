#!/usr/bin/env python3
"""Live-ROM contract for the late-game mini-boss framework.

late_mb_stage_type[] in src/game/late_miniboss.c says which stages swap
their Warden Sentinel for a table-driven 32x32 body. Stages mapped to 0xFF
must hold exactly the Warden they had before the framework existed; an
enabled stage must spawn its type, telegraph every pattern for its full
wind-up, hurt the hero, die to real shots and pay the Sentinel's reward.
A converted Warden is still an ENEMY_STONE_SENTINEL entity, tagged in
ai_data[2], so the reward path is the Sentinel's own.

  python scripts/test_late_minibosses.py                 # contract
  python scripts/test_late_minibosses.py --captures DIR  # also save 4x PNGs
"""
import re
import sys
from pathlib import Path

from PIL import Image

from quintra_sram import SUSPEND_BANK, sram_byte, sram_read
from quintra_topology import STAGE_START, dungeon_size, mission_graph
from test_stage_archetypes import EN, PL, RS, ROOM_H, ROOM_W, addr, generated_room
from test_miniboss_spawn_reach import WALKABLE, world_tiles

ROOT = Path(__file__).resolve().parent.parent
SRC = (ROOT / "src/game/late_miniboss.c").read_text()
ART = (ROOT / "src/render/late_miniboss_art.c").read_text()

ENTITY_SIZE = 28
ENT_PROJECTILE, ENT_ENEMY, ENT_PICKUP = 1, 2, 3
EF_PLAYER_PROJ = 0x10
ENEMY_STONE_SENTINEL, ENEMY_DREAD_BELL = 1, 20
ENEMY_AUX_BELLWARDEN = 0xB1
SPR_BOSS, SPR_FX_IMPACT = 24, 33
PICKUP_HEART_HALF, PICKUP_COIN_5, PICKUP_WEAPON = 0, 2, 5
LATE_MB_TAG = 0x10
REST, WINDUP, ACTIVE = 0, 1, 2
TILE_IDLE, TILE_TELL, TILE_STRIKE = 88, 64, 40
TILE_FLAP, N_FLAP = 120, 8      # idle wingbeat: 8 outer ring tiles
SEED = 0xCAFE1234
RUN_WARDEN_BOON_BIT, RUN_DEEP_WARDEN_BIT = 1 << 3, 1 << 7

LIVE = addr("_late_mb_live")

# What each stage's Warden cell held before this change, measured on the
# parent commit: (enemy id, sprite tile, palette, hp, damage, hitbox, aux).
# Stage index = bosses_beaten. Shadow Keep is index 5.
STAGE_TYPE = [int(v, 0) for v in re.findall(
    r"0x[0-9A-Fa-f]+|\d+", re.sub(r"/\*.*?\*/", "", re.search(
        r"late_mb_stage_type\[9\] = \{(.*?)\};", SRC, re.S).group(1)))]
ENABLED = [i for i, v in enumerate(STAGE_TYPE) if v != 0xFF]
BEFORE = {
    0: (1, 24, 6, 75, 3, 0xEE, 0),
    1: (1, 24, 7, 89, 3, 0xEE, 1),
    2: (1, 24, 0, 103, 3, 0xEE, 2),
    3: (1, 24, 4, 117, 3, 0xEE, 3),
    4: (1, 24, 3, 131, 3, 0xEE, 4),
    5: (1, 24, 0, 145, 3, 0xEE, 2),
    6: (20, 125, 6, 39, 2, 0x66, ENEMY_AUX_BELLWARDEN),
    7: (20, 125, 6, 43, 2, 0x66, ENEMY_AUX_BELLWARDEN),
    8: (20, 125, 6, 47, 2, 0x66, ENEMY_AUX_BELLWARDEN),
}



def parse_types():
    """late_mb_types[] as dicts, read from the C table itself."""
    body = re.search(r"late_mb_types\[\] = \{(.*?)\n\};", SRC, re.S).group(1)
    body = re.sub(r"//[^\n]*|/\*.*?\*/", "", body, flags=re.S)
    toks = re.findall(r"[{}]|LATE_MB_PAT_\w+|GLOAM_\w+|\d+", body)
    types, i = [], 0
    while i < len(toks):
        assert toks[i] == "{", toks[i:i + 5]
        head = toks[i + 1:i + 14]
        assert toks[i + 14] == "{", toks[i:i + 16]
        j, pats = i + 15, []
        while toks[j] == "{":
            row = toks[j + 1:j + 8]
            assert toks[j + 8] == "}", row
            pats.append(dict(kind=row[0][len("LATE_MB_PAT_"):],
                             windup=int(row[1]), active=int(row[2]),
                             cooldown=int(row[3]), shots=int(row[4]),
                             speed=int(row[5]), pal=int(row[6])))
            j += 9
        assert toks[j] == "}" and toks[j + 1] == "}", toks[j:j + 2]
        n, n_enrage = int(head[10]), int(head[11])
        assert len(pats) == n + n_enrage, (head, pats)
        types.append(dict(hp=int(head[0]), contact=int(head[1]),
                          shot=int(head[2]), pal=int(head[3]),
                          enrage_pal=int(head[12]), n=n,
                          patterns=pats))
        i = j + 2
    return types


TYPES = parse_types()


def g16(pb, address):
    v = pb.memory[address] | (pb.memory[address + 1] << 8)
    return v - 0x10000 if v & 0x8000 else v


def put16(pb, address, value):
    pb.memory[address] = value & 0xFF
    pb.memory[address + 1] = (value >> 8) & 0xFF


def ents(pb, kind):
    return [EN + i * ENTITY_SIZE for i in range(32)
            if pb.memory[EN + i * ENTITY_SIZE] == kind
            and pb.memory[EN + i * ENTITY_SIZE + 1] & 1]


def enemy_shots(pb):
    return {e for e in ents(pb, ENT_PROJECTILE)
            if not pb.memory[e + 1] & EF_PLAYER_PROJ}


def boot(stage, role="warden", difficulty="normal"):
    local = mission_graph(dungeon_size(stage), SEED, stage)[role]
    pb = generated_room(stage, SEED, local_room=local, keep_running=True,
                        difficulty=difficulty)
    assert pb.memory[RS + 1] == STAGE_START[stage] + local
    pb.tick(4)
    return pb


def warden_of(pb):
    """The room's Warden body: a Sentinel, or the tagged Dread Bell."""
    for e in ents(pb, ENT_ENEMY):
        eid, aux = pb.memory[e + 17], pb.memory[e + 19]
        if eid == ENEMY_STONE_SENTINEL and not pb.memory[e + 20]:
            return e
        if eid == ENEMY_DREAD_BELL and aux == ENEMY_AUX_BELLWARDEN:
            return e
    return None


def describe(pb, e):
    return (pb.memory[e + 17], pb.memory[e + 12], pb.memory[e + 13],
            pb.memory[e + 14], pb.memory[e + 26], pb.memory[e + 25],
            pb.memory[e + 19])


def drop_escorts(pb, keep):
    for e in ents(pb, ENT_ENEMY):
        if e != keep:
            pb.memory[e] = pb.memory[e + 1] = 0


def oam(pb):
    return [(pb.memory[0xFE00 + 4 * i], pb.memory[0xFE01 + 4 * i],
             pb.memory[0xFE02 + 4 * i], pb.memory[0xFE03 + 4 * i])
            for i in range(40)]


def ring_tiles_on_screen(pb, base):
    def ring(t):
        return base + 4 <= t < base + 16 or (
            base == TILE_IDLE and TILE_FLAP <= t < TILE_FLAP + N_FLAP)
    return sum(1 for y, _x, t, p in oam(pb) if y and p & 0x08 and ring(t))


def flap_tiles_on_screen(pb):
    return sum(1 for y, _x, t, p in oam(pb)
               if y and p & 0x08 and TILE_FLAP <= t < TILE_FLAP + N_FLAP)


def markers_on_screen(pb, pal):
    return sum(1 for y, _x, t, p in oam(pb)
               if y and t == SPR_FX_IMPACT and not p & 0x08 and p & 7 == pal)


def arena(pb, tiles):
    """A floor strip: 2x2 for the body, then a clear lane to the east."""
    world, w, h = world_tiles(pb, tiles)

    def ok(x, y):
        return 1 <= x < w - 1 and 1 <= y < h - 1 and world[y * w + x] in WALKABLE

    for y in range(5, min(h, 17) - 6):
        for x in range(6, min(w, 20) - 13):
            if all(ok(x + dx, y + dy) for dx in range(-4, 13) for dy in range(-1, 3)):
                return x * 8, y * 8
    raise AssertionError("no open lane in the Warden room for the pattern probe")


def shot(pb, name, out):
    if out is None:
        return
    out.mkdir(parents=True, exist_ok=True)
    img = pb.screen.image.convert("RGB")
    img.resize((img.width * 4, img.height * 4), Image.NEAREST).save(
        out / f"{name}.png")


def check_unchanged_stages():
    for stage, want in BEFORE.items():
        if stage in ENABLED:
            continue
        for role in ("warden", "deep_warden"):
            pb = boot(stage, role)
            e = warden_of(pb)
            assert e is not None, f"stage {stage} {role}: no Warden"
            got = describe(pb, e)
            assert got == want, f"stage {stage} {role} changed: {got} != {want}"
            assert not pb.memory[LIVE], f"stage {stage} flagged a late mini-boss"
            assert not any(pb.memory[x + 19] & 0xF0 == LATE_MB_TAG
                           and pb.memory[x + 17] == ENEMY_STONE_SENTINEL
                           for x in ents(pb, ENT_ENEMY)), (
                f"stage {stage} spawned a tagged late mini-boss")
            pb.stop(save=False)


def check_spawn(pb, hp, ti=0):
    t = TYPES[ti]
    e = warden_of(pb)
    assert e is not None, "late Warden cell has no Warden"
    eid, tile, pal, got_hp, dmg, hitbox, aux = describe(pb, e)
    assert eid == ENEMY_STONE_SENTINEL and aux == LATE_MB_TAG | ti, (
        f"Warden is not late type {ti}: id={eid} aux=0x{aux:02X}")
    assert tile in (TILE_IDLE, TILE_TELL, TILE_STRIKE) and tile != SPR_BOSS, (
        f"Reaver still points at the Sentinel art (tile {tile})")
    assert pal & 0x08, "Reaver body is not on the bank-1 OBJ page"
    assert got_hp == hp, f"Reaver HP {got_hp}, table says {hp}"
    assert dmg == t["contact"], (
        f"Reaver contact damage {dmg}, table says {t['contact']}")
    assert hitbox == 0xFF, f"Reaver hitbox 0x{hitbox:02X}"
    assert pb.memory[e + 23] == hp, "HUD max HP (ai_data[6]) not set"
    assert pb.memory[LIVE] == (e - EN) // ENTITY_SIZE + 1, "late_mb_live wrong"
    sentinels = [x for x in ents(pb, ENT_ENEMY)
                 if pb.memory[x + 17] == ENEMY_STONE_SENTINEL
                 and pb.memory[x + 12] == SPR_BOSS]
    assert not sentinels, "a 16x16 Sentinel spawned beside the Reaver"
    bells = [x for x in ents(pb, ENT_ENEMY)
             if pb.memory[x + 17] == ENEMY_DREAD_BELL
             and pb.memory[x + 19] == ENEMY_AUX_BELLWARDEN]
    assert not bells, "a Bellwarden spawned beside the late Warden"
    return e


def art_bytes():
    data = [int(b, 16) for b in re.findall(r"0x([0-9A-F]{2})", ART.split("{", 1)[1]
                                           .split("};", 1)[0])]
    assert len(data) == 768 + N_FLAP * 16
    return data


def check_art(pb, when):
    want = art_bytes()
    for n, base in enumerate((TILE_IDLE, TILE_TELL, TILE_STRIKE)):
        got = [pb.memory[1, 0x8000 + base * 16 + i] for i in range(256)]
        assert got == want[n * 256:(n + 1) * 256], (
            f"bank-1 OBJ tiles {base}..{base + 15} are not the Reaver art {when}")
    got = [pb.memory[1, 0x8000 + TILE_FLAP * 16 + i] for i in range(N_FLAP * 16)]
    assert got == want[768:], (
        f"bank-1 OBJ tiles {TILE_FLAP}..{TILE_FLAP + N_FLAP - 1} are not the "
        f"Reaver wingbeat {when}")


def check_patterns(pb, e, tiles, out, ti=0, enraged=False, tag=""):
    """Each pattern of one phase: full wind-up with a tell, then the
    attack; shots and the dash both cost the hero health. enraged holds
    the body under half HP, so the second loop runs."""
    t = TYPES[ti]
    first = t["n"] if enraged else 0
    PHASE_SET = t["patterns"][first:] if enraged else t["patterns"][:t["n"]]
    SHOT = t["shot"]
    hold = (t["hp"] // 2 - 1) if enraged else t["hp"]
    rest_pal = (t["enrage_pal"] if enraged else t["pal"]) | 0x08
    drop_escorts(pb, e)
    bx, by = arena(pb, tiles)
    hx, hy = bx + 56, by          # hero due east, on the dash lane
    seen = {}
    hurt = {"shot": False, "dash": False}
    beat = set()                  # wingbeat frames seen while resting
    state = dict(prev=REST, w_start=None, a_start=None, pos=None, shots=set(),
                 tell_frames=0, ring_frames=0, fired=None, moved=0)
    pb.memory[PL + 2] = pb.memory[PL + 1]
    shot_done = set()
    for frame in range(1500):
        phase = pb.memory[e + 21] & 3
        pat = pb.memory[e + 21] >> 2
        if phase == REST:
            # Hold the duel geometry until the wind-up commits.
            put16(pb, e + 3, bx)
            put16(pb, e + 7, by)
            put16(pb, PL + 9, hx)
            put16(pb, PL + 11, hy)
            pb.memory[PL + 2] = pb.memory[PL + 1]
            pb.memory[PL + 15] = 0
            pb.memory[e + 14] = hold
        # The hero is held on one spot, and #1928 answers that with a lobbed blast.
        # When it lands is chance here, and it is no shot of the pattern's.
        pb.memory[addr("_miniboss_lob_t")] = 0
        hp_before = pb.memory[PL + 2]
        shots_before = enemy_shots(pb)
        pos_before = (g16(pb, e + 3), g16(pb, e + 7))
        pb.tick()
        assert pb.memory[e] == ENT_ENEMY and pb.memory[e + 1] & 1, "Reaver vanished"
        now = pb.memory[e + 21] & 3
        now_pat = pb.memory[e + 21] >> 2
        assert first <= now_pat < first + len(PHASE_SET), (
            f"pattern {now_pat} outside the {'enraged' if enraged else 'first'} loop")
        p = t["patterns"][now_pat]
        pos = (g16(pb, e + 3), g16(pb, e + 7))
        new_shots = enemy_shots(pb) - shots_before
        s = state
        if now == WINDUP and s["prev"] != WINDUP:
            s.update(w_start=frame, pos=pos, tell_frames=0, ring_frames=0)
        if now == WINDUP:
            assert not new_shots, (
                f"{p['kind']}: shot fired during the wind-up: "
                f"{[[pb.memory[x + i] for i in range(28)] for x in new_shots]} "
                f"frame {frame} since {s['w_start']} boss {pos}")
            assert pos == s["pos"], f"{p['kind']}: body moved during the wind-up"
            assert pb.memory[e + 12] == TILE_TELL, f"{p['kind']}: no tell pose"
            if markers_on_screen(pb, p["pal"]) >= 3:
                s["tell_frames"] += 1
            if ring_tiles_on_screen(pb, TILE_TELL) == 12:
                s["ring_frames"] += 1
            if frame - s["w_start"] == p["windup"] // 2 and p["kind"] not in shot_done:
                shot(pb, f"{tag}tell_{p['kind'].lower()}", out)
        if now == ACTIVE and s["prev"] == WINDUP:
            lasted = frame - s["w_start"]
            assert lasted >= p["windup"] >= 30, (
                f"{p['kind']}: wind-up lasted {lasted} frames, table {p['windup']}")
            assert s["tell_frames"] >= p["windup"] - 4, (
                f"{p['kind']}: tell markers on {s['tell_frames']}/{lasted} frames")
            assert s["ring_frames"] >= p["windup"] - 4, (
                f"{p['kind']}: 32x32 ring drawn on {s['ring_frames']}/{lasted} frames")
            # The frame can end in the next pass, inside a dash's first step.
            slack = p["speed"] if p["kind"] == "DASH" else 0
            assert abs(pos[0] - s["pos"][0]) <= slack and pos[1] == s["pos"][1], (
                f"{p['kind']}: moved on the firing frame, {s['pos']} to {pos}")
            s["volley"] = set()
            s.update(a_start=frame, moved=0)
            seen[p["kind"]] = lasted
        if now == ACTIVE:
            assert pb.memory[e + 12] == TILE_STRIKE, f"{p['kind']}: no strike pose"
            # A big volley can straddle one emulator frame: count two.
            if frame - s["a_start"] <= 1:
                s["volley"] |= new_shots
            if frame - s["a_start"] == 1:
                shots = s["volley"]
                assert len(shots) == p["shots"], (
                    f"{p['kind']}: fired {len(shots)} shots, table {p['shots']}")
                vel = {(pb.memory[x + 10], pb.memory[x + 11]) for x in shots}
                assert len(vel) == p["shots"], f"{p['kind']}: shots overlap: {vel}"
                assert all(pb.memory[x + 26] == SHOT for x in shots), (
                    f"{p['kind']}: shot damage is not the table's {SHOT}")
                if p["kind"] == "FAN":
                    assert (p["speed"], 0) in vel, (
                        f"fan is not aimed at the hero: {vel}")
            if p["kind"] == "DASH":
                s["moved"] += pos[0] - pos_before[0]
                assert pos[1] == pos_before[1], "dash left its lane"
                if pb.memory[PL + 2] < hp_before:
                    hurt["dash"] = True
            if frame - s["a_start"] == 4 and p["kind"] not in shot_done:
                shot(pb, f"{tag}attack_{p['kind'].lower()}", out)
                shot_done.add(p["kind"])
        elif pb.memory[PL + 2] < hp_before and enemy_shots(pb) | shots_before:
            # Hit outside a dash, with the body nowhere near: a projectile.
            if abs(g16(pb, PL + 9) - pos[0]) > 24:
                hurt["shot"] = True
        if s["prev"] == ACTIVE and now == REST and t["patterns"][pat]["kind"] == "DASH":
            assert s["moved"] >= 24, f"dash only travelled {s['moved']} px"
        # The phase is written before the picture: judge them once the pass
        # that ends an attack is over.
        ticks = pb.memory[addr("_loop_frame_counter")]
        if now != REST or s["prev"] != REST or "rest_at" not in s:
            s["rest_at"] = ticks
        if now == REST and frame > 2 and (ticks - s["rest_at"] & 0xFF) >= 2:
            # Every resting frame, not one fixed frame: the first wind-up
            # starts first_delay frames after spawn, and room entry has
            # already spent some of them.
            assert pb.memory[e + 12] == TILE_IDLE, "no idle pose at rest"
            assert pb.memory[e + 13] == rest_pal, (
                f"resting palette {pb.memory[e + 13]:#x}, want {rest_pal:#x}")
        if now == REST and pb.memory[e + 12] == TILE_IDLE:
            n = flap_tiles_on_screen(pb)
            if ring_tiles_on_screen(pb, TILE_IDLE) == 12 and n in (0, N_FLAP):
                if n not in beat:
                    shot(pb, tag + ("idle" if not n else "idle_wingbeat"), out)
                beat.add(n)
        s["prev"] = now
        if len(seen) == len(PHASE_SET) and all(hurt.values()) and now == REST \
                and len(shot_done) == len(PHASE_SET) and len(beat) == 2:
            break
    assert set(seen) == {"DASH", "RING", "FAN"}, f"patterns entered: {seen}"
    assert beat == {0, N_FLAP}, f"idle wingbeat frames seen at rest: {beat}"
    assert hurt["shot"], "no Reaver projectile hurt the hero"
    assert hurt["dash"], "the dash did not hurt the hero"
    return seen


def kill_for_reward(pb, e, expect_real_damage):
    """Real player shots: first show they cost HP, then finish the body."""
    drop_escorts(pb, e)
    start_hp = pb.memory[e + 14]
    damaged = False
    for n in range(40):
        if pb.memory[e] != ENT_ENEMY or not pb.memory[e + 1] & 1:
            break
        if damaged or not expect_real_damage:
            pb.memory[e + 14] = 1
        # The body is put beside the hero by hand: a warp or lob the net (#1928)
        # began in the pattern checks must not land here (#1974).
        pb.memory[addr("_miniboss_warp_t")] = 0
        pb.memory[addr("_miniboss_lob_t")] = 0
        pb.memory[PL + 15] = 120
        pb.memory[PL + 4] = pb.memory[PL + 3]
        side = "left" if g16(pb, PL + 9) >= 96 else "right"
        put16(pb, e + 3, g16(pb, PL + 9) + (-32 if side == "left" else 32))
        put16(pb, e + 7, g16(pb, PL + 11))
        pb.memory[e + 1] |= 0x04
        pb.button(side)
        pb.tick(2)
        pb.button("a")
        pb.tick(10)
        if (pb.memory[e] == ENT_ENEMY and pb.memory[e + 1] & 1
                and 1 < pb.memory[e + 14] < start_hp):
            damaged = True
    assert pb.memory[e] != ENT_ENEMY or not pb.memory[e + 1] & 1, (
        "real player shots did not kill the Warden")
    if expect_real_damage:
        assert damaged, "real player shots never reduced the Reaver's HP"
    pb.tick(8)
    kinds = sorted({pb.memory[x + 17] for x in ents(pb, ENT_PICKUP)})
    return kinds


def check_cold_continue(stage):
    """Power-cycle inside a live late-Warden room, then CONTINUE from the
    title: the room-entry suspend save must bring back the same body, not
    a Sentinel or a Bellwarden, with full HP and its art in VRAM."""
    import io
    from pyboy import PyBoy
    from test_stage_archetypes import ROM
    ti = STAGE_TYPE[stage]
    hp = TYPES[ti]["hp"]
    first = boot(stage)
    check_spawn(first, hp, ti)
    room = first.memory[RS + 1]
    first.tick(60)
    # Banked cart-RAM view: no MBC register pokes under the game (#550).
    magic = sram_read(first, SUSPEND_BANK, 0xA000, 2)
    saved_room = sram_byte(first, SUSPEND_BANK, 0xA005 + 1)
    assert magic == b"QS", f"no suspend save in the Reaver room ({magic!r})"
    assert saved_room == room, f"suspend holds room {saved_room}, hero in {room}"
    battery = io.BytesIO()
    first.stop(save=True, ram_file=battery)
    battery.seek(0)
    second = PyBoy(str(ROM), window="null", cgb=True, ram_file=battery)
    second.tick(240)
    second.button("a")                   # title CONTINUE
    second.tick(120)
    assert second.memory[addr("_loop_current_screen")] == 5, (
        "cold boot CONTINUE did not resume the room")
    assert second.memory[RS + 1] == room, (
        f"CONTINUE resumed room {second.memory[RS + 1]}, expected {room}")
    check_spawn(second, hp, ti)
    check_art(second, "after a cold-boot CONTINUE")
    second.stop(save=False)


def c_bytes(path, name):
    text = (ROOT / path).read_text()
    body = re.search(rf"{name}\[\d+\] = \{{(.*?)\}};", text, re.S).group(1)
    return [int(b, 16) for b in re.findall(r"0x([0-9A-Fa-f]{2})", body)]


def check_colossus_art_restored():
    """Bloodmoon's hydra keeps both Colossus poses in bank-1 OBJ 40..87,
    under the late Warden's art. The stage identity is uploaded only on a
    stage change, so the room after the Warden must put the hydra back, or
    the Colossus fight draws Reaver tiles."""
    from test_stage_archetypes import ROM, enter_cell, symbol_addresses
    stage = 7
    hydra = (c_bytes("src/render/large_boss_gen.c", "large_hydra")
             + c_bytes("src/render/large_boss_pose_b.c", "large_hydra_strike"))
    assert len(hydra) == 48 * 16

    def bank1(lo, n):
        return [pb.memory[1, 0x8000 + lo * 16 + i] for i in range(n * 16)]
    pb = boot(stage)
    check_spawn(pb, TYPES[STAGE_TYPE[stage]]["hp"], STAGE_TYPE[stage])
    check_art(pb, "in the Bloodmoon Warden room")
    assert bank1(40, 48) != hydra, "Warden art did not land on the hydra's tiles"
    # A return champion's art sits in bank-0 SPR_BOSS_BIG (OBJ 40..55),
    # uploaded before the room's spawns are repaired. Mark that range: the
    # hydra restore must touch bank 1 only, never overwrite it (#1282
    # review: a backtrack echo room drew a crop of the Colossus).
    marker = [0xA5, 0x5A] * 8
    for i, b in enumerate(marker):
        pb.memory[0, 0x8000 + 40 * 16 + i] = b
    roles = mission_graph(dungeon_size(stage), SEED, stage)
    enter_cell(pb, symbol_addresses(ROM), stage, SEED, local_room=roles["sigil"])
    pb.tick(4)
    assert pb.memory[RS + 1] == STAGE_START[stage] + roles["sigil"]
    assert not pb.memory[LIVE], "late_mb_live survived leaving the Warden room"
    assert bank1(40, 48) == hydra, (
        "the room after the Bloodmoon Warden still holds its art over the "
        "hydra's Colossus tiles (bank-1 OBJ 40..87)")
    got = [pb.memory[0, 0x8000 + 40 * 16 + i] for i in range(16)]
    assert got == marker, (
        "restoring the hydra rewrote bank-0 SPR_BOSS_BIG (a return "
        "champion's art) as well")
    pb.stop(save=False)


def check_enrage_switch(pb, e, ti):
    """At half HP the first loop stops, the body roars and rests, and the
    enraged loop takes over in the enrage palette; above half it never does."""
    t = TYPES[ti]
    half = t["hp"] // 2
    pb.memory[e + 14] = half + 1
    pb.tick(2)
    assert pb.memory[e + 21] >> 2 < t["n"], "enraged above half HP"
    pb.memory[e + 14] = half
    before = enemy_shots(pb)
    # The body's next update switches it. Emulator frames can end before
    # that update runs (#1759 moved the phase; the HUD bar's redraw at a pip
    # costs more when the room is busy, which #2100's shuffled order varies),
    # so wait for the body's own next update: its timer or phase moves.
    mark = (pb.memory[e + 18], pb.memory[e + 21])
    for waited in range(1, 11):
        pb.tick(1)
        pat, phase = pb.memory[e + 21] >> 2, pb.memory[e + 21] & 3
        if (pb.memory[e + 18], pb.memory[e + 21]) != mark:
            break
    assert pat == t["n"] and phase == REST, (
        f"half HP did not start the enraged loop: pattern {pat} phase {phase}")
    assert pb.memory[e + 18] >= 28, f"no enrage pause ({pb.memory[e + 18]})"
    assert not enemy_shots(pb) - before, "the enrage fired something"
    assert pb.memory[e + 13] == t["enrage_pal"] | 0x08, "no enrage palette"


def check_stage(stage, out):
    ti = STAGE_TYPE[stage]
    t = TYPES[ti]
    hp = t["hp"]
    tag = f"s{stage + 1}_"
    easy = boot(stage, difficulty="easy")
    check_spawn(easy, (hp + 1) // 2, ti)
    easy.stop(save=False)

    captured = {}

    def keep_tiles(_pb, tiles):
        captured["tiles"] = tiles

    local = mission_graph(dungeon_size(stage), SEED, stage)["warden"]
    pb = generated_room(stage, SEED, local_room=local, keep_running=True,
                        probe=keep_tiles)
    pb.tick(4)
    body = check_spawn(pb, hp, ti)
    check_art(pb, "after spawn")
    shot(pb, tag + "spawn", out)
    seen = check_patterns(pb, body, captured["tiles"], out, ti, tag=tag)
    enraged = {}
    if len(t["patterns"]) > t["n"]:
        check_enrage_switch(pb, body, ti)
        enraged = check_patterns(pb, body, captured["tiles"], out, ti,
                                 enraged=True, tag=tag + "enraged_")
    # The pack screen must not eat the body's tiles.
    pb.button("start", 4)
    pb.tick(40)
    assert pb.memory[addr("_loop_current_screen")] != 5, "pack did not open"
    pb.button("start", 4)
    pb.tick(40)
    check_art(pb, "after the pack screen")
    kinds = kill_for_reward(pb, body, True)
    assert pb.memory[RS + 27] & RUN_WARDEN_BOON_BIT, (
        "late Warden kill did not set the Warden Boon")
    pb.tick(4)
    assert not pb.memory[LIVE], "late_mb_live survived the kill"
    assert not any(ring_tiles_on_screen(pb, b)
                   for b in (TILE_IDLE, TILE_TELL, TILE_STRIKE)) \
        and not flap_tiles_on_screen(pb), (
        "ring sprites left on screen after the kill")
    shot(pb, tag + "defeated_reward", out)
    pb.stop(save=False)
    must = {PICKUP_HEART_HALF, PICKUP_COIN_5, PICKUP_WEAPON}
    assert must <= set(kinds), (
        f"stage {stage + 1} reward {kinds} lacks the Sentinel's {sorted(must)}")

    deep = boot(stage, role="deep_warden")
    deep_body = check_spawn(deep, hp, ti)
    kill_for_reward(deep, deep_body, False)
    assert deep.memory[RS + 28] & RUN_DEEP_WARDEN_BIT, (
        "deep late Warden kill did not set the deep-Warden seal")
    deep.stop(save=False)
    return seen, enraged


def main():
    out = None
    if len(sys.argv) > 2 and sys.argv[1] == "--captures":
        out = Path(sys.argv[2])
    only = None
    if len(sys.argv) > 2 and sys.argv[1] == "--stage":
        only = int(sys.argv[2]) - 1
    for ti, t in enumerate(TYPES):
        assert all(p["windup"] >= 30 for p in t["patterns"]), (
            f"type {ti}: wind-up under 30 frames")
        for lo, hi in ((0, t["n"]), (t["n"], len(t["patterns"]))):
            kinds = sorted(p["kind"] for p in t["patterns"][lo:hi])
            assert kinds in ([], ["DASH", "FAN", "RING"]), (
                f"type {ti} loop {lo}..{hi}: {kinds}")
    assert [p["kind"] for p in TYPES[0]["patterns"][:TYPES[0]["n"]]] == ["DASH", "RING", "FAN"]

    assert len(STAGE_TYPE) == 9, STAGE_TYPE
    if not ENABLED:
        check_unchanged_stages()
        print("[late-minibosses] PASS framework linked, no stage enabled: "
              "all nine stages keep their Warden in both Warden cells")
        return
    # #1282: Shadow Keep and every stage after it field a 32x32 body; all
    # four change pattern loop at half HP (Shadow Keep's since #2100).
    assert ENABLED == [5, 6, 7, 8], f"test covers stages 6-9, table has {ENABLED}"
    assert STAGE_TYPE[5:] == [0, 1, 2, 3], STAGE_TYPE
    for later in (6, 7, 8):
        a, b = TYPES[STAGE_TYPE[later - 1]], TYPES[STAGE_TYPE[later]]
        assert b["hp"] >= a["hp"], f"stage {later + 1} body has less HP"
        assert len(b["patterns"]) >= len(a["patterns"]), (
            f"stage {later + 1} has fewer patterns than stage {later}")
    # #2100: every mini-boss escalates at half HP, the Gloam Reaver too.
    for ti in (0, 1, 2, 3):
        assert len(TYPES[ti]["patterns"]) > TYPES[ti]["n"], (
            f"type {ti} has no half-HP phase")

    stages = [only] if only is not None else ENABLED
    if only is None:
        check_unchanged_stages()
    report = []
    for stage in stages:
        seen, enraged = check_stage(stage, out)
        report.append(f"stage {stage + 1} type {STAGE_TYPE[stage]} HP "
                      f"{TYPES[STAGE_TYPE[stage]]['hp']}: "
                      + ", ".join(f"{k} {v}f" for k, v in seen.items())
                      + ("; enraged " + ", ".join(
                          f"{k} {v}f" for k, v in enraged.items())
                         if enraged else ""))
    if only is None:
        # Same kill against the Sentinel Warden one stage earlier: same reward.
        ref = boot(4)
        sentinel = warden_of(ref)
        sentinel_kinds = kill_for_reward(ref, sentinel, False)
        assert ref.memory[RS + 27] & RUN_WARDEN_BOON_BIT
        ref.stop(save=False)
        must = {PICKUP_HEART_HALF, PICKUP_COIN_5, PICKUP_WEAPON}
        assert must <= set(sentinel_kinds), (
            f"Sentinel reward changed: {sentinel_kinds}")
        check_cold_continue(5)
        check_cold_continue(6)
        check_cold_continue(7)
        check_colossus_art_restored()

    print("[late-minibosses] PASS "
          + ("" if only is not None else "stages 1-5 unchanged; ")
          + " | ".join(report)
          + "; tells, shots and dash hurt; real shots kill; Warden reward "
          "+ seals" + ("" if only is not None
                       else "; cold-boot CONTINUE respawns them"))


if __name__ == "__main__":
    main()
