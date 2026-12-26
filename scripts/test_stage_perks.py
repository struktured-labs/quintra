#!/usr/bin/env python3
"""Farfold stage relics (#256; spec 2026-11-27-stage-perk-items Option A):
stages 1-6 pay a named relic instead of a stat orb, the region-1 relics
change room clears and the dash, three relics wake the Seeker tier and six
the Attuned tier, the Pack Status page tracks them, and a 95-byte
(pre-relic) suspend still resumes. scripts/test_stage_perks_slice2.py
measures the stage 4-6 relics and the Attuned ward for every hero.
"""
import io
from pathlib import Path

from pyboy import PyBoy

from quintra_topology import (
    STAGE_START, dungeon_cache_cell, dungeon_maze_neighbor, dungeon_size,
)
from test_stage_archetypes import generated_room
from quintra_new_monsters import hold_vault_hand
from test_farfold_cache import (
    BGT_MAP_BIG_CACHE, BGT_VOID, EN, ENTITY_SIZE, NOI, PL, RS, SCREEN,
    SCREEN_ROOM, addr, clear_hostiles, close_compass, farfold_entities,
    get16, map_node, open_compass, put16, settle,
)

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
PERKS = RS + 95                 # run_state.stage_perks (u16, appended)
DUNGEON_PHASE = RS + 28
RUN_FARFOLD_CACHE_BIT = 0x02
TOPIC = 0xA0
SPR_MIRROR_SHARD, SPR_IRON_HEART, SPR_SPEED_RING = 154, 131, 132
SPR_WARD_CHARM, SPR_FLASK, SPR_ECHO_CHIME = 137, 149, 153
SPR_SURGE, SPR_BLOOD_SIGIL, SPR_ASCEND = 143, 140, 150
PERK_SPRITES = (SPR_MIRROR_SHARD, SPR_IRON_HEART, SPR_SPEED_RING,
                SPR_WARD_CHARM, SPR_FLASK, SPR_ECHO_CHIME,
                SPR_SURGE, SPR_BLOOD_SIGIL, SPR_ASCEND)
STAT_ITEMS = (10, 11, 12, 13, 15, 16, 17, 19)
SCREEN_DIALOG = 10
SEED = 0xCAFE1234
FONT_DASH = 44                  # the font's '-' (test_text_plus marks)
DASH_CD = addr("_room_dash_cd")
TOPIC_ADDR = addr("_dialog_topic")
MAJOR = addr("_room_major_reward_pending")
SUSPEND_RUN_SIZE = 97
SRAM_SIZE = 32 * 1024


def font_tiles(text):
    out = []
    for ch in text:
        if "A" <= ch <= "Z":
            out.append(11 + ord(ch) - ord("A"))
        elif "0" <= ch <= "9":
            out.append(1 + ord(ch) - ord("0"))
        elif ch == "-":
            out.append(FONT_DASH)
        else:
            out.append(0)
    return out


def bg_row(pb, row, col, n):
    base = 0x9800 + row * 32 + col
    return list(pb.memory[base:base + n])


def ticks(pb, n):
    for _ in range(n):
        pb.memory[PL + 15] = 120      # i-frames: guards cannot interfere
        # A stage 6-9 Vault Hand surfaces on the idle fixture and its grab
        # foyer-carries it out of the cache room (#948).
        hold_vault_hand(pb, EN)
        pb.tick()


def enter_cache(stage, perks=None):
    cache = dungeon_cache_cell(dungeon_size(stage), SEED, stage)

    def pre_cross(pb, _addrs):
        if perks is not None:
            pb.memory[PERKS] = perks

    pb = generated_room(stage, SEED, local_room=cache, keep_running=True,
                        pre_cross=pre_cross)
    ticks(pb, 120)
    assert pb.memory[RS + 1] == STAGE_START[stage] + cache
    relics = farfold_entities(pb)
    assert len(relics) == 1, f"stage {stage + 1} cache spawned {len(relics)}"
    return pb, relics[0]


def claim(pb, relic):
    put16(pb, PL + 9, 72)
    put16(pb, PL + 11, 60)
    ticks(pb, 6)
    clear_hostiles(pb)
    ticks(pb, 30)
    put16(pb, PL + 9, pb.memory[relic + 3])
    put16(pb, PL + 11, pb.memory[relic + 7])
    ticks(pb, 12)
    assert pb.memory[DUNGEON_PHASE] & RUN_FARFOLD_CACHE_BIT, "cache not claimed"
    assert not farfold_entities(pb), "claimed relic stayed"
    assert pb.memory[MAJOR] > 100, "no raised-arm ceremony"
    ticks(pb, 125)
    assert pb.memory[SCREEN] == SCREEN_DIALOG, "relic lacks its claim card"


def close_card(pb):
    pb.button("a")
    ticks(pb, 40)
    assert pb.memory[SCREEN] == SCREEN_ROOM


def double_tap(pb, key):
    """Highest dash cooldown seen: the value the dash start wrote."""
    seen = 0

    def run(n):
        nonlocal seen
        for _ in range(n):
            ticks(pb, 1)
            seen = max(seen, pb.memory[DASH_CD])

    for _ in range(2):
        pb.button_press(key)
        run(3)
        pb.button_release(key)
        run(3)
    run(4)
    return seen


def stage1_relic_and_perks():
    pb, relic = enter_cache(0)
    try:
        assert pb.memory[relic + 18] == TOPIC, (
            f"stage 1 cache pays {pb.memory[relic + 18]}, not Prism Shard")
        assert pb.memory[relic + 12] == SPR_MIRROR_SHARD

        # Prism Shard + Bloom Seed on the guards' clear: +2 MP, +1 half-heart.
        pb.memory[PERKS] = 0b011
        pb.memory[PL + 3] = max(pb.memory[PL + 3], 8)     # mp_max
        pb.memory[PL + 4] = 0
        pb.memory[PL + 1] = max(pb.memory[PL + 1], 8)     # hp_max
        pb.memory[PL + 2] = 2
        put16(pb, PL + 9, 72)
        put16(pb, PL + 11, 60)
        ticks(pb, 6)
        if "DEF _mp_regen " in NOI:
            pb.memory[addr("_mp_regen")] = 0
        pb.memory[PL + 4] = 0
        clear_hostiles(pb)
        ticks(pb, 8)
        mp, hp = pb.memory[PL + 4], pb.memory[PL + 2]
        assert mp == 2, f"Prism Shard clear gave MP {mp}, want 2"
        assert hp == 3, f"Bloom Seed clear left HP {hp}, want 3"
        print(f"[stage-perks] room clear with Prism+Bloom: MP 0->{mp}, HP 2->{hp}")
        pb.stop(save=False)

        # Fresh room: claim the relic with no perks poked.
        pb, relic = enter_cache(0)
        inventory = bytes(pb.memory[PL + 24 + i] for i in range(16))
        stats = bytes(pb.memory[PL + i] for i in (1, 3, 5, 6, 7, 8))
        pb.memory[PERKS] = 0
        claim(pb, relic)
        assert pb.memory[PERKS] == 0b001, f"perk bits {pb.memory[PERKS]:#x}"
        assert pb.memory[TOPIC_ADDR] == TOPIC
        assert bytes(pb.memory[PL + 24 + i] for i in range(16)) == inventory
        assert bytes(pb.memory[PL + i] for i in (1, 3, 5, 6, 7, 8)) == stats, \
            "a stage relic changed a stat"
        assert bg_row(pb, 5, 1, 13) == font_tiles("FARFOLD RELIC")
        assert bg_row(pb, 5, 16, 1) == font_tiles("1")
        pb.screen.image.save(ROOT / "tmp" / "stage-perk-card-prism.png")
        close_card(pb)

        # Cinder Spur: the dash cooldown starts at 20 instead of 30.
        ticks(pb, 40)
        plain = double_tap(pb, "left")
        ticks(pb, 40)
        pb.memory[PERKS] |= 0b100
        spur = double_tap(pb, "right")
        assert plain == 30, f"plain dash cooldown {plain}"
        assert spur == 20, f"Cinder Spur dash cooldown {spur}"
        print(f"[stage-perks] dash cooldown {plain} -> {spur} with Cinder Spur")
    finally:
        pb.stop(save=False)


def stage3_seeker_and_pack():
    pb, relic = enter_cache(2)
    try:
        assert pb.memory[relic + 18] == TOPIC + 2
        assert pb.memory[relic + 12] == SPR_SPEED_RING
        pb.memory[PERKS] = 0b011
        claim(pb, relic)
        assert pb.memory[PERKS] == 0b111
        assert bg_row(pb, 5, 16, 1) == font_tiles("3")
        assert bg_row(pb, 11, 1, 6) == font_tiles("SEEKER"), "tier line missing"
        pb.screen.image.save(ROOT / "tmp" / "stage-perk-card-cinder.png")
        close_card(pb)

        open_status(pb)
        row17 = bg_row(pb, 17, 1, 17)
        assert row17 == font_tiles("SEEKER  123------"), row17
        # The status legend keeps its rows (test_text_plus pins its marks).
        assert bg_row(pb, 14, 1, 5) == font_tiles("GREEN"), "legend lost"
        pb.screen.image.save(ROOT / "tmp" / "stage-perk-pack.png")
        print("[stage-perks] stage 3 relic wakes SEEKER; Status reads SEEKER 123------")
    finally:
        pb.stop(save=False)


def open_status(pb):
    pb.button("start")
    ticks(pb, 90)
    for _ in range(6):
        if bg_row(pb, 16, 1, 8) == font_tiles("SEL HELP"):
            return
        pb.button("select")
        ticks(pb, 60)
    raise AssertionError("no Status page")


def stage6_attuned_and_pack():
    pb, relic = enter_cache(5)
    try:
        assert pb.memory[relic + 18] == TOPIC + 5, (
            f"stage 6 cache pays {pb.memory[relic + 18]}, not Gloam Thread")
        assert pb.memory[relic + 12] == SPR_ECHO_CHIME
        pb.memory[PERKS] = 0b011111
        claim(pb, relic)
        assert pb.memory[PERKS] == 0b111111
        assert bg_row(pb, 5, 16, 1) == font_tiles("6")
        assert bg_row(pb, 11, 1, 7) == font_tiles("ATTUNED"), "tier line missing"
        pb.screen.image.save(ROOT / "tmp" / "stage-perk-card-gloam.png")
        close_card(pb)
        open_status(pb)
        row17 = bg_row(pb, 17, 1, 17)
        assert row17 == font_tiles("ATTUNED 123456---"), row17
        print("[stage-perks] stage 6 relic wakes ATTUNED; Status reads ATTUNED 123456---")
    finally:
        pb.stop(save=False)


def stage9_crowned_and_pack():
    pb, relic = enter_cache(8)
    try:
        assert pb.memory[relic + 18] == TOPIC + 8, (
            f"stage 9 cache pays {pb.memory[relic + 18]}, not Rift Core")
        assert pb.memory[relic + 12] == SPR_ASCEND
        pb.memory[PERKS] = 0xFF
        pb.memory[PERKS + 1] = 0
        claim(pb, relic)
        # Rift Core is bit 8: the claim has to reach the high byte.
        assert pb.memory[PERKS] == 0xFF and pb.memory[PERKS + 1] == 0x01, (
            f"perk bits {pb.memory[PERKS + 1]:02x}{pb.memory[PERKS]:02x}")
        assert bg_row(pb, 5, 16, 1) == font_tiles("9")
        assert bg_row(pb, 11, 1, 7) == font_tiles("CROWNED"), "tier line missing"
        pb.screen.image.save(ROOT / "tmp" / "stage-perk-card-rift.png")
        close_card(pb)
        open_status(pb)
        row17 = bg_row(pb, 17, 1, 17)
        assert row17 == font_tiles("CROWNED 123456789"), row17
        pb.screen.image.save(ROOT / "tmp" / "stage-perk-pack-crowned.png")
        print("[stage-perks] stage 9 relic wakes CROWNED; Status reads CROWNED 123456789")
    finally:
        pb.stop(save=False)


def stage4_to_8_relics():
    for stage in range(3, 8):
        pb, relic = enter_cache(stage)
        try:
            assert pb.memory[relic + 18] == TOPIC + stage, (
                f"stage {stage + 1} cache pays {pb.memory[relic + 18]}")
            assert pb.memory[relic + 12] == PERK_SPRITES[stage]
        finally:
            pb.stop(save=False)
    print("[stage-perks] stage 4-8 caches pay Still Heart, Mire Gland, Gloam "
          "Thread, Sun Censer and Red Tithe")


def stat_relic_where_no_new_relic():
    # A relic already owned (the post-win descent revisits stages 1-9)
    # never pays twice: that cache keeps the class stat relic.
    pb, relic = enter_cache(0, perks=0b001)
    try:
        item = pb.memory[relic + 18]
        assert item in STAT_ITEMS, f"owned Prism Shard cache pays {item}"
        print(f"[stage-perks] owned Prism Shard: stage 1 cache pays stat item {item}")
    finally:
        pb.stop(save=False)


def seeker_compass():
    pb = PyBoy(str(ROM), window="null", cgb=True)
    try:
        settle(pb, 240)
        pb.button("start")
        settle(pb, 30)
        pb.button("a")
        settle(pb, 90)
        assert pb.memory[SCREEN] == SCREEN_ROOM
        seed = sum(pb.memory[RS + 2 + i] << (i * 8) for i in range(4))
        size = dungeon_size(0)
        cache = dungeon_cache_cell(size, seed, 0)
        entry = pb.memory[RS + 1]
        lookout = next(c for c in (dungeon_maze_neighbor(cache, size, d, seed, 0)
                                   for d in range(4)) if c is not None)
        for bits, want in ((0b011, BGT_VOID), (0b111, BGT_MAP_BIG_CACHE)):
            pb.memory[PERKS] = bits
            pb.memory[RS + 1] = STAGE_START[0] + lookout
            open_compass(pb)
            node = map_node(pb, cache)
            pb.memory[RS + 1] = entry
            close_compass(pb)
            assert node == want, f"perks {bits:#05b}: cache node {node}, want {want}"
        print(f"[stage-perks] Seeker tier charts the unvisited cache cell {cache}")
    finally:
        pb.stop(save=False)


def pre_relic_suspend():
    run = bytearray(95)
    run[6] = 0xFF
    player = bytearray(49)
    player[:9] = bytes((0, 8, 8, 6, 6, 4, 2, 5, 2))
    player[24:40] = bytes((0xFF,)) * 16
    payload = run + player
    record = b"QS" + bytes((1, len(run), len(player))) + payload
    record += bytes((sum(payload) & 255,))
    battery = io.BytesIO(record + bytes(SRAM_SIZE - len(record)))
    pb = PyBoy(str(ROM), window="null", cgb=True, ram_file=battery)
    try:
        pb.tick(240)
        # Poison the relic bytes: only the load's zero-fill can clear them.
        pb.memory[PERKS] = pb.memory[PERKS + 1] = 0xFF
        pb.button("a")
        for _ in range(360):
            pb.tick()
            if pb.memory[SCREEN] == SCREEN_ROOM:
                break
        assert pb.memory[SCREEN] == SCREEN_ROOM, "95-byte suspend did not resume"
        assert pb.memory[PERKS] == 0 and pb.memory[PERKS + 1] == 0
        print("[stage-perks] 95-byte suspend resumes with no relics")
    finally:
        pb.stop(save=False)


def main():
    seeker_compass()
    pre_relic_suspend()
    stage1_relic_and_perks()
    stage3_seeker_and_pack()
    stage4_to_8_relics()
    stage6_attuned_and_pack()
    stage9_crowned_and_pack()
    stat_relic_where_no_new_relic()
    print("[stage-perks] PASS stage 1-9 relics, room clear, dash, Seeker, "
          "Attuned, Crowned, Pack, stat relic for an owned relic, "
          "95-byte suspend")


if __name__ == "__main__":
    main()
