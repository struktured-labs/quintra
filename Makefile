# Quintra — GBC Native + Rust dev-host tooling
# Runtime: C / GBDK-2020 / SDCC — only thing in the ROM
# Tooling:  Rust workspace under tools/ — never linked into ROM

# Local default. CI and other machines override this with the GBDK
# environment variable or `make GBDK=/path/to/gbdk` (`?=` keeps an explicit
# setting, including the existing checkout at /home/struktured/gbdk).
GBDK    ?= /home/struktured/gbdk
LCC     = $(GBDK)/bin/lcc

PROJECT = quintra
SRCDIR  = src
OBJDIR  = obj
BINDIR  = rom/working
GENDIR  = $(SRCDIR)/generated
# External PyBoy curriculum checkpoints are developer artifacts, never ROM or
# SRAM data. Rebuild them after every linked cartridge so a tester never gets
# an emulator state whose manifest belongs to the previous ROM bytes.
STATE_OUT ?= $(CURDIR)/tmp/stage-states
MGBA_STATE_OUT ?= $(CURDIR)/tmp/mgba-states
MGBA_STATE_SMOKE_OUT ?= $(CURDIR)/tmp/mgba-states-smoke
POCKET_STATE_OUT ?= $(CURDIR)/tmp/pocket-test-saves
DEMO_KIT_OUT ?= $(CURDIR)/builds/quintra-demo-kit
MGBA_BIN ?= mgba-headless
TIMED_STATE_OUT ?= $(CURDIR)/tmp/timed-states
TIMED_MGBA_STATE_OUT ?= $(CURDIR)/tmp/timed-mgba-states
TIMED_MINUTES ?= 30
TIMED_STATE_START ?= $(STATE_OUT)/quintra-stage-04-entry-wolfkin-easy.pyboy
TIMED_CHECKPOINT ?= 30

# Keep uv self-contained inside the ignored workspace cache. Linked worktrees
# may expose a read-only home cache, and verification should never require
# system installs or writable global state.
UV_CACHE_DIR ?= $(CURDIR)/tmp/uv-cache
export UV_CACHE_DIR
PYBOY_SPEC ?= pyboy==2.7.0
PYBOY_RUN = uv run --quiet --with "$(PYBOY_SPEC)" python

# Auto-mute the new-run foyer vignette in PyBoy tests (see
# scripts/quintra_sitecustomize/sitecustomize.py). test_stage_vignettes
# opts out with QUINTRA_KEEP_VIGNETTES=1.
export PYTHONPATH := $(CURDIR)/scripts/quintra_sitecustomize$(if $(PYTHONPATH),:$(PYTHONPATH))

# All .c under src/ (including generated)
# Link order affects autobank placement and therefore the ROM hash. `find`
# order varies by filesystem/copy history, so sort the manifest explicitly.
SRCS = $(sort $(shell find $(SRCDIR) -name '*.c' 2>/dev/null))
OBJS = $(SRCS:%.c=$(OBJDIR)/%.o)

# GBDK / SDCC flags — BANKED build (see docs/superpowers/specs/
# 2026-07-05-gbdk-banking-architecture.md). -autobank runs bankpack, which
# still auto-sizes the ROM. Gameplay banks are pinned explicitly: autobank's
# assignment heuristic depends on absolute checkout paths and changed hashes.
# DO NOT add -Wm-yo<n>: a fixed bank count suppresses the auto sizing and
# collapses all banked code back into banks 0-1 (silent boot-breakage).
# The ROM is 2 MiB (128 banks). Banks 1-63 are full or nearly so; pin new files
# to bank 64 and up with `#pragma bank N`. The auto sizing picks the 128-bank
# image from the highest bank used, and scripts/check_cartridge.py expects that
# size.
LCCFLAGS  = -Wa-l -Wl-m -Wl-j
LCCFLAGS += -autobank
LCCFLAGS += -Wm-yt0x1B          # MBC5 + RAM + BATTERY (set via makebin header byte)
LCCFLAGS += -Wm-ya4             # 4 SRAM banks (32KB)
LCCFLAGS += -Wm-yC              # CGB only (Quintra is GBC-native)
LCCFLAGS += -Wm-yn"QUINTRA"     # cart/flash-tool header title
LCCFLAGS += -I$(SRCDIR) -I$(GENDIR)
# Extra defines for an alternate build in its own OBJDIR/BINDIR, such as the
# music-only render ROM (make music-render, #1431).
EXTRA_CFLAGS ?=
LCCFLAGS += $(EXTRA_CFLAGS)
# Prototype swirl look for Picsean's Tide Vortex (gameplay unchanged).
#   make VORTEX_SWIRL=1 rom/working/quintra.gbc
ifeq ($(VORTEX_SWIRL),1)
LCCFLAGS += -DPICSEAN_VORTEX_SWIRL=1
endif

# Bare `make` must build the cartridge. The manual target is declared
# first, so pin the default explicitly instead of relying on order.
.DEFAULT_GOAL := all

.PHONY: endurance-report all clean cleangen cleanall dirs gen build force-link force-title test verify preflight repro-check demo-check balance endurance fatal-report fixed-controller-matrix boss-pacing boss-curriculum-audit room-curriculum-audit picsean-endurance victory-proof final-sigil-proof media media-check showcase showcase-check play play-state play-mgba-state play-timed-state play-timed-mgba-state info check-balance-bot agent-events stall-maps stage-states pocket-test-saves demo-kit mgba-states mgba-state-smoke timed-states timed-mgba-states manual pyboy-suite music-render

# Print booklet and local HTML preview. Does not link the cartridge.
# Requires typst on PATH (or ~/.local/bin/typst) plus Pillow and pypdf.
manual:
	python3 docs/manual/tools/build_manual.py
# Two-stage build: gen produces src/generated/*.c BEFORE SRCS is evaluated
# for the rom-link step. Without the recursive $(MAKE), Make captures SRCS
# at parse time and misses the generated files on a fresh build.
all: gen
	@$(MAKE) --no-print-directory build

build: dirs $(BINDIR)/$(PROJECT).gbc
	@$(PYBOY_RUN) scripts/make_stage_states.py \
		--rom "$(BINDIR)/$(PROJECT).gbc" --out "$(STATE_OUT)"

dirs:
	@mkdir -p $(OBJDIR) $(BINDIR) $(GENDIR)

# Rust codegen: content tables + sprite/tile art, both from typed Rust.
gen:
	@cargo build --release -q -p quintra-codegen -p quintra-assets
	@if [ ! -x target/release/quintra-codegen ] || [ ! -x target/release/quintra-assets ]; then \
		echo "[gen] FATAL: Rust tooling failed to build"; exit 1; \
	fi
	@target/release/quintra-codegen --content content --out $(GENDIR)
	@target/release/quintra-assets --out $(SRCDIR)/render/sprites_gen.c \
		--header-out $(SRCDIR)/render/sprites_gen.h

# All headers under src/ (+ generated). lcc/SDCC can't emit .d dep files here,
# so use a coarse dependency for ordinary headers. version.h is deliberately
# title-only; keeping it in this global list makes a one-character release
# footer bump rebuild the entire ROM even though no other translation unit can
# observe it. The same goes for its generated title_version.h (#2082).
HDRS = $(filter-out $(SRCDIR)/game/version.h $(GENDIR)/title_version.h,$(shell find $(SRCDIR) -name '*.h' 2>/dev/null))

# Compile each .c under any subdir of src/
$(OBJDIR)/src/render/gear_art.o: src/render/gear_tiles.inc

$(OBJDIR)/src/audio/music_song.o $(OBJDIR)/src/audio/songs/coda.o: src/audio/songs/hexa_coda.inc

$(OBJDIR)/%.o: %.c $(HDRS)
	@mkdir -p $(dir $@)
	$(LCC) $(LCCFLAGS) -c -o $@ $<

# The title renders QUINTRA_VERSION directly from version.h. A version edit
# made within the same one-second filesystem timestamp as a prior build can
# otherwise leave title.o looking newer than its header. Recompile this tiny
# unit every build so a release ROM can never advertise its previous tag.
force-title:

$(OBJDIR)/src/game/title.o: force-title $(SRCDIR)/game/version.h

# #2082: the footer shows the git tag this ROM was built from, not whatever
# version.h was last bumped to (it read v0.20.57 through the v0.20.59 betas).
# scripts/quintra_version.py falls back to version.h when no tag is reachable.
# It writes $(GENDIR)/title_version.h (only when the string changes); lcc
# drops the quotes of a -D string, so the define travels in a header.
$(GENDIR)/title_version.h: force-title
	@mkdir -p $(GENDIR)
	@python3 scripts/quintra_version.py --header $@
$(OBJDIR)/src/game/title.o: $(GENDIR)/title_version.h
$(OBJDIR)/src/game/title.o: LCCFLAGS += -DQUINTRA_VERSION_GEN=1

# Link to ROM, then verify the memory layout. The layout check exists
# because the linker SILENTLY placed init code past 0x8000 when the flat
# 32KB image overflowed (white screen at boot, shipped 6 broken commits).
# Always perform the final link. Bankpack resolves auto-bank assignments into
# the objects on its first cold pass, so link twice to make clean and warm
# builds byte-identical.
force-link:

# The cartridge is gitignored, so a fresh checkout has no rom/working.
# CI links this target directly and does not run the dirs prerequisite.
$(BINDIR)/$(PROJECT).gbc: $(OBJS) Makefile force-link
	@mkdir -p $(BINDIR)
	@$(LCC) $(LCCFLAGS) -o $@ $(OBJS)
	$(LCC) $(LCCFLAGS) -o $@ $(OBJS)
	@python3 scripts/check_song_runs.py
	@python3 scripts/check_rom_layout.py $(BINDIR)/$(PROJECT)
	@python3 scripts/check_cartridge.py $@
	@python3 scripts/check_sdcc_hl_reuse.py $(OBJDIR)
	@python3 scripts/check_queue_leases.py $(OBJDIR) src
	@python3 scripts/check_wram_owners.py $(OBJDIR) src
	@python3 scripts/check_irq_nesting.py --selftest
	@python3 scripts/check_irq_nesting.py $(OBJDIR)
	@python3 scripts/check_puzzle_overlay.py $(OBJDIR) src
	@python3 scripts/check_boss_overlay.py $(OBJDIR) $(BINDIR)/$(PROJECT).noi src
	@python3 scripts/check_sdcc_dropped_compare.py $(OBJDIR)
	@python3 scripts/check_obj_band.py $(BINDIR)/$(PROJECT)
	@GBDK=$(GBDK) python3 scripts/check_decl_after_stmt.py $(SRCDIR)

# #1431: the music-only render ROM. Its main runs the sequencer and nothing
# else (src/main.c, QUINTRA_MUSIC_RENDER), so scripts/render_boss_music.py
# captures scores with no SFX or gameplay in the mix. Its own objects and
# output, never rom/working.
music-render: gen
	@$(MAKE) --no-print-directory OBJDIR=obj-music-render BINDIR=rom/music-render \
		EXTRA_CFLAGS=-DQUINTRA_MUSIC_RENDER=1 rom/music-render/$(PROJECT).gbc

clean:
	rm -rf $(OBJDIR) $(BINDIR)/$(PROJECT).gbc $(BINDIR)/$(PROJECT).map $(BINDIR)/$(PROJECT).noi

cleangen:
	rm -rf $(GENDIR)/*

cleanall: clean cleangen
	cargo clean

# Fast live-cartridge test (build + boot + state-asserted screenshots).
# Keep this honest: the old target swallowed a missing Phase-3 script and
# reported success without exercising the ROM.
test: all
	bash scripts/test_smoke.sh $(BINDIR)/$(PROJECT).gbc

# Parallel run of the PyBoy contracts in scripts/pyboy_suite.txt (the ones
# `verify` runs that have no step of their own in the CI ROM job, #369).
pyboy-suite: all
	bash scripts/run_pyboy_suite.sh scripts/pyboy_suite.txt

# The whole verification stack: Rust unit/property/golden tests, the
# headless gameplay smoke (pixel + state asserts), and the cross-seam
# procgen parity check (Rust reference vs the ROM's WRAM).
verify: all check-balance-bot
	bash scripts/capture_media.sh $(BINDIR)/$(PROJECT).gbc
	python3 scripts/check_media.py $(BINDIR)/$(PROJECT).gbc
	python3 scripts/report_budget.py $(BINDIR)/$(PROJECT)
	python3 scripts/check_cartridge.py $(BINDIR)/$(PROJECT).gbc
	cargo test -q
	cargo build --release -q -p quintra-procgen
	bash scripts/test_smoke.sh
	$(PYBOY_RUN) scripts/test_persistent_aim.py
	$(PYBOY_RUN) scripts/test_boss_aim.py
	uv run --quiet --with pyboy python scripts/test_procgen_parity.py
	uv run --quiet --with pyboy python scripts/test_town.py
	$(PYBOY_RUN) scripts/test_exit_confirm.py
	$(PYBOY_RUN) scripts/test_dialogue.py
	$(PYBOY_RUN) scripts/test_companion.py
	$(PYBOY_RUN) scripts/test_town_compass.py
	$(PYBOY_RUN) scripts/test_village_size.py
	$(PYBOY_RUN) scripts/test_village_second_visit.py
	$(PYBOY_RUN) scripts/test_duskwild.py
	uv run --quiet --with pyboy python scripts/test_cartographer_scout.py
	uv run --quiet --with pyboy python scripts/test_village_chart.py
	uv run --quiet --with pyboy python scripts/test_stage_archetypes.py
	uv run --quiet --with "pyboy==2.7.0" --with pillow python scripts/test_ford_room.py
	uv run --quiet --with "pyboy==2.7.0" --with pillow python scripts/test_oam_line_cap.py
	uv run --quiet --with "pyboy==2.7.0" --with pillow python scripts/test_oam_line_cap_fx.py
	uv run --quiet --with "pyboy==2.7.0" --with pillow python scripts/test_oam_post_defeat.py
	uv run --quiet --with "pyboy==2.7.0" --with pillow --with numpy python scripts/test_oam_line_cap_all.py
	uv run --quiet --with "pyboy==2.7.0" --with pillow --with numpy python scripts/test_basilisk_wall.py
	uv run --quiet --with "pyboy==2.7.0" --with pillow python scripts/test_arena_frame_time.py
	$(PYBOY_RUN) scripts/test_stage_scenery.py
	$(PYBOY_RUN) scripts/test_stage_events.py
	$(PYBOY_RUN) scripts/test_fading_floor_monster.py
	$(PYBOY_RUN) scripts/test_procgen_variety.py
	$(PYBOY_RUN) scripts/test_stage_entry_pacing.py
	$(PYBOY_RUN) scripts/test_mid_litter.py
	uv run --quiet --with pyboy python scripts/test_music.py
	python3 scripts/test_music_drums.py
	$(PYBOY_RUN) scripts/test_sfx_priority.py
	$(PYBOY_RUN) scripts/test_portal_sfx.py
	uv run --quiet --with pyboy python scripts/test_adaptive_music.py
	python3 scripts/music_sheet.py --self-test
	uv run --quiet --with pyboy python scripts/test_melee_visual.py
	$(PYBOY_RUN) scripts/test_corvin_murder_capacity.py
	uv run --quiet --with pyboy python scripts/test_wolfkin_forms.py
	$(PYBOY_RUN) scripts/test_wolfkin_longsword.py
	$(PYBOY_RUN) scripts/test_class_status_resist.py
	$(PYBOY_RUN) scripts/test_attack_relics.py
	$(PYBOY_RUN) scripts/test_attack_physics_relics.py
	$(PYBOY_RUN) scripts/test_pickup_feedback.py
	$(PYBOY_RUN) scripts/test_stat_max_pickup.py
	python3 scripts/test_stat_drop_curve.py
	python3 scripts/test_stat_curve.py
	python3 scripts/test_stage_hits_to_kill.py
	python3 scripts/test_pilot_walkable.py
	$(PYBOY_RUN) scripts/test_pilot_riftwild_route.py
	$(PYBOY_RUN) scripts/test_pilot_door_lip.py
	$(PYBOY_RUN) scripts/test_pilot_stall_fixes.py
	$(PYBOY_RUN) scripts/test_pilot_briar_corner.py
	$(PYBOY_RUN) scripts/test_pilot_briar_aim.py
	$(PYBOY_RUN) scripts/test_pilot_stall_1146.py
	$(PYBOY_RUN) scripts/test_pilot_sun_1164.py
	$(PYBOY_RUN) scripts/test_pilot_qa113.py
	$(PYBOY_RUN) scripts/test_pilot_dither.py
	$(PYBOY_RUN) scripts/test_pilot_dither_1186.py
	$(PYBOY_RUN) scripts/test_pilot_detour_contact.py
	$(PYBOY_RUN) scripts/test_pilot_still_body.py
	$(PYBOY_RUN) scripts/test_pilot_reset.py
	$(PYBOY_RUN) scripts/test_pilot_spike_cost.py
	$(PYBOY_RUN) scripts/test_pilot_room_traps.py
	$(PYBOY_RUN) scripts/test_pilot_crumble_stance.py
	$(PYBOY_RUN) scripts/test_pilot_charge_lane.py
	$(PYBOY_RUN) scripts/test_pilot_lane_path.py
	$(PYBOY_RUN) scripts/test_pickup_notices.py
	$(PYBOY_RUN) scripts/test_hero_gear_word.py
	$(PYBOY_RUN) scripts/test_gear_art.py
	$(PYBOY_RUN) scripts/test_law_lock_readable.py
	$(PYBOY_RUN) scripts/test_speed_cap.py
	$(PYBOY_RUN) scripts/test_will_max.py
	$(PYBOY_RUN) scripts/test_max_art_cells.py
	$(PYBOY_RUN) scripts/test_will_tiers.py
	$(PYBOY_RUN) scripts/test_picsean_tide_vortex.py
	$(PYBOY_RUN) scripts/test_will_max_levels.py
	$(PYBOY_RUN) scripts/test_will_mastery_hud.py
	$(PYBOY_RUN) scripts/test_will_bar.py
	$(PYBOY_RUN) scripts/test_will_bar_linear.py
	$(PYBOY_RUN) scripts/test_will_max_v2.py
	$(PYBOY_RUN) scripts/test_cut_list_oracle.py
	$(PYBOY_RUN) scripts/test_rare_champions.py
	$(PYBOY_RUN) scripts/test_wolfkin_max_dive_spin.py
	$(PYBOY_RUN) scripts/test_wolfkin_max_continuity.py
	$(PYBOY_RUN) scripts/test_sauran_aftershock.py
	$(PYBOY_RUN) scripts/test_corvin_max_will_pickup.py
	$(PYBOY_RUN) scripts/test_serpent_tail_shield.py
	uv run --quiet --with "$(PYBOY_SPEC)" --with numpy python scripts/test_will_sfx.py
	uv run --quiet --with "$(PYBOY_SPEC)" --with numpy python scripts/test_floor_cues.py
	$(PYBOY_RUN) scripts/test_will_cap_notice.py
	$(PYBOY_RUN) scripts/test_will_ready_cue.py
	$(PYBOY_RUN) scripts/test_pack_slots.py
	$(PYBOY_RUN) scripts/test_will_b_weapons.py
	$(PYBOY_RUN) scripts/test_enemy_patterns.py
	$(PYBOY_RUN) scripts/test_magic.py
	$(PYBOY_RUN) scripts/test_status_effects.py
	$(PYBOY_RUN) scripts/test_stop_shatter.py
	$(PYBOY_RUN) scripts/test_disarm.py
	$(PYBOY_RUN) scripts/test_disarm_context.py
	$(PYBOY_RUN) scripts/test_bubble_untargetable.py
	$(PYBOY_RUN) scripts/test_bubble_clear.py
	$(PYBOY_RUN) scripts/test_note_crawlers.py
	$(PYBOY_RUN) scripts/test_note_crawler_spawn_pose.py
	$(PYBOY_RUN) scripts/test_dungeon_tools.py
	$(PYBOY_RUN) scripts/test_world_interactions.py
	$(PYBOY_RUN) scripts/test_oath_arts.py
	$(PYBOY_RUN) scripts/test_oath_continue.py
	$(PYBOY_RUN) scripts/test_riftwild_oath_sfx.py
	$(PYBOY_RUN) scripts/test_dungeon_law.py
	$(PYBOY_RUN) scripts/test_mission_graph.py
	uv run --quiet --with pyboy python scripts/test_champion_animation.py
	$(PYBOY_RUN) scripts/test_visual_progression.py
	uv run --quiet --with pyboy python scripts/test_rift_flail.py
	uv run --quiet --with pyboy python scripts/test_astral_spear.py
	uv run --quiet --with pyboy python scripts/test_performance.py
	uv run --quiet --with pyboy python scripts/test_run_clock.py
	uv run --quiet --with pyboy python scripts/test_compass_map.py
	$(PYBOY_RUN) scripts/test_compass_rift_link.py
	$(PYBOY_RUN) scripts/test_compass_hero_icon.py
	uv run --quiet --with pyboy python scripts/test_merchant_map.py
	$(PYBOY_RUN) scripts/test_quest_guidance.py
	uv run --quiet --with "$(PYBOY_SPEC)" --with pillow python scripts/test_riftwild_mission.py
	uv run --quiet --with "$(PYBOY_SPEC)" --with pillow python scripts/test_riftwild_density.py
	python3 scripts/test_dungeon_topology.py
	python3 scripts/test_objective_reachability.py
	python3 scripts/test_start_cell_distribution.py
	$(PYBOY_RUN) scripts/test_farfold_cache.py
	$(PYBOY_RUN) scripts/test_farfold_guard_notice.py
	$(PYBOY_RUN) scripts/test_sealed_room_cue.py
	$(PYBOY_RUN) scripts/test_cache_court.py
	$(PYBOY_RUN) scripts/test_dungeon_courts.py
	$(PYBOY_RUN) scripts/test_dungeon_districts.py
	$(PYBOY_RUN) scripts/test_continuous_districts.py
	$(PYBOY_RUN) scripts/test_difficulty_mode.py
	$(PYBOY_RUN) scripts/test_difficulty_persist.py
	$(PYBOY_RUN) scripts/test_title_stage_warp.py
	$(PYBOY_RUN) scripts/test_palette_heal.py
	$(PYBOY_RUN) scripts/test_boss_threshold.py
	$(PYBOY_RUN) scripts/test_sanctuary_escape.py
	uv run --quiet --with pyboy python scripts/test_inventory_action_tip.py
	$(PYBOY_RUN) scripts/test_b_item_picker.py
	$(PYBOY_RUN) scripts/test_b_item_new.py
	uv run --quiet --with pyboy python scripts/test_full_mp_hud.py
	$(PYBOY_RUN) scripts/test_pyboy_env.py
	python3 scripts/test_playtest_report.py
	$(PYBOY_RUN) scripts/test_stage_states.py
	$(PYBOY_RUN) scripts/test_colossus_checkpoint.py
	$(PYBOY_RUN) scripts/test_balance_hit_source.py
	$(PYBOY_RUN) scripts/test_balance_hit_labels.py
	$(PYBOY_RUN) scripts/test_balance_status_names.py
	$(PYBOY_RUN) scripts/test_victory_rule.py
	$(PYBOY_RUN) scripts/test_fold_star_unpin.py
	$(PYBOY_RUN) scripts/test_sram_compat.py
	$(PYBOY_RUN) scripts/test_hero_win_crowns.py
	$(PYBOY_RUN) scripts/test_sram_garbage_boot.py
	$(PYBOY_RUN) scripts/test_shim_waits_for_main.py
	python3 scripts/make_mgba_states.py \
		--rom "$(BINDIR)/$(PROJECT).gbc" --out "$(MGBA_STATE_SMOKE_OUT)" \
		--mgba "$(MGBA_BIN)" --difficulty easy
	$(PYBOY_RUN) scripts/test_puzzles.py
	$(PYBOY_RUN) scripts/test_glitch_tiles.py
	$(PYBOY_RUN) scripts/test_lattice_glitch.py
	$(PYBOY_RUN) scripts/test_kite_room.py
	$(PYBOY_RUN) scripts/test_hornet_cap.py
	uv run --quiet --with "$(PYBOY_SPEC)" --with lupa python scripts/test_bot_phase_switch.py
	uv run --quiet --with "$(PYBOY_SPEC)" --with lupa python scripts/test_bot_glitch_avoid.py
	uv run --quiet --with "$(PYBOY_SPEC)" --with lupa python scripts/test_bot_lattice_avoid.py
	uv run --quiet --with "$(PYBOY_SPEC)" --with lupa python scripts/test_bot_facet_ram.py
	uv run --quiet --with "$(PYBOY_SPEC)" --with lupa python scripts/test_bot_rope_body_pin.py
	uv run --quiet --with "$(PYBOY_SPEC)" --with lupa python scripts/test_bot_doom_shelter.py
	uv run --quiet --with lupa python scripts/test_bot_prism_strike.py
	uv run --quiet --with lupa python scripts/test_bot_quantum_route.py
	uv run --quiet --with lupa python scripts/test_bot_scythe_sidestep.py
	uv run --quiet --with lupa python scripts/test_bot_bubble_reaper.py
	uv run --quiet --with lupa python scripts/test_bot_lane_clear.py
	uv run --quiet --with lupa python scripts/test_bot_harkstone_windows.py
	uv run --quiet --with lupa python scripts/test_bot_fang_lane.py
	uv run --quiet --with "$(PYBOY_SPEC)" --with lupa python scripts/test_bot_wall_sweep.py
	uv run --quiet --with lupa python scripts/test_bot_cache_exit.py
	uv run --quiet --with lupa python scripts/test_bot_sleeper_progress.py
	uv run --quiet --with lupa python scripts/test_bot_bloom_window.py
	uv run --quiet --with lupa python scripts/test_bot_pearl.py
	uv run --quiet --with lupa python scripts/test_bot_seam_goal.py
	uv run --quiet --with lupa python scripts/test_bot_body_dash_lane.py
	uv run --quiet --with lupa python scripts/test_bot_route_field.py
	uv run --quiet --with lupa python scripts/test_bot_loot_give_up.py
	python3 scripts/test_verify_in_ci.py
	uv run --quiet python scripts/test_room_harness.py
	python3 scripts/test_qa_sweep_tiles.py
	python3 scripts/test_qa_sweep_no_progress.py
	python3 scripts/test_qa_sweep_seeds.py
	python3 scripts/test_qa_sweep_pos_stall.py
	python3 scripts/test_qa_sweep_law_wall.py
	python3 scripts/test_wide_anchor_law.py
	uv run --quiet --with numpy python scripts/test_qa_sweep_lcd_blank.py
	python3 scripts/test_qa_sweep_tone.py
	uv run --quiet --with "$(PYBOY_SPEC)" --with pillow --with numpy python scripts/test_pilot_shuttle_column.py
	uv run --quiet --with "$(PYBOY_SPEC)" --with pillow --with numpy python scripts/test_pilot_dead_end_target.py
	uv run --quiet --with "$(PYBOY_SPEC)" --with pillow --with numpy python scripts/test_toxic_veil.py
	uv run --quiet --with "$(PYBOY_SPEC)" --with pillow python scripts/test_law_switch_hitbox.py
	uv run --quiet --with "$(PYBOY_SPEC)" --with numpy python scripts/test_pilot_fold_star_window.py
	uv run --quiet --with "$(PYBOY_SPEC)" --with numpy python scripts/test_pilot_fold_body.py
	$(PYBOY_RUN) scripts/test_sun_lattice_anim.py
	$(PYBOY_RUN) scripts/test_no_basilisk_in_sun_lattice.py
	$(PYBOY_RUN) scripts/test_basilisk_tanky.py
	$(PYBOY_RUN) scripts/test_basilisk_art.py
	$(PYBOY_RUN) scripts/test_basilisk_laser.py
	$(PYBOY_RUN) scripts/test_sprite_audit_fixes.py
	$(PYBOY_RUN) scripts/test_hero_walk_dirs.py
	$(PYBOY_RUN) scripts/test_note_palette_handoff.py
	$(PYBOY_RUN) scripts/test_plate_reachability.py
	$(PYBOY_RUN) scripts/test_boss_exit_landing.py
	$(PYBOY_RUN) scripts/test_prism_toggle.py
	$(PYBOY_RUN) scripts/test_prism_gate_enemy.py
	$(PYBOY_RUN) scripts/test_prism_burrows.py
	$(PYBOY_RUN) scripts/test_pilot_puzzles.py
	$(PYBOY_RUN) scripts/test_pilot_puzzle_rooms.py
	$(PYBOY_RUN) scripts/test_pilot_doom.py
	uv run --quiet --with "$(PYBOY_SPEC)" --with lupa python scripts/test_pilot_wyrm_icicles.py
	$(PYBOY_RUN) scripts/test_law_lock.py
	$(PYBOY_RUN) scripts/test_hidden_secrets.py
	$(PYBOY_RUN) scripts/test_hidden_secret_reentry.py
	$(PYBOY_RUN) scripts/test_sanctuary_secret_return.py
	$(PYBOY_RUN) scripts/test_transition_audio.py
	$(PYBOY_RUN) scripts/test_timed_states.py
	$(PYBOY_RUN) scripts/test_controller_policy.py
	uv run --quiet --with pyboy python scripts/test_title_version.py
	uv run --quiet --with pyboy python scripts/test_boss_identity.py
	uv run --quiet --with pyboy python scripts/test_boss_contact.py
	uv run --quiet --with pyboy python scripts/test_boss_movement.py
	uv run --quiet --with pyboy python scripts/test_colossus_signatures.py
	$(PYBOY_RUN) scripts/test_scrolling_colossi.py
	$(PYBOY_RUN) scripts/test_colossal_crystal.py
	$(PYBOY_RUN) scripts/test_colossal_serpent.py
	$(PYBOY_RUN) scripts/test_colossal_cinder.py
	$(PYBOY_RUN) scripts/test_cinder_big.py
	$(PYBOY_RUN) scripts/test_kiln_king.py
	$(PYBOY_RUN) scripts/test_cinder_absorb.py
	$(PYBOY_RUN) scripts/test_cinder_phase_heal.py
	$(PYBOY_RUN) scripts/test_cinder_hit_feedback.py
	$(PYBOY_RUN) scripts/test_cinder_kill_hearts.py
	$(PYBOY_RUN) scripts/test_colossal_mire.py
	$(PYBOY_RUN) scripts/test_colossal_reaper.py
	uv run --quiet --with pillow python scripts/gen_caster_fx_art.py --check
	uv run --quiet --with pillow python scripts/gen_pendulum_art.py --check
	uv run --quiet --with pillow python scripts/gen_pivot_art.py --check
	uv run --quiet --with pillow python scripts/gen_hexa_brood_art.py --check
	uv run --quiet --with pillow python scripts/gen_hexa_ko_art.py --check
	uv run --quiet --with pillow python scripts/gen_hexa_open_art.py --check
	uv run --quiet --with pillow python scripts/gen_rift_sink_art.py --check
	python3 scripts/gen_solmar_art.py --check
	python3 scripts/gen_gear_art.py --check
	python3 scripts/gen_sentry_art.py --check
	python3 scripts/gen_duel_art.py --check
	python3 scripts/gen_bear_art.py --check
	$(PYBOY_RUN) scripts/test_trap_sentry.py
	python3 scripts/gen_hole_art.py --check
	uv run --quiet --with pillow python scripts/gen_golem_huge_art.py --check
	uv run --quiet --with pillow python scripts/gen_splash_wordmark.py --check
	$(PYBOY_RUN) scripts/test_huge_golem.py
	uv run --quiet --with pillow python scripts/gen_hydra_huge_art.py --check
	$(PYBOY_RUN) scripts/test_huge_hydra.py
	uv run --quiet --with pillow python scripts/gen_harkstone_art.py --check
	$(PYBOY_RUN) scripts/test_harkstone.py
	uv run --quiet python scripts/gen_wyrm_tiles.py --check
	uv run --quiet python scripts/gen_bog_tiles.py --check
	python3 scripts/gen_briar_wreath.py --check
	$(PYBOY_RUN) scripts/test_frost_wyrm.py
	$(PYBOY_RUN) scripts/test_rime_limbs.py
	$(PYBOY_RUN) scripts/test_rime_phase_two.py
	$(PYBOY_RUN) scripts/test_bogheart.py
	$(PYBOY_RUN) scripts/test_bog_swallow.py
	uv run --quiet python scripts/gen_dusk_tiles.py --check
	$(PYBOY_RUN) scripts/test_duskharrow.py
	uv run --quiet python scripts/gen_sun_tiles.py --check
	$(PYBOY_RUN) scripts/test_sun_golem.py
	$(PYBOY_RUN) scripts/test_golem_sunfall.py
	$(PYBOY_RUN) scripts/test_golem_fists.py
	$(PYBOY_RUN) scripts/test_golem_sweep_warning.py
	$(PYBOY_RUN) scripts/test_golem_volley.py
	$(PYBOY_RUN) scripts/test_briar_reach.py
	$(PYBOY_RUN) scripts/test_briar_rose_reach.py
	uv run --quiet --with pillow python scripts/gen_boss_wreck_art.py --check
	$(PYBOY_RUN) scripts/test_boss_wrecks.py
	$(PYBOY_RUN) scripts/test_harkstone_armour.py
	$(PYBOY_RUN) scripts/test_harkstone_oracle.py
	$(PYBOY_RUN) scripts/test_boss_shot_visibility.py
	$(PYBOY_RUN) scripts/test_reaper_art_entry.py
	$(PYBOY_RUN) scripts/test_colossal_hydra.py
	$(PYBOY_RUN) scripts/test_colossal_void.py
	$(PYBOY_RUN) scripts/test_finale_acts.py
	uv run --quiet --with pyboy python scripts/test_hexa_dragmar.py
	uv run --quiet --with pyboy python scripts/test_hexa_pilot_aim.py
	$(PYBOY_RUN) scripts/test_hexa_unlock_run.py
	$(PYBOY_RUN) scripts/test_hexa_fall.py
	$(PYBOY_RUN) scripts/test_hexa_readable.py
	$(PYBOY_RUN) scripts/test_hexa_breath.py
	$(PYBOY_RUN) scripts/test_hexa_curtains.py
	$(PYBOY_RUN) scripts/test_hexa_sauran_share.py
	python3 scripts/gen_ending_art.py --check
	uv run --quiet --with "$(PYBOY_SPEC)" --with pillow python scripts/test_ending.py
	uv run --quiet --with pyboy python scripts/test_hexa_body_art_and_contrast.py
	uv run --quiet --with pyboy python scripts/test_void_collapse.py
	uv run --quiet --with pyboy python scripts/test_boss_rewards.py
	$(PYBOY_RUN) scripts/test_boss_drop_persist.py
	$(PYBOY_RUN) scripts/test_starting_hearts.py
	uv run --quiet --with pyboy python scripts/test_convergence_boss_cap.py
	$(PYBOY_RUN) scripts/test_boss_guard.py
	uv run --quiet --with pyboy python scripts/test_convergence_transform.py
	$(PYBOY_RUN) scripts/test_ascended_walk_tiles.py
	uv run --quiet --with pyboy python scripts/test_enemy_identity.py
	$(PYBOY_RUN) scripts/test_medium_cinder.py
	$(PYBOY_RUN) scripts/test_reinforcement_caller.py
	bash scripts/test_enemy_coverage_config.sh
	uv run --quiet --with pyboy python scripts/test_hornet_swarm.py
	uv run --quiet --with pyboy python scripts/test_ooze_cycle.py
	uv run --quiet --with pyboy python scripts/test_ember_movement_roster.py
	uv run --quiet --with pyboy python scripts/test_dusk_midge.py
	uv run --quiet --with pyboy python scripts/test_cinder_kite.py
	$(PYBOY_RUN) scripts/test_kilnback_drills.py
	uv run --quiet --with pyboy python scripts/test_bog_toad.py
	uv run --quiet --with pyboy python scripts/test_orc_late_windup.py
	uv run --quiet --with pyboy python scripts/test_frost_lancer.py
	uv run --quiet --with pyboy python scripts/test_bramble_sprite.py
	uv run --quiet --with pyboy python scripts/test_shard_crab.py
	uv run --quiet --with pyboy python scripts/test_void_halo.py
	uv run --quiet --with pyboy python scripts/test_sunwheel.py
	uv run --quiet --with pyboy python scripts/test_bellwarden.py
	uv run --quiet --with pyboy python scripts/test_warden_stays_beaten.py
	$(PYBOY_RUN) scripts/test_miniboss_variety.py
	uv run --quiet --with pyboy python scripts/test_enemy_density.py
	$(PYBOY_RUN) scripts/test_dungeon_director.py
	$(PYBOY_RUN) scripts/test_return_echo.py
	$(PYBOY_RUN) scripts/test_return_miniboss.py
	$(PYBOY_RUN) scripts/test_hunt_dash.py
	$(PYBOY_RUN) scripts/test_reaper_respec.py
	$(PYBOY_RUN) scripts/test_reaper_scythe_lethal.py
	$(PYBOY_RUN) scripts/test_boss_bar.py
	uv run --quiet --with "$(PYBOY_SPEC)" --with pillow python scripts/test_weapon_glyphs.py
	uv run --quiet --with "$(PYBOY_SPEC)" --with pillow python scripts/test_hud_single_enemy_meter.py
	uv run --quiet --with pyboy python scripts/test_score.py
	uv run --quiet --with pyboy python scripts/test_diagonal_dash.py
	uv run --quiet --with pyboy python scripts/test_block_lower_edge.py
	uv run --quiet --with pyboy python scripts/test_doors.py
	uv run --quiet --with pyboy python scripts/test_rift_sigil.py
	$(PYBOY_RUN) scripts/test_sigil_claim_overhead.py
	uv run --quiet --with pyboy python scripts/test_stage8_sigil_path.py
	uv run --quiet --with pyboy python scripts/test_overworld.py
	$(PYBOY_RUN) scripts/test_regional_riftwild.py
	$(PYBOY_RUN) scripts/test_riftwild_landmarks.py
	$(PYBOY_RUN) scripts/test_riftwild_warden_tap.py
	$(PYBOY_RUN) scripts/test_riftwild_miniboss_calm.py
	$(PYBOY_RUN) scripts/test_riftwild_setpiece.py
	$(PYBOY_RUN) scripts/test_riftwild_tiles.py
	$(PYBOY_RUN) scripts/test_riftwild_phase.py
	$(PYBOY_RUN) scripts/test_riftwild_terrain_map.py
	$(PYBOY_RUN) scripts/test_pgm_demo.py
	uv run --quiet --with pyboy python scripts/test_riftwell.py
	$(PYBOY_RUN) scripts/test_riftwild_dens.py
	$(PYBOY_RUN) scripts/test_riftwild_secrets.py
	$(PYBOY_RUN) scripts/test_riftwild_hook_gaps.py
	$(PYBOY_RUN) scripts/test_riftwild_fairy_ring.py
	$(PYBOY_RUN) scripts/test_riftwild_secret_rocks.py
	$(PYBOY_RUN) scripts/test_antidote.py
	$(PYBOY_RUN) scripts/test_status_floor.py
	$(PYBOY_RUN) scripts/test_riftwild_trader_wares.py
	uv run --quiet --with pyboy python scripts/test_victory.py
	uv run --quiet --with pyboy python scripts/test_gameover.py
	uv run --quiet --with pyboy python scripts/test_title_sprite_leak.py
	uv run --quiet --with pyboy python scripts/test_title_cold_obj_palettes.py
	$(PYBOY_RUN) scripts/test_corner_slide.py
	$(PYBOY_RUN) scripts/test_waygear_layout.py
	$(PYBOY_RUN) scripts/test_boulder_refuse.py
	$(PYBOY_RUN) scripts/test_boulder_passable.py
	$(PYBOY_RUN) scripts/test_bomb_wall.py
	$(PYBOY_RUN) scripts/test_water_ride.py
	$(PYBOY_RUN) scripts/test_auto_waygear.py
	$(PYBOY_RUN) scripts/test_meta_saturation.py
	uv run --quiet --with pyboy python scripts/test_damage_hud.py
	uv run --quiet --with pyboy python scripts/test_corvin_hp_bar.py
	uv run --quiet --with pyboy python scripts/test_heart_pickup.py
	uv run --quiet --with pyboy python scripts/test_pickup_sfx.py
	$(PYBOY_RUN) scripts/test_text_plus.py
	$(PYBOY_RUN) scripts/test_hud_hearts_agree.py
	$(PYBOY_RUN) scripts/test_pickup_reachability.py
	uv run --quiet --with pyboy python scripts/test_unlock_feedback.py
	$(PYBOY_RUN) scripts/test_crystal_drum_hiss.py
	uv run --quiet --with pyboy python scripts/test_vampiric_sigil.py
	uv run --quiet --with pyboy python scripts/test_shop_surge.py
	uv run --quiet --with pyboy python scripts/test_sauran_regen.py
	uv run --quiet --with pyboy python scripts/test_surge.py
	uv run --quiet --with pyboy python scripts/test_powerups.py
	$(PYBOY_RUN) scripts/test_longreach_trail.py
	$(PYBOY_RUN) scripts/test_enemy_wall_samples.py
	$(PYBOY_RUN) scripts/test_shade_clear.py
	$(PYBOY_RUN) scripts/test_balance_arena_wardens.py
	$(PYBOY_RUN) scripts/test_cinder_peel_holds.py
	$(PYBOY_RUN) scripts/test_powerup_ceremony.py
	$(PYBOY_RUN) scripts/test_powerup_phase2.py
	$(PYBOY_RUN) scripts/test_formation_uptime.py
	$(PYBOY_RUN) scripts/test_powerup_roulette.py
	$(PYBOY_RUN) scripts/test_powerup_shrine.py
	$(PYBOY_RUN) scripts/test_no_roulette_in_merchant_rooms.py
	$(PYBOY_RUN) scripts/test_confusion.py
	bash scripts/test_miniboss_escorts.sh $(BINDIR)/$(PROJECT).gbc
	uv run --quiet --with pyboy python scripts/test_miniboss_spawn_reach.py
	uv run --quiet --with pyboy python scripts/test_riftwild_guard_spawn.py
	$(PYBOY_RUN) scripts/test_trap_boss_unstick.py
	$(PYBOY_RUN) scripts/test_boss_unstick.py
	$(PYBOY_RUN) scripts/test_trap_rift_sink.py
	bash scripts/test_rift_sigil_pathing.sh $(BINDIR)/$(PROJECT).gbc
	bash scripts/test_sigil_sanctuary_return.sh $(BINDIR)/$(PROJECT).gbc
	bash scripts/test_picsean_victory_replay.sh $(BINDIR)/$(PROJECT).gbc
	bash scripts/test_balance_bot_determinism.sh $(BINDIR)/$(PROJECT).gbc
	bash scripts/test_weapon_trade_policy.sh $(BINDIR)/$(PROJECT).gbc
	bash scripts/test_town_continuation.sh $(BINDIR)/$(PROJECT).gbc
	bash scripts/test_wolfkin_cadence_policy.sh $(BINDIR)/$(PROJECT).gbc
	bash scripts/test_wolfkin_leech_lane.sh $(BINDIR)/$(PROJECT).gbc
	bash scripts/test_wolfkin_unsealed_exit.sh $(BINDIR)/$(PROJECT).gbc
	bash scripts/test_giant_wall_dash.sh $(BINDIR)/$(PROJECT).gbc
	bash scripts/test_balance_observation_trace.sh $(BINDIR)/$(PROJECT).gbc
	bash scripts/test_picsean_convergence_policy.sh $(BINDIR)/$(PROJECT).gbc
	bash scripts/test_wolfkin_mire_entry.sh $(BINDIR)/$(PROJECT).gbc
	bash scripts/test_boss_relic_collection.sh $(BINDIR)/$(PROJECT).gbc
	uv run --quiet --with pyboy python scripts/test_leech_detach.py
	bash scripts/test_sauran_boss_policy.sh $(BINDIR)/$(PROJECT).gbc
	bash scripts/test_sauran_miniboss_guard.sh $(BINDIR)/$(PROJECT).gbc
	bash scripts/test_sauran_frost_miniboss_lane.sh $(BINDIR)/$(PROJECT).gbc
	bash scripts/test_sauran_open_room_exit.sh $(BINDIR)/$(PROJECT).gbc
	bash scripts/test_sauran_rope_policy.sh $(BINDIR)/$(PROJECT).gbc
	bash scripts/test_death_telemetry.sh $(BINDIR)/$(PROJECT).gbc
	bash scripts/test_corvin_boss_policy.sh $(BINDIR)/$(PROJECT).gbc
	bash scripts/test_corvin_spore_policy.sh $(BINDIR)/$(PROJECT).gbc
	bash scripts/test_corvin_riftwild_pathing.sh $(BINDIR)/$(PROJECT).gbc
	bash scripts/test_vespine_boss_policy.sh $(BINDIR)/$(PROJECT).gbc
	bash scripts/test_vespine_flutterbat_pathing.sh $(BINDIR)/$(PROJECT).gbc
	bash scripts/test_vespine_rope_escape.sh $(BINDIR)/$(PROJECT).gbc
	bash scripts/test_balance_replay.sh $(BINDIR)/$(PROJECT).gbc

# Release/hardware gate: static cartridge header plus a true battery-backed
# suspend across emulator process restart. Safe to run before GB Operator flash.
preflight: all repro-check
	python3 scripts/check_cartridge.py $(BINDIR)/$(PROJECT).gbc
	uv run --quiet --with pyboy python scripts/test_suspend.py
	uv run --quiet --with pyboy python scripts/test_suspend_range.py
	uv run --quiet --with pillow python scripts/check_media.py

demo-check: demo-kit
	$(PYBOY_RUN) scripts/test_quest_guidance.py
	python3 scripts/quintra_version.py --self-test
	$(PYBOY_RUN) scripts/test_title_version.py
	$(PYBOY_RUN) scripts/test_shop_surge.py
	$(PYBOY_RUN) scripts/test_magic.py
	$(PYBOY_RUN) scripts/test_boss_identity.py
	$(PYBOY_RUN) scripts/test_descent_colossus_hp.py
	$(PYBOY_RUN) scripts/test_descent_colossus_hit.py
	$(PYBOY_RUN) scripts/test_descent_colossus_dealt.py
	$(PYBOY_RUN) scripts/test_boss_rewards.py
	$(PYBOY_RUN) scripts/test_boss_drop_persist.py
	$(PYBOY_RUN) scripts/test_performance.py
	$(PYBOY_RUN) scripts/test_transition_audio.py
	$(PYBOY_RUN) scripts/test_gameover.py
	$(PYBOY_RUN) scripts/test_title_sprite_leak.py
	$(PYBOY_RUN) scripts/test_title_cold_obj_palettes.py
	$(PYBOY_RUN) scripts/test_corner_slide.py
	$(PYBOY_RUN) scripts/test_suspend.py
	$(PYBOY_RUN) scripts/test_suspend_range.py
	$(PYBOY_RUN) scripts/test_continue_grace.py
	$(PYBOY_RUN) scripts/test_contact_cadence.py
	tools/build_itch_web.sh

# Fresh-copy determinism: rebuild without obj/target/current ROM and demand
# exact cartridge bytes. This catches filesystem-dependent source/link order.
repro-check: all
	bash scripts/check_reproducible.sh

media: all
	bash scripts/capture_media.sh

media-check: all
	uv run --quiet --with pillow python scripts/check_media.py

# Local, dependency-free browser of every stage, final Colossus, and monster.
# Generated caps come from the linked cartridge in each enemy's actual stage
# palette/VRAM context; the browser itself can be opened directly from disk.
showcase: all
	$(PYBOY_RUN) scripts/build_showcase.py
	$(PYBOY_RUN) scripts/check_showcase.py

showcase-check:
	$(PYBOY_RUN) scripts/check_showcase.py

# Controller-only heuristic agents. Unlike smoke tests, these receive no HP
# or entity writes and produce comparable per-class run telemetry.
# mGBA runs Lua 5.4 and the bot uses its bitwise operators, so a distro
# default luac 5.1 rejects valid code (#203). Prefer luac5.4, as CI does.
LUAC ?= $(shell command -v luac5.4 || command -v luac)
check-balance-bot:
	@$(LUAC) -v 2>&1 | grep -q 'Lua 5\.[34]' || { \
	  echo "check-balance-bot: $(LUAC) is not Lua 5.3+; install lua5.4 (mGBA's Lua)" >&2; exit 1; }
	@$(LUAC) -p scripts/quintra_balance_bot.lua
	python3 scripts/test_balance_arena_caps.py
	python3 scripts/test_final_sigil_rate.py

balance: all check-balance-bot
	QUINTRA_BALANCE_MIN_SHOP_RUNS=2 \
	QUINTRA_BALANCE_MAX_COMBAT_STALLS=0 QUINTRA_BALANCE_MAX_ROUTE_STALLS=0 \
	QUINTRA_BALANCE_MAX_WORLD_HOPS=150 \
	bash scripts/run_balance_bot.sh $(BINDIR)/$(PROJECT).gbc

# Turn retained QUINTRA_BALANCE_DEBUG_DIR event logs into an actionable
# collision/ability summary. Example: make agent-events AGENT_EVENTS_DIR=tmp/agent-debug
agent-events:
	@test -n "$(AGENT_EVENTS_DIR)" || (echo "set AGENT_EVENTS_DIR=tmp/agent-debug" >&2; exit 2)
	python3 scripts/report_agent_events.py "$(AGENT_EVENTS_DIR)"

# Decode the read-only controller watchdog's compact geometry artifacts.
# Example: make stall-maps STALL_MAP_DIR=tmp/agent-debug
stall-maps:
	@test -n "$(STALL_MAP_DIR)" || (echo "set STALL_MAP_DIR=tmp/agent-debug" >&2; exit 2)
	python3 scripts/report_stall_maps.py "$(STALL_MAP_DIR)" --last

# Controller-only policy search: compares giant movement plus optional lunge
# and Sauran-shield body-buffer policies using real ROM and ordinary inputs.
# Defaults to Sauran + Corvin; override QUINTRA_POLICY_* to widen the experiment.
policy-sweep: all check-balance-bot
	bash scripts/sweep_giant_policy.sh $(BINDIR)/$(PROJECT).gbc

# Long-form pre-show soak: three entropy samples per champion and enough
# emulated time for a cautious full clear. Every champion must clear twice;
# missing reports, skipped economies, and live-enemy/route stalls fail the target.
# Every generated enemy ID must appear in the fresh controller matrix. The
# list is derived from codegen, so a new monster cannot be silently omitted.
endurance: all check-balance-bot
	QUINTRA_BALANCE_REPS=3 QUINTRA_BALANCE_FRAMES=90000 \
	QUINTRA_BALANCE_MIN_WINS=2 QUINTRA_BALANCE_MIN_SHOP_RUNS=3 \
	QUINTRA_BALANCE_MAX_COMBAT_STALLS=0 \
	QUINTRA_BALANCE_MAX_ROUTE_STALLS=0 QUINTRA_BALANCE_MAX_WORLD_HOPS=150 \
	QUINTRA_BALANCE_REQUIRED_ENEMIES="$$(bash scripts/released_enemy_ids.sh)" \
	QUINTRA_BALANCE_STALL_FRAMES=7200 \
	QUINTRA_BALANCE_OUT=$(CURDIR)/tmp/endurance-runs.csv \
	bash scripts/run_balance_bot.sh $(BINDIR)/$(PROJECT).gbc

# Weekly Endurance (#203): the same 90k-frame matrix, failing only on what
# the pilot can already promise - every (run, class) row reported, no
# combat or route stall. Wins, shop runs and enemy coverage are reported but
# not gated until the pilot survives stage 1 (strict gate: make endurance).
endurance-report: all check-balance-bot
	QUINTRA_BALANCE_REPS=3 QUINTRA_BALANCE_FRAMES=90000 \
	QUINTRA_BALANCE_MAX_COMBAT_STALLS=0 \
	QUINTRA_BALANCE_MAX_ROUTE_STALLS=0 QUINTRA_BALANCE_MAX_WORLD_HOPS=150 \
	QUINTRA_BALANCE_STALL_FRAMES=7200 \
	QUINTRA_BALANCE_OUT=$(CURDIR)/tmp/endurance-runs.csv \
	bash scripts/run_balance_bot.sh $(BINDIR)/$(PROJECT).gbc

fatal-report:
	python3 scripts/report_fatal_context.py tmp/endurance-runs.csv

# Fixed-world all-champion diagnostic: every vessel uses controller input to
# enter the same frame-derived procgen run. It reports honest outcomes rather
# than claiming the current balance already meets the endurance delivery bar.
fixed-controller-matrix: all check-balance-bot
	bash scripts/fixed_controller_matrix.sh $(BINDIR)/$(PROJECT).gbc

# Human-facing boss tuning starts with observed cartridge timing, not only
# health math. This reuses the paired fixed-world pilot and prints per-stage
# median clear frames with the class/fatal context alongside it. Its very high
# stall threshold makes it a diagnostic report; `endurance` remains the gate.
boss-pacing: fixed-controller-matrix
	cargo run --quiet --manifest-path Cargo.toml -p quintra-mgba -- \
		report $(CURDIR)/tmp/fixed-controller-matrix.csv --runs 1 --classes 5 \
		--min-wins 0 --min-shop-runs 0 --stall-frames 999999

# Quick external-policy diagnostic over all progression-matched live bosses.
# This is not a delivery balance gate: the mGBA controller/replay remains the
# authoritative whole-run evidence, while this catches PyBoy curriculum and
# observation regressions (walkability, class identity, projectile lanes).
AUDIT_DIFFICULTY ?= normal
boss-curriculum-audit: stage-states
	@$(PYBOY_RUN) scripts/audit_boss_curriculum.py \
		--rom "$(BINDIR)/$(PROJECT).gbc" --state-dir "$(STATE_OUT)" \
		--difficulty "$(AUDIT_DIFFICULTY)"

# Complement the giant sample with the ordinary room at each progression-
# matched Normal stage entry. Reports exits, deaths, HP loss, density, and
# projectile pressure independently so boss and room tuning cannot mask one
# another.
room-curriculum-audit: stage-states
	@$(PYBOY_RUN) scripts/audit_room_curriculum.py \
		--rom "$(BINDIR)/$(PROJECT).gbc" --state-dir "$(STATE_OUT)" \
		--difficulty "$(AUDIT_DIFFICULTY)"

# Four completed Picsean seeds; complements the all-class soak above.
picsean-endurance: all check-balance-bot
	bash scripts/test_picsean_endurance.sh $(BINDIR)/$(PROJECT).gbc

# Deterministic all-nine-boss controller proof plus clean-emulator replay.
victory-proof: all check-balance-bot
	bash scripts/test_picsean_victory_replay.sh $(BINDIR)/$(PROJECT).gbc

# Targeted controller proof for the formerly-stalled final mandatory fixture.
final-sigil-proof: all check-balance-bot
	bash scripts/test_final_sigil_controller.sh $(BINDIR)/$(PROJECT).gbc

# Human play
play: all
	@bash mgba-qt.sh $(BINDIR)/$(PROJECT).gbc

# External emulator fixtures for testing/RL at dungeon, post-boss Riftwild,
# and village milestones. These are PyBoy save states in tmp/, never ROM or
# battery-SRAM data. `build` refreshes the
# requested output after the ROM link; this target remains a discoverable
# explicit command and accepts STATE_OUT for an alternate curriculum set.
stage-states: all

# Analogue Pocket cannot consume PyBoy/mGBA snapshots directly. Export the
# full hash-bound curriculum as 460 separately named ROM/battery-save pairs:
# two difficulties, five champions, stage entry/court/sanctuary/boss states,
# eight Riftwild arrivals, and both villages. Nested folders keep it browsable.
# Every SRAM image must cold-resume through the cartridge's real CONTINUE path.
pocket-test-saves: all
	@$(PYBOY_RUN) scripts/make_pocket_test_saves.py \
		--rom "$(BINDIR)/$(PROJECT).gbc" --states "$(STATE_OUT)" \
		--out "$(POCKET_STATE_OUT)" --difficulty all --checkpoint all

demo-kit: all
	@$(PYBOY_RUN) scripts/make_demo_kit.py \
		--rom "$(BINDIR)/$(PROJECT).gbc" --states "$(STATE_OUT)" \
		--out "$(DEMO_KIT_OUT)"

# Native mGBA equivalents for hands-on testing in mGBA-Qt. Generation covers
# the same 460 champion/difficulty/checkpoint combinations as the PyBoy set and
# independently starts one file from every family through mGBA's -t loader.
mgba-states: all
	@python3 scripts/make_mgba_states.py \
		--rom "$(BINDIR)/$(PROJECT).gbc" --out "$(MGBA_STATE_OUT)" \
		--mgba "$(MGBA_BIN)"

# Fast native-format contract used by `make verify`.
mgba-state-smoke:
	@python3 scripts/make_mgba_states.py \
		--rom "$(BINDIR)/$(PROJECT).gbc" --out "$(MGBA_STATE_SMOKE_OUT)" \
		--mgba "$(MGBA_BIN)" --difficulty easy
	@python3 scripts/test_compass_mgba.py \
		--rom "$(BINDIR)/$(PROJECT).gbc" --states "$(MGBA_STATE_SMOKE_OUT)" \
		--mgba "$(MGBA_BIN)"

# Controller-driven periodic capture. The default begins from the plausible
# stage-four Wolfkin Easy curriculum and emits a fresh PyBoy checkpoint every
# five emulated minutes for thirty minutes. If an entire interval makes no
# forward progress, the external trainer records a manifest-bound advance to
# the next stage entry rather than publishing six copies of one stuck room.
timed-states: all
	@$(PYBOY_RUN) scripts/run_pyboy_checkpoints.py \
		--rom "$(BINDIR)/$(PROJECT).gbc" --out "$(TIMED_STATE_OUT)" \
		--state "$(TIMED_STATE_START)" \
		--minutes "$(TIMED_MINUTES)" --checkpoint-minutes 5

# Preferred hands-on training set: the real mGBA controller plays one fixed
# Easy Picsean expedition and serializes native states every five emulated
# minutes. Every file is then cold-loaded through mGBA's -t startup path.
timed-mgba-states: all check-balance-bot
	@python3 scripts/make_timed_mgba_states.py \
		--rom "$(BINDIR)/$(PROJECT).gbc" --out "$(TIMED_MGBA_STATE_OUT)" \
		--mgba "$(MGBA_BIN)" --minutes "$(TIMED_MINUTES)" \
		--checkpoint-minutes 5

# Open a manifest-verified external checkpoint for hands-on deep testing.
# Closing the window writes passive room/HP/map/boss timing telemetry under
# tmp/human-playtests; the observer never supplies input or mutates cartridge
# state. Set PLAYTEST_REPORT_DIR to retain the JSON somewhere else.
# Examples: `make play-state STAGE=3`,
# `make play-state STAGE=3 CHECKPOINT=court DIFFICULTY=easy`,
# `make play-state STAGE=7 CHECKPOINT=sanctuary HERO=sauran`,
# `make play-state STAGE=7 CHECKPOINT=boss HERO=sauran`, or
# `make play-state STAGE=1 CHECKPOINT=riftwild DIFFICULTY=easy`, or
# `make play-state STAGE=3 CHECKPOINT=village DIFFICULTY=easy`.
STAGE ?= 1
DIFFICULTY ?= normal
CHECKPOINT ?= entry
HERO ?= wolfkin
PLAYTEST_REPORT_DIR ?= $(CURDIR)/tmp/human-playtests
play-state:
	@$(PYBOY_RUN) scripts/play_stage_state.py --rom "$(BINDIR)/$(PROJECT).gbc" \
		--state-dir "$(STATE_OUT)" --stage "$(STAGE)" --difficulty "$(DIFFICULTY)" \
		--checkpoint "$(CHECKPOINT)" --champion "$(HERO)" \
		--report-dir "$(PLAYTEST_REPORT_DIR)"

# Open the matching ROM-bound native state in the project's software-rendered
# mGBA-Qt wrapper. Unlike play-state this is the exact emulator the human uses.
play-mgba-state:
	@python3 scripts/play_mgba_state.py --rom "$(BINDIR)/$(PROJECT).gbc" \
		--state-dir "$(MGBA_STATE_OUT)" --stage "$(STAGE)" \
		--difficulty "$(DIFFICULTY)" --checkpoint "$(CHECKPOINT)" \
		--champion "$(HERO)"

# Open one of the controller-produced five-minute checkpoints without a ROM
# rebuild. The manifest rejects stale cartridge, PyBoy, or state bytes; the
# same readiness pause and passive human report used by play-state apply here.
play-timed-state:
	@$(PYBOY_RUN) scripts/play_timed_state.py --rom "$(BINDIR)/$(PROJECT).gbc" \
		--state-dir "$(TIMED_STATE_OUT)" --minutes "$(TIMED_CHECKPOINT)"

# Open the equivalent native mGBA training beat (5, 10, ... 30 minutes).
play-timed-mgba-state:
	@python3 scripts/play_timed_mgba_state.py --rom "$(BINDIR)/$(PROJECT).gbc" \
		--state-dir "$(TIMED_MGBA_STATE_OUT)" --minutes "$(TIMED_CHECKPOINT)"

info:
	@echo "Quintra build info:"
	@echo "  Project:   $(PROJECT)"
	@echo "  Sources:   $(words $(SRCS)) .c files"
	@echo "  Output:    $(BINDIR)/$(PROJECT).gbc"
	@echo "  Toolchain: $(LCC)"
