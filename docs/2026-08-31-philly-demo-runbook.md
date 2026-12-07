# Quintra show-floor runbook

## Pitch

Quintra is a new Game Boy Color roguelike with five monster heroes,
procedural Zelda-like dungeons, and bullet-hell Colossi, running on original
hardware.

## Setup

- Primary: charged Analogue Pocket with the ordinary latest ROM.
- Recovery: the six `QDEMO` ROM/save pairs produced by `make demo-kit`
  (Pocket layout at the kit root, MiSTer layout under `MiSTer/`, raw backups
  under `pristine-saves/`). The hardware checklist is
  `docs/2026-12-07-stream-demo-hardware-checklist.md`.
- Backup: laptop, known-good wired controller, itch build, and the raw ROM.
- Carry the current ROM hash separately and test the exact display/controller
  chain before doors open.

Press B to skip the lore intro, then A at the `QDEMO` title for **CONTINUE**.
START intentionally creates a new run and replaces that station's prepared
suspend. CONTINUE holds a blank screen for up to about 2 s while the room
rebuilds (#511); do not press anything during it.

## Five-minute path

1. Let the visitor choose a hero and play a fresh Normal run. Wolfkin is the
   quickest recommendation; Easy remains available on the hero screen.
2. If the conversation continues, open `QDEMO 2 BOOMERANG SHOP`, buy the
   Boomerang, and use B during the prepared signature cooldown.
3. Use `QDEMO 3 CRYSTAL BOSS` for the first scrolling Colossus.
4. Use `QDEMO 4 RIFTWILD` only when exploration or the soundtrack comes up.
5. For late-game footage, `QDEMO 8 BLOODMOON SAURAN EASY` resumes Stage 8 on
   Easy with Sauran, and `QDEMO 8B BLOODMOON BOSS SAURAN EASY` resumes the same
   run at the boss door.

## Recovery

- Input problem: reconnect before refreshing; use the known-good wired pad if
  the browser remaps the 8BitDo mode.
- Browser problem: switch to the Pocket or mGBA and preserve the visitor's
  time rather than debugging at the table.
- Run ends early: offer another hero or Easy, then use a prepared station if
  they want to see a later system.
- A station died or someone pressed START: death is permanent, so the title
  no longer offers CONTINUE. Copy the station's save back from the kit
  (`Saves/...` for Pocket, `MiSTer/saves/GBC/` or `pristine-saves/` for MiSTer)
  and relaunch. `make demo-kit` proves this restore resumes the identical run.

## Useful feedback

Ask three things after play:

1. What did you think B did for your hero?
2. What did you think your next goal was?
3. What, if anything, made you want to try another run?

Record the first point of confusion and first exciting moment. Those are more
actionable than a general score.
