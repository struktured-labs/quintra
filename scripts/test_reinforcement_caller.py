#!/usr/bin/env python3
"""Live-ROM contract for the one-wave Rift Cantor reinforcement caller."""

import re
from pathlib import Path

from test_stage_archetypes import EN, PL, RS, TM, generated_room, put16, addr
from quintra_vram import vram


ENTITY_SIZE = 28
ENT_ENEMY = 2
ENEMY_RIFT_CANTOR = 32


def active_enemies(pb):
    return [
        EN + i * ENTITY_SIZE for i in range(32)
        if pb.memory[EN + i * ENTITY_SIZE] == ENT_ENEMY
        and pb.memory[EN + i * ENTITY_SIZE + 1] & 1
    ]


def clear_entities(pb):
    pb.memory[addr('_entity_enemy_count')] = 0
    for i in range(32):
        e = EN + i * ENTITY_SIZE
        pb.memory[e] = 0
        pb.memory[e + 1] = 0


def install_cantor(pb):
    clear_entities(pb)
    pb.memory[addr('_entity_enemy_count')] = 1
    put16(pb, PL + 9, 72)
    put16(pb, PL + 11, 64)
    e = EN
    pb.memory[e] = ENT_ENEMY
    # Generated courts simulate only the active camera sector. This injected
    # body is deliberately on-screen, so publish the same visibility flag the
    # real spawner/sector pass would own.
    pb.memory[e + 1] = 7  # active + alive + on-screen
    put16(pb, e + 3, 72)
    put16(pb, e + 7, 104)
    pb.memory[e + 12] = 70
    pb.memory[e + 13] = 6
    pb.memory[e + 14] = 13
    pb.memory[e + 15] = 0
    pb.memory[e + 16] = 30
    pb.memory[e + 17] = ENEMY_RIFT_CANTOR
    for offset in range(18, 25):
        pb.memory[e + offset] = 0
    pb.memory[e + 25] = 0x66
    pb.memory[e + 26] = 1
    pb.memory[e + 27] = 4


def generated_sprite(name):
    """16 bytes of a generated OBJ tile, so redrawn art cannot go stale here."""
    source = (Path(__file__).resolve().parent.parent
              / "src/render/sprites_gen.c").read_text()
    match = re.search(rf"const u8 {name}\[16\] = \{{([^}}]*)\}}", source)
    assert match, f"missing generated sprite {name}"
    return bytes(int(v, 16) for v in match.group(1).split(","))


def cantor_anim_frames():
    """The Cantor's idle frames from enemy_anim_gen.c. A Cantor rolled into
    the room re-uploads them into tile 70 on every 16-frame beat, so a probe
    landing on a beat sees frame A or B rather than the base sprite. Since
    #1110's follow-up the Cantor also wears a per-dungeon look, so every
    stage's frames count (enemy_anim_stage_unit)."""
    source = (Path(__file__).resolve().parent.parent
              / "src/render/enemy_anim_gen.c").read_text()

    def table(name):
        body = re.search(rf"{name}\[\d+\] = \{{([^}}]*)\}}", source)
        assert body, f"missing {name}"
        return [int(v, 16) for v in body.group(1).split(",")]

    atlas = table("enemy_anim_atlas")
    unit = table("enemy_anim_unit")[ENEMY_RIFT_CANTOR]
    tiles = table("enemy_anim_tiles")[ENEMY_RIFT_CANTOR]
    assert unit != 0xFF and tiles == 1
    units = {unit}
    row = table("enemy_anim_var")[ENEMY_RIFT_CANTOR]
    if row:
        units.update(table("enemy_anim_stage_unit")[(row - 1) * 9:row * 9])
    frames = set()
    for u in units:
        for k in (0, 1):
            start = (u + k * tiles) * 16
            frames.add(bytes(atlas[start:start + 16]))
    return frames


def assert_cantor_art_loaded(pb):
    expected = generated_sprite("sprite_enemy_rift_cantor")
    merchant = generated_sprite("sprite_fx_merchant")
    assert expected != merchant
    frames = {expected} | cantor_anim_frames()
    assert merchant not in frames
    start = 0x8000 + 70 * 16
    actual = bytes(vram(pb, 0, start, start + 16))
    assert actual in frames, (
        f"combat room retained merchant art in Cantor slot: {actual.hex()}"
    )


def assert_normal_wave(pb, _tiles):
    assert_cantor_art_loaded(pb)
    install_cantor(pb)
    # Detection starts the interruptible 48-frame chant. No escort may
    # materialize during its readable warning window.
    for _ in range(24):
        pb.tick()
    assert pb.memory[EN + 19] == 1, "Cantor did not enter its chant state"
    assert len(active_enemies(pb)) == 1, "escort appeared before chant resolved"

    for _ in range(40):
        pb.tick()
    wave = active_enemies(pb)
    ids = [pb.memory[e + 17] for e in wave]
    assert len(wave) == 3, f"Normal Cantor wave was not bounded at two: {ids}"
    assert ids.count(ENEMY_RIFT_CANTOR) == 1, \
        f"Cantor recursively summoned itself: {ids}"
    assert pb.memory[EN + 19] == 2, "Cantor did not mark its wave spent"

    # It may evade after the call, but it must never return to the summoning
    # state or grow the enemy population again.
    for _ in range(150):
        pb.tick()
    assert len(active_enemies(pb)) == 3, "Cantor produced a second wave"
    assert pb.memory[EN + 19] == 2, "Cantor re-armed after its one wave"

    for e in active_enemies(pb):
        if e != EN: pb.memory[e] = pb.memory[e+1] = 0
    pb.memory[addr('_entity_enemy_count')] = 1
    pb.memory[EN+14] = 1
    put16(pb,EN+3,72); put16(pb,EN+7,104)
    for _ in range(160):
        pb.memory[PL+15] = 120
        pb.tick()
    assert pb.memory[EN+22] == 1, 'wounded caller never spent its last chant'
    assert len(active_enemies(pb)) == 3, 'wounded caller failed its bounded second wave'
    for _ in range(220):
        pb.memory[PL+15] = 120
        pb.tick()
    assert len(active_enemies(pb)) == 3, 'caller summoned a third wave'


def assert_easy_wave(pb, _tiles):
    assert_cantor_art_loaded(pb)
    install_cantor(pb)
    pb.memory[RS + 26] = 1  # DIFFICULTY_EASY
    for _ in range(64):
        pb.tick()
    wave = active_enemies(pb)
    ids = [pb.memory[e + 17] for e in wave]
    assert len(wave) == 2, f"Easy Cantor did not reduce to one escort: {ids}"
    assert ids.count(ENEMY_RIFT_CANTOR) == 1


def assert_spent_caller_leaves_outer_band(pb, _tiles):
    install_cantor(pb)
    # Reproduce the final-stage softlock in the visible northwest equivalent
    # of its captured southeast pocket. A spent caller at (8,8) sees the
    # champion southeast, so its ordinary away vector points into the two
    # world bounds. Keep the local apron honest floor and prove that the live
    # cartridge chooses the inward vector instead of retrying the corner.
    for ty in range(6):
        for tx in range(6):
            pb.memory[TM + ty * 20 + tx] = 1
    put16(pb, PL + 9, 72)
    put16(pb, PL + 11, 64)
    put16(pb, EN + 3, 8)
    put16(pb, EN + 7, 8)
    pb.memory[EN + 19] = 2  # wave spent
    pb.memory[EN + 21] = 0  # movement divider
    for _ in range(96):
        pb.tick()
    x = pb.memory[EN + 3] | (pb.memory[EN + 4] << 8)
    y = pb.memory[EN + 7] | (pb.memory[EN + 8] << 8)
    assert x > 8 or y > 8, \
        f"spent Cantor retried its blocked outer corner forever: ({x},{y})"


def main():
    # Stage index three is the first pool that can roll a Cantor. Injecting
    # the typed ID into a real generated court isolates AI behavior from the
    # 6% roster roll while retaining the actual cartridge dispatcher,
    # collision map, entity budget, SFX, and difficulty state.
    generated_room(3, seed=0xCA110012, probe=assert_normal_wave)
    generated_room(3, seed=0xCA110013, probe=assert_easy_wave)
    generated_room(8, seed=0xCA110014,
                   probe=assert_spent_caller_leaves_outer_band)
    generated_room(3, seed=0xCA110015, probe=assert_occupied_summon_sites)
    print("[reinforcement-caller] PASS 48f interruptible tell, two escorts on "
          "Normal / one on Easy, bounded wounded second wave, outer-band "
          "escape")


def assert_occupied_summon_sites(pb, _tiles):
    install_cantor(pb)
    put16(pb, PL+9, 24); put16(pb, PL+11, 24)
    put16(pb, EN+3, 72); put16(pb, EN+7, 72)
    for y in range(1,16):
        for x in range(1,19): pb.memory[TM+y*20+x]=1
    for slot,(dx,dy) in enumerate(((24,0),(-24,0),(0,24),(0,-24),
                                  (24,24),(-24,24),(24,-24),(-24,-24)),1):
        e=EN+slot*ENTITY_SIZE
        for off in range(ENTITY_SIZE): pb.memory[e+off]=0
        pb.memory[e]=2; pb.memory[e+1]=7; pb.memory[e+14]=80
        pb.memory[e+25]=0x66
        put16(pb,e+3,72+dx); put16(pb,e+7,72+dy)
        pb.memory[addr('_enemy_status_kind')+slot]=4
        pb.memory[addr('_enemy_status_ticks')+slot]=100
    pb.memory[addr('_entity_enemy_count')]=9
    pb.memory[addr('_status_enemy_active')]=1
    pb.memory[EN+19]=1; pb.memory[EN+20]=1
    pb.tick(8)
    assert pb.memory[EN+19]==2, 'chant did not resolve'
    assert len(active_enemies(pb))==9, 'summon overlapped an occupied body'


if __name__ == "__main__":
    main()
