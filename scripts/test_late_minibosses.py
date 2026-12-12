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

PATTERNS = [
    dict(kind=m.group(1), windup=int(m.group(2)), active=int(m.group(3)),
         cooldown=int(m.group(4)), shots=int(m.group(5)), speed=int(m.group(6)),
         pal=int(m.group(7)))
    for m in re.finditer(
        r"\{\s*LATE_MB_PAT_(\w+),\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+),"
        r"\s*(\d+),\s*(\d+)\s*\}", SRC)
]
HEAD = re.search(
    r"\{\s*(\d+),\s*// HP.*?\n\s*(\d+),\s*// contact damage\s*\n\s*(\d+),"
    r"\s*// shot damage\s*\n\s*(\d+),\s*// palette", SRC)
HP, CONTACT, SHOT, PAL = (int(HEAD.group(i)) for i in (1, 2, 3, 4))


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


def check_spawn(pb, hp):
    e = warden_of(pb)
    assert e is not None, "Shadow Keep Warden cell has no Warden"
    eid, tile, pal, got_hp, dmg, hitbox, aux = describe(pb, e)
    assert eid == ENEMY_STONE_SENTINEL and aux == LATE_MB_TAG | 0, (
        f"Shadow Keep Warden is not the Gloam Reaver: id={eid} aux=0x{aux:02X}")
    assert tile in (TILE_IDLE, TILE_TELL, TILE_STRIKE) and tile != SPR_BOSS, (
        f"Reaver still points at the Sentinel art (tile {tile})")
    assert pal & 0x08, "Reaver body is not on the bank-1 OBJ page"
    assert got_hp == hp, f"Reaver HP {got_hp}, table says {hp}"
    assert dmg == CONTACT, f"Reaver contact damage {dmg}, table says {CONTACT}"
    assert hitbox == 0xFF, f"Reaver hitbox 0x{hitbox:02X}"
    assert pb.memory[e + 23] == hp, "HUD max HP (ai_data[6]) not set"
    assert pb.memory[LIVE] == (e - EN) // ENTITY_SIZE + 1, "late_mb_live wrong"
    sentinels = [x for x in ents(pb, ENT_ENEMY)
                 if pb.memory[x + 17] == ENEMY_STONE_SENTINEL
                 and pb.memory[x + 12] == SPR_BOSS]
    assert not sentinels, "a 16x16 Sentinel spawned beside the Reaver"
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


def check_patterns(pb, e, tiles, out):
    """Each pattern: full wind-up with a tell, then the attack; shots and
    the dash both cost the hero health."""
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
            pb.memory[e + 14] = HP
        hp_before = pb.memory[PL + 2]
        shots_before = enemy_shots(pb)
        pos_before = (g16(pb, e + 3), g16(pb, e + 7))
        pb.tick()
        assert pb.memory[e] == ENT_ENEMY and pb.memory[e + 1] & 1, "Reaver vanished"
        now = pb.memory[e + 21] & 3
        now_pat = pb.memory[e + 21] >> 2
        p = PATTERNS[now_pat]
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
                shot(pb, f"tell_{p['kind'].lower()}", out)
        if now == ACTIVE and s["prev"] == WINDUP:
            lasted = frame - s["w_start"]
            assert lasted >= p["windup"] >= 30, (
                f"{p['kind']}: wind-up lasted {lasted} frames, table {p['windup']}")
            assert s["tell_frames"] >= p["windup"] - 4, (
                f"{p['kind']}: tell markers on {s['tell_frames']}/{lasted} frames")
            assert s["ring_frames"] >= p["windup"] - 4, (
                f"{p['kind']}: 32x32 ring drawn on {s['ring_frames']}/{lasted} frames")
            assert pos == s["pos"], f"{p['kind']}: moved on the firing frame"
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
                    assert (2, 0) in vel, f"fan is not aimed at the hero: {vel}"
            if p["kind"] == "DASH":
                s["moved"] += pos[0] - pos_before[0]
                assert pos[1] == pos_before[1], "dash left its lane"
                if pb.memory[PL + 2] < hp_before:
                    hurt["dash"] = True
            if frame - s["a_start"] == 4 and p["kind"] not in shot_done:
                shot(pb, f"attack_{p['kind'].lower()}", out)
                shot_done.add(p["kind"])
        elif pb.memory[PL + 2] < hp_before and enemy_shots(pb) | shots_before:
            # Hit outside a dash, with the body nowhere near: a projectile.
            if abs(g16(pb, PL + 9) - pos[0]) > 24:
                hurt["shot"] = True
        if s["prev"] == ACTIVE and now == REST and PATTERNS[pat]["kind"] == "DASH":
            assert s["moved"] >= 24, f"dash only travelled {s['moved']} px"
        if now == REST and pb.memory[e + 12] == TILE_IDLE:
            n = flap_tiles_on_screen(pb)
            if ring_tiles_on_screen(pb, TILE_IDLE) == 12 and n in (0, N_FLAP):
                if n not in beat:
                    shot(pb, "idle" if not n else "idle_wingbeat", out)
                beat.add(n)
        if frame == 20:
            assert pb.memory[e + 12] == TILE_IDLE, "no idle pose at rest"
            assert ring_tiles_on_screen(pb, TILE_IDLE) == 12, "idle ring missing"
        s["prev"] = now
        if len(seen) == len(PATTERNS) and all(hurt.values()) and now == REST \
                and len(shot_done) == len(PATTERNS):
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
    """Power-cycle inside a live Reaver room, then CONTINUE from the title:
    the room-entry suspend save must bring back the Reaver, not a Sentinel,
    with full HP and its art in VRAM."""
    import io
    from pyboy import PyBoy
    from test_stage_archetypes import ROM
    first = boot(stage)
    check_spawn(first, HP)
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
    check_spawn(second, HP)
    check_art(second, "after a cold-boot CONTINUE")
    second.stop(save=False)


def main():
    out = None
    if len(sys.argv) > 2 and sys.argv[1] == "--captures":
        out = Path(sys.argv[2])
    assert [p["kind"] for p in PATTERNS] == ["DASH", "RING", "FAN"], PATTERNS
    assert all(p["windup"] >= 30 for p in PATTERNS), "wind-up under 30 frames"

    assert len(STAGE_TYPE) == 9, STAGE_TYPE
    check_unchanged_stages()
    if not ENABLED:
        print("[late-minibosses] PASS framework linked, no stage enabled: "
              "all nine stages keep their Warden in both Warden cells")
        return
    assert ENABLED == [5], f"test covers Shadow Keep only, table has {ENABLED}"
    stage = 5

    # Both Warden roles, Normal and Easy.
    easy = boot(stage, difficulty="easy")
    check_spawn(easy, (HP + 1) // 2)
    easy.stop(save=False)

    captured = {}

    def keep_tiles(_pb, tiles):
        captured["tiles"] = tiles

    local = mission_graph(dungeon_size(stage), SEED, stage)["warden"]
    pb = generated_room(stage, SEED, local_room=local, keep_running=True,
                        probe=keep_tiles)
    pb.tick(4)
    reaver = check_spawn(pb, HP)
    check_art(pb, "after spawn")
    seen = check_patterns(pb, reaver, captured["tiles"], out)
    # The pack screen must not eat the body's tiles.
    pb.button("start")
    pb.tick(40)
    assert pb.memory[addr("_loop_current_screen")] != 5, "pack did not open"
    pb.button("start")
    pb.tick(40)
    check_art(pb, "after the pack screen")
    reaver_kinds = kill_for_reward(pb, reaver, True)
    assert pb.memory[RS + 27] & RUN_WARDEN_BOON_BIT, (
        "Reaver kill did not set the Warden Boon")
    pb.tick(4)
    assert not pb.memory[LIVE], "late_mb_live survived the kill"
    assert not any(ring_tiles_on_screen(pb, b)
                   for b in (TILE_IDLE, TILE_TELL, TILE_STRIKE)) \
        and not flap_tiles_on_screen(pb), (
        "ring sprites left on screen after the kill")
    shot(pb, "defeated_reward", out)
    pb.stop(save=False)

    # Same kill against the Sentinel Warden one stage earlier: same reward.
    ref = boot(stage - 1)
    sentinel = warden_of(ref)
    sentinel_kinds = kill_for_reward(ref, sentinel, False)
    assert ref.memory[RS + 27] & RUN_WARDEN_BOON_BIT
    ref.stop(save=False)
    must = {PICKUP_HEART_HALF, PICKUP_COIN_5, PICKUP_WEAPON}
    assert must <= set(sentinel_kinds), f"Sentinel reward changed: {sentinel_kinds}"
    assert must <= set(reaver_kinds), (
        f"Reaver reward {reaver_kinds} lacks the Sentinel's {sorted(must)}")

    deep = boot(stage, role="deep_warden")
    deep_reaver = check_spawn(deep, HP)
    kill_for_reward(deep, deep_reaver, False)
    assert deep.memory[RS + 28] & RUN_DEEP_WARDEN_BIT, (
        "deep Reaver kill did not set the deep-Warden seal")
    deep.stop(save=False)

    check_cold_continue(stage)

    print("[late-minibosses] PASS other stages unchanged; Gloam Reaver in "
          f"Shadow Keep (HP {HP}, Easy {(HP + 1) // 2}); wind-ups "
          + ", ".join(f"{k} {v}f" for k, v in seen.items())
          + "; shots and dash hurt; real shots kill; Warden reward + seals; "
          "cold-boot CONTINUE respawns it")


if __name__ == "__main__":
    main()
