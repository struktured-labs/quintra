# PGM demo kit: build and table checklist

Date: 2026-12-10. For the Philly Game Mechanics demo table. This branch only
adds files. The kit itself is built locally and never committed: it contains
the ROM. Hardware steps (Pocket, MiSTer, EverDrive) are for whoever runs the
table. No agent writes to an SD card.

The general hardware checks are in
`docs/2026-12-07-stream-demo-hardware-checklist.md`. This page adds the two
stations the CPO asked for, an EverDrive layout, and the build that was
proven for this kit.

## 1. Build (any machine with the toolchain)

```bash
git checkout <current main>      # proven on fdc15133 (v0.20.20)
make demo-kit                    # ROM, 460 stage states, then the kit
PYTHONPATH=scripts/quintra_sitecustomize \
  uv run --with pyboy python scripts/demo_boss_station_check.py
```

- `make demo-kit` writes `builds/quintra-demo-kit/` (gitignored). For every
  station it proves, headless: CONTINUE resumes the right stage, hero and
  difficulty; a power cycle keeps the run; a real death wipes the suspend;
  restoring the pristine save brings the identical run back.
- `scripts/demo_boss_station_check.py` additionally proves that QDEMO 3
  resumes beside a live Crystal Colossus and that the Bloodmoon stations
  resume with the hero alive.
- Saves are bound to the ROM they were made from. Rebuild the whole kit if
  main moves; never mix a save from one kit with a ROM from another.
  `manifest.json` and `DEMO-RUNBOOK.txt` record the ROM SHA-256.

### Proven build (2026-12-10)

ROM v0.20.20, SHA-256 starts `7a1c8e699fadb355`.

| Station | Resumes (headless) | Save SHA-256 (first 16) |
|---|---|---|
| QDEMO 1 FIRST ROOM | Stage 1 first room, Wolfkin, Normal | `878d52068c37ad59` |
| QDEMO 2 BOOMERANG SHOP | Stage 1 merchant, Boomerang in stock | `942b3bcd07f98039` |
| **QDEMO 3 CRYSTAL BOSS** | Stage 1, room 19, Wolfkin, Normal; Crystal Colossus live at 220 HP | `dd884ca248885b80` |
| QDEMO 4 RIFTWILD | Riftwild after stage 1 | `aed3e430c55e2226` |
| **QDEMO 8 BLOODMOON SAURAN EASY** | Stage 8, room 167, Sauran, Easy | `7464d5cc179e3cc6` |
| QDEMO 8B BLOODMOON BOSS SAURAN EASY | Stage 8, room 190, Sauran, Easy; Colossus at 150 HP | `c571583c0af12415` |

The save hashes are the raw 32 KiB images in `pristine-saves/`. They are
also the bytes of `MiSTer/saves/GBC/*.sav` and `EverDrive/srm/*.srm`. Pocket
saves add a 16-byte trailer, so they hash differently.

## 2. Before copying anything to a card

- [ ] `manifest.json` ROM SHA-256 equals `sha256sum rom/working/quintra.gbc`
      from the same checkout.
- [ ] `[demo-kit] PASS 6 cold-resumable stations` is in the build output.
- [ ] `demo_boss_station_check.py` exits 0.
- [ ] Copy `pristine-saves/` to a laptop or USB stick that stays at the
      table. It is the recovery source for every device.

## 3. The two CPO stations

### Bloodmoon / Sauran / Easy (QDEMO 8, then 8B)

- [ ] Launch `QDEMO 8 BLOODMOON SAURAN EASY`. Press **B** to skip the intro,
      then **A** for CONTINUE. Do not press START at the title, which starts
      a new run and erases the station.
- [ ] The screen stays blank for up to about 2 s while the stage-8 room
      rebuilds (#511). Do not press anything.
- [ ] Sauran, Bloodmoon palette, Easy. Sauran's shield (B hold) works.
- [ ] For the boss, launch `QDEMO 8B ...` the same way: the boss is already
      up.

### Crystal boss path (QDEMO 1, then QDEMO 3)

- [ ] For the whole path, start at `QDEMO 1 FIRST ROOM` and play through
      stage 1. Otherwise jump straight to the fight with
      `QDEMO 3 CRYSTAL BOSS`.
- [ ] QDEMO 3: B, then A. The Crystal Colossus is on screen with its HUD HP
      bar, Wolfkin on Normal.
- [ ] A clear ends in the Riftwild. `QDEMO 4 RIFTWILD` is the same point
      for a player who does not beat it.

## 4. Per device (operator only)

**Analogue Pocket:** as in the 2026-12-07 checklist. Copy `Assets/` and
`Saves/` to the SD root. Pocket saves need the 16-byte trailer, so recover
from the kit's `Saves/` copy, not from `pristine-saves/`.

**MiSTer:** as in the 2026-12-07 checklist. `MiSTer/games/GBC/Quintra Demo/`
goes to `/media/fat/games/GBC/` and `MiSTer/saves/GBC/*.sav` to
`/media/fat/saves/GBC/`. Keep file names and enable autosave.

**EverDrive GB:** new in this kit, and not yet tried on hardware.

- [ ] First, only look: find where the card already keeps `.srm` files. The
      folder depends on the cart's OS version. An older `quintra*.srm` there
      is the sign (`scripts/test_sram_garbage_boot.py` was written against
      one).
- [ ] Copy `EverDrive/Quintra Demo/*.gbc` to the card's ROM folder and
      `EverDrive/srm/*.srm` to that save folder. The cart pairs ROM and save
      by file name, so rename nothing.
- [ ] The EverDrive writes SRAM to the card only when the OS gets control
      back (reset into the menu, or on the next boot, depending on the OS).
      Before a power cycle test, return to the menu once.
- [ ] Per station: B, then A, and the right room appears. Die once on
      purpose, then restore by copying the station's `.srm` back from the
      table copy of `pristine-saves/` (same bytes, `.sav` → `.srm`).
- [ ] A stale `.srm` with a station's name changes what CONTINUE shows.
      Every kit station has its own name, so it cannot collide with a normal
      `quintra` save.

## 5. Table rules (print this)

1. **B** skips the intro. **A** at the title is CONTINUE. **Never START** at
   the title.
2. After CONTINUE, wait for the blank screen to clear.
3. An idle title plays the attract demo, and the save survives. Press B,
   then A.
4. Death is permanent. Restore the station's save, then CONTINUE.
5. Controls: D-pad move/aim · A primary · B hero power (hold: ward) ·
   A+B Oath · double-tap D-pad dash · START Pack · SELECT Compass.
