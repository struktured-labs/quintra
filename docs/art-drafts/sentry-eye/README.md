# Glare Sentry art drafts (#1377)

Round 1 of the sprite-eval pipeline: four gpt-image-2.6-sunburst renders of a
cute stone eye dome (`renders/`, 256 px copies of the 1024 px originals, with
each prompt). Spend $0.29 (`tools/spend.json`).

`tools/quant.py` turns a render into the game's tiles:

- the dome's top-left 8x8 quarter in the room's floor palette (outline,
  stone, floor, rim), which the game mirrors into a 2x2;
- the eye white, the pupil with its shine, and the cone glint (the same eye
  at half size). These are OBJ tiles in the bone-white skeleton palette when
  calm and the red heart palette when hot.

`quant/` has every render's tiles and a preview: calm, hot, resting. The
pick is `r1_3`, and its tiles are `assets/sentry/sentry_art.json` on the
feature branch. `in_game_lock.png` and `sentry_lock.gif` show it in an
Ember Depths room: sweep, lock, flash, bolt, rest.

Nothing here is wired into the game.
