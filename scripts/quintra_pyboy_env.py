#!/usr/bin/env python3
"""Small controller-only PyBoy environment for Quintra research and RL.

This deliberately reads only the cartridge's ordinary WRAM state and drives
only normal joypad input.  It is a reusable counterpart to the long mGBA
balance pilot: use it for short interactive policies, curriculum rollouts,
and emulator-native deep-stage save-state work without putting test hooks in
the GBC ROM.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import re
from importlib.metadata import version
from pathlib import Path
from typing import Any
from functools import lru_cache

from pyboy import PyBoy

from pilot_puzzles import PUZZLE_SYMBOLS, read_puzzle


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ROM = ROOT / "rom" / "working" / "quintra.gbc"

# A compact six-bit action space. Directions can be ORed with A/B; for
# example ACTION_RIGHT | ACTION_A is a normal aimed attack while moving.
ACTION_UP = 0x01
ACTION_RIGHT = 0x02
ACTION_DOWN = 0x04
ACTION_LEFT = 0x08
ACTION_A = 0x10
ACTION_B = 0x20

_BUTTONS = (
    (ACTION_UP, "up"), (ACTION_RIGHT, "right"),
    (ACTION_DOWN, "down"), (ACTION_LEFT, "left"),
    (ACTION_A, "a"), (ACTION_B, "b"),
)

# Keep these explicit rather than borrowing historical harness numbers: the
# current cartridge's screen enum is BOOT..DIALOG=0..10, GAMEOVER=11,
# VICTORY=12 (src/game/screen.h).
SCREEN_GAMEOVER = 11
SCREEN_VICTORY = 12
ROOM_PIXEL_W = 20 * 8
# run_state_room_is_town (run_state.c): the two villages' room counters.
TOWN_ROOMS = (63, 136)
ROOM_PIXEL_H = 17 * 8
ROOM_W = 20
ROOM_H = 17
ROOM_WIDE_W = 31
ROOM_WIDE_H = 31
ROOM_WIDE_EXT_W = ROOM_WIDE_W - ROOM_W
BGT_FLOOR = 1
BGT_WALL = 2
BGT_DOOR = 3
BLANK_SRAM_BYTES = 32 * 1024
KIT_MARKER = 0xD1             # a bullet-kit shot's ai_data[6] (bullet_kit.h)
KIT_PEARL = 8                 # its state: the shot a hero can bat back
ENEMY_STONE_SENTINEL = 1
ENEMY_GLOAM_LEECH = 13
ENEMY_HUE_MIMIC = 51           # #1157: hue_mimic.c, enemy id 51


def _symbol_addresses(rom: Path) -> dict[str, int]:
    noi = rom.with_suffix(".noi").read_text()
    names = ("_run_state", "_player", "_entities", "_room_tilemap",
             "_room_world_extension", "_room_world_bottom",
             "_room_world_width", "_room_world_height",
             "_room_camera_x", "_room_camera_y",
             "_loop_current_screen", "_input_keys", "_input_pressed",
             "_loop_frame_counter")
    result: dict[str, int] = {}
    for name in names:
        found = re.search(rf"DEF {re.escape(name)} 0x([0-9A-Fa-f]+)", noi)
        if not found:
            raise RuntimeError(f"missing ROM symbol {name}")
        result[name] = int(found.group(1), 16)
    # Optional boss-part arrays (#202 hazards): older ROMs simply lack them.
    for name in (# #1659: the Hydra's tell shortens in Act IV's rage, and
                 # each head's strike depth is locked at its tell.
                 "_boss_act", "_boss_phase_clock", "_hh_depth", "_hy_guard",
                 # #1872: the ring on the hero's old spot (boss_phase.c).
                 "_boss_area_x", "_boss_area_y", "_boss_area_armed",
                 # #1659: boss bar v2 floor patches (boss_floor.h).
                 "_boss_floor_live", "_procgen_current_room_is_boss", "_bf_tx", "_bf_ty", "_bf_w", "_bf_h",
                 "_bf_kind", "_bf_painted",
                 # #1907: Duskharrow's black holes (dusk_voids.h).
                 "_dv_spot", "_dv_look",
                 # #1619: the hold-B ward's state (magic.c).
                 "_magic_ward_ticks", "_magic_ward_cd", "_magic_cure_used",
                 "_magic_hold",
                 # #1672: a Basilisk's leybeam is locked (tell or burn).
                 "_leybeam_beam_live",
                 "_serpent_tail_active", "_serpent_tail_visible",
                 "_serpent_tail_count", "_serpent_tail_x", "_serpent_tail_y",
                 "_cinder_pack_active", "_cinder_phase", "_cinder_pack_alive",
                 "_cinder_pack_x", "_cinder_pack_y", "_cinder_fire_tx",
                 # #1753: the Kilnback drills (_kiln_charges).
                 "_cinder_pattern", "_cinder_timer", "_kp_gx", "_kp_gy",
                 "_cinder_fire_ty", "_cinder_fire_size", "_cinder_fire_delay",
                 "_cinder_fire_ttl", "_room_bg_origin_x", "_room_bg_origin_y",
                 # #839: Hexa Dragmar's limbs (_mark_hexa_target).
                 "_hexa_boss_active", "_hexa_core_entity",
                 "_hexa_spotlight_limb", "_hexa_phase", "_hexa_limb_state",
                 "_hexa_limb_ox", "_hexa_limb_oy",
                 # #1300 step 4: the heart opens once the broods are cleared.
                 "_hexa_heart_open", "_hexa_head_open",   # #1818
                 # #1300 step 4: the coil wave (state in reach_queue).
                 "_hexa_coil_phase", "_reach_queue",
                 # #1693: a pendulum's wall slot + 1, 0 none (_pendulum_cells).
                 "_trap_pend_live", "_trap_sink", "_trap_sentry_count",
                 # #1300 step 5: the area attack's floor mark.
                 "_hexa_area_kind", "_hexa_area_box",
                 # #940: the hero's status and Confusion's d-pad remap.
                 "_player_status_kind", "_confusion_mode",
                 # #1157: the Hue Mimic's live slot and the colour it wears.
                 "_hue_slot", "_hue_colour",
                 # #1467: Briar Crown's buds and bloom (_mark_briar_target).
                 "_br_bloom", "_rf_state", "_br_bud_phase", "_br_bud_x", "_br_bud_y", "_br_wither", "_br_stretch",
                 # #1505: the Frost Wyrm's state (_mark_wyrm_target).
                 "_wy_mode", "_wy_open", "_wy_dead", "_wy_tx", "_wy_ty", "_wy_sunk",
                 "_wy_eye_x", "_wy_eye_y", "_wy_ic_x", "_wy_ic_y", "_wy_ic_t",
                 # #1575: Bogheart's beat, valve, bladders and spores.
                 "_bog_mode", "_bog_open", "_bog_dead", "_large_boss_index", "_bog_bl", "_bog_bl_x",
                 "_bog_bl_y", "_bog_sp_x", "_bog_sp_y", "_bog_sp_t",
                 # #1905: his root web (bog_roots.h).
                 "_br_stage", "_web_t", "_br_n", "_br_drawn", "_web_x", "_web_yk",
                 # #1480: the Kiln King's body, door and chimneys.
                 "_kiln_on", "_kiln_tx", "_kiln_ty", "_kiln_door", "_kiln_chim",
                 "_kiln_mode",
                 # #1445: Harkstone's well and open window (_harkstone).
                 "_hk_well", "_hk_window", "_boss_act",
                 # #1996: the camp lob's ring (miniboss_net.c), a mini-boss's
                 # or the Sun Golem's and the Blood Hydra's.
                 "_miniboss_lob_t", "_miniboss_lob_x", "_miniboss_lob_y",
                 # #1582: Duskharrow's Harvest (its omen's safe cells are
                 # the Doom Strike's, reach_queue + 614).
                 "_dk_mode", "_boss_link_active", "_sg_mode", "_sg_live", "_sun_state",
                 "_sg_fuse", "_sg_open", "_bog_doom", "_reaper_loaded",
                 # #1583: a floor patch's warning left (_golem_fists).
                 "_duel_on", "_duel_state", "_duel_t", "_duel_face", "_duel_x", "_duel_y", "_duel_kit",
                 "_duel_marks", "_duel_mark_x", "_duel_mark_y", "_duel_gap", "_duel_bub_x", "_duel_bub_y",
                 "_duel_bub_t", "_duel_fan", "_duel_act", "_duel_step",
                 "_bf_warn",
                 # #1391: borrowed scratch holding the huge Hydra's heads.
                 "_reach_queue",
                 # #1227: the room's stage event (4 = Stage 6's fading floor).
                 "_room_stage_event_kind",
                 # #1595: the huge boss's statue wall (statue_box). #1495:
                 # room traps share reach_queue with boss arenas, so they are
                 # read only outside a boss room.
                 "_large_boss_index", "_procgen_current_room_is_boss",
                 # #1621: Briar Crown's Bramble Creep bands (briar_bar.c).
                 "_bb_phase", "_bb_side",
                 # #1495: pit fields' moving cells (trap_holes.c).
                 "_trap_holes",
                 # #1061: Trial puzzles (pilot_puzzles.read_puzzle).
                 *PUZZLE_SYMBOLS):
        found = re.search(rf"DEF {re.escape(name)} 0x([0-9A-Fa-f]+)", noi)
        if found:
            result[name] = int(found.group(1), 16)
    return result


@lru_cache(maxsize=1)
def _hexa_coil_runs() -> tuple[list[int], list[int]]:
    """Hexa's coil segments from the sanctum export (#1300 step 4):
    hexa31_seg_ofs and hexa31_seg_runs, each run (y, x, length)."""
    text = (Path(__file__).resolve().parent.parent
            / "src/render/hexa_sanctum_art.c").read_text()

    def array(name: str) -> list[int]:
        body = re.search(rf"\b{name}\[\d+\] = \{{([^}}]*)\}}", text).group(1)
        return [int(v, 0) for v in body.replace("\n", " ").split(",") if v.strip()]

    return array("hexa31_seg_ofs"), array("hexa31_seg_runs")


class QuintraPyBoyEnv:
    """A minimal reset/step environment with JSON-serializable observations.

    It is intentionally framework-neutral: gymnasium, Stable Baselines, or a
    bespoke policy can wrap this tiny surface without making either dependency
    part of the project toolchain. Reward favors real run progress while
    retaining HP loss as a negative signal.
    """

    def __init__(self, rom: Path | str = DEFAULT_ROM, *, cgb: bool = True,
                 window: str = "null"):
        self.rom = Path(rom)
        self.addrs = _symbol_addresses(self.rom)
        self._cgb = cgb
        self._window = window
        self.pb: PyBoy | None = None
        self._ram_file: io.BytesIO | None = None
        self.episode_frames = 0
        self._new_emulator()
        self._held = 0
        self._last_score = 0
        self._last_hp = 0
        self._last_room = 0
        self._last_bosses = 0

    def _new_emulator(self) -> None:
        # #1621: the Bramble Creep bands the observation has seen start.
        self._bb_bands: list = [None, None]
        self._bb_seen_idle = [False, False]
        if self.pb is not None:
            self.pb.stop(save=False)
        # RL/checkpoint runs must not inherit a developer's adjacent .ram file.
        # Keeping the BytesIO alive also gives every reset the same blank SRAM.
        self._ram_file = io.BytesIO(bytes(BLANK_SRAM_BYTES))
        self.pb = PyBoy(str(self.rom), window=self._window, cgb=self._cgb,
                        ram_file=self._ram_file)
        self._held = 0
        self.episode_frames = 0

    def close(self) -> None:
        self._set_action(0)
        if self.pb is not None:
            self.pb.stop(save=False)
            self.pb = None

    def _tick(self, frames: int) -> None:
        assert self.pb is not None
        for _ in range(frames):
            self.pb.tick()
        self.episode_frames += frames

    def _wait_loop_live(self, updates: int = 2, limit: int = 600) -> None:
        """Return once the main loop is running updates again.

        Room entry (and its first topology solve) can hold the loop for
        tens of frames after SCREEN_ROOM is published. An episode that
        starts inside that window spends its first actions on a cartridge
        that is not reading the pad yet."""
        assert self.pb is not None
        address = self.addrs["_loop_frame_counter"]
        start = self._u16(self.pb.memory, address)
        for _ in range(limit):
            self._tick(1)
            if ((self._u16(self.pb.memory, address) - start) & 0xFFFF) >= updates:
                return
        raise RuntimeError("main loop did not resume after room entry")

    def _set_action(self, mask: int) -> None:
        assert self.pb is not None
        mask &= 0x3F
        for bit, name in _BUTTONS:
            was_held = bool(self._held & bit)
            now_held = bool(mask & bit)
            if now_held and not was_held:
                self.pb.button_press(name)
            elif was_held and not now_held:
                self.pb.button_release(name)
        self._held = mask

    @staticmethod
    def _u16(memory: Any, address: int) -> int:
        return memory[address] | (memory[address + 1] << 8)

    @classmethod
    def _i16(cls, memory: Any, address: int) -> int:
        """Read the cartridge's signed ``ppos_t`` entity coordinate."""
        value = cls._u16(memory, address)
        return value - 0x10000 if value & 0x8000 else value

    @staticmethod
    def _i8(value: int) -> int:
        return value - 0x100 if value & 0x80 else value

    def reset(self, class_id: int = 0, *, difficulty: str = "normal") -> dict[str, Any]:
        """Boot a fresh run through title/class-select using ordinary input."""
        if not 0 <= class_id < 5:
            raise ValueError("class_id must be in 0..4")
        if difficulty not in ("normal", "easy"):
            raise ValueError("difficulty must be 'normal' or 'easy'")
        # RL reset means a genuinely fresh emulator episode. Reusing a game
        # already in a room made a second reset press START into live combat
        # rather than title/class-select, leaking prior-run state into data.
        self._new_emulator()
        self._tick(240)
        self.pb.button("start")
        self._tick(24)
        for _ in range(class_id):
            self.pb.button("down")
            self._tick(8)
        if difficulty == "easy":
            self.pb.button("select")
            self._tick(8)
        self.pb.button("a")
        self._tick(60)
        self._wait_loop_live()
        obs = self.observe()
        self._remember(obs)
        self.episode_frames = 0
        return obs

    def load_state(self, state_path: Path | str, *, require_manifest: bool = True) -> dict[str, Any]:
        """Restore an external PyBoy checkpoint and begin observing from it.

        Checkpoints are intentionally emulator-native developer fixtures, not
        a second cartridge save system. Regenerate them after a ROM rebuild
        with ``make stage-states`` before using them for a training run.  The
        generated-state manifest pins the ROM hash, so a stale curriculum
        checkpoint cannot silently train against shifted WRAM/layout data.
        """
        path = Path(state_path)
        manifest_path = path.parent / "manifest.json"
        # A band seen in an earlier state is no part of this one (#1621).
        self._bb_bands = [None, None]
        self._bb_seen_idle = [False, False]
        record = None
        if not manifest_path.exists() and require_manifest:
            raise RuntimeError(f"checkpoint manifest is missing: {manifest_path}")
        if manifest_path.exists():
            try:
                manifest = json.loads(manifest_path.read_text())
                expected = manifest.get("rom_sha256")
            except (OSError, json.JSONDecodeError) as exc:
                raise RuntimeError(f"cannot read stage-state manifest: {manifest_path}") from exc
            actual = hashlib.sha256(self.rom.read_bytes()).hexdigest()
            if expected != actual:
                raise RuntimeError(
                    "stage-state ROM hash does not match the active cartridge; "
                    "regenerate with make stage-states")
            expected_pyboy = manifest.get("pyboy_version")
            actual_pyboy = version("pyboy")
            if expected_pyboy != actual_pyboy:
                raise RuntimeError(
                    f"checkpoint requires PyBoy {expected_pyboy}, active is {actual_pyboy}")
            record = next((item for item in manifest.get("states", [])
                           if item.get("file") == path.name), None)
            if record is None:
                raise RuntimeError(f"checkpoint is not listed in manifest: {path.name}")
            expected_state_hash = record.get("sha256")
            actual_state_hash = hashlib.sha256(path.read_bytes()).hexdigest()
            if expected_state_hash != actual_state_hash:
                raise RuntimeError(f"checkpoint hash does not match manifest: {path.name}")
        self._set_action(0)
        assert self.pb is not None
        with path.open("rb") as saved:
            self.pb.load_state(saved)
        obs = self.observe()
        if record is not None:
            expected_stage = record.get("stage")
            expected_room = record.get("room_counter")
            expected_class = record.get("class_id")
            expected_difficulty = record.get("difficulty")
            if expected_stage is not None and obs["stage"] != expected_stage:
                raise RuntimeError(f"checkpoint restored wrong stage: {path.name}")
            if expected_room is not None and obs["room"] != expected_room:
                raise RuntimeError(f"checkpoint restored wrong room: {path.name}")
            if expected_class is not None and obs["class_id"] != expected_class:
                raise RuntimeError(f"checkpoint restored wrong champion: {path.name}")
            if (expected_difficulty is not None
                    and obs["difficulty"] != expected_difficulty):
                raise RuntimeError(f"checkpoint restored wrong difficulty: {path.name}")
        self._remember(obs)
        self.episode_frames = 0
        return obs

    def save_state(self, state_path: Path | str) -> Path:
        """Atomically capture the exact current frame without advancing it."""
        path = Path(state_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(path.suffix + ".tmp")
        self._set_action(0)
        assert self.pb is not None
        with temp.open("wb") as saved:
            self.pb.save_state(saved)
        temp.replace(path)
        return path

    def _remember(self, obs: dict[str, Any]) -> None:
        self._last_score = obs["score"]
        self._last_hp = obs["hp"]
        self._last_room = obs["room"]
        self._last_bosses = obs["bosses"]

    def _floor_patches(self, mem) -> list[tuple[int, int, int, int, int]]:
        """(tx, ty, w, h, kind) for each painted boss_floor patch (#1659).

        boss_floor_live stays set after a bar-v2 fight, and the tables are
        boss_overlay bytes the serpent Colossus and Briar Crown (skin 1)
        reuse, so the cart reads them only in a boss room
        (procgen_current_room_is_boss); the pilot also wants a live Colossus
        that is not skin 1."""
        a = self.addrs
        if "_boss_floor_live" not in a or not mem[a["_boss_floor_live"]]:
            return []
        if not mem[a["_procgen_current_room_is_boss"]]:
            return []
        en = a["_entities"]
        skins = [mem[en + i * 28 + 19] for i in range(32)
                 if mem[en + i * 28] == 2 and mem[en + i * 28 + 1] & 1
                 and mem[en + i * 28 + 20] & 1]
        if not skins or 1 in skins:
            return []
        out = []
        for i in range(4):                       # BF_SLOTS
            if mem[a["_bf_painted"] + i] and mem[a["_bf_kind"] + i]:
                out.append((mem[a["_bf_tx"] + i], mem[a["_bf_ty"] + i],
                            mem[a["_bf_w"] + i], mem[a["_bf_h"] + i],
                            mem[a["_bf_kind"] + i]))
        # #1907: Duskharrow's black holes, cracked (1) or open (2), as pits.
        # Drawn on the floor like any patch, and gone with him.
        if "_dv_spot" in a and self.DUSK_SKIN in skins:
            for i in range(6):                   # DV_SLOTS
                spot = mem[a["_dv_spot"] + i]
                if spot < 12 and mem[a["_dv_look"] + i]:
                    out.append((self.VOID_COL[spot & 3], self.VOID_ROW[spot >> 2],
                                3, 3, 3))
        return out

    VOID_COL, VOID_ROW = (4, 10, 15, 21), (2, 7, 12)   # dusk_voids.c

    def _void_wells(self, mem) -> list[tuple[int, int]]:
        """#1967: the middles of the open black holes, px. They pull, and the dust
        that streams into them says so; a crack does not."""
        a = self.addrs
        if "_dv_spot" not in a or not self._floor_patches(mem):
            return []
        return [(self.VOID_COL[s & 3] * 8 + 12, self.VOID_ROW[s >> 2] * 8 + 12)
                for s, look in ((mem[a["_dv_spot"] + i], mem[a["_dv_look"] + i]) for i in range(6))
                if s < 12 and look == 2]

    def _statue_box(self, mem, entities: int) -> tuple[int, int, int, int] | None:
        """The huge boss's statue as a wall box in tiles (x, y, w, h), or None.

        golem_huge.h's GOLEM_STATUE_BOX: while the Golem, Hydra, Harkstone or
        Frost Wyrm stands, room_player_position_clear refuses any hero whose
        feet box (x+2..x+13, y+8..y+15) meets gh_box. Its tiles are drawn
        straight to VRAM, so room_tilemap shows floor there (#1595)."""
        need = ("_reach_queue", "_large_boss_index", "_procgen_current_room_is_boss")
        if not all(n in self.addrs for n in need):
            return None
        g = self.addrs["_reach_queue"] + 646        # SCRATCH_GOLEM (spawn_reach.h)
        if mem[g + 12] != 0xA5:                     # gh_statue != GH_STATUE_UP
            return None
        boss = mem[self.addrs["_large_boss_index"]]
        if not mem[self.addrs["_procgen_current_room_is_boss"]] or boss >= 32:
            return None
        base = entities + boss * 28
        if not mem[base + 1] & 0x01 or mem[base + 17 + 2] != mem[g + 14]:
            return None                             # EF_ACTIVE, ai_data[2] == skin
        box = (mem[g + 15], mem[g + 16], mem[g + 17], mem[g + 18])
        return box if box[2] and box[3] else None

    SUN_PILLARS = ((8, 12, 2, 2), (18, 12, 2, 2))   # sun_golem.h SG_PIL_X0/X1/Y

    def _pillar_boxes(self, mem, statue) -> list[tuple[int, int, int, int]]:
        """#1741: the Sun Golem's standing pillars as wall boxes in tiles
        (x, y, w, h). Drawn straight to VRAM like the statue they stand by
        (sun_pillar_blocks), so room_tilemap shows floor there."""
        a = self.addrs
        if (statue is None or "_sun_state" not in a or "_sg_live" not in a
                or mem[a["_reach_queue"] + 646 + 14] != self.GOLEM_SKIN
                or not mem[a["_sg_live"]] or mem[a["_sun_state"] + 36] != 2):
            return []
        return list(self.SUN_PILLARS)

    def observe(self, *, include_tiles: bool = True) -> dict[str, Any]:
        """Return the complete current-world player-visible observation.

        ``tiles`` retains the compact 20x17 compatibility view while
        ``world_tiles`` spans the live generated field or Colossus arena.
        Enemy bodies are public world entities; no private RNG, future rooms,
        or collision hooks are exposed. ``statue_box`` is the one piece of
        collision state: a standing huge boss's statue, a wall drawn on
        screen but missing from room_tilemap (#1595).
        """
        mem = self.pb.memory
        rs = self.addrs["_run_state"]
        player = self.addrs["_player"]
        entities = self.addrs["_entities"]
        tilemap = self.addrs["_room_tilemap"]
        extension = self.addrs["_room_world_extension"]
        bottom = self.addrs["_room_world_bottom"]
        world_width = mem[self.addrs["_room_world_width"]] or ROOM_PIXEL_W
        world_height = mem[self.addrs["_room_world_height"]] or ROOM_PIXEL_H
        world_width = max(ROOM_PIXEL_W, min(ROOM_WIDE_W * 8, world_width))
        world_height = max(ROOM_PIXEL_H, min(ROOM_WIDE_H * 8, world_height))
        world_tile_w = world_width // 8
        world_tile_h = world_height // 8

        hostiles = []
        projectiles = []
        pickups = []
        for slot in range(32):
            base = entities + slot * 28
            flags = mem[base + 1]
            # ENT_PROJECTILE (1) without EF_PLAYER_PROJ (bit 4) is an
            # on-screen hostile bullet. Keep its public kinematics alongside
            # enemy bodies so an RL policy can learn the same dodge problem
            # as the mGBA controller without any cartridge debug hook.
            if mem[base] == 1 and (flags & 0x01) and not (flags & 0x10):
                x = self._i16(mem, base + 3)
                y = self._i16(mem, base + 7)
                vx, vy = self._i8(mem[base + 10]), self._i8(mem[base + 11])
                if mem[base + 23] == KIT_MARKER:
                    # bullet_kit.c: 8.8 a pass, the fraction in the pad byte
                    # (#1766). Rounded down, a slow orb would stand still.
                    vx += mem[base + 5] / 256
                    vy += mem[base + 9] / 256
                if -8 < x < world_width and -8 < y < world_height:
                    projectiles.append({
                        "x": x, "y": y,
                        "vx": vx, "vy": vy,
                        "damage": mem[base + 26], "ttl": mem[base + 16],
                        "kit": mem[base + 23] == KIT_MARKER,
                        # entity_t.hitbox, the box entity.c's
                        # aabb_overlap_player tests: width, height from (x, y).
                        "w": mem[base + 25] >> 4, "h": mem[base + 25] & 15,
                        "pearl": mem[base + 23] == KIT_MARKER
                                 and mem[base + 15] == KIT_PEARL,
                    })
            # Pickups are visible room objects. Exposing their position and
            # kind lets a controller learn the same Sigil/heart/relic choices
            # a player sees without reading future rooms or private RNG.
            if mem[base] == 3 and (flags & 0x01):
                x = self._i16(mem, base + 3)
                y = self._i16(mem, base + 7)
                if -8 < x < world_width and -8 < y < world_height:
                    pickups.append({"kind": mem[base + 17], "x": x, "y": y})
            # ENT_ENEMY (2) with bit 0 of flags marks a live hostile.
            if mem[base] != 2 or not (flags & 0x01):
                continue
            x = self._i16(mem, base + 3)
            y = self._i16(mem, base + 7)
            # During a Zelda-style room slide, the previous room's entity
            # table can remain live for a few frames while the next room is
            # streaming. It is neither visible nor actionable. Clip bodies
            # wholly outside the live world (with a 32px giant margin), not
            # the old 160x136 viewport: every Colossus arena is 224px wide
            # and generated districts are 248x248.
            is_giant = (mem[base + 17] == ENEMY_STONE_SENTINEL
                        and bool(mem[base + 20] & 0x01))
            size = 32 if is_giant else 16
            if x <= -size or x >= world_width or y <= -size or y >= world_height:
                continue
            hostiles.append({
                "kind": mem[base + 17],
                "x": x, "y": y,
                "vx": self._i8(mem[base + 10]), "vy": self._i8(mem[base + 11]),
                "hp": mem[base + 14], "state": mem[base + 15],
                # entity_t.hitbox: 4-bit width, 4-bit height from (x, y).
                # Most small bodies are 6x6 (enemy_spawn.c), not 16x16.
                "hitbox": mem[base + 25],
                # EF_ON_SCREEN: a wide-room body outside the camera sleeps
                # and shots pass through it (entity_visibility.c, #893).
                "on_screen": bool(flags & 0x04),
                # The giant's current movement pattern and its phase timer
                # are the same public runtime state sampled by the mGBA
                # controller trace. They let an offline policy learn a
                # telegraphed lunge/blink rather than treating it as noise.
                "pattern": mem[base + 19], "phase_timer": mem[base + 18],
                # ai_data[3]: a Charger's telegraph or charge countdown
                # (enemy_ai.c charger_tick; #1495). The wind-up blinks and
                # clicks on screen, so the tick count leaks nothing a player
                # does not see coming.
                "ai_timer": mem[base + 20],
                # Void Lord's visible World Collapse telegraph. The charge
                # flag and announced safe-corner slot are intentionally
                # public to controller-only curricula just as they are to
                # the live mGBA pilot; no future position or immunity leaks.
                "collapse": mem[base + 21],
                "safe_slot": mem[base + 22],
                # ai_data[3] is enemy-private storage. Only Stone Sentinel
                # interprets bit 0 as the authored giant marker; Folding Star
                # and other specialists may legitimately reuse that same bit.
                "giant": is_giant,
                # #202: a Colossus signature is charging (ai_data[3] bit 6).
                # The cartridge announces it with a shake, a roar and lane
                # markers; phase_timer is then the countdown to the strike.
                "charging": bool(is_giant and mem[base + 20] & 0x40),
            })
            hostiles[-1]["slot"] = slot
            if mem[base + 17] == ENEMY_GLOAM_LEECH:
                # #1675: ai_data[6], the Leech rides the hero (enemy_ai.c
                # leech_tick). On screen it sits on the hero and drains.
                hostiles[-1]["latched"] = bool(mem[base + 23])

        # #1157: the Hue Mimic (enemy 51) takes hits only while it wears the
        # hero's starting colour (OBJ palette 1, hue_mimic.c). The colour is
        # on screen, so a player sees it too; nothing future leaks.
        if "_hue_slot" in self.addrs and "_hue_colour" in self.addrs:
            hue_slot = mem[self.addrs["_hue_slot"]]
            for enemy in hostiles:
                if enemy["kind"] == ENEMY_HUE_MIMIC and enemy["slot"] == hue_slot:
                    enemy["hue_open"] = mem[self.addrs["_hue_colour"]] == 1

        self._mark_wyrm_target(mem, hostiles, player)
        self._mark_bog_target(mem, hostiles)
        self._mark_hexa_target(mem, hostiles, player)
        self._last_hostiles = hostiles      # #1583: _golem_fists
        self._mark_hydra_target(mem, hostiles, player)
        self._mark_briar_target(mem, hostiles, player)
        self._mark_kiln_target(mem, hostiles, player)
        for enemy in hostiles:
            if enemy["giant"]:
                enemy["shut"] = self._body_shut(mem, enemy)

        giant_alive = any(enemy["giant"] for enemy in hostiles)

        def tile_grid() -> list[int]:
            grid: list[int] = []
            for y in range(world_tile_h):
                for x in range(world_tile_w):
                    if y < ROOM_H and x < ROOM_W:
                        tile = mem[tilemap + y * ROOM_W + x]
                    elif y < ROOM_H and world_height > ROOM_PIXEL_H:
                        tile = mem[extension + y * ROOM_WIDE_EXT_W
                                   + (x - ROOM_W)]
                    elif y >= ROOM_H:
                        tile = mem[bottom + (y - ROOM_H) * ROOM_WIDE_W + x]
                    else:
                        # Colossus arenas synthesize their 8-column eastern
                        # chamber at query/render time rather than spending
                        # WRAM on a third compact strip. Mirror room_tile_at_px:
                        # visual projection space is walkable; the true far
                        # border is solid until the giant has fallen.
                        if x == world_tile_w - 1:
                            tile = (BGT_DOOR if not giant_alive and y in (8, 9)
                                    else BGT_WALL)
                        elif y in (0, ROOM_H - 1):
                            tile = BGT_WALL
                        else:
                            tile = BGT_FLOOR
                    grid.append(tile)
            return grid

        world_tiles: list[int] = tile_grid() if include_tiles else []
        leybeam = self._leybeam_hazards(
            mem, lambda: world_tiles or tile_grid(), world_tile_w, world_tile_h)

        return {
            "screen": mem[self.addrs["_loop_current_screen"]],
            "room": mem[rs + 1],
            "bosses": mem[rs + 11],
            # Stage and world mode are already player-visible through the
            # Pack/compass UI.  Exposing them explicitly lets a curriculum
            # distinguish a late dungeon checkpoint from Riftwild traversal
            # without asking a policy to reverse-engineer that fact from
            # tile art alone.
            "stage": min(9, mem[rs + 11] + 1),
            "world_mode": bool(mem[rs + 17]),
            "world_screen": mem[rs + 18],
            # #1597: a village's 3x3 streets share one room counter (63 or
            # 136, run_state_room_is_town); world_return_screen holds the
            # street (town_layout.h). None outside a village.
            "town_screen": (mem[rs + 19] if mem[rs + 1] in TOWN_ROOMS
                            and not mem[rs + 17] else None),
            # #883: regional Warden bits (RIFT_REGION_GUARD_n_BIT 0x04/
            # 0x08/0x10). A cleared Warden wakes its region's arch; the
            # compass shows the same fact as its next target.
            "riftwild_flags": mem[rs + 47],
            "entered_from": mem[rs + 6],
            "world_width": world_width,
            "world_height": world_height,
            "camera_x": mem[self.addrs["_room_camera_x"]],
            "camera_y": mem[self.addrs["_room_camera_y"]],
            "difficulty": "easy" if mem[rs + 26] else "normal",
            "victory": bool(mem[rs + 10]),
            "class_id": mem[player],
            # player.waygear_owned: bit 0 Glove, 1 Raft, 2 Hook (#893).
            "waygear_owned": mem[player + 44],
            "hp_max": mem[player + 1], "hp": mem[player + 2],
            "mp_max": mem[player + 3], "mp": mem[player + 4],
            "x": self._u16(mem, player + 9),
            "y": self._u16(mem, player + 11),
            "iframes": mem[player + 15],
            # player.facing: FACE_S 0, E 1, N 2, W 3 (player.h).
            "facing": mem[player + 13],
            # #940: the HUD names the hero's status ("CONFUS"), and a
            # confused d-pad is remapped (status_kind.c remap_dirs). A
            # player learns the turn within a step; the pilot reads it.
            "status_kind": (mem[self.addrs["_player_status_kind"]]
                            if "_player_status_kind" in self.addrs else 0),
            "confusion_mode": (mem[self.addrs["_confusion_mode"]]
                               if "_confusion_mode" in self.addrs else 0),
            # #1227: the room's stage event. 4 is Stage 6's fading floor,
            # whose panels show a gold warning plate before they drop; the
            # plates are on screen and the event starts with a tick SFX.
            "statue_box": self._statue_box(mem, entities),
            "pillar_boxes": self._pillar_boxes(mem, self._statue_box(mem, entities)),
            # #1659: boss bar v2 arena tile attacks (boss_floor.h), warning
            # or live: a person sees the cracked warning and the molten
            # floor, but the cart leaves the collision tile plain floor.
            "floor_patches": self._floor_patches(mem),
            "void_wells": self._void_wells(mem),
            "stage_event_kind": (mem[self.addrs["_room_stage_event_kind"]]
                                 if "_room_stage_event_kind" in self.addrs else 0),
            # #1495: trap_holes.count (trap_holes.h: cell, state and timer
            # rows of HOLE_MAX = 4, then the count). Nonzero only in a room
            # whose pit fields have moving cells, the one place tiles 42/44
            # are loose floor cracking and a trapdoor warning (elsewhere
            # 40..54 are Hexa's body art); the cart zeroes it in a boss room
            # and in the Riftwild.
            "hole_count": (mem[self.addrs["_trap_holes"] + 3 * 4]
                           if "_trap_holes" in self.addrs else 0),
            "coins": self._u16(mem, player + 16),
            "weapon": mem[player + 21],
            "active_charge": mem[player + 19],
            "shield_timer": mem[player + 20],
            # #1619: the hold-B ward (magic.c). A secondary weapon on B
            # (player.active_item 45..48) fires instead of the hero power.
            "active_item": mem[player + 18],
            "ward_ticks": (mem[self.addrs["_magic_ward_ticks"]]
                           if "_magic_ward_ticks" in self.addrs else 0),
            "ward_cd": (mem[self.addrs["_magic_ward_cd"]]
                        if "_magic_ward_cd" in self.addrs else 0),
            "cure_used": (mem[self.addrs["_magic_cure_used"]]
                          if "_magic_cure_used" in self.addrs else 0),
            # Passes B has been held for the hold spell (a hitstop pass
            # skips magic_input, so it can trail loop_counter).
            "magic_hold": (mem[self.addrs["_magic_hold"]]
                           if "_magic_hold" in self.addrs else None),
            # #202: the HUD Will meter. A banked level fires the class MAX
            # attack on the next fresh A press.
            # Room-loop passes so far: shots and bodies move once a pass,
            # and a dense room takes 1-3 video frames per pass (#202).
            "loop_counter": self._u16(mem, self.addrs["_loop_frame_counter"]),
            "will_charge": mem[player + 42],
            "will_level": mem[player + 48],
            "score": self._u16(mem, player + 40),
            # These are the cartridge's ordinary post-poll joypad bytes. They
            # let a passive human report distinguish real interaction from an
            # unattended hero taking damage; they do not inject or alter input.
            "input_keys": mem[self.addrs["_input_keys"]],
            "input_pressed": mem[self.addrs["_input_pressed"]],
            # Interactive human telemetry samples every displayed frame and
            # does not need the 340-byte collision grid. Policies retain the
            # full default observation; passive launchers may omit it to avoid
            # adding needless overhead to the SDL play experience.
            "tiles": (list(mem[tilemap:tilemap + 20 * 17])
                      if include_tiles else []),
            "world_tiles": world_tiles,
            "hostiles": hostiles,
            "projectiles": projectiles,
            "pickups": pickups,
            "hazards": (self._hazards(mem) + self._wyrm_icicles(hostiles)
                        + self._bog_spores(hostiles)
                        + self._bog_web(mem, hostiles)
                        + self._harkstone(mem, hostiles)
                        + self._solid_body(mem, hostiles)
                        + self._sprite_body(mem, hostiles)
                        + self._area_strike(mem, hostiles)
                        + leybeam),
            # #1621: the Doom Strike's omen and its safe rectangles, or None.
            "doom": self._doom(mem),
            "dusk": self._dusk(mem, hostiles),
            "sun_grid": self._sun_grid(mem, hostiles),
            # #1061: the room's Trial puzzle (Prism Toggle barriers, Rune
            # Sequence plates, Sun Lattice vanes), as drawn on screen.
            "puzzle": read_puzzle(mem, self.addrs),
        }

    # #1582: Duskharrow's Harvest. dk_mode 2 is the omen; the lantern path is
    # the Doom Strike's safe rectangles (boss_doom.c: SCRATCH_DOOM at
    # reach_queue + 614; byte 3 the count, then tx, ty, w, h each).
    DUSK_SKIN = 5                     # duskharrow.h

    GOLEM_SKIN = 6                    # golem_huge.h
    # #1583: the Solar Grid (sun_golem.c): sun_state + 8 is the state (1 warn,
    # 2 burn), + 10 the parity: a floor cell (x, y) in cols 1..26, rows 2..14
    # burns when ((x >> 2) + (y >> 2) + parity) is odd.
    SUN_GRID, SUN_GRID_PAR = 8, 10

    def _sun_grid(self, mem, hostiles: list[dict]) -> dict[str, int] | None:
        a = self.addrs.get("_sun_state")
        if a is None or not mem[a + self.SUN_GRID] or not any(
                h["giant"] and h["pattern"] == self.GOLEM_SKIN for h in hostiles):
            return None
        return {"state": mem[a + self.SUN_GRID], "par": mem[a + self.SUN_GRID_PAR]}

    def _dusk(self, mem, hostiles: list[dict]) -> dict[str, Any] | None:
        a = self.addrs.get("_dk_mode")
        if a is None:
            return None
        mode = mem[a]
        base = self.addrs["_reach_queue"] + 614
        # #1583: the Sun Golem's Solar Judgment is the same Doom Strike, its
        # safe rectangles the two shadows under the raised fists: the pilot
        # walks into one as into Duskharrow's lantern path.
        sg = self.addrs.get("_sg_mode")
        if (sg is not None and mem[sg] == 1 and mem[base] == 1 and any(
                h["giant"] and h["pattern"] == self.GOLEM_SKIN for h in hostiles)):
            n = min(mem[base + 3], 3)
            return {"mode": 2, "link": False,
                    "rects": [tuple(mem[base + 4 + i * 4 + k] for k in range(4)) for i in range(n)]}
        # dk_mode outlives a death mid-omen (it is reset at the next fight):
        # only a doom in its omen (state 1) beside a live reaper is a Harvest,
        # else the "rects" are another room's scratch (review, #1582).
        if mode == 2 and (mem[base] != 1 or not any(
                h["giant"] and h["pattern"] == self.DUSK_SKIN for h in hostiles)):
            mode = 0
        # The Soul Link (boss_phase.c): the HUD shows it; a hero shot on the
        # linked reaper comes back at the hero (boss_link_reflect).
        link = bool(mem[self.addrs["_boss_link_active"]]) if "_boss_link_active" in self.addrs else False
        if mode != 2:
            # The HUD's LINK warning: from Act II the link comes on at tick
            # 128 of a 256-tick clock, warned from tick 96 (boss_phase.c).
            clock = mem[self.addrs["_boss_phase_clock"]] if "_boss_phase_clock" in self.addrs else 0
            act = mem[self.addrs["_boss_act"]] if "_boss_act" in self.addrs else 0
            soon = 128 - clock if act and 96 <= clock < 128 else 255
            return {"mode": mode, "rects": [], "link": link, "link_in": soon}
        n = min(mem[base + 3], 3)
        return {"mode": mode, "link": link,
                "rects": [tuple(mem[base + 4 + i * 4 + k] for k in range(4)) for i in range(n)]}

    # Hexa Dragmar (#839). In phase 0 only the five limbs take hits
    # (enemy_hexa.c hexa_shot_overlap): the core box opens from phase 1. The
    # limbs are BG art, not entities, so a pilot aiming at the nearest
    # hostile fired at an untouchable core.
    # #1300 step 4: the 31x31 sanctum. A limb's hit and touch box is 24x24
    # on its centre (HEXA31_LIMB_X/Y in render/hexa_sanctum_art.h); the
    # tables below hold centre - 8, so a target's x + 8 is the centre, as
    # for a 16x16 body.
    HEXA_LIMB_X = (28, 20, 112, 204, 208)
    HEXA_LIMB_Y = (28, 140, 20, 140, 36)
    HEXA_LIMB_HALF = 12
    HEXA_LIMB_BROKEN = 4
    # The coil wave (render/hexa_bg.c): hexa_bg_state_t at reach_queue + 646,
    # coil_seg[4] at + 661. A lit segment burns the hero whose feet cell
    # ((x + 8) >> 3, (y + 12) >> 3) is on it (hexa_touches_player).
    HEXA_COIL_SEGS = 661
    HEXA_COIL_WARN, HEXA_COIL_HOT = 1, 2
    # Measured on a 5-hero x 4-seed bot rush (balance_rush.py --continue),
    # damage dealt to Hexa / zero-damage fights / deaths:
    #   core (main before #839)   1599 / 12 / 9
    #   nearest unbroken limb     1786 /  6 / 4   <- default
    #   spotlit limb first        1450 /  2 / 14  (the spotlit limb attacks
    #                                              every cycle; standing in
    #                                              its lane gets heroes killed)
    # QUINTRA_HEXA_AIM=core|spotlight reproduces the other rows.
    HEXA_AIM = os.environ.get("QUINTRA_HEXA_AIM", "nearest")

    def _hexa_brood_points(self) -> list[tuple[int, int]]:
        """Each limb's summoning point (hexa_heads.c hexa_brood_x/_y)."""
        if not hasattr(self, "_brood_points"):
            text = (Path(__file__).resolve().parents[1]
                    / "src/game/hexa_heads.c").read_text()
            xs, ys = (
                [int(v) for v in re.search(
                    rf"hexa_brood_{axis}\[5\] = \{{([^}}]*)\}}", text).group(1).split(",")]
                for axis in ("x", "y"))
            self._brood_points = list(zip(xs, ys))
        return self._brood_points

    def _mark_hexa_target(self, mem, hostiles: list[dict], player: int) -> None:
        """Where the pilot aims in Hexa's sanctum (#1300 step 4).

        A shut head is no target. Until the heart opens, the core hostile is
        ``hexa_idle`` (pick_target prefers any brood) and its ``hexa_target``
        is the spotlit limb's summoning point, where the next brood appears.
        While a head lies open (#1818) the core stands on it and is the
        target, ``hexa_open``; at the end the core is the open heart.
        """
        a = self.addrs
        if "_hexa_boss_active" not in a or not mem[a["_hexa_boss_active"]]:
            return
        if self.HEXA_AIM == "core":
            return
        core_slot = mem[a["_hexa_core_entity"]]
        core = next((h for h in hostiles if h.get("slot") == core_slot), None)
        if core is None:
            return
        phase = mem[a["_hexa_phase"]]
        core["hexa_phase"] = phase
        # Each limb's centre: its 24x24 box hurts on touch (the pilot walls
        # it off, run_pyboy_checkpoints.hexa_limb_cells).
        core["hexa_limbs"] = [(self.HEXA_LIMB_X[i] + 8, self.HEXA_LIMB_Y[i] + 8)
                              for i, _, _ in self._hexa_live_limbs(mem)]
        if "_hexa_head_open" in a and mem[a["_hexa_head_open"]] < 5:
            core["hexa_open"] = True
            core["hexa_target"] = (core["x"], core["y"])
            return
        if "_hexa_heart_open" in a and mem[a["_hexa_heart_open"]]:
            core["hexa_target"] = (core["x"], core["y"])
            return
        core["hexa_idle"] = True
        points = self._hexa_brood_points()
        spot = mem[a["_hexa_spotlight_limb"]]
        if spot < 5:
            core["hexa_target"] = points[spot]
        else:
            hx = self._u16(mem, player + 9)
            hy = self._u16(mem, player + 11)
            core["hexa_target"] = min(points, key=lambda p: abs(p[0] - hx) + abs(p[1] - hy))

    # The huge Hydra (#1306, #1391): the core entity is pinned at the coil's
    # heart, and a shot into the coil is armour (#1352), so only the three
    # sprite heads take hits. Their state is in borrowed scratch
    # (SCRATCH_GOLEM, spawn_reach.h): x, y (16x16 top-left), state, timer per
    # head. The heads are on screen, and a striking head opens its jaws.
    HYDRA_SKIN = 7
    HYDRA_DEAD = 5
    HYDRA_IDLE = 0
    HYDRA_AIM = 1
    HYDRA_STRIKING = (2, 3)        # HH_LUNGE, HH_BITE
    HYDRA_GAPE = 7                 # HH_GAPE
    HYDRA_BACK = 4                 # stuck in the ground, then drawing back

    def _hydra_tell(self, mem) -> int:
        """The aim's still frames (HH_TELL, Act IV's HH_TELL_RAGE), from
        hydra_huge.c: the pilot sees the whole tell, as a person does."""
        if not hasattr(self, "_hydra_tells"):
            text = (Path(__file__).resolve().parents[1]
                    / "src/game/hydra_huge.c").read_text()
            tell = re.search(r"#define HH_TELL\s+(\d+)", text)
            rage = re.search(r"#define HH_TELL_RAGE\s+(\d+)", text)
            self._hydra_tells = (int(tell.group(1)) if tell else 10,
                                 int(rage.group(1)) if rage else 10)
        act = mem[self.addrs["_boss_act"]] if "_boss_act" in self.addrs else 0
        return self._hydra_tells[1] if act >= 3 else self._hydra_tells[0]

    def _hydra_heads_at(self) -> int | None:
        if not hasattr(self, "_hydra_scratch"):
            self._hydra_scratch = None
            text = (Path(__file__).resolve().parents[1]
                    / "src/game/spawn_reach.h").read_text()
            found = re.search(r"SCRATCH_GOLEM\s+\(\(u8 \*\)reach_queue \+ (\d+)\)", text)
            if found and "_reach_queue" in self.addrs:
                self._hydra_scratch = self.addrs["_reach_queue"] + int(found.group(1))
        return self._hydra_scratch

    def _mark_hydra_target(self, mem, hostiles: list[dict], player: int) -> None:
        """Give the Hydra's core hostile ``hydra_heads`` (each living head's
        x, y and whether it is striking) and ``hydra_target``, the nearest
        living head's top-left. The pilot aims there; body avoidance keeps
        the core and, in observation_grid, the coil."""
        self._hydra_hazards = []
        core = next((h for h in hostiles
                     if h["giant"] and h["pattern"] == self.HYDRA_SKIN), None)
        base = self._hydra_heads_at()
        if core is None or base is None:
            return
        heads = []
        tell = self._hydra_tell(mem)
        for i in range(3):
            hx, hy, state, timer = (mem[base + i * 4 + k] for k in range(4))
            if state == self.HYDRA_DEAD:
                continue
            heads.append({"x": hx, "y": hy,
                          "striking": state in self.HYDRA_STRIKING,
                          # #1659: an idle head's scales are shut (all open
                          # in a Bloodtide, which the pilot does not read).
                          # #1909: and so are those of one still drifting.
                          "open": state != self.HYDRA_IDLE
                          and not (state == self.HYDRA_AIM and timer > tell)
                          and not ("_hy_guard" in self.addrs
                                   and mem[self.addrs["_hy_guard"]]),
                          # #1659: stuck after its bite or drawing back:
                          # harmless, the head a person punishes.
                          # #1909: or hanging open after its own attack.
                          "spent": state in (self.HYDRA_BACK, self.HYDRA_GAPE)})
            # hydra_huge_contact, in hero-centre space: a head at (hx, hy)
            # touches a centre in hx-3..hx+18, hy+1..hy+16. The tell (the
            # last HH_TELL aim frames, the head still over the hero) marks
            # the strike; a lunge marks its path to the depth in its timer.
            if state == self.HYDRA_AIM and timer <= tell:
                # #1659: the depth is locked as the tell starts (hh_depth),
                # so the tell marks the lunge's own box.
                depth = (mem[self.addrs["_hh_depth"] + i]
                         if "_hh_depth" in self.addrs else 128)
                y0, y1 = min(hy, depth) + 1, max(hy, depth) + 17
            elif state == self.HYDRA_STRIKING[0]:
                y0, y1 = min(hy, timer) + 1, max(hy, timer) + 17
            elif state == self.HYDRA_STRIKING[1]:
                y0, y1 = hy + 1, hy + 17
            else:
                continue
            self._hydra_hazards.append({"kind": "hydra_head", "x0": hx - 3,
                                        "y0": y0, "x1": hx + 19, "y1": y1,
                                        "delay": 0})
        core["hydra_heads"] = heads
        if heads:
            px, py = self._u16(mem, player + 9), self._u16(mem, player + 11)
            # #1659: a spent head first (it has bitten: open and harmless),
            # then any open one (a shot on a shut head is refused). An aiming
            # head is open too, but walking under it is walking into its
            # strike.
            near = min(heads, key=lambda h: (not h["spent"], not h["open"],
                                             abs(h["x"] - px) + abs(h["y"] - py)))
            core["hydra_target"] = (near["x"], near["y"])

    # #1583: the huge Golem's fists (golem_huge.c), 5 bytes each, the first two
    # in SCRATCH_GOLEM, the third and fourth (#1742) in the Sun Golem's own
    # state (golem_fuse.h, SUN_* below): x, y (16x16 mark, top-left), height, state, timer. A
    # player sees the fist hold still over its mark (the last 40 tracking
    # frames), the drop, the dust of the landing and the sweep along a row.
    # golem_huge_contact in hero-centre space (x+8, y+12) is the half-open box
    # fx-2..fx+19, fy+2..fy+19: a fist only hurts on the ground (#1874).
    GH_TRACK, GH_DROP, GH_LANDED, GH_SWEEP = 1, 2, 3, 5
    GH_LANDED_TICKS, GH_HURT_LANDED, GH_TELL = 36, 6, 40   # SG_FIST_TELL
    # golem_fuse.h: SS_FIST2, SS_FISTS, SS_FUSE_T / X / Y / DIR, and FU_AIM,
    # FU_CHARGE. test_golem_fists.py holds them to the header.
    SUN_FIST2, SUN_FISTS, SUN_FUSE_T, SUN_FUSE_X, SUN_FUSE_Y, SUN_FUSE_DIR = 45, 55, 63, 64, 65, 66
    FU_AIM, FU_CHARGE = 2, 3
    # golem_bears.h: the third fist as a bear, a 24x16 body. Its lunge is 32 px.
    GH_BEAR, BEAR_WALK, BEAR_REAR, BEAR_LUNGE, BEAR_LUNGE_PX = 8, 10, 11, 12, 4

    def _golem_bear(self, bx: int, by: int, fs: int, ft: int) -> list[dict[str, int]]:
        """What a player reads: its body while it walks, and once it rears up the
        lane it will cross, due when it comes down (golem_bears.c touches, in
        hero-centre space). Dropping, curled or winded it harms nobody."""
        state, delay, x0, x1 = fs & 0x7F, 0, bx, bx
        if state == self.BEAR_REAR:
            delay = ft
        if state in (self.BEAR_REAR, self.BEAR_LUNGE):
            far = self.BEAR_LUNGE_PX * (8 if state == self.BEAR_REAR else ft)
            x0, x1 = (bx, bx + far) if fs & 0x80 else (bx - far, bx)
        elif state != self.BEAR_WALK:
            return []
        return [{"kind": "fist", "x0": x0 - 1, "y0": by + 2, "x1": x1 + 26, "y1": by + 19,
                 "delay": delay}]

    def _fist_drop_reach(self) -> int:
        """How high (px) a dropping fist already hurts: golem_huge.c's
        golem_fist_hurts, or 0 where a fist hurts only once it has landed."""
        if not hasattr(self, "_drop_reach"):
            text = (Path(__file__).resolve().parents[1] / "src/game/golem_huge.c").read_text()
            rule = re.search(r"GH_DROP\)\s*return\s+f\[GH_FH\]\s*<=\s*(\d+)", text)
            self._drop_reach = int(rule.group(1)) if rule else 0
        return self._drop_reach

    # duel.h: what Solmar is doing, and whom he borrows from.
    DU_RAISE, DU_SWING, DU_CAST, DU_GLOW, DU_BURN = 3, 4, 9, 11, 12
    DK_SWORD, DK_CHARGE, DK_FAN, DK_BUBBLE, DK_STING = 0, 1, 2, 3, 4

    def _duel(self, mem) -> list[dict[str, int]]:
        """#1915: what a player reads in the Solmar duel, in hero-centre space
        (x+8, y+12): the dotted reach of his sword, his charge's lane, the marked
        spots of his magic, darts and bubbles, hanging bubbles, and the lanes of
        his Convergence. `delay` is what is left of the warning. His feathers and
        bolts are shots, seen as any others; the dots show the feathers' ways before."""
        a = self.addrs
        if "_duel_on" not in a or not mem[a["_duel_on"]]:
            return []
        st, t, face, x, y, kit = (mem[a["_duel_" + n]] for n in ("state", "t", "face", "x", "y", "kit"))
        out = []
        # Each warning is a new one, also where the last one stood: `id` keeps a
        # person's reaction from carrying over (HumanFilter.sight).
        told_now = st in (self.DU_RAISE, self.DU_CAST, self.DU_GLOW)
        was = getattr(self, "_duel_seen", (0, 0, 0, 0))
        n, bubbles = was[2], was[3]
        if told_now and (st != was[0] or t > was[1]):
            n += 1
            if st == self.DU_RAISE and kit == self.DK_BUBBLE:
                bubbles = n
        self._duel_seen = (st, t, n, bubbles)

        def box(x0, y0, x1, y1, delay, which=0):
            out.append({"kind": "duel", "x0": x0, "y0": y0, "x1": x1 + 1, "y1": y1 + 1,
                        "delay": max(0, delay), "id": which or n})
        cx, cy = x + 8, y + 12
        told = st == self.DU_RAISE
        if kit == self.DK_SWORD and st in (self.DU_RAISE, self.DU_SWING):
            d = t if told else 0
            if face == 1:
                box(cx - 4, cy - 28, cx + 28, cy + 28, d)
            elif face == 3:
                box(cx - 28, cy - 28, cx + 4, cy + 28, d)
            elif face == 2:
                box(cx - 28, cy - 4, cx + 28, cy + 28, d)
            else:
                box(cx - 28, cy - 28, cx + 28, cy + 4, d)
        if kit == self.DK_CHARGE and st in (self.DU_RAISE, self.DU_SWING):
            d = t if told else 0
            if face in (1, 3):
                box(cx if face == 1 else 0, cy - 12, 160 if face == 1 else cx, cy + 12, d)
            else:
                box(cx - 12, cy if face == 2 else 0, cx + 12, 136 if face == 2 else cy, d)
        # The last act's sword throws feathers, too; never on Easy.
        throws = kit == self.DK_SWORD and mem[a["_duel_act"]] == 2 and not mem[a["_run_state"] + 26]
        if (kit == self.DK_FAN or throws) and told:
            # The dots: each feather's way, reached at its 1.5 px a tick.
            n = 3 if throws else 2
            for f in range(-n, n + 1):
                turn = (mem[a["_duel_fan"]] + mem[a["_duel_step"]] * f) % 32 * math.pi / 16
                for k in range(1, 9):
                    px, py = x + 8 + math.sin(turn) * k * 12, y + 8 - math.cos(turn) * k * 12
                    if 8 < px < 152 and 8 < py < 128:
                        box(round(px) - 7, round(py) - 7, round(px) + 7, round(py) + 7, t + k * 8)
        for k in range(min(mem[a["_duel_marks"]], 3)):
            mx, my = mem[a["_duel_mark_x"] + k], mem[a["_duel_mark_y"] + k] + 2
            d = t if st in (self.DU_RAISE, self.DU_CAST) else 0
            if kit == self.DK_BUBBLE and st != self.DU_CAST:
                d = d + 48 if told else mem[a["_duel_bub_t"]] - 102
            box(mx - 13, my - 13, mx + 13, my + 13, d)
        for k in range(3):
            left = mem[a["_duel_bub_t"] + k]
            if 0 < left < 102:
                bx, by = mem[a["_duel_bub_x"] + k], mem[a["_duel_bub_y"] + k]
                box(bx - 10, by - 10, bx + 10, by + 10, 0, bubbles)
        if st in (self.DU_GLOW, self.DU_BURN):
            d = t if st == self.DU_GLOW else 0
            for lane, (dx, dy) in enumerate(((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1))):
                if lane != mem[a["_duel_gap"]]:
                    for k in range(1, 9):
                        box(x + 8 + dx * k * 10 - 8, y + 8 + dy * k * 10 - 8,
                            x + 8 + dx * k * 10 + 8, y + 8 + dy * k * 10 + 8, d)
        return out

    def _golem_giant(self, mem) -> list[dict[str, int]] | None:
        """#1742: the four fists fused. A player sees the giant follow their
        row at a side wall, hold still, then cross to the other wall: its lane
        is one long box (golem_charge.c giant_touches in hero-centre space),
        due when the aim runs out. None when the fists are apart."""
        a = self.addrs
        if "_sg_fuse" not in a or not mem[a["_sg_fuse"]]:
            return None
        phase, sun = mem[a["_sg_fuse"]], a["_sun_state"]
        if phase not in (self.FU_AIM, self.FU_CHARGE):
            return []                        # gathering, or stuck in the wall
        x, y = mem[sun + self.SUN_FUSE_X], mem[sun + self.SUN_FUSE_Y]
        end = 8 if mem[sun + self.SUN_FUSE_DIR] else (mem[a["_room_world_width"]] or 160) - 40
        return [{"kind": "fist", "x0": min(x, end) - 3, "y0": y + 2,
                 "x1": max(x, end) + 35, "y1": y + 33,
                 "delay": mem[sun + self.SUN_FUSE_T] if phase == self.FU_AIM else 0}]

    def _golem_fists(self, mem) -> list[dict[str, int]]:
        base = self._hydra_heads_at()
        if base is None or not any(
                h["giant"] and h["pattern"] == self.GOLEM_SKIN
                for h in getattr(self, "_last_hostiles", ())):
            return []
        giant = self._golem_giant(mem)
        out = giant or []
        sun = self.addrs.get("_sun_state")
        n = 0 if giant is not None else 2 if "_sg_fuse" not in self.addrs or sun is None \
            else max(2, min(4, mem[sun + self.SUN_FISTS]))
        for i in range(n):
            at = base + i * 5 if i < 2 else sun + self.SUN_FIST2 + (i - 2) * 5
            fx, fy, fh, fs, ft = (mem[at + k] for k in range(5))
            state = fs & 0x7F
            if state >= self.GH_BEAR:                    # #1908
                out += self._golem_bear(fx, fy, fs, ft)
                continue
            if state == self.GH_TRACK and ft <= self.GH_TELL:
                delay = ft + 3
            elif state == self.GH_DROP:
                delay = 0
            elif state == self.GH_LANDED and ft > self.GH_LANDED_TICKS - self.GH_HURT_LANDED:
                delay = 0
            elif state == self.GH_SWEEP:
                # The rest of its slide along the row, to the far edge.
                # #1874: a player sees it hold still first (ft ticks left).
                end = 8 if i & 1 else (mem[self.addrs["_room_world_width"]] or 160) - 24
                x0, x1 = (min(fx, end), max(fx, end) + 16)
                out.append({"kind": "fist", "x0": x0 - 2, "y0": fy + 2,
                            "x1": x1 + 3, "y1": fy + 19, "delay": ft})
                continue
            else:
                continue
            # A fist that hurts as it falls hits a hero above the landing box.
            reach = 0 if state == self.GH_LANDED else self._fist_drop_reach()
            out.append({"kind": "fist", "x0": fx - 2, "y0": fy - reach + 2,
                        "x1": fx + 19, "y1": fy + 19, "delay": delay})
        # The Golem's floor patches (meteor shadows, then their rubble): a
        # player sees the cracked shadow and steps off it. Feet space, the
        # tile box itself; delay is the warning left. _floor_patches (#1659)
        # reports painted patches for every Colossus; this adds the lead time.
        a = self.addrs
        if "_bf_kind" in a:
            for k in range(4):
                if not mem[a["_bf_kind"] + k]:
                    continue
                x0, y0 = mem[a["_bf_tx"] + k] * 8, mem[a["_bf_ty"] + k] * 8
                out.append({"kind": "floor", "x0": x0, "y0": y0,
                            "x1": x0 + mem[a["_bf_w"] + k] * 8,
                            "y1": y0 + mem[a["_bf_h"] + k] * 8,
                            "delay": mem[a["_bf_warn"] + k]})
        return out

    BRIAR_SKIN = 1
    BRIAR_RIPE = 2

    def _mark_briar_target(self, mem, hostiles: list[dict], player: int) -> None:
        """#1467: Briar Crown's crown is armour until it blooms, and a ripe
        bud on its hedge (a distinct tile on screen) is what opens it. While
        the crown is shut and a bud is ripe, give the crown hostile
        ``briar_target``, the nearest ripe bud's cell (top-left, 8x8)."""
        a = self.addrs
        if "_br_bloom" not in a:
            return
        core = next((h for h in hostiles
                     if h["giant"] and h["pattern"] == self.BRIAR_SKIN), None)
        if core is None:
            return
        if mem[a["_br_bloom"]]:
            core["briar_open"] = True            # the mouth gapes, on screen
            return
        buds = [(mem[a["_br_bud_x"] + k], mem[a["_br_bud_y"] + k]) for k in range(3)
                if mem[a["_br_bud_phase"] + k] == self.BRIAR_RIPE
                and mem[a["_br_bud_x"] + k] != 0xFF]
        if not buds:
            return
        px, py = self._u16(mem, player + 9), self._u16(mem, player + 11)
        buds.sort(key=lambda b: abs(b[0] * 8 - px) + abs(b[1] * 8 - py))
        # #1724: every ripe bud, nearest first: the nearest may have no lane.
        core["briar_buds"] = [(bx * 8, by * 8) for bx, by in buds]
        core["briar_target"] = core["briar_buds"][0]

    KILN_SKIN = 2
    KC_SMOKE = 2
    KM_BACKDRAFT = 2

    def _kiln_charges(self, mem, count: int) -> list[dict]:
        """#1753: the ground a rattling or charging Kilnback is about to cross
        (kiln_pack.c, cinder_chain_tick), in hero-centre space, with the
        frames until it starts. A player reads the same from the rattle and
        the line-up. Nothing while the pack is still forming up."""
        a = self.addrs
        drill, t = mem[a["_cinder_pattern"]], mem[a["_cinder_timer"]]
        easy = mem[a["_run_state"] + 26]
        if t >= 120 or (drill < 6 and t < 28):
            return []
        go = 76 if easy else 64
        hero = mem[a["_player"] + 9]
        out = []
        for i in range(count):
            x, y = mem[a["_cinder_pack_x"] + i], mem[a["_cinder_pack_y"] + i]
            gx, gy = mem[a["_kp_gx"] + i], mem[a["_kp_gy"] + i]
            delay = 0
            if drill == 6:
                u = t - 14 * i
                if u < 24 or (easy and i == 4):
                    continue
                if u < 38:                       # it rattles over the column
                    delay, gy = 38 - u, 128 - gy
            elif t < go:
                delay = go - t
                if drill == 4:
                    gx = 200 if x < hero else 8
                else:
                    gx = hero
            if (x, y) == (gx, gy):
                continue
            out.append({"kind": "kiln_charge", "delay": delay,
                        "x0": min(x, gx) + 1, "x1": max(x, gx) + 15,
                        "y0": min(y, gy) + 4, "y1": max(y, gy) + 18})
        return out

    def _solid_body(self, mem, hostiles: list[dict]) -> list[dict[str, int]]:
        """#1828: Rimeweaver, Bogheart and the Sun Golem's torso are walls,
        and running into one costs a heart (boss_touch.c boss_touch_solid).
        They used to be free, and the pilot leaned on them: a whole Golem
        fight went by against its flank. A player sees the body, and whether
        it lies open (then it does not hurt). The box is the cart's, in
        hero-centre space: the statue box and the pixel it holds a hero off by."""
        a = self.addrs
        core = next((h for h in hostiles if h["giant"]
                     and h["pattern"] in (self.WYRM_SKIN, self.BOG_SKIN, self.GOLEM_SKIN)), None)
        if core is None or "_reach_queue" not in a:
            return []
        soft = {self.WYRM_SKIN: ("_wy_open", "_wy_sunk", "_wy_dead"),
                self.BOG_SKIN: ("_bog_open", "_bog_dead", "_bog_doom"),
                self.GOLEM_SKIN: ("_sg_open", "_sg_fuse", "_sg_mode")}[core["pattern"]]
        if any(s not in a or mem[a[s]] for s in soft):
            return []
        if core["pattern"] == self.WYRM_SKIN and mem[a["_wy_mode"]] == 12:    # WM_DOOM
            return []
        g = a["_reach_queue"] + 646                    # SCRATCH_GOLEM (spawn_reach.h)
        x, y, w, h = (mem[g + k] * 8 for k in (15, 16, 17, 18))
        if not w:
            return []
        return [{"kind": "solid", "x0": x - 6, "x1": x + w + 7,
                 "y0": y - 4, "y1": y + h + 5, "delay": 0}]

    # boss_touch.c sprite_box, by skin: x, width, y, height from the core.
    SPRITE_BODY = {1: (3, 26, 4, 17), 5: (7, 20, 2, 26), 8: (2, 30, 4, 22)}

    def _sprite_body(self, mem, hostiles: list[dict]) -> list[dict[str, int]]:
        """#1828: Briar's crown, Duskharrow and The Unnamer hurt where they
        are drawn. Only a 13 px corner of them used to, and the pilot walked
        through Duskharrow's robe. Not the open crown, nor a folded reaper.
        In hero-centre space (the cart tests the hero's middle 6x6)."""
        a = self.addrs
        core = next((h for h in hostiles if h["giant"]
                     and h["pattern"] in self.SPRITE_BODY), None)
        if core is None or not mem[a["_procgen_current_room_is_boss"]]:
            return []
        if core["pattern"] == 1 and "_br_bloom" in a and mem[a["_br_bloom"]]:
            return []
        if core["pattern"] == 5 and "_reaper_loaded" in a and mem[a["_reaper_loaded"]] >= 4:
            return []
        x, w, y, h = self.SPRITE_BODY[core["pattern"]]
        return [{"kind": "body", "x0": core["x"] + x - 2, "x1": core["x"] + x + w + 3,
                 "y0": core["y"] + y - 2, "y1": core["y"] + y + h + 3, "delay": 0}]

    def _camp_lob(self, mem) -> list[dict[str, int]]:
        """#1996: the ring a mini-boss (#1928) or the Sun Golem and the Blood
        Hydra put on a spot the hero has kept to: drawn round its middle from
        the first tick, then a 14x14 strike there when miniboss_lob_t runs
        out. In hero-centre space, against the hero box x+5..x+11, y+9..y+15.
        A "mark", so a person sees it after their reaction time."""
        a = self.addrs
        if "_miniboss_lob_t" not in a or not mem[a["_miniboss_lob_t"]]:
            return []
        x, y = mem[a["_miniboss_lob_x"]], mem[a["_miniboss_lob_y"]]
        return [{"kind": "mark", "x0": x - 9, "x1": x + 10, "y0": y - 9, "y1": y + 10,
                 "delay": mem[a["_miniboss_lob_t"]]}]

    def _area_strike(self, mem, hostiles: list[dict]) -> list[dict[str, int]]:
        """#1872: the ring The Unnamer marks where the hero stood (boss_phase.c
        area_tick), 48 ticks before it strikes an 18 px circle. The pilot never
        saw it, and both tiers were hit alike. In hero-centre space. Harkstone
        has the same ring, 32 ticks long; the pilot does not see his yet."""
        a = self.addrs
        if ("_boss_area_armed" not in a or not mem[a["_procgen_current_room_is_boss"]]
                or not mem[a["_boss_area_armed"]]
                or not any(h["giant"] and h["pattern"] == 8 for h in hostiles)):
            return []
        x, y = mem[a["_boss_area_x"]], mem[a["_boss_area_y"]]
        return [{"kind": "mark", "x0": x - 17, "x1": x + 18, "y0": y - 17, "y1": y + 18,
                 "delay": max(0, 96 - mem[a["_boss_phase_clock"]])}]

    # harkstone.h: the core's anchor in each well.
    HARK_WELLS = ((24, 48), (96, 32), (176, 72))

    def _harkstone(self, mem, hostiles: list[dict]) -> list[dict[str, int]]:
        """#1766: Harkstone's shut stone costs a half-heart on every face
        (harkstone_contact), and the pilot leaned on it: about 80% of its
        damage, and no wins at all. A player sees the stone go blue, and blink
        before it shuts: it is a hazard while it is shut or about to be. The
        well it jumps to next cracks for its last 56 ticks: that one too. The
        Choir's bodies do not hurt to touch. Boxes in hero-centre space."""
        a = self.addrs
        if "_hk_well" not in a or not mem[a["_procgen_current_room_is_boss"]]:
            return []
        core = next((h for h in hostiles if h["giant"] and h["pattern"] == 0
                     and (h["x"], h["y"]) in self.HARK_WELLS), None)
        well = mem[a["_hk_well"]]
        if core is None or well > 2 or mem[a["_boss_act"]] == 2:
            return []
        out = []
        for k in (well, (well + 1) % 3):
            # HK_CLOSE_WARN: the first of the blinks before it shuts.
            if k == well and mem[a["_hk_window"]] >= 24:
                continue
            delay = 0 if k == well else core["vx"] & 0xFF
            if k != well and delay > 56:         # HK_CRACK_TICKS
                continue
            x, y = self.HARK_WELLS[k]        # the 48x48 body is 8 px up and left
            out.append({"kind": "harkstone", "x0": x - 15, "x1": x + 47,
                        "y0": y - 13, "y1": y + 45, "delay": delay})
        return out

    def _kiln_box(self, mem):
        """The Kiln King's 64x48 body top-left (world px), or None."""
        a = self.addrs
        if "_kiln_on" not in a or not mem[a["_kiln_on"]]:
            return None
        return mem[a["_kiln_tx"]] * 8, mem[a["_kiln_ty"]] * 8

    def _mark_kiln_target(self, mem, hostiles: list[dict], player: int) -> None:
        """#1480: the Kiln King's anchor sits on its firebox door and takes
        hits only while the door is open; its other bricks are armour, but a
        shot into a smoking chimney chokes it (three choked: the door blows
        open). Give the Colossus hostile ``kiln_target`` = (x, y, hitbox):
        the open door, else the nearest smoking chimney mouth, else the shut
        door (wait in front of it). The shut kiln is kept as a hostile: its
        anchor lacks EF_ON_SCREEN, which would read as vanished."""
        box = self._kiln_box(mem)
        if box is None:
            return
        core = next((h for h in hostiles
                     if h["giant"] and h["pattern"] == self.KILN_SKIN), None)
        if core is None:
            return
        a = self.addrs
        bx, by = box
        core["on_screen"] = True
        core["kiln_box"] = box
        core["kiln_open"] = bool(mem[a["_kiln_door"]])
        # A backdraft staggers the kiln: its whole brick below the chimney
        # band takes hits (kiln.c armor), so aim at the nearest brick.
        core["kiln_soft"] = mem[a["_kiln_mode"]] == self.KM_BACKDRAFT
        if core["kiln_soft"]:
            cx = self._u16(mem, player + 9) + 8
            cy = self._u16(mem, player + 11) + 12
            tx = min(max(cx, bx + 4), bx + 59) - 7
            ty = min(max(cy, by + 12), by + 45) - 7
            core["kiln_target"] = (min(max(tx, bx + 4), bx + 45),
                                   min(max(ty, by + 12), by + 31), 0xFF)
            return
        if core["kiln_open"]:
            core["kiln_target"] = (core["x"], core["y"], 0xFF)
            return
        smoking = [k for k in range(3) if mem[a["_kiln_chim"] + k] == self.KC_SMOKE]
        if smoking:
            px = self._u16(mem, player + 9)
            k = min(smoking, key=lambda c: abs(bx + 10 + 15 * c - px))
            # kiln.c armor(): chimney k catches shots at x 10+15k..25+15k,
            # above the brick line (y < 12).
            core["kiln_target"] = (bx + 10 + 15 * k, by + 1, 0xEA)
            return
        core["kiln_target"] = (core["x"], core["y"], 0xFF)

    WYRM_SKIN = 3

    def _mark_wyrm_target(self, mem, hostiles: list[dict], player: int) -> None:
        """#1505: the Frost Wyrm's body is armour; its head opens when a bite
        misses (fangs in the ice) or a throat shot chokes the inhale, and in
        the whiteout only its eyes take hits. Give the core hostile
        ``wyrm_target``, the state a player reads off the screen: the body's
        top-left px, the move (frost_wyrm.h WM_*), whether the head is open,
        and while it is under the ice the left eye's px (else None)."""
        a = self.addrs
        if "_wy_dead" not in a or mem[a["_wy_dead"]]:
            return
        core = next((h for h in hostiles
                     if h["giant"] and h["pattern"] == self.WYRM_SKIN), None)
        if core is None:
            return
        eyes = ((mem[a["_wy_eye_x"]], mem[a["_wy_eye_y"]])
                if mem[a["_wy_sunk"]] else None)
        core["wyrm_target"] = {
            "x": mem[a["_wy_tx"]] * 8, "y": mem[a["_wy_ty"]] * 8,
            "mode": mem[a["_wy_mode"]], "open": bool(mem[a["_wy_open"]]),
            "eyes": eyes,
            # The icicle marks on the floor (each falls when its ticks run out).
            "icicles": [(mem[a["_wy_ic_x"] + k], mem[a["_wy_ic_y"] + k])
                        for k in range(3) if mem[a["_wy_ic_t"] + k]],
            "icicle_ticks": [(mem[a["_wy_ic_x"] + k], mem[a["_wy_ic_y"] + k],
                              mem[a["_wy_ic_t"] + k])
                             for k in range(3) if mem[a["_wy_ic_t"] + k]],
        }

    @staticmethod
    def _wyrm_icicles(hostiles: list[dict]) -> list[dict[str, int]]:
        """#1628: the Frost Wyrm's icicle marks as hazards. frost_wyrm.c
        icicles_tick hits a hero whose centre is within 8 px of a mark on
        both axes, the tick its count runs out (``delay``, ticks to go). The
        evade layer did not see them: a walk out past the eyes' contact box
        scored worse than standing on a mark, so it stood there 12 frames
        before its freeze cap let the step through."""
        core = next((h for h in hostiles if h.get("wyrm_target")), None)
        if core is None:
            return []
        return [{"kind": "icicle", "x0": mx - 8, "y0": my - 8, "x1": mx + 9,
                 "y1": my + 9, "delay": t - 1}
                for mx, my, t in core["wyrm_target"]["icicle_ticks"]]

    @staticmethod
    def _bog_spores(hostiles: list[dict]) -> list[dict[str, int]]:
        """#1766: Bogheart's spore marks as hazards, as the Wyrm's icicles.
        bogheart.c spores_tick hits a hero whose centre is within 9 px of a
        mark on both axes, the tick its count runs out. Unseen by the evade
        layer, they were nine hits in ten: among Act III's pools it vetoed
        the step off a mark, and in Act IV the pilot left one and walked
        back under it."""
        core = next((h for h in hostiles if h.get("bog_target")), None)
        if core is None:
            return []
        return [{"kind": "spore", "x0": mx - 9, "y0": my - 9, "x1": mx + 10,
                 "y1": my + 10, "delay": t - 1}
                for mx, my, t in core["bog_target"]["spore_ticks"]]

    # bog_roots.h: the ticks of warning after the cracks' stage, and how near
    # the hero a strand is listed (px; the rest cannot be reached in time).
    BOG_SAP, BOG_SAP_EASY, WEB_NEAR = 32, 48, 48

    def _bog_web(self, mem, hostiles: list[dict]) -> list[dict[str, int]]:
        """#1905: the strands of Bogheart's root web near the hero, as boxes
        for the hero's centre (bog_roots.c touch: feet x + 5..x + 10, y + 10..
        y + 13), and the ticks until they burst. As a player sees it: a crack
        only once it is drawn, and once the web withers only the strand that
        stays (bit 7 of its x)."""
        a = self.addrs
        core = next((h for h in hostiles if h.get("bog_target")), None)
        stage = mem[a["_br_stage"]] if "_br_stage" in a else 0
        if core is None or not stage:
            return []
        left = mem[a["_web_t"]]
        easy = mem[a["_run_state"] + 26] if "_run_state" in a else 0
        delay = 0 if stage >= 3 else left + (0 if stage == 2 else
                                             self.BOG_SAP_EASY if easy else self.BOG_SAP)
        n = mem[a["_br_drawn"]] if stage == 1 else mem[a["_br_n"]]
        px = mem[a["_player"] + 9] + 8
        py = mem[a["_player"] + 11] + 12
        out = []
        for i in range(n):
            x = mem[a["_web_x"] + i]
            if stage > 3 and not x & 128:
                continue
            x, y = (x & 31) * 8, (mem[a["_web_yk"] + i] & 15) * 8
            if abs(x + 4 - px) <= self.WEB_NEAR and abs(y + 4 - py) <= self.WEB_NEAR:
                out.append({"kind": "root", "x0": x - 2, "y0": y - 1, "x1": x + 11,
                            "y1": y + 10, "delay": delay})
        return out

    BOG_SKIN = 4

    def _body_shut(self, mem, core: dict) -> bool:
        """The shut bodies that turn a MAX away (will_maxfx.c body_shut):
        wyrm_shut, bog_shut, hydra_shut, briar_shut, unnamer_shut. The level stays banked, so
        trying again only holds the hero in place. A player sees each body
        open: the head lies in the ice, the valve and the crown open, a head
        rises. Harkstone turns it away too and is left out on purpose: waiting
        there cost wins (skilled 65 -> 52 of 80)."""
        a, skin = self.addrs, core["pattern"]
        if not mem[a["_procgen_current_room_is_boss"]]:
            return False
        if skin == self.WYRM_SKIN and "_wy_open" in a:
            return not mem[a["_wy_open"]]
        if skin == self.BOG_SKIN and "_bog_open" in a:
            return not mem[a["_bog_open"]]
        if skin == self.HYDRA_SKIN and "hydra_heads" in core:
            tide = mem[a["_reach_queue"] + self.DOOM_OFS]      # SCRATCH_DOOM[0]
            return not (tide or any(h["open"] for h in core["hydra_heads"]))
        if skin == 1 and "_br_bloom" in a:
            return not mem[a["_br_bloom"]]
        if skin == 8 and "_rf_state" in a:
            return 2 <= mem[a["_rf_state"]] <= 4      # his Refusal's ring (#1910)
        return False

    def _bog_live(self, mem) -> bool:
        a = self.addrs
        if "_bog_dead" not in a or mem[a["_bog_dead"]]:
            return False
        idx = mem[a["_large_boss_index"]]
        return idx < 32 and mem[a["_entities"] + idx * 28 + 19] == self.BOG_SKIN

    def _mark_bog_target(self, mem, hostiles: list[dict]) -> None:
        """#1575: Bogheart's bark is armour; its valve (the core's spot) opens
        on the slack after each thump and wide in a gasp. Give the core
        hostile ``bog_target``, the state a player reads off the screen: the
        beat (bogheart.h BM_*), whether the valve is open, the sap bladders
        (top-left px and stage, 3 ripe) and the spore marks."""
        a = self.addrs
        if "_bog_dead" not in a or mem[a["_bog_dead"]]:
            return
        core = next((h for h in hostiles
                     if h["giant"] and h["pattern"] == self.BOG_SKIN), None)
        if core is None:
            return
        core["bog_target"] = {
            "vx": core["x"] + 4, "vy": core["y"] + 8,
            # The hero's top row right under the valve: the bark stops it.
            "foot": core["y"] + 13,
            "mode": mem[a["_bog_mode"]], "open": bool(mem[a["_bog_open"]]),
            "bladders": [(mem[a["_bog_bl_x"] + k] * 8, mem[a["_bog_bl_y"] + k] * 8,
                          mem[a["_bog_bl"] + k]) for k in range(4) if mem[a["_bog_bl"] + k]],
            "spores": [(mem[a["_bog_sp_x"] + k], mem[a["_bog_sp_y"] + k])
                       for k in range(3) if mem[a["_bog_sp_t"] + k]],
            "spore_ticks": [(mem[a["_bog_sp_x"] + k], mem[a["_bog_sp_y"] + k],
                             mem[a["_bog_sp_t"] + k])
                            for k in range(3) if mem[a["_bog_sp_t"] + k]],
        }

    def _hexa_live_limbs(self, mem) -> list[tuple[int, int, int]]:
        """(index, top-left x, top-left y) of every Hexa head that hurts to
        touch: not one that is out, nor the open one (#1818)."""
        a = self.addrs
        if "_hexa_boss_active" not in a or not mem[a["_hexa_boss_active"]]:
            return []
        live = []
        for i in range(5):
            if (mem[a["_hexa_limb_state"] + i] == self.HEXA_LIMB_BROKEN
                    or mem[a["_hexa_head_open"]] == i):
                continue
            x = self.HEXA_LIMB_X[i] + self._i8(mem[a["_hexa_limb_ox"] + i])
            y = self.HEXA_LIMB_Y[i] + self._i8(mem[a["_hexa_limb_oy"] + i])
            live.append((i, x, y))
        return live

    def _hexa_coil_cells(self, mem) -> list[dict[str, int]]:
        """#1300 step 4: the lit coil wave, one box per run of cells, in the
        feet-point space hazard_score uses. A warning is a delayed hazard."""
        a = self.addrs
        if "_hexa_coil_phase" not in a or not mem[a["_hexa_boss_active"]]:
            return []
        state = mem[a["_hexa_coil_phase"]]
        if state not in (self.HEXA_COIL_WARN, self.HEXA_COIL_HOT):
            return []
        ofs, runs = _hexa_coil_runs()
        out = []
        for k in range(4):
            seg = mem[a["_reach_queue"] + self.HEXA_COIL_SEGS + k]
            if not seg or seg > len(ofs) - 1:
                continue
            for r in range(ofs[seg - 1], ofs[seg]):
                y, x, n = runs[r * 3:r * 3 + 3]
                out.append({"kind": "coil", "x0": x * 8, "y0": y * 8,
                            "x1": (x + n) * 8, "y1": y * 8 + 8,
                            "delay": 0 if state == self.HEXA_COIL_HOT else 1})
        return out

    def _hexa_mark_cells(self, mem) -> list[dict[str, int]]:
        """#1300 step 5: a slam's square or the tail's band (minus its safe
        lane) while it warns or burns, as feet-point boxes."""
        a = self.addrs
        if "_hexa_area_box" not in a or not mem[a["_hexa_boss_active"]]:
            return []
        state = mem[a["_hexa_coil_phase"]]
        if state not in (self.HEXA_COIL_WARN, self.HEXA_COIL_HOT):
            return []
        x0, y0, x1, y1, g0, g1 = (mem[a["_hexa_area_box"] + k] for k in range(6))
        if x0 == 0xFF or mem[a["_hexa_area_kind"]] == 0:
            return []
        spans = [(x0, x1)] if g0 > g1 else [(x0, g0 - 1), (g1 + 1, x1)]
        delay = 0 if state == self.HEXA_COIL_HOT else 1
        return [{"kind": "mark", "x0": lo * 8, "y0": y0 * 8,
                 "x1": (hi + 1) * 8, "y1": (y1 + 1) * 8, "delay": delay}
                for lo, hi in spans if lo <= hi]

    # #1621: the Doom Strike (boss_doom.c, #1577). Its state is SCRATCH_DOOM
    # = reach_queue + 614, leased to boss rooms only (spawn_reach.h), so no
    # other room reads it. D[0] state, D[1] ticks left, D[2] the omen's
    # length, D[3] safe rectangles, D[4 + 4i] tx, ty, w, h (tiles). A hero is
    # safe when the feet cell ((x + 8) >> 3, (y + 12) >> 3) is in one.
    # Nothing clears these bytes on a boss-room build (only a doom boss's
    # spawn does), and other borrowers leave values there (the Kite Kennel,
    # the Riftwild fit maps). So an omen is
    # believed only when every field is one boss_doom_begin_len can write.
    DOOM_OFS = 614
    DOOM_OMEN = 1
    DOOM_SAFE_MAX = 3
    DOOM_SAFE_SIDE = 7
    DOOM_OMEN_TICKS = 150

    def _doom(self, mem) -> dict[str, Any] | None:
        a = self.addrs
        if ("_reach_queue" not in a or "_procgen_current_room_is_boss" not in a
                or not mem[a["_procgen_current_room_is_boss"]]):
            return None
        # #1586: a lane shut in Hexa's sanctum widens her one rectangle.
        side = 31 if "_hexa_boss_active" in a and mem[a["_hexa_boss_active"]] \
            else self.DOOM_SAFE_SIDE
        d = a["_reach_queue"] + self.DOOM_OFS
        if mem[d] != self.DOOM_OMEN:
            return None
        left, length, n = mem[d + 1], mem[d + 2], mem[d + 3]
        if (not 1 <= n <= self.DOOM_SAFE_MAX or length < self.DOOM_OMEN_TICKS
                or not 1 <= left <= length):
            return None
        room_w = (mem[a["_room_world_width"]] or 160) >> 3
        room_h = (mem[a["_room_world_height"]] or 128) >> 3
        rects = [tuple(mem[d + 4 + 4 * i + k] for k in range(4)) for i in range(n)]
        if not all(1 <= w <= side and 1 <= h <= side
                   and x + w <= room_w and y + h <= room_h for x, y, w, h in rects):
            return None
        return {"left": left, "length": length, "rects": rects}

    # #1621: Briar Crown's Bramble Creep (briar_bar.c). A band grows from a
    # wall, BB_CREEP_ALONG cells along it and up to BB_CREEP_DEEP deep, as
    # dry twigs for BB_CREEP_WARN frames (Easy x1.5) and then as live thorn
    # that bites the hero whose feet cell is in it. Its first cell and depth
    # are static in the cart, so they are rebuilt here as creep_start does,
    # from bb_side and the hero's feet when the band starts; a band already
    # running when observation began is the whole wall strip at full depth.
    # The warning is timed in loop passes (_loop_frame_counter), as the
    # crown counts it: qa_sweep ticks the emulator itself, so episode_frames
    # does not move there.
    BB_CREEPS = 2
    BB_CREEP_ALONG = 10
    BB_CREEP_DEEP = 6
    BB_CREEP_WARN = 48
    BBC_NONE, BBC_WARN, BBC_GROW, BBC_HOLD = 0, 1, 2, 3

    def _bramble_bands(self, mem) -> list[dict[str, int]]:
        a = self.addrs
        if "_bb_phase" not in a or "_bb_side" not in a:
            return []
        # Briar's fight only: bb_phase is cleared at its spawn and kill, so a
        # hero who fell mid-creep leaves it set for a later run's boss room.
        if ("_procgen_current_room_is_boss" not in a
                or not mem[a["_procgen_current_room_is_boss"]]
                or "_serpent_tail_active" not in a
                or not mem[a["_serpent_tail_active"]]):
            self._bb_bands = [None, None]
            self._bb_seen_idle = [False, False]
            return []
        at_w = (mem[a["_room_world_width"]] or 160) >> 3
        at_h = (mem[a["_room_world_height"]] or 128) >> 3
        player = a["_player"]
        hx = ((self._u16(mem, player + 9) + 8) & 0xFF) >> 3
        hy = ((self._u16(mem, player + 11) + 12) & 0xFF) >> 3
        easy = bool(mem[a["_run_state"] + 26])
        warn = self.BB_CREEP_WARN + (self.BB_CREEP_WARN >> 1 if easy else 0)
        now = self._u16(mem, a["_loop_frame_counter"])
        out = []
        for k in range(self.BB_CREEPS):
            ph = mem[a["_bb_phase"] + k]
            side = mem[a["_bb_side"] + k] & 3
            band = self._bb_bands[k]
            if ph == self.BBC_NONE:
                self._bb_bands[k] = None
                continue
            if band is None or band["side"] != side:
                along_n = at_w if side < 2 else at_h
                if ph == self.BBC_WARN and band is None and self._bb_seen_idle[k]:
                    h = hx if side < 2 else hy
                    d = (hy - 1, at_h - 2 - hy, hx - 1, at_w - 2 - hx)[side]
                    deep = max(3, min(self.BB_CREEP_DEEP, d + 2))
                    a0 = h - self.BB_CREEP_ALONG // 2 if h > self.BB_CREEP_ALONG // 2 + 1 else 1
                    if a0 + self.BB_CREEP_ALONG > along_n - 1:
                        a0 = along_n - 1 - self.BB_CREEP_ALONG
                    # One cell of slack all round: the hero may have crossed
                    # a cell between creep() and this observation.
                    lo, hi, deep = a0 - 1, a0 + self.BB_CREEP_ALONG + 1, deep + 1
                else:
                    deep, lo, hi = self.BB_CREEP_DEEP, 1, along_n - 1
                band = {"side": side, "deep": deep, "lo": lo, "hi": hi,
                        "start": now}
                self._bb_bands[k] = band
            if ph not in (self.BBC_WARN, self.BBC_GROW, self.BBC_HOLD):
                continue                        # receding: the bite is over
            deep, lo, hi = band["deep"], band["lo"], band["hi"]
            if side == 0:
                cells = (lo, 1, hi, 1 + deep)
            elif side == 1:
                cells = (lo, at_h - 1 - deep, hi, at_h - 1)
            elif side == 2:
                cells = (1, lo, 1 + deep, hi)
            else:
                cells = (at_w - 1 - deep, lo, at_w - 1, hi)
            x0, y0, x1, y1 = cells
            delay = (max(0, warn - ((now - band["start"]) & 0xFFFF))
                     if ph == self.BBC_WARN else 0)
            # Feet-cell test, in the hero-centre space hazard_score uses.
            out.append({"kind": "thorn", "x0": x0 * 8, "y0": y0 * 8,
                        "x1": x1 * 8, "y1": y1 * 8, "delay": delay})
        for k in range(self.BB_CREEPS):
            self._bb_seen_idle[k] = mem[a["_bb_phase"] + k] == self.BBC_NONE
        return out

    def _hazards(self, mem) -> list[dict[str, int]]:
        """On-screen boss threats that are not entities (#202).

        The Serpent's tail and the Cinder pack's Kilnbacks and floor brands
        live in their own WRAM arrays, so ``hostiles`` showed only the
        anchor body and a pilot walked into parts it could not see. Each
        rectangle is in hero-centre space (x+8, y+12), half-open, exactly
        the box the cartridge tests; ``delay`` counts down a fire pool's
        visible warning ring (0 = burning). All of it is drawn on screen.
        """
        out: list[dict[str, int]] = []
        a = self.addrs
        if "_serpent_tail_active" in a and mem[a["_serpent_tail_active"]]:
            count = mem[a["_serpent_tail_visible"]]
            total = mem[a["_serpent_tail_count"]]
            if total and count >= total:
                count = total - 1
            if "_br_wither" in a and mem[a["_br_wither"]]:
                # #1467: Briar Crown's withered hedge never lashes.
                count = min(count, mem[a["_br_wither"]] - 1)
            # #1726: the neck a burst stretches thin neither lashes nor walls.
            neck = mem[a["_br_stretch"]] if "_br_stretch" in a else 0
            for i in range(1 + neck, count + 1):
                tx = (mem[a["_serpent_tail_x"] + i] & 0xF8) + 4
                ty = (mem[a["_serpent_tail_y"] + i] & 0xF8) + 4
                out.append({"kind": "tail", "x0": tx - 7, "y0": ty - 7,
                            "x1": tx + 8, "y1": ty + 8, "delay": 0})
        kiln = self._kiln_box(mem)
        if kiln is not None:
            # #1480: kiln.c body_touches_player, hero-centre space.
            kx, ky = kiln
            out.append({"kind": "kiln", "x0": kx + 4, "y0": ky + 12,
                        "x1": kx + 60, "y1": ky + 46, "delay": 0})
        if "_cinder_pack_active" in a and mem[a["_cinder_pack_active"]]:
            phase = mem[a["_cinder_phase"]]
            if phase != 2:
                count = mem[a["_cinder_pack_alive"]] if phase == 0 else 5
                for i in range(min(count, 5)):
                    kx = mem[a["_cinder_pack_x"] + i]
                    ky = mem[a["_cinder_pack_y"] + i]
                    out.append({"kind": "kilnback", "x0": kx + 1, "y0": ky + 4,
                                "x1": kx + 15, "y1": ky + 18, "delay": 0})
                if phase == 0 and "_kp_gx" in a and mem[a["_cinder_pattern"]] >= 4:
                    out.extend(self._kiln_charges(mem, min(count, 5)))
        # #1575: Bogheart's Act III flood lays the same pools. Only these two
        # fights own those boss_overlay bytes (Briar's tail spans them).
        if ("_cinder_pack_active" in a and mem[a["_cinder_pack_active"]]) or self._bog_live(mem):
            for i in range(8):
                if not mem[a["_cinder_fire_ttl"] + i]:
                    continue
                x0 = (mem[a["_cinder_fire_tx"] + i] << 3) + 2
                y0 = (mem[a["_cinder_fire_ty"] + i] << 3) + 2
                span = (mem[a["_cinder_fire_size"] + i] << 3) - 4
                out.append({"kind": "brand", "x0": x0, "y0": y0,
                            "x1": x0 + span, "y1": y0 + span,
                            "delay": mem[a["_cinder_fire_delay"] + i]})
        # #839: an unbroken Hexa limb is body contact (hexa_touches_player:
        # hero box x+5..x+11, y+9..y+15 against the limb's 16x16). In
        # hero-centre space that is the half-open box below. Without it a
        # pilot aiming at a limb walked into the one it was aiming at.
        # #1300 step 4: the box is 24x24 on the limb's centre (lx + 8).
        for _, lx, ly in self._hexa_live_limbs(mem):
            half = self.HEXA_LIMB_HALF
            out.append({"kind": "limb", "x0": lx + 8 - half - 2,
                        "y0": ly + 8 - half - 2, "x1": lx + 8 + half + 3,
                        "y1": ly + 8 + half + 3, "delay": 0})
        out.extend(self._hexa_coil_cells(mem))
        out.extend(self._bramble_bands(mem))
        out.extend(self._hexa_mark_cells(mem))
        # #1391: the huge Hydra's heads in their tell and strike, from
        # _mark_hydra_target (observe calls it first).
        out.extend(getattr(self, "_hydra_hazards", ()))
        out.extend(self._golem_fists(mem))
        out.extend(self._duel(mem))
        out.extend(self._camp_lob(mem))
        if self.report_fold_cells:
            out.extend(self._fold_cells(mem))
        out.extend(self._room_trap_cells(mem))
        return out

    # #1495: room traps the cartridge draws on the BG map. A fault line's
    # crack (trap_fault.c) is BG-only, so the tile grid never shows it, and
    # a thorn bloom's ring (trap_thorn.c) borrows the walkable Riftwild snow
    # id. Both live in reach_queue scratch, which boss arenas reuse: read
    # them only in a dungeon room that is not a boss room.
    TRAP_OFS, MAGMA_COUNT_OFS, THORN_OFS = 642, 667, 608
    TRAP_KIND_MASK, TRAP_KIND_FAULT = 0xB0, 0x90
    FAULT_WARN_MIN, FAULT_CRAWL_STEP = 64, 2
    FAULT_ST_WEST, FAULT_ST_HIT, FAULT_ST_CRAWLED = 0x04, 0x08, 0x40
    THORN_MARK, THORN_STEPS = 0x81, 7
    THORN_STEP_RADIUS = (0, 0, 1, 2, 3, 2, 1)

    def _room_trap_cells(self, mem) -> list[dict[str, int]]:
        a = self.addrs
        if ("_reach_queue" not in a or "_procgen_current_room_is_boss" not in a
                or mem[a["_procgen_current_room_is_boss"]]
                or mem[a["_run_state"] + 17]):
            return []
        return (self._fault_cells(mem) + self._thorn_cells(mem)
                + self._pendulum_cells(mem) + self._wheel_cells(mem)
                + self._sink_cells(mem) + self._guardian_cells(mem))

    # #1923: trap_sentry.h. The state is two bytes a field, one a guardian: tile
    # x, y, heading or mark x, phase, timer, line length or mark y.
    GUARD_OFS, GUARD_LOCK, GUARD_FIRE = 627, 1, 3
    GUARD_TELL, GUARD_TELL_EASY, GUARD_FLY, GUARD_RADIUS, GUARD_HALF = 40, 56, 32, 12, 8

    def _guardian_cells(self, mem) -> list[dict[str, int]]:
        """What a player sees coming: Glarestone's flashing line and its beam,
        Cragmortar's ring. In hero-centre space, delay = frames until it hurts."""
        a = self.addrs
        if "_trap_sentry_count" not in a:
            return []
        q, run = a["_reach_queue"] + self.GUARD_OFS, a["_run_state"]
        lob = mem[run + 11] >= 4 and mem[q] & 2
        tell = self.GUARD_TELL_EASY if mem[run + 26] == 1 else self.GUARD_TELL
        out = []
        for i in range(min(mem[a["_trap_sentry_count"]], 2)):
            x, y, head, phase, timer, aim = (mem[q + 2 * f + i] for f in range(6))
            if phase not in (self.GUARD_LOCK, self.GUARD_FIRE):
                continue
            left = max(0, tell - timer) if phase == self.GUARD_LOCK else 0
            if lob:
                r = self.GUARD_RADIUS
                left += self.GUARD_FLY if phase == self.GUARD_LOCK else self.GUARD_FLY - timer
                out.append({"kind": "guardian", "x0": head - r, "y0": aim - r,
                            "x1": head + r + 1, "y1": aim + r + 1, "delay": max(0, left)})
                continue
            turn = head * math.tau / 256
            for d in range(8, aim + 5, 8):
                cx, cy = (int(c * 8 + 8 + d * t) for c, t in ((x, math.cos(turn)), (y, math.sin(turn))))
                r = self.GUARD_HALF
                out.append({"kind": "guardian", "x0": cx - r, "y0": cy - r,
                            "x1": cx + r + 1, "y1": cy + r + 1, "delay": left})
        return out

    def _fault_cells(self, mem) -> list[dict[str, int]]:
        """A live fault lane, in hero-centre space (x+8, y+12).

        fault_hit tests the band (16x16 at lx, top) against the body
        x+3..x+12, y+4..y+15: the centre is hit for cx in [lx-4, lx+21)
        and cy in [top-3, top+24). While the crack crawls the whole lane
        is coming (delay = frames to the eruption, at least); once it
        erupts, the lane from the band onward in its run is hot."""
        t = self.addrs["_reach_queue"] + self.TRAP_OFS
        count, world_w = mem[t + 5], mem[t + 22]
        out = []
        for i in range(min(count, 4)):
            state = mem[t + 14 + i]
            phase = state & 3
            if (state & self.TRAP_KIND_MASK != self.TRAP_KIND_FAULT
                    or phase not in (1, 2) or state & self.FAULT_ST_HIT):
                continue
            row, head, timer = mem[t + 6 + i], mem[t + 10 + i], mem[t + 18 + i]
            west = bool(state & self.FAULT_ST_WEST)
            top = row * 8
            x0, x1 = -4, world_w * 8 + 21
            if phase == 1:
                delay = max(self.FAULT_WARN_MIN - timer, 1)
                if not state & self.FAULT_ST_CRAWLED:
                    left = (head + 1) if west else (world_w - head)
                    delay = max(delay, left * self.FAULT_CRAWL_STEP)
            else:
                delay = 0
                # The band is the last head painted and the one behind it
                # (the head has already stepped on): fault_hit's lx is
                # band * 8 running west, (band - 1) * 8 running east. Ahead
                # of it the lane is still to come; behind it is safe.
                # A u8 on the cart (trap_fault.c): past column 0 running west
                # the head wraps to 255, and a band at or past world_w hits
                # nothing (#1673 review: the lane read hot for ~9 passes
                # after the band had left). Running east, head 0 at the
                # eruption's start has the whole lane still ahead.
                band = ((head + 1) if west else (head - 1)) & 0xFF
                if band >= world_w:
                    if west:
                        continue
                elif west:
                    x1 = band * 8 + 21
                else:
                    x0 = (band - 1) * 8 - 4
            out.append({"kind": "fault", "x0": x0, "y0": top - 3,
                        "x1": x1, "y1": top + 24, "delay": delay})
        return out

    # #1693: a pendulum's swing (trap_pendulum.c pend_sine), the frames there
    # and back, and how far ahead its path is reported: PEND_NOW frames as
    # hot, the next PEND_NOW as coming. A player sees the same steady beat.
    TRAP_KIND_PENDULUM = 0x30
    PEND_SINE = (0, 1, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15, 16,
                 17, 18, 19, 19, 20, 21, 21, 22, 22, 23, 23, 23, 24, 24, 24,
                 24, 24, 24, 24, 23, 23, 23, 22, 22, 21, 21, 20, 19, 19, 18,
                 17, 16, 15, 14, 13, 12, 11, 10, 9, 7, 6, 5, 4, 3, 1)
    PEND_NOW = 12

    @classmethod
    def _pendulum_offset(cls, t: int) -> int:
        half = len(cls.PEND_SINE)
        t %= 2 * half
        return cls.PEND_SINE[t] if t < half else -cls.PEND_SINE[t - half]

    def _pendulum_cells(self, mem) -> list[dict[str, int]]:
        """Where a pendulum's blade is and will be, in hero-centre space.

        pend_hit tests the head's 12x12 core (hx-6..hx+5) against the body
        x+3..x+12, y+4..y+15: the centre (x+8, y+12) is hit for cx in
        [hx-10, hx+11) and cy in [hy-9, hy+14)."""
        if "_trap_pend_live" not in self.addrs or not mem[self.addrs["_trap_pend_live"]]:
            return []                       # none, or retired for the room
        t = self.addrs["_reach_queue"] + self.TRAP_OFS
        out = []
        for i in range(min(mem[t + 5], 4)):
            state = mem[t + 14 + i]
            if state & self.TRAP_KIND_MASK != self.TRAP_KIND_PENDULUM:
                continue
            cx, cy = (mem[t + 6 + i] + 1) * 8, (mem[t + 10 + i] + 1) * 8
            for lo in (1, 1 + self.PEND_NOW):
                off = [self._pendulum_offset(mem[t + 18 + i] + k)
                       for k in range(lo, lo + self.PEND_NOW)]
                dx = (min(off), max(off)) if state & 4 else (0, 0)
                dy = (0, 0) if state & 4 else (min(off), max(off))
                out.append({"kind": "pendulum", "x0": cx + dx[0] - 10, "y0": cy + dy[0] - 9,
                            "x1": cx + dx[1] + 11, "y1": cy + dy[1] + 14, "delay": lo - 1})
        return out

    # #1693: the spike wheel (trap_magma.h) shares the thorn's bytes; the count
    # says which. It hurts the tile the hero's feet centre (x+8, y+12) is on,
    # so a box is the tile itself. Magma swells sit there too and are left
    # out: reported, they hit the pilot no less (17 and 22 hits in 586 fights),
    # as it does not walk on their tiles.
    WHEEL_MARK, WHEEL_SHADOW_PASSES = 0x80, 24
    WHEEL_ARM = (((1, -1), (1, -2), (1, -3)), ((2, -1), (3, -2)),
                 ((2, 1), (3, 1), (4, 1)), ((2, 2), (3, 3)),
                 ((0, 2), (0, 3), (0, 4)), ((-1, 2), (-2, 3)),
                 ((-1, 0), (-2, 0), (-3, 0)), ((-1, -1), (-2, -2)))

    def _wheel_cells(self, mem) -> list[dict[str, int]]:
        """The lit balls (delay 0) and, once its shadow shows, the arm's next
        place (delay = passes to the step)."""
        q = self.addrs["_reach_queue"]
        if mem[q + self.MAGMA_COUNT_OFS] != self.WHEEL_MARK:
            return []
        hx, hy, angle, timer, turn, arms = (mem[q + self.THORN_OFS + f] for f in range(6))
        poses = [(angle, 0)]
        if timer <= self.WHEEL_SHADOW_PASSES:
            poses.append((angle + turn, max(timer, 1)))
        return [{"kind": "wheel", "x0": (hx + dx) * 8, "y0": (hy + dy) * 8,
                 "x1": (hx + dx) * 8 + 8, "y1": (hy + dy) * 8 + 8, "delay": delay}
                for a, delay in poses for n in range(min(arms, 2))
                for dx, dy in self.WHEEL_ARM[(a + 4 * n) & 7]]

    def _sink_cells(self, mem) -> list[dict[str, int]]:
        """A Rift Sink's core, SINK_CORE_PX (4) round the seal's middle, while
        it pulls (delay 0) or pulses (delay = passes left)."""
        if "_trap_sink" not in self.addrs:
            return []
        x, y, phase, timer = (mem[self.addrs["_trap_sink"] + f] for f in range(4))
        if not x or phase not in (1, 2):
            return []
        return [{"kind": "sink", "x0": x * 8 - 4, "y0": y * 8 + 4, "x1": x * 8 + 5,
                 "y1": y * 8 + 13, "delay": max(timer, 1) if phase == 1 else 0}]

    def _thorn_cells(self, mem) -> list[dict[str, int]]:
        """A thorn bloom's ring as drawn (delay 0), the ring a repaint job is
        drawing (delay 1), else the next ring while the beat is on its way
        to it (delay = passes left in the step).

        A thorn hurts when the hero's feet centre (x+8, y+12) is on one:
        each ring is four strips of tiles round the 2x2 pod. The 2-tile gap
        is left in (it is a way through, so it is a small loss of room)."""
        q = self.addrs["_reach_queue"]
        if mem[q + self.MAGMA_COUNT_OFS] != self.THORN_MARK:
            return []
        b = q + self.THORN_OFS
        px, py, step, timer, radius, job, want, reach = (
            mem[b], mem[b + 1], mem[b + 2], mem[b + 3], mem[b + 4],
            mem[b + 6], mem[b + 7], mem[b + 8])
        out = []

        def ring(d: int, delay: int) -> None:
            x0, x1 = (px - d) * 8, (px + 2 + d) * 8
            y0, y1 = (py - d) * 8, (py + 2 + d) * 8
            for box in ((x0, y0, x1, y0 + 8), (x0, y1 - 8, x1, y1),
                        (x0, y0 + 8, x0 + 8, y1 - 8),
                        (x1 - 8, y0 + 8, x1, y1 - 8)):
                # #1673: "thorn_bloom", not "thorn": Briar Crown's Bramble
                # Creep bands (#1621) already report as "thorn".
                out.append({"kind": "thorn_bloom", "x0": box[0], "y0": box[1],
                            "x1": box[2], "y1": box[3], "delay": delay})

        if radius:
            ring(radius, 0)
        if job and want and want != radius:
            # A repaint job is in hand (one a pass): the step has already
            # moved on, and its ring is drawn within the next few passes.
            ring(want, 1)
        elif step < self.THORN_STEPS:
            nxt = min(self.THORN_STEP_RADIUS[(step + 1) % self.THORN_STEPS], reach)
            if nxt and nxt != radius:
                ring(nxt, max(timer, 1))
        return out

    # Fold Star (#263): the fractal bloom and the laser paint the room's BG
    # map, not entities. Tile 55 is the ghost (a laser tell, or a bloom level
    # about to grow) and 56-59 are hot veins (src/game/fold_bloom.c,
    # fold_laser.c). The same Mire tiles are Colossus art in a boss arena,
    # so cells count only while a live Fold Star has its bloom (ai_data[5]
    # bit 6) or laser (bit 5) out. A ghost cell is a warning (delay > 0).
    # On by default (#807): it was opt-in while the pilot did worse seeing
    # every cell. #834 fixed the room exits behind that (the double-tap
    # guard), and over 100 stage 3 Fold Star fights the pilot cleared 47
    # with the cells shown and 45 hidden. QUINTRA_FOLD_CELLS=0 hides them
    # for an A/B; scripts/fold_star_balance.py --blind does the same.
    report_fold_cells = os.environ.get("QUINTRA_FOLD_CELLS", "1") != "0"
    FOLD_STAR, FOLD_GHOST, FOLD_HOT = 11, 55, (56, 57, 58, 59)

    # #1228: a cell counts only where a live star could have painted it: on
    # a laser lane (a cardinal or diagonal line from its core, at most
    # FOLD_LANE_MAX cells; fold_laser.c lane_max) or in its bloom (arms reach
    # FOLD_BLOOM_REACH cells; fold_bloom.c arm_dx/arm_dy). A star knocked
    # back mid-laser leaves lanes painted from its old core that nothing
    # clears or fires (Riftwild-2 room 55, seed 9E3779B9); counted, they held
    # the pilot in a "warning" for 5,000+ frames. The cart's damage samples
    # the lanes from the current core too (fold_laser.c touches_player).
    FOLD_LANE_MAX, FOLD_BLOOM_REACH = 12, 6
    FOLD_LASING, FOLD_BLOOMING = 0x20, 0x40
    fold_cells_owned = True     # False: every painted cell (test controls)

    def _fold_cells(self, mem) -> list[dict[str, int]]:
        a = self.addrs
        if "_room_bg_origin_x" not in a:
            return []
        entities = a["_entities"]
        stars = []
        for s in range(32):
            base = entities + s * 28
            bits = mem[base + 22]
            if (mem[base] == 2 and mem[base + 1] & 0x01
                    and mem[base + 17] == self.FOLD_STAR and bits & 0x60):
                stars.append((self._i16(mem, base + 3) >> 3,
                              self._i16(mem, base + 7) >> 3, bits))
        if not stars:
            return []

        def owned(tx: int, ty: int) -> bool:
            if not self.fold_cells_owned:
                return True
            for sx, sy, bits in stars:
                dx, dy = abs(tx - sx), abs(ty - sy)
                if (bits & self.FOLD_BLOOMING
                        and max(dx, dy) <= self.FOLD_BLOOM_REACH):
                    return True
                if (bits & self.FOLD_LASING
                        and 0 < max(dx, dy) <= self.FOLD_LANE_MAX
                        and (dx == 0 or dy == 0 or dx == dy)):
                    return True
            return False
        ox, oy = mem[a["_room_bg_origin_x"]], mem[a["_room_bg_origin_y"]]
        cam_x = mem[a["_room_camera_x"]] >> 3
        cam_y = mem[a["_room_camera_y"]] >> 3
        out = []
        for ty in range(cam_y, cam_y + 18):
            row = 0x9800 + ((oy + ty) & 31) * 32
            for tx in range(cam_x, cam_x + 21):
                tile = mem[0, row + ((ox + tx) & 31)]
                if ((tile == self.FOLD_GHOST or tile in self.FOLD_HOT)
                        and owned(tx, ty)):
                    out.append({"kind": "fold", "x0": tx * 8, "y0": ty * 8,
                                "x1": tx * 8 + 8, "y1": ty * 8 + 8,
                                "delay": 0 if tile in self.FOLD_HOT else 20})
        return out

    # #1672: Basilisk leybeams (enemy_new_ai.c leybeam_tick). The lanes are
    # module statics the .noi does not list, so they are rebuilt from the
    # caster the way leybeam_lock builds them, once, when the lock is first
    # seen: the cart never moves a locked beam, but a hit still knocks the
    # caster (poise 1) 3 px during the tell and the burn, so rebuilding
    # every frame would slide the boxes a lane off the burn. Only one caster
    # holds a beam (a second waits in phase 0), and the lanes stop at the
    # first non-floor cell of the RAM tile map, which the beam's stamp (VRAM
    # only) leaves alone. Entity bytes: ai_data
    # starts at +17: [0] tier id, [1] timer, [2] phase (1 tell, 2 burn),
    # [3] direction (0 N, 1 E, 2 S, 3 W), [4] bit 0 facing left.
    BASILISK_LANES = {40: 2, 42: 3, 43: 4}      # Ley, Sun, Nox Basilisk
    LEY_FLOOR = (1, 19, 20, 23)                 # BGT_FLOOR/2/3, BGT_RUBBLE
    PUZZLE_SPAWN_TAG = 0xA5       # puzzle_spawner.h: such a body never sleeps
    # tell_ticks by tier (content/src/enemies.rs BeamCaster); Easy adds a
    # quarter (leybeam_tick).
    LEY_TELL = {40: 40, 42: 44, 43: 48}

    def _leybeam_hazards(self, mem, tiles, tw: int, th: int) -> list[dict[str, int]]:
        """One half-open hero-centre box per locked lane, exactly the cells
        leybeam_hits_player tests. delay is room passes until the burn (0
        while burning); the pilot heeds a box once delay <= its warning
        window (HAZARD_WARN_FRAMES), i.e. the last 40 passes of the tell."""
        a = self.addrs
        if "_leybeam_beam_live" not in a or not mem[a["_leybeam_beam_live"]]:
            self._ley_lock = None
            return []
        ent = a["_entities"]
        caster = None
        for s in range(32):
            b = ent + s * 28
            kind = mem[b + 17]
            if (mem[b] == 2 and mem[b + 1] & 0x01 and mem[b + 14]
                    and kind in self.BASILISK_LANES and mem[b + 19] in (1, 2)):
                caster = b
                break
        if caster is None:
            self._ley_lock = None
            return []
        b = caster
        timer, phase = mem[b + 18], mem[b + 19]
        tell = self.LEY_TELL[mem[b + 17]]
        if mem[a["_run_state"] + 26]:
            tell += tell >> 2
        delay = max(1, tell - timer) if phase == 1 else 0
        lock = getattr(self, "_ley_lock", None)
        # A new lock: another caster, or a tell that started again (the
        # timer went back, or a burn was followed by a tell).
        if (lock is None or lock["slot"] != b
                or (phase == 1 and (lock["phase"] == 2 or timer < lock["timer"]))):
            lock = {"slot": b, "boxes": self._leybeam_lanes(mem, b, tiles, tw, th)}
        lock["phase"], lock["timer"] = phase, timer
        self._ley_lock = lock
        if ((tw > ROOM_W or th > ROOM_H) and not mem[b + 1] & 0x04
                and mem[b + 2] != self.PUZZLE_SPAWN_TAG):
            # Asleep off camera in a wide room (entity.c entity_update_
            # nonprojectile): the countdown stands still and a burn cannot
            # hurt. Vespine and Picsean waited 3,000 frames in room 194 for a
            # beam 8 passes from its burn.
            return []
        return [dict(box, delay=delay) for box in lock["boxes"]]

    def _leybeam_lanes(self, mem, b: int, tiles, tw: int, th: int) -> list[dict[str, int]]:
        """leybeam_lock's lanes for the caster at b, as hero-centre boxes."""
        width = self.BASILISK_LANES[mem[b + 17]]
        d = mem[b + 20] & 3
        x, y = self._i16(mem, b + 3), self._i16(mem, b + 7)
        cx = x + (-2 if mem[b + 21] & 1 else 18)
        cy = y - 6
        vert = d in (0, 2)
        step = 1 if d in (1, 2) else -1
        across = cx if vert else cy
        first = max(0, (across + 4 - width * 4) >> 3)
        if vert:
            tx0, ty0 = first & 0xFF, (cy >> 3) & 0xFF
        else:
            tx0, ty0 = (cx >> 3) & 0xFF, first & 0xFF
        grid = tiles()
        out = []
        for k in range(width):
            n = 0
            while n < 24:
                tx = tx0 + k if vert else ((tx0 + n * step) & 0xFF)
                ty = ((ty0 + n * step) & 0xFF) if vert else ty0 + k
                if tx < 1 or ty < 1 or tx >= tw - 1 or ty >= th - 1:
                    break
                if (grid[ty * tw + tx] & 0x7F) not in self.LEY_FLOOR:
                    break
                n += 1
            if not n:
                continue
            l0 = ((tx0 if vert else ty0) + k) * 8
            a0 = ty0 if vert else tx0
            lo, hi = (a0, a0 + n) if step > 0 else (a0 - n + 1, a0 + 1)
            # Across: the cart's 4 px band (x+6..x+9 or y+10..y+13) meets
            # the lane's 8 px, so the centre (x+8, y+12) is in [l0-1, l0+10).
            # Along: the centre's own cell, (y+12)>>3 or (x+8)>>3.
            if vert:
                box = (l0 - 1, lo * 8, l0 + 10, hi * 8)
            else:
                box = (lo * 8, l0 - 1, hi * 8, l0 + 10)
            out.append({"kind": "leybeam", "x0": box[0], "y0": box[1],
                        "x1": box[2], "y1": box[3]})
        return out

    @staticmethod
    def is_terminal(observation: dict[str, Any]) -> bool:
        return observation["screen"] in (SCREEN_GAMEOVER, SCREEN_VICTORY) or observation["victory"]

    def step(self, action: int, frames: int = 4) -> tuple[dict[str, Any], float, bool, dict[str, Any]]:
        """Apply a six-bit controller mask for 1..60 emulated frames."""
        if not 1 <= frames <= 60:
            raise ValueError("frames must be in 1..60")
        self._set_action(action)
        self._tick(frames)
        obs = self.observe()
        reward = (obs["score"] - self._last_score) * 0.05
        reward += (obs["room"] - self._last_room) * 2.0
        reward += (obs["bosses"] - self._last_bosses) * 20.0
        reward -= max(0, self._last_hp - obs["hp"]) * 0.5
        terminal = self.is_terminal(obs)
        info = {"action": action & 0x3F, "frames": frames}
        self._remember(obs)
        return obs, reward, terminal, info


def main() -> None:
    parser = argparse.ArgumentParser(description="Emit a short Quintra PyBoy environment rollout as JSONL")
    parser.add_argument("--rom", type=Path, default=DEFAULT_ROM)
    parser.add_argument("--class-id", type=int, default=0)
    parser.add_argument("--difficulty", choices=("normal", "easy"),
                        default="normal")
    parser.add_argument("--steps", type=int, default=4)
    parser.add_argument("--frames", type=int, default=4)
    parser.add_argument("--action", type=int, default=ACTION_RIGHT | ACTION_A)
    parser.add_argument("--state", type=Path,
                        help="external PyBoy state from make stage-states; skips fresh reset")
    args = parser.parse_args()

    env = QuintraPyBoyEnv(args.rom)
    try:
        initial = (env.load_state(args.state) if args.state
                   else env.reset(args.class_id, difficulty=args.difficulty))
        print(json.dumps({"reset": initial}, separators=(",", ":")))
        for _ in range(args.steps):
            obs, reward, terminal, info = env.step(args.action, args.frames)
            print(json.dumps({"observation": obs, "reward": reward,
                              "terminal": terminal, "info": info}, separators=(",", ":")))
            if terminal:
                break
    finally:
        env.close()


if __name__ == "__main__":
    main()
