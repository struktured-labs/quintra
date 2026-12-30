# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**Quintra** — a top-down action roguelike for Game Boy Color, native CGB, written in C with GBDK-2020. Pure roguelike (only knowledge persists), 5 monster-human classes, procgen rooms every run, a suspend save on every room entry that is wiped on death, item-driven builds (no XP grinding). Heavy Penta Dragon mechanical influence (bullet-hell projectile patterns, form-energy mechanics) crossed with Zelda LA / FF Adventure / Ultima ROV (top-down maze exploration, items as permanent character expansions).

**The novelty layer:** all *dev-host* tooling and content authoring is in Rust under `tools/`. The C runtime is the only thing that ships on cart. Typed Rust content schema catches invalid items/enemies/biomes at `cargo build`, never at runtime. The seam is `src/generated/`.

**Lineage:** this project began as a Penta Dragon DX colorization effort (that history lives in the separate `penta-dragon-dx` repo) and pivoted into Quintra, a Penta-inspired but wholly original game.

**Current Status:** v0.20.57 (`QUINTRA_VERSION` in `src/game/version.h`;
latest tag `v0.20.57-beta129`). Playable end to end, **banked ROM** (autobank; see
the 2026-07-05 banking spec — new gameplay files need `#pragma bank 64` or up, never 255, +
`BANKED`, and `scripts/check_rom_layout.py` gates every link). The cartridge
is not in git. `make` writes `rom/working/quintra.gbc`; the ROM CI job
uploads that file as the `quintra-gbc` artifact. The itch.io browser player
lives under `web/`.

TITLE (pulsing + music, CONTINUE when a suspend save exists, SELECT for
records and help) → CLASS_SELECT (Wolfkin, Sauran, Corvin, Picsean, Vespine;
live preview + cursor + SFX) → nine themed dungeons (Crystal Caverns →
Verdant Hollow → Ember Depths → Frost Vault → Toxic Mire → Shadow Keep →
Golden Temple → Bloodmoon → Void Sanctum). Dungeons are procedural grids of
up to 6×5 cells, three to a region, with a
three-screen village between regions and the 4×4 Riftwild overworld after a
cleared dungeon. Each dungeon has a mini-boss, a merchant, and a Colossus
with a HUD HP bar. Beat all 9 → VICTORY, then an optional post-win descent.

Combat: A = class primary, B = the selected hero spell (tap = attack spell,
1 MP; hold = ward, 2 MP; the Pack aim page also picks a secondary B weapon), A+B = Oath at 2 MP and
full-MP Spirit Convergence, plus a Will meter. DEF/LCK/elemental, hit-flash
+ hit-stop + knockback both ways, pickup magnetism, dodge-dash. SRAM bank 0
suspends the run on room entry and clears it on death (permadeath holds),
except a fall in a live Colossus fight, which keeps the arena-door save so
CONTINUE retries the fight (#579);
SRAM bank 1 keeps best score, runs, wins, and best win time. Shoot cracked
walls for treasure rooms.

Content counts are the `registry_counts` test in `content/src/lib.rs`:
**5 classes, 28 items, 35 enemies, 9 stages**, plus one Zelda overworld.
That replaces the v0.15 summary (15 items, 8 enemies, six rooms a stage).
`make verify` runs cargo tests, the gameplay smoke, and the C↔Rust procgen
parity check.

### Controls
- D-pad move (double-tap a direction to dodge-dash with i-frames) · A
  primary weapon · B hero spell (tap attack 1 MP, hold ward 2 MP) · A+B oath (2 MP)
  · START pack screen · SELECT map/compass · shoot the glowing amber cracked
  walls for secrets · title: A continues a suspended run, SELECT opens
  records and help.

### Toolchain

- **GBDK-2020 v4.5.0** at `~/gbdk` (C runtime)
- **SDCC 4.5.1** (included with GBDK)
- **Rust stable** (host-side tooling only — never compiled into ROM)
- Compiler driver: `~/gbdk/bin/lcc`

### Why a Rust tooling layer?

Rust cannot target GBC's Sharp SM83 CPU — no LLVM/GCC backend exists. Game runtime *must* be C. But Rust shines on the host side for content authoring: typed schemas, compile-time invariant checking, deterministic procgen reference impls, automated asset processing. See `docs/superpowers/specs/2026-06-30-quintra-engine-design.md` for the full architecture.

## Common Commands

### Build

```bash
make            # cargo codegen → SDCC → rom/working/quintra.gbc
make clean      # clean C build
make cleangen   # wipe src/generated/
make cleanall   # nuke everything
make info       # print build summary
```

### Test / Play

```bash
make test       # build + headless mGBA + screenshots (Phase 3+)
make play       # build + launch mGBA-qt for human testing
```

### Rust tooling

```bash
cd tools
cargo build --release             # build all crates
cargo test                        # run all Rust tests
cargo run -p quintra-codegen      # regen src/generated/ from content/
cargo run -p quintra-assets       # PNG → tile data (Phase 2+)
cargo run -p quintra-mgba         # mGBA debug TUI (Phase 3+)
```

## Architecture

```
penta-dragon-remake/
├── src/                  # C runtime (ONLY thing in the ROM)
│   ├── core/             # types, allocator, RNG, banking, fixed-point
│   ├── render/           # palette, OAM, BG/tilemap, top-down scroll
│   ├── audio/            # music + SFX
│   ├── input/            # joypad
│   ├── game/             # screens, ECS-lite, combat, procgen runtime
│   ├── generated/        # Rust → C tables (gitignored)
│   └── main.c
├── tools/                # Rust workspace (host-only)
│   └── crates/
│       ├── quintra-content/   # typed content schema
│       ├── quintra-codegen/   # content → C tables emitter
│       ├── quintra-assets/    # PNG → tile data
│       ├── quintra-procgen/   # reference procgen + rng
│       └── quintra-mgba/      # mGBA debug bridge
├── content/              # hand-authored content (Rust source)
├── assets/               # raw PNGs + music
├── docs/superpowers/specs/    # design docs
├── rom/working/          # local/CI build output (gitignored; not a Release asset)
└── Makefile
```

### Cart spec
- **MBC5 + RAM + battery** (cart type 0x1B)
- **2 MiB ROM (128 banks)**: banks 1-63 are full or nearly so, so new files
  are pinned to bank 64 and up (`#pragma bank 64`); `scripts/check_cartridge.py`
  expects this size
- **Auto-sized ROM** via `-autobank` — NEVER add a fixed bank count
  (`-Wm-yo<n>`/`-Wl-yo`): it suppresses auto sizing and collapses banked code
  into banks 0–1, breaking boot silently (see Makefile warning)
- **32 KB SRAM** (4 × 8KB banks)
- **CGB only** (`-Wm-yC` enforces)

### Memory layout

See `docs/superpowers/specs/2026-06-30-quintra-engine-design.md` §2 for the full bank/WRAM/SRAM plan. High-level:
- Banks 0–7: hot engine code (always resident)
- Banks 8+: warm/cold content + per-biome data
- WRAM `$C100`: 32-slot entity table (768 B)
- WRAM `$C400`: player state
- SRAM 0: suspend save; SRAM 1: meta-progress; SRAM 2: stats

### Build flow

1. `cargo run -p quintra-codegen` reads `content/*.rs` → emits `src/generated/*.{c,h}`
2. `cargo run -p quintra-assets` processes `assets/` → tile/sprite C arrays
3. SDCC compiles `src/**/*.c` (including generated) → `rom/working/quintra.gbc`

The Makefile chains these. `cargo build` failures fail the whole build — no ROM is emitted if content is invalid.

## Development conventions

### C runtime
- Plain GBDK-2020 idioms: `void main(void)`, `wait_vbl_done()`, `SHOW_BKG`, etc.
- Typedefs in `src/core/types.h`: `u8/i8/u16/i16/u32/i32`, `fix8_t` for 8.8 fixed point
- Typed IDs (`class_id_t`, `item_id_t`, etc.) — opaque newtypes, opaque to C
- `BANKED` keyword for far-bank functions
- `__addressmod` far pointers for cross-bank data reads
- One cross-bank far call per frame stage; no nested banking
- SDCC 4.5.1 can pass a stale HL as `&array[i]` right after a compare on
  the same element (#444). Pass the index and take `&array[i]` in the
  callee; `scripts/check_sdcc_hl_reuse.py` gates every link
- SDCC 4.5.1 can also drop `hit = (a < f); f = a;` outright, with no compare
  and no store to `f` (#1303). Use temporaries, store, then compare in an `if`;
  `scripts/check_sdcc_dropped_compare.py` gates every link

### Rust tooling
- 2021 edition, MSRV 1.75
- `#![forbid(unsafe_code)]` in all crates
- Container types with `&'static [T]` skip serde (hand-authored Rust consts only)
- Leaf scalars (enums) keep serde for future RON support
- Validation always before emit: orphan ID, oversize table → cargo build fails

### Spec-first
- New systems get spec entries before code — see `docs/superpowers/specs/`
- Spec is source of truth for memory layout, bank plan, RPG numbers

## Testing

### Headless (preferred for automation)
- `make test` boots ROM in headless mGBA + screenshots (Phase 3+)
- Save-state anchors at title / mid-combat / rest-room / boss for fast regression
- NEVER launch mgba-qt GUI during automated testing (KDE Wayland)
- ALWAYS clean stray Xvfb procs: `pkill -9 -f 'Xvfb :'`
- Lua `emu:screenshot()` needs the patched headless mGBA (#206): stock
  `mgba-headless` writes an empty PNG. `scripts/build_mgba_headless.sh` builds
  the CI binary into `tmp/mgba-pinned`; set `QUINTRA_MGBA_BIN` to use it.
  `scripts/check_mgba_screenshot.sh` is the contract.
- Power-on boots into the lore intro (`SCREEN_INTRO`). PyBoy tests mute it, and the foyer vignette, via `scripts/quintra_sitecustomize` (`PYTHONPATH`, set by the Makefile and CI). It writes `_attract_mute = 1` every frame, which also disables title attract. Opt out with `QUINTRA_KEEP_INTRO=1` / `QUINTRA_KEEP_VIGNETTES=1`. New boot-timed scripts must do the same.
- Attract demos are recorded inputs (`assets/attract/*.json`). Rerecord them with `scripts/record_attract_demo.py` after gameplay changes to the stage 1 or Verdant Hollow opening, then run `--emit`. `test_attract_mode.py` reports a drift. The recorder starts its run through attract itself, so its trace is playback's (#2044). Record slot 0 first, emit and rebuild, then slot 1, which plays after it.
- Scratch files go to `$TMPDIR` when it is set, else to the repo's `tmp/`, and never to `/tmp` (#1073). Shell scripts use `QTMP="${TMPDIR:-$ROOT/tmp}"`, Python uses `scripts/quintra_tmp.py`, and `scripts/check_no_tmp.py` gates it in CI.

### Rust unit tests
- `cargo test` — content validation, procgen determinism, codegen output,
  sprite-pipeline golden test (quintra-assets output == checked-in
  sprites_gen.c), room-shape property tests (door connectivity across
  seeds, lane clearance, boss sealing)
- xorshift32 determinism is pinned by test — the on-cart C impl must match
- `uv run --with pyboy python scripts/test_procgen_parity.py` — cross-seam
  check: quintra-procgen's reference tilemap vs the real ROM's WRAM for
  seeded rooms (plain/mini-boss/shop/rest/boss). Run after ANY change to
  procgen.c's RNG call order or room layout code.

### mGBA MCP
- When available, prefer MCP `mgba_*` tools over CLI subprocess

## Legal Notice

Quintra is wholly original — no assets from Penta Dragon or any other game are used. This repository contains no original ROMs.
