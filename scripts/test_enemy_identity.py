#!/usr/bin/env python3
"""Regression: specialist IDs map to four unique OBJ tiles loaded by the ROM."""
import re
from pathlib import Path

from pyboy import PyBoy
from loop_sync import LoopSync
from make_stage_states import cross_graph_edge, normalize_compact_source
from quintra_topology import (
    STAGE_BOSS_ROOM, STAGE_START, dungeon_predecessor, dungeon_size,
)

ROOT = Path(__file__).resolve().parent.parent
ROM = ROOT / "rom/working/quintra.gbc"
NOI = ROM.with_suffix(".noi").read_text()
ENEMY_HEADER = (ROOT / "src/generated/enemies.h").read_text()
ENEMY_SOURCE = (ROOT / "src/generated/enemies.c").read_text()
SPAWN_SOURCE = (ROOT / "src/game/enemy_spawn.c").read_text()
SPRITE_SOURCE = (ROOT / "src/render/sprites_gen.c").read_text()

IDENTITIES = {
    0: (20, 3), 1: (24, 6), 2: (21, 5), 3: (22, 0), 4: (56, 7),
    5: (34, 0), 6: (60, 4), 7: (37, 0), 8: (64, 7), 9: (39, 7),
    10: (68, 3), 11: (72, 5), 12: (73, 0), 13: (74, 4),
    14: (64, 4), 15: (76, 7), 16: (77, 5), 17: (78, 7),
    18: (80, 5), 19: (124, 6), 20: (125, 4), 21: (81, 6),
    22: (69, 6), 23: (79, 6),
    27: (79, 7),
    29: (79, 7),
    31: (79, 6),
    33: (242, 6),
    34: (250, 0),
    35: (220, 6),   # 16x16 specialists share stage-exclusive windows (#502)
    36: (208, 3),
    37: (212, 0),
    38: (208, 7),
    39: (212, 5),
    40: (219, 7),
    41: (220, 4),
    42: (219, 4),
    43: (219, 6),
    # Lane-13 odd bodies share bank-1 slot A, stage-multiplexed (odd_art.c).
    45: (112, 4),
    46: (112, 3),
    47: (112, 6),
}

SPECIALISTS = {
    11: (72, 37, "FOLD_STAR", "SPR_ENEMY_FOLD_STAR", "fold-star"),
    12: (73, 21, "FLUTTERBAT", "SPR_ENEMY_FLUTTERBAT", "flutterbat"),
    13: (74, 34, "GLOAM_LEECH", "SPR_ENEMY_GLOAM_LEECH", "gloam-leech"),
    14: (64, 75, "CINDER_MAW", "SPR_MEDIUM_CINDER_MAW", "cinder-maw"),
    15: (76, 20, "RIFT_OOZE", "SPR_ENEMY_RIFT_OOZE", "rift-ooze"),
    16: (77, 21, "MIRROR_MOTH", "SPR_ENEMY_MIRROR_MOTH", "mirror-moth"),
    17: (78, 20, "MIRE_SPORE", "SPR_ENEMY_MIRE_SPORE", "mire-spore"),
    18: (80, 68, "ECHO_GUARD", "SPR_ENEMY_ECHO_GUARD", "echo-guard"),
    19: (124, 75, "RUNE_LANTERN", "SPR_ENEMY_RUNE_LANTERN", "rune-lantern"),
    20: (125, 124, "DREAD_BELL", "SPR_ENEMY_DREAD_BELL", "dread-bell"),
    21: (81, 35, "RIFT_WARDEN", "SPR_ENEMY_RIFT_WARDEN", "rift-warden"),
    22: (69, 20, "PRISM_SKITTER", "SPR_ENEMY_PRISM_SKITTER", "prism-skitter"),
    23: (79, 71, "DUSK_MIDGE", "SPR_ENEMY_DUSK_MIDGE", "dusk-midge"),
}


def put_fix8(pb, address, pixels):
    raw = pixels << 8
    for i in range(4):
        pb.memory[address + i] = (raw >> (i * 8)) & 0xFF


def put16(pb, address, value):
    pb.memory[address] = value & 0xFF
    pb.memory[address + 1] = (value >> 8) & 0xFF


def addr(name):
    match = re.search(rf"DEF {name} 0x([0-9A-Fa-f]+)", NOI)
    if not match:
        raise RuntimeError(f"missing symbol {name}")
    return int(match.group(1), 16)


def clear_entities(pb, entities):
    """Reset direct-injection fixtures through the status-era actor ABI."""
    for i in range(32 * 28):
        pb.memory[entities + i] = 0
    for symbol in ("_enemy_status_kind", "_enemy_status_ticks",
                   "_enemy_status_aux"):
        base = addr(symbol)
        for i in range(32):
            pb.memory[base + i] = 0
    pb.memory[addr("_status_confused_projectiles")] = 0


def generated_sprite(name):
    match = re.search(rf"const u8 {name}\[16\] = \{{([^}}]+)\}};", SPRITE_SOURCE)
    if not match:
        raise RuntimeError(f"missing generated sprite {name}")
    return bytes(int(token.strip(), 0) for token in match.group(1).split(",") if token.strip())


def wait_for_obj_tile(pb, slot, expected, frames=32):
    """Sample OBJ VRAM slot until it matches the authored base tile.

    enemy_anim_tick streams a two-frame walk into several specialist slots
    (beat = entity_anim_counter >> 4). A longer room-entry path can land
    the first settled sample on the off-beat, so wait one walk cycle.
    """
    tiles = max(1, len(expected) // 16)
    actual = None
    for _ in range(frames):
        actual = bytes(pb.memory[0x8000 + slot * 16:0x8000 + (slot + tiles) * 16])
        if actual == expected:
            return actual
        pb.tick()
    return actual


def main():
    assert "e->sprite_tile = def->sprite_set;" in SPAWN_SOURCE
    assert "e->palette     = def->palette;" in SPAWN_SOURCE
    assert "sprite_for_enemy" not in SPAWN_SOURCE
    assert "palette_for_enemy" not in SPAWN_SOURCE
    room_source = (ROOT / "src/game/room.c").read_text()
    # The per-room specialist OBJ loaders live in room_music.c's
    # room_load_dynamic_fx_identity, which every room.c entry path calls.
    assert "room_load_dynamic_fx_identity();" in room_source
    room_source += (ROOT / "src/game/room_music.c").read_text()
    assert "tiles_load_dread_bell_sprite" in room_source
    assert "tiles_load_dusk_midge_sprite" in room_source
    assert "tiles_load_sunwheel_sprite" in room_source
    assert "tiles_load_void_halo_sprite" in room_source
    assert "!RUN_ROOM_IS_TOWN(run_state.room_counter)" in room_source
    assert "room_state_has_shop_wares" in room_source
    # Generated content is the sole runtime identity source. Pin every roster
    # entry's hardware OBJ slot/palette so no hand-written C switch can drift.
    for enemy_id, (slot, palette) in IDENTITIES.items():
        enemy_symbol = next(v[2] for k, v in SPECIALISTS.items() if k == enemy_id) \
            if enemy_id in SPECIALISTS else None
        if enemy_symbol:
            id_pattern = rf"#define\s+ENEMY_{enemy_symbol}\s+{enemy_id}\b"
            assert re.search(id_pattern, ENEMY_HEADER), f"enemy {enemy_id} generated ID drifted"
        record = rf'\{{ \.id={enemy_id}, \.name="[^"]+", \.sprite_set={slot}, \.palette={palette},'
        assert re.search(record, ENEMY_SOURCE), f"enemy {enemy_id} generated identity drifted"

    for enemy_id, (_, _, enemy_symbol, _, name) in SPECIALISTS.items():
        id_pattern = rf"#define\s+ENEMY_{enemy_symbol}\s+{enemy_id}\b"
        assert re.search(id_pattern, ENEMY_HEADER), f"{name} generated ID drifted"

    # Boot the real cartridge so room_enter loads OBJ VRAM through the same
    # loader used by gameplay, then compare the compiled 2bpp tiles.
    pb = PyBoy(str(ROM), window="null", cgb=True)
    for _ in range(240):
        pb.tick()
    assert pb.memory[addr("_music_track_id")] == 18, "ROM did not boot to title"
    pb.button("start")
    for _ in range(30):
        pb.tick()
    pb.button("a")
    for _ in range(240):
        pb.tick()
    tiles = {}
    for enemy_id, (slot, legacy_slot, _, _, name) in SPECIALISTS.items():
        # Ember phase-loads the four-tile Cinder Maw over Warlock's mutually
        # exclusive block. test_medium_cinder.py exercises that real room;
        # the opening stage correctly still owns Warlock art here.
        if enemy_id == 14:
            continue
        tile = bytes(pb.memory[0x8000 + slot * 16 + i] for i in range(16))
        legacy = bytes(pb.memory[0x8000 + legacy_slot * 16 + i] for i in range(16))
        assert any(tile), f"{name} OBJ tile is blank in runtime VRAM"
        assert tile != legacy, f"{name} still aliases its legacy silhouette"
        tiles[enemy_id] = tile
    assert len(set(tiles.values())) == len(tiles), "specialist OBJ silhouettes are not unique"

    # Slot 125 is deliberately multiplexed.  In combat it holds Dread Bell
    # art, but the real room transition into a merchant room must restore the
    # proximity-callout sprite. This catches a loader-order regression that a
    # static source guard cannot see.
    dread_tile = bytes(pb.memory[0x8000 + 125 * 16:0x8000 + 126 * 16])
    assert dread_tile == tiles[20], "combat room did not install Dread Bell art"

    # Vine Coil shares the phase-safe slot 79 with later specialists.  The
    # game-select harness above is deliberately a real boot, while the
    # complete specialist/town path below remains live-ROM coverage.  Do not
    # mutate run_state halfway through a running room to fabricate a stage
    # transition: that can bypass the banked handoff being tested.  Instead
    # pin the authored routing and generated tile declaration directly.
    # room_load_dynamic_fx_identity routes per-stage art through a
    # switch on the destination stage; Vine Coil is Verdant's (stage 1) only.
    assert "case 1: tiles_load_vine_coil_sprite(); break;" in room_source
    assert room_source.count("tiles_load_vine_coil_sprite();") == 1
    assert "sprite_enemy_vine_coil" in SPRITE_SOURCE

    # The opening shop remains two cells before its boss, after the Waystone,
    # both Wardens, and the expanded maze route. Its predecessor is a seeded
    # maze neighbour, not counter - 1, so cross that real graph edge.
    run_state = addr("_run_state")
    shop_room = STAGE_BOSS_ROOM[0] - 2
    seed = int.from_bytes(bytes(pb.memory[run_state + 2:run_state + 6]), "little")
    size = dungeon_size(0)
    source, direction = dungeon_predecessor(shop_room - STAGE_START[0],
                                            size, seed, 0)
    clear_entities(pb, addr("_entities"))
    pb.memory[run_state + 1] = STAGE_START[0] + source
    pb.memory[addr("_room_puzzle_locked")] = 0
    pb.memory[addr("_room_combat_sealed")] = 0
    normalize_compact_source(pb, {name: addr(name) for name in (
        "_procgen_current_room_is_large", "_room_world_width",
        "_room_world_height", "_room_camera_x", "_room_camera_y")})
    direction_name = ("up", "right", "down", "left")[direction]
    cross_graph_edge(pb, addr("_player"), addr("_room_tilemap"), direction_name)
    for _ in range(120):
        pb.tick()
        if pb.memory[run_state + 1] == shop_room:
            break
    pb.button_release(direction_name)
    assert pb.memory[addr("_run_state") + 1] == shop_room, (
        "could not enter merchant room: "
        f"room={pb.memory[addr('_run_state') + 1]} "
        f"player={pb.memory[addr('_player') + 9]},{pb.memory[addr('_player') + 11]}"
    )
    entities = addr("_entities")
    merchant_count = 0
    for _ in range(60):
        pb.tick()
        merchant_count = sum(
            pb.memory[entities + i * 28] == 3
            and pb.memory[entities + i * 28 + 1] & 1
            and pb.memory[entities + i * 28 + 17] == 8
            for i in range(32)
        )
        if merchant_count == 1:
            break
    assert merchant_count == 1, (
        f"room {shop_room} did not generate its merchant: {merchant_count}"
    )
    callout = generated_sprite("sprite_fx_merchant_callout")
    actual_callout = bytes(pb.memory[0x8000 + 125 * 16:0x8000 + 126 * 16])
    assert actual_callout == callout, (
        "merchant room retained Dread Bell art in callout slot: "
        f"got={actual_callout.hex()} expected={callout.hex()} "
        f"room={pb.memory[addr('_run_state') + 1]} "
        f"world={pb.memory[addr('_run_state') + 17]}"
    )

    # Put a live leech across a long pillar wall from the player. Its edge
    # slide must route around cover through the real enemy update loop;
    # otherwise direct homing keeps a sealed room alive indefinitely.
    entities = addr("_entities")
    player = addr("_player")
    tilemap = addr("_room_tilemap")
    clear_entities(pb, entities)
    for i in range(20 * 17):
        pb.memory[tilemap + i] = 1
    wall_x = 12
    for wall_y in range(3, 15):
        pb.memory[tilemap + wall_y * 20 + wall_x] = 2
    put16(pb, player + 9, 8 * 8)
    put16(pb, player + 11, 12 * 8)
    leech = entities
    pb.memory[leech] = 2
    pb.memory[leech + 1] = 7
    put_fix8(pb, leech + 2, 15 * 8)
    put_fix8(pb, leech + 6, 12 * 8)
    pb.memory[leech + 14] = 4
    pb.memory[leech + 17] = 13
    pb.memory[leech + 25] = 0x66
    frame_counter = addr("_loop_frame_counter")
    before_frames = pb.memory[frame_counter] | (pb.memory[frame_counter + 1] << 8)
    for _ in range(900):
        pb.tick()
    after_frames = pb.memory[frame_counter] | (pb.memory[frame_counter + 1] << 8)
    escaped_x, escaped_y = pb.memory[leech + 3], pb.memory[leech + 7]
    assert escaped_x < wall_x * 8, (
        f"Gloom Leech never routed around cover: {escaped_x},{escaped_y}; "
        f"stuck={pb.memory[leech + 21]} state_timer={pb.memory[leech + 16]} "
        f"flags={pb.memory[leech + 1]} screen={pb.memory[addr('_loop_current_screen')]} "
        f"hp={pb.memory[player + 2]} room={pb.memory[addr('_run_state') + 1]} "
        f"hitstop={pb.memory[addr('_g_hitstop')]} pause={pb.memory[tilemap + 340]}"
        f" loop_frames={before_frames}->{after_frames}"
    )

    # A Flutterbat can fit into a diagonal notch that the champion's wider
    # feet-box cannot enter. Recreate that exact corner: NE is blocked by the
    # tile above, while east is open. Its cardinal fallback must escape rather
    # than repeatedly settling there and softlocking a sealed melee room.
    clear_entities(pb, entities)
    for i in range(20 * 17):
        pb.memory[tilemap + i] = 1
    pb.memory[tilemap + 9 * 20 + 10] = 2
    bat = entities
    pb.memory[bat] = 2
    pb.memory[bat + 1] = 7
    put_fix8(pb, bat + 2, 80)
    put_fix8(pb, bat + 6, 79)
    pb.memory[bat + 14] = 2
    pb.memory[bat + 15] = 1       # flutter phase
    pb.memory[bat + 16] = 1       # move on the next update
    pb.memory[bat + 17] = 12
    pb.memory[bat + 19] = 1       # NE diagonal seed
    pb.memory[bat + 25] = 0x66
    pb.memory[player + 2] = 20
    pb.memory[addr("_g_hitstop")] = 0
    for _ in range(20):
        pb.tick()
        if pb.memory[bat + 3] != 80 or pb.memory[bat + 7] != 79:
            break
    assert pb.memory[bat + 3] > 80 and pb.memory[bat + 7] == 79, (
        f"Flutterbat did not cardinal-fallback out of notch: "
        f"{pb.memory[bat + 3]},{pb.memory[bat + 7]}"
    )

    # A persistent Skeleton chaser must not enter a one-tile lane that the
    # hero's 12px feet box cannot occupy.  Before the Skeleton-specific
    # clearance, it could pursue through this lane and strand a melee run in
    # a sealed room.  The same direct chase also exercises both perpendicular
    # fallback attempts rather than only a static collision predicate.
    clear_entities(pb, entities)
    for i in range(20 * 17):
        pb.memory[tilemap + i] = 1
    for tx in range(1, 19):
        pb.memory[tilemap + 7 * 20 + tx] = 2
        pb.memory[tilemap + 9 * 20 + tx] = 2
    put16(pb, player + 9, 120)
    put16(pb, player + 11, 64)
    skeleton = entities
    pb.memory[skeleton] = 2
    pb.memory[skeleton + 1] = 7
    put_fix8(pb, skeleton + 2, 64)
    put_fix8(pb, skeleton + 6, 64)
    pb.memory[skeleton + 14] = 10
    pb.memory[skeleton + 16] = 2  # Skeleton (speed 64) steps next tick
    pb.memory[skeleton + 17] = 3
    pb.memory[skeleton + 25] = 0x66
    pb.memory[addr("_g_hitstop")] = 0
    for _ in range(20):
        pb.tick()
    assert (pb.memory[skeleton + 3], pb.memory[skeleton + 7]) == (64, 64), (
        "Skeleton entered a champion-inaccessible one-tile lane: "
        f"{pb.memory[skeleton + 3]},{pb.memory[skeleton + 7]}"
    )

    # Blue Crawlers are small Walker enemies, but their older 6px movement
    # envelope could randomly wander into this same one-tile lane. Unlike a
    # transient projectile, a live crawler can then become the final target
    # of a sealed encounter while a 12px champion has no melee route to it.
    # Start a real eastward walker update at the lane mouth: its feet-box must
    # reject that move before the walker can get stranded.
    clear_entities(pb, entities)
    for i in range(20 * 17):
        pb.memory[tilemap + i] = 1
    for tx in range(1, 19):
        pb.memory[tilemap + 7 * 20 + tx] = 2
        pb.memory[tilemap + 9 * 20 + tx] = 2
    crawler = entities
    pb.memory[crawler] = 2
    pb.memory[crawler + 1] = 7
    put_fix8(pb, crawler + 2, 64)
    put_fix8(pb, crawler + 6, 64)
    pb.memory[crawler + 14] = 2
    pb.memory[crawler + 15] = 2  # east; Walker moves when its timer hits zero
    pb.memory[crawler + 16] = 1
    pb.memory[crawler + 17] = 0  # Blue Crawler
    pb.memory[crawler + 25] = 0x66
    pb.memory[addr("_g_hitstop")] = 0
    pb.tick()
    assert (pb.memory[crawler + 3], pb.memory[crawler + 7]) == (64, 64), (
        "Blue Crawler entered a champion-inaccessible one-tile lane: "
        f"{pb.memory[crawler + 3]},{pb.memory[crawler + 7]}"
    )

    # Gloom Leeches are also persistent chasers, but their old 8px movement
    # envelope could cross this exact one-tile lane and latch from a pocket
    # a champion cannot physically enter. Their Metroid-like drain remains
    # dangerous in open rooms; this only preserves a fair player-sized route.
    clear_entities(pb, entities)
    for i in range(20 * 17):
        pb.memory[tilemap + i] = 1
    for tx in range(1, 19):
        pb.memory[tilemap + 7 * 20 + tx] = 2
        pb.memory[tilemap + 9 * 20 + tx] = 2
    put16(pb, player + 9, 120)
    put16(pb, player + 11, 64)
    leech = entities
    pb.memory[leech] = 2
    pb.memory[leech + 1] = 7
    put_fix8(pb, leech + 2, 64)
    put_fix8(pb, leech + 6, 64)
    pb.memory[leech + 14] = 10
    pb.memory[leech + 16] = 2  # Gloom Leech (speed 72) steps next tick
    pb.memory[leech + 17] = 13
    pb.memory[leech + 25] = 0x66
    pb.memory[addr("_g_hitstop")] = 0
    for _ in range(20):
        pb.tick()
    assert (pb.memory[leech + 3], pb.memory[leech + 7]) == (64, 64), (
        "Gloom Leech entered a champion-inaccessible one-tile lane: "
        f"{pb.memory[leech + 3]},{pb.memory[leech + 7]}"
    )

    # Mirror Moth runs through its typed AI_MIRROR dispatch in bank 3. Real
    # controller movement to the right must make it step left, and its authored
    # fire clock must produce a hostile reflected bolt without direct writes.
    clear_entities(pb, entities)
    for i in range(20 * 17):
        pb.memory[tilemap + i] = 1
    put16(pb, player + 9, 64)
    put16(pb, player + 11, 72)
    pb.memory[player + 2] = 20
    moth = entities
    pb.memory[moth] = 2
    pb.memory[moth + 1] = 7
    put_fix8(pb, moth + 2, 112)
    put_fix8(pb, moth + 6, 72)
    pb.memory[moth + 14] = 4
    pb.memory[moth + 17] = 16
    pb.memory[moth + 18] = 116      # four ticks from reflected fire
    pb.memory[moth + 25] = 0x66
    pb.memory[addr("_g_hitstop")] = 0
    pb.tick()                        # initialize last-player sample
    player_x0, moth_x0 = pb.memory[player + 9], pb.memory[moth + 3]
    pb.button_press("right")
    for _ in range(18):
        pb.tick()
    pb.button_release("right")
    assert pb.memory[player + 9] > player_x0, "controller did not move hero right"
    assert pb.memory[moth + 3] < moth_x0, (
        f"Mirror Moth did not reverse hero movement: {moth_x0}->{pb.memory[moth + 3]}"
    )
    reflected = []
    for i in range(1, 32):
        ep = entities + i * 28
        if pb.memory[ep] == 1 and pb.memory[ep + 1] & 1:
            reflected.append((pb.memory[ep + 5], pb.memory[ep + 9]))
    assert reflected, "Mirror Moth did not fire its reflected hostile bolt"

    # A Mire Spore must remain inert at range, arm only inside its authored
    # 40px Manhattan radius, honor the 36-frame tell, then produce all eight
    # hostile lanes through the actual banked dispatch.
    clear_entities(pb, entities)
    for i in range(20 * 17):
        pb.memory[tilemap + i] = 1
    put16(pb, player + 9, 32)
    put16(pb, player + 11, 32)
    pb.memory[player + 2] = 20
    spore = entities
    pb.memory[spore] = 2
    pb.memory[spore + 1] = 7
    put_fix8(pb, spore + 2, 112)
    put_fix8(pb, spore + 6, 80)
    pb.memory[spore + 14] = 5
    pb.memory[spore + 17] = 17
    pb.memory[spore + 25] = 0x66
    for _ in range(20):
        pb.tick()
    assert pb.memory[spore + 15] == 0, "Mire Spore armed outside trigger radius"
    put16(pb, player + 9, 88)
    put16(pb, player + 11, 80)
    # A preceding live fixture may leave at most a couple of ordinary
    # hit-stop frames. Give the banked enemy dispatch a bounded four-frame
    # window rather than turning its exact presentation phase into the
    # gameplay contract; the 36-frame tell must still be essentially intact.
    for _ in range(4):
        pb.tick()
    assert pb.memory[spore + 15] == 1, "Mire Spore did not arm near hero"
    assert pb.memory[spore + 18] >= 32, "Mire Spore skipped its readable fuse"
    for _ in range(40):
        pb.tick()
    spores = []
    for i in range(1, 32):
        ep = entities + i * 28
        if pb.memory[ep] == 1 and pb.memory[ep + 1] & 1:
            spores.append((pb.memory[ep + 5], pb.memory[ep + 9]))
    assert len(spores) == 8, f"Mire Spore radial burst drifted: {spores}"
    assert pb.memory[spore + 15] == 2, "Mire Spore did not enter punish recovery"

    # Echo Guard must consume the first real player attack without losing HP,
    # rush toward the attacker, then accept damage while its shield is down.
    clear_entities(pb, entities)
    for i in range(20 * 17):
        pb.memory[tilemap + i] = 1
    put16(pb, player + 9, 120)
    put16(pb, player + 11, 72)
    pb.memory[player + 2] = 20
    pb.memory[player + 8] = 0       # no crit chance
    guard = entities
    shot = entities + 28
    pb.memory[guard] = 2
    pb.memory[guard + 1] = 7
    put_fix8(pb, guard + 2, 80)
    put_fix8(pb, guard + 6, 72)
    pb.memory[guard + 12] = 80
    pb.memory[guard + 13] = 5
    pb.memory[guard + 14] = 7
    pb.memory[guard + 17] = 18
    pb.memory[guard + 25] = 0x66
    pb.memory[shot] = 1
    pb.memory[shot + 1] = 0x13
    put_fix8(pb, shot + 2, 80)
    put_fix8(pb, shot + 6, 72)
    pb.memory[shot + 14] = 2
    pb.memory[shot + 16] = 30
    pb.memory[shot + 17] = 0
    pb.memory[shot + 25] = 0x77
    pb.memory[shot + 27] = 1
    pb.memory[addr("_g_hitstop")] = 0
    for _ in range(6):
        pb.tick()
        if not (pb.memory[shot + 1] & 1):
            break
    assert pb.memory[guard + 14] == 7, "Echo Guard's ready shield leaked damage"
    assert pb.memory[guard + 15] == 1 and pb.memory[guard + 23] > 90, (
        "Echo Guard did not enter its counter cooldown: "
        f"state={pb.memory[guard + 15]} cooldown={pb.memory[guard + 23]} "
        f"shot_flags={pb.memory[shot + 1]}"
    )
    assert not (pb.memory[shot + 1] & 1), "Echo Guard did not spend the parried shot"
    guard_x0 = pb.memory[guard + 3]
    for _ in range(10):
        pb.tick()
    assert pb.memory[guard + 3] > guard_x0, "Echo Guard did not rush the attacker"
    put_fix8(pb, shot + 2, pb.memory[guard + 3])
    put_fix8(pb, shot + 6, pb.memory[guard + 7])
    pb.memory[shot] = 1
    pb.memory[shot + 1] = 0x13
    pb.memory[shot + 14] = 2
    pb.memory[shot + 16] = 30
    pb.memory[shot + 17] = 0
    pb.memory[shot + 25] = 0x77
    pb.memory[shot + 27] = 1
    for _ in range(6):
        pb.tick()
        if pb.memory[guard + 14] < 7:
            break
    assert pb.memory[guard + 14] < 7, "Echo Guard stayed invulnerable after its parry"

    # Facet Ram uses a strict Darknut-style read: its bright rear facet is the
    # only vulnerable side. Exercise impact side *and* travel direction through
    # the real resolver so a fast shot cannot cross the centre and fake a rear
    # contact after entering through armor.
    clear_entities(pb, entities)
    for i in range(20 * 17):
        pb.memory[tilemap + i] = 1
    pb.memory[player + 8] = 0       # deterministic: no critical hit
    ram = entities
    shot = entities + 28
    pb.memory[ram] = 2
    pb.memory[ram + 1] = 7
    put_fix8(pb, ram + 2, 80)
    put_fix8(pb, ram + 6, 72)
    pb.memory[ram + 12] = 242
    pb.memory[ram + 13] = 6
    pb.memory[ram + 14] = 18
    pb.memory[ram + 15] = 2         # faces east; rear is west
    pb.memory[ram + 16] = 48
    pb.memory[ram + 17] = 33
    pb.memory[ram + 25] = 0xBD
    pb.memory[ram + 26] = 2
    pb.memory[shot] = 1
    pb.memory[shot + 1] = 0x13
    put_fix8(pb, shot + 2, 90)       # overlapping east/front face
    put_fix8(pb, shot + 6, 76)
    pb.memory[shot + 10] = 0xFE      # travels west, from front toward rear
    pb.memory[shot + 11] = 0
    pb.memory[shot + 14] = 1
    pb.memory[shot + 16] = 30
    pb.memory[shot + 25] = 0x66
    pb.memory[shot + 26] = 3
    pb.memory[shot + 27] = 1
    pb.memory[addr("_g_hitstop")] = 0
    for _ in range(6):
        pb.tick()
        if not (pb.memory[shot + 1] & 1):
            break
    assert pb.memory[ram + 14] == 18, "Facet Ram's armored face leaked damage"
    assert not (pb.memory[shot + 1] & 1), "Facet Ram did not reject the frontal shot"

    # Re-arm the same slot from the western/rear side. This one must pass the
    # specialist gate and reduce HP through ordinary damage/poise handling.
    pb.memory[shot] = 1
    pb.memory[shot + 1] = 0x13
    put_fix8(pb, shot + 2, 76)
    put_fix8(pb, shot + 6, pb.memory[ram + 7] + 4)
    pb.memory[shot + 10] = 2         # travels east, from rear toward front
    pb.memory[shot + 11] = 0
    pb.memory[shot + 14] = 1
    pb.memory[shot + 16] = 30
    pb.memory[shot + 25] = 0x66
    pb.memory[shot + 26] = 3
    pb.memory[shot + 27] = 1
    for _ in range(6):
        pb.tick()
        if not (pb.memory[shot + 1] & 1):
            break
    assert pb.memory[ram + 14] < 18, "Facet Ram's rear facet rejected damage"

    # A perpendicular north-to-south strike may overlap the western half of
    # the long body, but it still came from the side and must spark on armor.
    side_hp = pb.memory[ram + 14]
    pb.memory[shot] = 1
    pb.memory[shot + 1] = 0x13
    put_fix8(pb, shot + 2, 78)
    put_fix8(pb, shot + 6, 68)
    pb.memory[shot + 10] = 0
    pb.memory[shot + 11] = 2
    pb.memory[shot + 14] = 1
    pb.memory[shot + 16] = 30
    pb.memory[shot + 25] = 0x66
    pb.memory[shot + 26] = 3
    pb.memory[shot + 27] = 1
    for _ in range(6):
        pb.tick()
        if not (pb.memory[shot + 1] & 1):
            break
    assert pb.memory[ram + 14] == side_hp, (
        "Facet Ram accepted a perpendicular side hit")

    # Turn north and repeat the two meaningful faces. This catches accidental
    # hard-coding of the horizontal sprite instead of live cardinal facing.
    pb.memory[ram + 14] = 18
    pb.memory[ram + 15] = 0          # faces north; rear is south
    pb.memory[ram + 16] = 48
    pb.memory[shot] = 1
    pb.memory[shot + 1] = 0x13
    put_fix8(pb, shot + 2, 82)
    put_fix8(pb, shot + 6, 68)
    pb.memory[shot + 10] = 0
    pb.memory[shot + 11] = 2         # north/front toward south
    pb.memory[shot + 14] = 1
    pb.memory[shot + 16] = 30
    pb.memory[shot + 25] = 0x66
    pb.memory[shot + 26] = 3
    pb.memory[shot + 27] = 1
    for _ in range(6):
        pb.tick()
        if not (pb.memory[shot + 1] & 1):
            break
    assert pb.memory[ram + 14] == 18, (
        "Facet Ram's north-facing armor leaked damage")
    pb.memory[shot] = 1
    pb.memory[shot + 1] = 0x13
    put_fix8(pb, shot + 2, 82)
    put_fix8(pb, shot + 6, 82)
    pb.memory[shot + 10] = 0
    pb.memory[shot + 11] = 0xFE      # south/rear toward north
    pb.memory[shot + 14] = 1
    pb.memory[shot + 16] = 30
    pb.memory[shot + 25] = 0x66
    pb.memory[shot + 26] = 3
    pb.memory[shot + 27] = 1
    for _ in range(6):
        pb.tick()
        if pb.memory[ram + 14] < 18:
            break
    assert pb.memory[ram + 14] < 18, (
        "Facet Ram's north-facing rear rejected damage")

    # The Dread Reaper's signature is intentionally terrifying but fair: a
    # mortal scythe consumes itself, and on Normal one hit takes at most half
    # the max HP (#1144), so a full 12 half-hearts falls to 6. (Below that it
    # still leaves one heart; test_reaper_scythe_lethal covers the ladder.)
    clear_entities(pb, entities)
    for i in range(20 * 17):
        pb.memory[tilemap + i] = 1
    put16(pb, player + 9, 80)
    put16(pb, player + 11, 72)
    pb.memory[player + 1] = 12
    pb.memory[player + 2] = 12
    pb.memory[player + 15] = 0
    scythe = entities
    pb.memory[scythe] = 1
    pb.memory[scythe + 1] = 3
    put_fix8(pb, scythe + 2, 84)
    put_fix8(pb, scythe + 6, 80)
    pb.memory[scythe + 12] = 250
    pb.memory[scythe + 14] = 1
    pb.memory[scythe + 16] = 30
    pb.memory[scythe + 23] = 0xE1
    pb.memory[scythe + 25] = 0x88
    pb.memory[scythe + 26] = 6
    pb.memory[scythe + 27] = 1
    pb.memory[addr("_g_hitstop")] = 0
    for _ in range(4):
        pb.tick()
        if pb.memory[player + 2] == 6:
            break
    assert pb.memory[player + 2] == 6, (
        f"Dread Reaper mortal scythe left {pb.memory[player + 2]} half-hearts; "
        f"shot type/flags={pb.memory[scythe]}/{pb.memory[scythe + 1]} "
        f"xy={pb.memory[scythe + 3]},{pb.memory[scythe + 7]} "
        f"player={pb.memory[player + 9]},{pb.memory[player + 11]} "
        f"iframes={pb.memory[player + 15]} shield={pb.memory[player + 20]} "
        f"screen={pb.memory[addr('_loop_current_screen')]}"
    )
    assert not (pb.memory[scythe + 1] & 1), "mortal scythe survived player contact"

    # Kill a Rift Ooze through the real projectile/combat loop. The corpse
    # must become two fragile crawler fragments, not merely claim to split in
    # authored data or a unit-test-only helper.
    clear_entities(pb, entities)
    for i in range(20 * 17):
        pb.memory[tilemap + i] = 1
    ooze = entities
    shot = entities + 28
    # Saturate all other slots with harmless long-lived FX. Both fragments
    # must still appear, proving the lethal shot is released early enough.
    for i in range(2, 32):
        filler = entities + i * 28
        pb.memory[filler] = 4
        pb.memory[filler + 1] = 7
        pb.memory[filler + 16] = 100
    pb.memory[ooze] = 2
    pb.memory[ooze + 1] = 7
    put_fix8(pb, ooze + 2, 80)
    put_fix8(pb, ooze + 6, 72)
    pb.memory[ooze + 14] = 1
    pb.memory[ooze + 16] = 30
    pb.memory[ooze + 17] = 15
    pb.memory[ooze + 25] = 0x66
    pb.memory[ooze + 27] = 1
    pb.memory[shot] = 1
    pb.memory[shot + 1] = 0x13
    put_fix8(pb, shot + 2, 80)
    put_fix8(pb, shot + 6, 72)
    pb.memory[shot + 14] = 1
    pb.memory[shot + 16] = 10
    pb.memory[shot + 25] = 0x77
    pb.memory[shot + 27] = 1
    pb.memory[addr("_g_hitstop")] = 0
    for _ in range(4):
        pb.tick()
    fragments = []
    for i in range(32):
        e = entities + i * 28
        if pb.memory[e] == 2 and pb.memory[e + 1] & 1:
            fragments.append((pb.memory[e + 17], pb.memory[e + 14]))
    assert fragments.count((0, 2)) == 2, f"Rift Ooze split drifted: {fragments}"
    assert all(enemy_id != 15 for enemy_id, _ in fragments), (
        f"dead Rift Ooze remained active: {fragments}"
    )

    # Rune Lantern is the late-game moving ring caster. Its authored four
    # cardinal lanes must emerge from the real AI_SHOOTER dispatch, leaving
    # the diagonals as visible escape paths instead of becoming a data-only
    # roster entry or a generic single-shot wisp.
    clear_entities(pb, entities)
    for i in range(20 * 17):
        pb.memory[tilemap + i] = 1
    put16(pb, player + 9, 32)
    put16(pb, player + 11, 32)
    pb.memory[player + 2] = 20
    lantern = entities
    pb.memory[lantern] = 2
    pb.memory[lantern + 1] = 7
    put_fix8(pb, lantern + 2, 88)
    put_fix8(pb, lantern + 6, 72)
    pb.memory[lantern + 14] = 8
    pb.memory[lantern + 17] = 19
    pb.memory[lantern + 18] = 0       # fire immediately
    pb.memory[lantern + 25] = 0x66
    pb.memory[addr("_g_hitstop")] = 0
    for _ in range(4):
        pb.tick()
        if pb.memory[lantern + 18]:
            break
    ring = []
    for i in range(1, 32):
        ep = entities + i * 28
        if pb.memory[ep] == 1 and pb.memory[ep + 1] & 1:
            vx, vy = pb.memory[ep + 10], pb.memory[ep + 11]
            ring.append((vx - 256 if vx >= 128 else vx,
                         vy - 256 if vy >= 128 else vy))
    assert set(ring) == {(2, 0), (-2, 0), (0, 2), (0, -2)}, (
        f"Rune Lantern cardinal ring drifted: {ring}"
    )

    # Dread Bell is the heavier late-game lane check: a deliberately slow
    # cadence, but a full fast eight-way peal. It must exercise the generated
    # Ring(8) data and its special 3px/tick velocity through live AI, rather
    # than only occupying a weighted roster slot.
    clear_entities(pb, entities)
    for i in range(20 * 17):
        pb.memory[tilemap + i] = 1
    put16(pb, player + 9, 32)
    put16(pb, player + 11, 32)
    pb.memory[player + 2] = 20
    bell = entities
    pb.memory[bell] = 2
    pb.memory[bell + 1] = 7
    put_fix8(pb, bell + 2, 88)
    put_fix8(pb, bell + 6, 72)
    pb.memory[bell + 12] = 125
    pb.memory[bell + 14] = 17
    pb.memory[bell + 17] = 20
    pb.memory[bell + 18] = 0          # peal immediately
    pb.memory[bell + 25] = 0x66
    pb.memory[addr("_g_hitstop")] = 0
    for _ in range(4):
        pb.tick()
        if pb.memory[bell + 18]:
            break
    # A dense room's game frame can span a VBlank: the bell's cadence is
    # already re-armed while the second half of its eight-bolt ring is still
    # being spawned. Let that game frame finish before sampling the peal.
    loop_frames = addr("_loop_frame_counter")
    fired_on = pb.memory[loop_frames]
    for _ in range(8):
        if pb.memory[loop_frames] != fired_on:
            break
        pb.tick()
    peal = []
    for i in range(1, 32):
        ep = entities + i * 28
        if pb.memory[ep] == 1 and pb.memory[ep + 1] & 1:
            vx, vy = pb.memory[ep + 10], pb.memory[ep + 11]
            peal.append((vx - 256 if vx >= 128 else vx,
                         vy - 256 if vy >= 128 else vy))
    assert set(peal) == {
        (3, 0), (3, 3), (0, 3), (-3, 3),
        (-3, 0), (-3, -3), (0, -3), (3, -3),
    }, f"Dread Bell eight-way fast peal drifted: {peal}"

    # Rift Warden is the new late-stage center-lane breaker. Its five-way fan
    # must differ from both the Lantern's cardinal ring and the Bell's full
    # peal, while slot 81 proves combat safely reclaims merchant-only tag art.
    # Poke and read at game-loop boundaries: a PyBoy tick can end mid
    # update, which once read four shots of the five-way fan (#760).
    sync = LoopSync(pb, NOI)
    warden = entities

    def place_warden(pb):
        clear_entities(pb, entities)
        for i in range(20 * 17):
            pb.memory[tilemap + i] = 1
        put16(pb, player + 9, 32)
        put16(pb, player + 11, 72)
        pb.memory[player + 2] = 20
        pb.memory[warden] = 2
        pb.memory[warden + 1] = 7
        put_fix8(pb, warden + 2, 88)
        put_fix8(pb, warden + 6, 72)
        pb.memory[warden + 12] = 81
        pb.memory[warden + 14] = 16
        pb.memory[warden + 16] = 1       # keep the pre-fire aim on a clean row
        pb.memory[warden + 17] = 21
        pb.memory[warden + 18] = 0       # fan immediately
        pb.memory[warden + 25] = 0x66
        pb.memory[addr("_g_hitstop")] = 0

    def read_fan(pb):
        fan = []
        for i in range(1, 32):
            ep = entities + i * 28
            if pb.memory[ep] == 1 and pb.memory[ep + 1] & 1:
                vx, vy = pb.memory[ep + 10], pb.memory[ep + 11]
                fan.append((vx - 256 if vx >= 128 else vx,
                            vy - 256 if vy >= 128 else vy))
        return fan

    sync.read(place_warden)
    fan = sync.read(read_fan)
    assert set(fan) == {(-2, -2), (-2, 0), (-2, 2), (0, -2), (0, 2)}, (
        f"Rift Warden five-way fan drifted: {fan}")

    # Prism Skitter activates the previously-unused typed AI_SPINNER path.
    # Its job is positional rather than another dense volley: at its authored
    # 40px ring it takes a tangential step, then (since #3's patterned
    # enemies) plants and turns a one-bolt spiral, one 8-way step every eight
    # updates. This proves both movement and projectile identity through the
    # real banked enemy dispatch, not merely generated content metadata.
    skitter = entities

    def place_skitter(_pb):
        clear_entities(pb, entities)
        for i in range(20 * 17):
            pb.memory[tilemap + i] = 1
        put16(pb, player + 9, 80)
        put16(pb, player + 11, 72)
        pb.memory[player + 2] = 20
        pb.memory[skitter] = 2
        pb.memory[skitter + 1] = 7
        put_fix8(pb, skitter + 2, 40)
        put_fix8(pb, skitter + 6, 72)
        pb.memory[skitter + 12] = 69
        pb.memory[skitter + 14] = 14
        pb.memory[skitter + 16] = 2       # orbit step on the next update
        pb.memory[skitter + 17] = 22
        pb.memory[skitter + 18] = 0       # start the spin immediately
        pb.memory[skitter + 19] = 0       # first bolt points north
        pb.memory[skitter + 20] = 0       # counter-clockwise turn
        pb.memory[skitter + 25] = 0x66
        pb.memory[skitter + 26] = 2
        pb.memory[addr("_g_hitstop")] = 0

    sync.read(place_skitter)
    sync.read(lambda _pb: None)              # one whole update later
    assert pb.memory[skitter + 7] < 72, (
        f"Prism Skitter did not take a tangential orbit step: "
        f"{pb.memory[skitter + 3]},{pb.memory[skitter + 7]}")
    # On Normal outside boss rooms each bolt is a BOSS_SHOT_WAVE pellet whose
    # 32-step angle lives in ai_data[0]; collect each new bolt once.
    seen = {}
    for _ in range(80):
        pb.memory[player + 15] = 60
        pb.tick()
        for i in range(1, 32):
            ep = entities + i * 28
            if (pb.memory[ep] == 1 and pb.memory[ep + 1] & 1
                    and pb.memory[ep + 1] & 0x80 and i not in seen):
                seen[i] = pb.memory[ep + 17] & 31
    spiral = list(seen.values())
    assert len(spiral) >= 6, f"Prism Skitter spiral ran dry: {spiral}"
    assert spiral[0] == 0, f"Prism Skitter spiral did not open north: {spiral}"
    steps = {(b - a) & 31 for a, b in zip(spiral, spiral[1:])}
    assert steps == {28}, (
        f"Prism Skitter spiral stopped turning one counter-clockwise step: {spiral}")
    pb.stop(save=False)
    print("[enemy-id] PASS specialist art + "
          "guard/ram/reaper/spore/mirror/leech/lantern/bell/warden/skitter "
          "behavior + ooze split")


if __name__ == "__main__":
    main()
