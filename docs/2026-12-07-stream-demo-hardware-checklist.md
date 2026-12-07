# Stream demo: hardware checklist (Analogue Pocket docked, MiSTer)

`make demo-kit` writes `builds/quintra-demo-kit/` (gitignored; never commit
it, it contains the ROM). Rebuild the kit against the exact ROM you will show:
battery saves are bound to that ROM's RAM layout. `DEMO-RUNBOOK.txt` and
`manifest.json` in the kit record the ROM version and SHA-256.

The generator has already proven every station headlessly
(`scripts/demo_station_check.py`):

- cold boot, then CONTINUE, resumes the expected stage, hero and difficulty
- a power cycle with SRAM written back still CONTINUEs into the same run
- a real combat death wipes the suspend, so the title offers no CONTINUE,
  and START still begins a clean run
- restoring the pristine save resumes the identical run

The checks below confirm the same behaviour on real hardware.

## Stations

| Station | Resumes |
|---|---|
| QDEMO 1 FIRST ROOM | Stage 1 first room, Wolfkin, Normal |
| QDEMO 2 BOOMERANG SHOP | Stage 1 merchant with coins, Boomerang in stock |
| QDEMO 3 CRYSTAL BOSS | Stage 1 Crystal Colossus, Wolfkin, Normal |
| QDEMO 4 RIFTWILD | Riftwild after Stage 1 |
| QDEMO 8 BLOODMOON SAURAN EASY | Stage 8 Bloodmoon entry, Sauran, Easy |
| QDEMO 8B BLOODMOON BOSS SAURAN EASY | Stage 8 boss door, Sauran, Easy |

## Rules for whoever runs the table

1. **B** skips the lore intro. Do not press START to skip it: START at the
   title starts a **new run** and erases that station.
2. **A** at the title means CONTINUE.
3. After CONTINUE the screen stays blank for 0.7 to 2 s while the room
   rebuilds (#511). Do not press anything.
4. A station left idle on the title plays the attract demo. Its save
   survives. Press B, then A.
5. Death is permanent. Restore the station's save to bring it back (see
   Recovery).

## Analogue Pocket (docked)

- [ ] Copy the kit's `Assets/` and `Saves/` to the SD root. Pocket saves are
      32 KiB of SRAM plus a 16-byte core trailer (32,784 bytes).
- [ ] Also copy the kit's `Saves/gbc/common/Quintra Demo/` to a backup folder
      on the SD card.
- [ ] Docked, on the stream controller and capture chain, for each station:
      B, then A. The blank screen gives way to the right room, hero and HUD.
  - [ ] QDEMO 8: Sauran in Bloodmoon, Easy.
  - [ ] QDEMO 3: Crystal Colossus visible, with its HP bar.
- [ ] Quit to the menu mid-room, relaunch, CONTINUE: you are in the same
      stage. The Pocket writes the save on quit.
- [ ] Die once on purpose. GAME OVER, then START: the title has no CONTINUE.
      Restore from the backup folder; CONTINUE is back and resumes the same
      room.
- [ ] Hero and enemy sprites are not black on room entry (Pocket VRAM-bank
      bug class; CI guards it).

## MiSTer

- [ ] Copy `MiSTer/games/GBC/Quintra Demo/` to `/media/fat/games/GBC/` and
      `MiSTer/saves/GBC/*.sav` to `/media/fat/saves/GBC/`. These are raw
      32,768-byte saves; the core matches them to ROMs by file name, so do
      not rename anything.
- [ ] The GBC core's autosave (or save to SD) is enabled. Otherwise the
      power-cycle check fails because SRAM never reaches the card.
- [ ] Same per-station checks as on the Pocket.
- [ ] OSD reset (or reload the ROM), then CONTINUE: same run.
- [ ] Recovery: copy `pristine-saves/<station>.sav` over
      `/media/fat/saves/GBC/<station>.sav`, then reload the ROM.
- [ ] A stale `saves/GBC/<name>.sav` left by an older build changes what
      CONTINUE shows. Each kit station has its own name, so it never collides
      with an existing save.
