# Talk: one developer, a fleet of agents, a Game Boy Color cartridge

About 10 minutes plus questions. Slides are the route shots from
`scripts/pgm_demo.py route` (see [README](README.md)) and the GitHub pages
named below. Counts are as of `main` on 2026-12-11; refresh them with
`git log --oneline | wc -l` and `gh pr list --state merged --limit 1000`.

## 1. The game (1 min)

- Quintra: an original top-down action roguelike for the Game Boy Color,
  written in C (GBDK-2020) for a real MBC5 cartridge. Five monster heroes,
  nine procedural dungeons, bullet-hell Colossi, a 6×6 overworld.
- Show: `contact.png` (title → Riftwild → two field seams → Compass), then
  hand over the controller.

## 2. The constraint that shapes everything (1 min)

- 1 MiB of ROM in 16 KiB banks, and work RAM already at its limit. Every
  bank must keep 256 B free and the stack 384 B of headroom, or the build
  fails (`scripts/check_rom_layout.py`).
- The ROM is C, but the content (items, enemies, stages) is typed Rust on
  the host. Invalid content fails `cargo build`, so it never reaches the
  cartridge.

## 3. The workflow (3 min)

- One human sets direction and makes design calls. A coordinator agent
  hands out issues. Many coding agents ("lanes") run in parallel, each in
  its own git worktree.
- The loop for every change:
  1. Claim the GitHub issue in a comment, so no two lanes collide.
  2. Reproduce and measure in a **headless** emulator (PyBoy). There is no
     window and no human in the loop.
  3. Fix, then prove it: the two mandatory boot tests, the related PyBoy
     contracts, the ROM layout gate, and the C-vs-Rust procgen parity check.
  4. Open a PR; the lane merges it once CI is green. Design calls are
     written on the issue, where the next lane reads them.
- Scale: about 1,300 commits and 430 merged PRs on `main`, and over 100
  design specs in `docs/superpowers/specs/`.

## 4. Case study: a 1.5-second freeze (3 min) — issue #755

- Symptom: crossing between overworld fields froze play for 69–89 frames.
- Measure: hook every function entry in the emulator and charge the time
  between them. About 27 frames were one loop that drew a column of tiles,
  doing two multiplies per tile.
- Fix (#756): walk the tile arrays with a pointer. East/west crossings
  went 81 → 56 and 89 → 61 frames.
- Proof: after all nine crossings in the regression test, the background
  map, both attribute planes and the scroll registers are byte-identical
  to the old ROM. Faster, and provably the same picture.
- The honest part: a follow-up rewrite (#766) also looked byte-identical
  on those crossings, but CI caught it breaking the serpent Colossus's
  defeat (its reward-slot cleanup), a path the dumps never touched. It was
  closed, not merged. The gates are the point.

## 5. Case study: a map that shows the real land (1 min) — issue #291

- The designer asked the Compass to show actual terrain. The design call
  went on the issue: existing tiles and palettes only, same navigation,
  ship in slices.
- Three slices merged: terrain sampled on field entry into cartridge
  SRAM, then mountains, then climate marks. Each slice came with a test
  that reads the record back out of SRAM and diffs the drawn map.
- Show: `04-compass-chart.png`.

## 6. Questions to invite

- What do the agents get wrong? (Timing-sensitive tests; claims that are
  right on the cases measured and wrong elsewhere.)
- What stays human? (Design calls, what counts as fun, and when to ship.)
- Can I play it? (Hand over the controller, or the itch.io browser build.)
