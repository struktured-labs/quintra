# Claw Sword forms on current main (#210)

Date: 2026-12-10. Status: **first slice shipped (#210, 2026-12-11)** under the
zero-approval workflow, taking the recommendation on every question in §6:
four forms keyed to `WILL_LEVEL_CAP`, Repelclaw dropped, the highest form
automatic, palette and hooks before art, and Rendclaw skipping Colossi and
mini-bosses. Each is a one-line change if the owner rules otherwise.

Issue #210 asks for five Claw Sword forms (Fangclaw, Rendclaw, Repelclaw,
Shardclaw, Hookclaw/Reapclaw) on "max-Will levels", each with its own
palette, hit hook, full-heart flick and MAX special. The issue was written
against the #161 XP plan (`MAXWILL_MAX`, an XP threshold near 400). Main
has moved since then. This spec maps #210 onto what ships today, flags
what no longer fits, and proposes a first slice that needs **no new tiles**.
GPT Image credits are out, and hand-made art is not allowed for serious
sprite work, so per-form blade art waits.

Everything below was read from `origin/main @ 04ccd151`. Nothing was built
or run for this spec.

## 1. What main has today

| #210 assumes | Main today | Where |
|---|---|---|
| XP levels with `MAXWILL_MAX` raised to 5 | No XP and no `MAXWILL_MAX`. `player.will_level` is the number of **stored** Will tiers (0..cap). `WILL_LEVEL_CAP` is 1 + Titan Glove, Tide Raft and Rift Hook owned (Worldglass does not count), so 1..4. | `src/game/will.h:10-11`, `src/game/will_support.c:16-46` |
| The form "follows the current level" | `will_level` is spent. A MAX sets it to 0 (`room.c:1876`), spells subtract from it (`magic.c:119`), and Hookshot and the heavy secondaries zero it (`hookshot.c:76`, `secondary_heavy.c:224,237`). A form keyed to it would change mid-fight, several times a room. | as cited |
| L3 Repelclaw: hits knock enemies away | **Shipped for every form.** Every Claw Sword blade hit knocks the body straight away from the hero (#447). Only the MAX Whirlwind blades do not push. | `src/game/claw_knock.c` |
| L4 Shardclaw: cracks crystals and cracked tiles | The blade already strikes crystals, pots and Helio Vanes it overlaps. It does not touch amber cracked walls. | `src/game/sword_touch_tiles.c` |
| MAX special per form | Wolfkin's MAX is Sword Dive (d-pad + A) and Whirlwind (A alone), spec #438. | `src/game/wolfkin_max.c`, `2026-12-03-wolfkin-max-dive-spin.md` |
| Pal 2 swapped on equip, steel restored otherwise | OBJ palette 2 already **is** the weapon palette, chosen by weapon kind on hero load. MAX effects borrow it briefly and restore it. | `src/render/class_palettes.c:94`, `src/game/will_maxfx.c:437-794` |
| One reserved 16-tile window, 144-159 | Still reserved for the blade. 13 is blank, and 15 is the full-heart beam tile. | `src/game/wolfkin_sword.h:8-22` |
| Bleed as a short tick on hit | Enemy statuses exist: `status_enemy_apply(idx, QSTATUS_BLEED, ticks)`. Bleed is red, 60 beats by default. | `src/game/status.h:90`, `src/game/status.c:95-170` |

## 2. What the form should follow

The form must grow with the run and must never flicker. Three candidates:

| Key | Range | Grows when | Notes |
|---|---|---|---|
| **A. `WILL_LEVEL_CAP`** (Waygear owned) | 1..4 | Titan Glove, Tide Raft, Rift Hook (not Worldglass) | Already the Will ladder's ceiling, so "forms on max-Will levels" stays true. Only four steps. Waygear order varies by route. |
| B. Bosses beaten | 0..9 | every Colossus | Five forms at 0/2/4/6/8 is a clean, predictable clock. It ignores Will. |
| C. Peak `will_level` this run | 1..4 | first time a tier is stored at each level | Needs a new byte. It mostly mirrors A with a delay. |

**Recommendation: A, with four forms.** It keeps the issue's promise (the
sword grows as the Will ladder grows), costs no RAM, and cannot flicker:
Waygear is never lost in a run. Five forms on four steps would need B.

## 3. Proposed forms (four)

Repelclaw's hook already ships as everyone's baseline (#447), so it stops
being a form. That leaves four, one per Will cap:

| Cap | Form | Pal 2 | Hook on every blade hit | Reuses |
|---|---|---|---|---|
| 1 | **Fangclaw** | steel (today's row) | baseline: knockback (#447) | as is |
| 2 | **Rendclaw** | crimson | Bleed, capped short: `status_enemy_apply(idx, QSTATUS_BLEED, 2 ticks)`, not on bosses | `status.c` |
| 3 | **Shardclaw** | bone-white | +1 damage to armored and elite bodies; the blade also cracks the amber cracked walls it overlaps (walls and cover stay bomb-only) | `sword_touch_tiles.c`, combat damage path |
| 4 | **Reapclaw** | dark brown | A spin hit drags small bodies about one tile toward the hero instead of pushing; stab hits still push | `claw_knock.c` (inverted direction) |

Each form keeps stab (pad held) and spin (still). The full-heart flick and
the MAX keep their current shape in this slice. Per-form flick and MAX
variants (issue table columns 5-6) come with the art.

**Overlap audit (unchanged from #210, re-checked):** Reapclaw stays
contact-only, with no latch, travel or self-move, so it does not copy the
Hookshot. Shardclaw only touches cracked tiles the blade covers, so Bomb
Bag and Rift Bomb keep cover-breaking. Rendclaw is red and capped at 2
ticks, never green, so it is not Stinger's poison.

## 4. First slice (no new tiles)

1. `claw_form()`: derive the form from `WILL_LEVEL_CAP` (no new state, no
   save change).
2. Four rows in `weapon_obj_palettes` (or a sibling table), picked by form
   when the Claw Sword is the hero's weapon. MAX effects already restore pal
   2 through the same loader.
3. Hooks: Rendclaw bleed and Shardclaw armor bonus on the blade-hit path;
   Reapclaw's spin pull as a sign flip in `claw_knock_dir`; Shardclaw's
   cracked-wall strike in `sword_touch_tiles`.
4. A one-line HUD word on form change (`NW_*`, the same path as A MAX) and
   the form name on the Pack Status/Loadout page.
5. Code in a bank-32+ file. The hot hit path only reads one cached form byte.

**Art (deferred, needs GPT Image credits):** four 16-tile blade sets for
bank-1 OBJ 144-159 (256 B each), plus per-form flick tiles. The palette
change alone should make each form readable in one swing until then.

## 5. Tests

- `scripts/test_claw_forms.py`: poke `waygear_owned` bits 0-2 for caps 1-4 and assert
  OBJ palette 2 matches the form row. On a dummy enemy, a Rendclaw hit sets
  enemy Bleed (and never on a boss), a Shardclaw hit on an elite deals +1, and
  a Reapclaw spin hit moves the body toward the hero.
- `test_wolfkin_longsword.py` (reserved window untouched) and
  `test_attack_physics_relics.py` (knockback) must still pass.
- Perf floors from the issue: fixed-roster 167, dense 135 (`test_perf_survey`).

## 6. Questions for the owner

1. Four forms keyed to Waygear (A), or five keyed to bosses beaten (B)?
2. Drop Repelclaw, since knockback is now baseline? Or keep it with a
   stronger push and drop another form?
3. Should the hero always use the highest form, or pick any unlocked form
   (the issue's open question)?
4. Ship the palette-and-hook slice before the art, or hold it all until
   GPT Image credits return?
5. Should Rendclaw's bleed skip mini-bosses as well as colossi?

## 7. As shipped (first slice)

- `src/game/claw_forms.h`: `CLAW_FORM()` = `WILL_LEVEL_CAP - 1`, with no state
  and no save change.
- Palettes: `weapon_obj_palettes` rows 8-10 (crimson, bone, dark brown).
  `weapon_palette_kind()` picks the row whenever the Claw Sword is worn, so
  every reload path, including the end of the MAX effects, keeps the form.
- `claw_knock.c` (bank 33):
  - `claw_form_hit()`: blade segments only, so travelling Fang lanes (Will
    wave, Howl, Moonfang) and MAX blades are untouched. Rendclaw applies 48
    frames of Bleed (at most 2 HP) to non-heavy bodies with no other status.
    A body already bleeding only has its timer topped up, because
    re-applying would zero the moved-frame counter. Shardclaw adds +1 on
    heavy bodies, applied before every cap (status, return encounter,
    Colossus). "Heavy" is magic.c's set: elite, alpha,
    rare, Stone Sentinel, Reaper, Bellwarden, large and Hexa bosses.
  - Reapclaw: in `claw_knock_dir`, a spin hit on a non-heavy body flips the
    knock toward the hero. Stabs still push.
- Rendclaw owns its blade's on-hit status: `status_try_player_shot` returns
  early for a Rendclaw blade, so the random Brittle/Bleed/Burn roll cannot
  overwrite the bleed or bleed an elite. Other forms keep the roll.
- `sword_touch_tiles`: Shardclaw opens `BGT_WALL_CRACK` cells the blade
  overlaps (`room_open_secret`).
- `waygear_grant`: after `WILL+1`, a Claw Sword wielder sees `REND`, `SHARD`
  or `REAP` (NW_CLAW_*).
- Test: `scripts/test_claw_forms.py` (in the CI PyBoy suite).
- Not in this slice: the Pack page form name, the per-form flick and MAX
  variants, and blade art.

## 8. Second slice (2026-12-11)

Calls (lane 1, zero-approval, each a one-line change to reverse):

- **Repelclaw and Hookclaw stay folded.** Knockback is everyone's baseline
  (#447), and Reapclaw is the contact-only pull that replaces Hookclaw's
  latch, so the Hookshot keeps its identity. Four forms, not five.
- **The flick is the full-heart sword beam.** It already draws in OBJ pal 2,
  so its colour follows the form with no change. This slice gives it the
  form's hook: a Rendclaw flick bleeds, and a Shardclaw flick bites heavy
  bodies for +1 and already opens cracked walls as any shot does. Reapclaw's
  pull stays contact-only (the beam travels, so it keeps its push along
  its path).
- **The MAX (Sword Dive, Whirlwind) stays shared** until form art exists. A
  per-form MAX without its own look would read as a bug, and MAX blades are
  capped, authored volleys.
- **The Pack page names the form.** The Status page's weapon tip reads
  `FANGCLAW STAB MAX`, `RENDCLAW BLEEDS`, `SHARDCLAW CRACKS` or
  `REAPCLAW DRAGS IN` (`inventory_write_weapon_tip`, bank 14).

Test: `test_claw_forms.py` adds the Pack tip for caps 1-4 and the flick's
Rendclaw bleed and Shardclaw +1 on a body beyond the blade's reach.

Still open: per-form MAX variants and blade/flick art (GPT Image is blocked).

## 9. Third slice (2026-12-11): the MAX carries the form

Calls (lane 11, zero-approval, each a one-line change to reverse). Existing
art only.

- **The MAX keeps its shared shape and takes the form's colour and hook**,
  the same way slice 2 treated the flick. Slice 2 held per-form MAX variants
  until there was art to tell them apart, and the colour now does that job:
  the Whirlwind already draws in OBJ pal 2 (the form's row), and the Sword
  Dive's crescent and blade now load the form row as well, reordered dark,
  mid, bright (`will_maxfx.c` `pal_claw_form`). Fangclaw keeps the violet
  `pal_wolfkin`, and the white shear flash stays shared.
- **Hooks on both MAX blades (Dive and Whirlwind):** Rendclaw bleeds ordinary
  bodies (48 frames, never a heavy body, and the random on-hit roll is
  skipped as for its blade). Shardclaw adds +1 on heavy bodies, before every
  cap, and opens amber cracked walls.
- **Reapclaw's Whirlwind drags small bodies in**, where the other forms'
  Whirlwinds do not push at all. That keeps them under the blade for the
  once-per-revolution re-hit. The Whirlwind has no i-frames, so the drag
  stops `REAP_MAX_NEAR` (18) px from his centre (`claw_knock.c`). There the
  inner blade piece still cuts, and the body is never hauled onto him. The
  Dive keeps its velocity knock, as before.
- **The form rides only while the Claw Sword is worn.** The MAX belongs to
  the champion and survives a weapon swap (#438), so after a swap it is
  Fangclaw's: violet, with no rider.
- **No new RAM** (stack reserve 387) and no new tiles.

Pre-req fixed alongside (#796): `magic_hit_status` read every Whirlwind blade
as a spell shot, because `0x80 | 0x20 | aim` carries `MAGIC_SHOT_TAG`. The
cast aim picked a Moonfire, Hex or Blizzard rider, which would have
overwritten Rendclaw's bleed.

Test: `test_claw_forms.py` adds the Whirlwind's bleed, +1 and drag (with a
long hold that stops short), a swap dropping every rider, and the Dive's
OBJ pal 2 on caps 1-4.

Still open: per-form blade and flick art (GPT Image is blocked).

## 10. Fourth slice (2026-12-11): each form's hit pop

Calls (lane 7, zero-approval, each a one-line change to reverse). Existing
art only: every pop is a byte-for-byte copy of a tile already on the cart.

- **Each form gets its own hit pop**, the issue's "own hit-pop" for reading a
  form in one swing. Rendclaw pops the blade's own spin-trail arc (window
  tile 11, a rake), Shardclaw the Bomb Bag shard (`sprite_bomb_frag`),
  Reapclaw the Reaper's scythe (`sprite_fx_mortal_scythe`). All draw in OBJ
  pal 2, so the form's colour comes with them. **Fangclaw keeps the shared
  impact.**
- **The pop lives in window tile 14**, the reserved blank. `claw_pop_load`
  (`wolfkin_sword_art.c`) writes it whenever the window loads (room entry,
  Pack resume, MAX end) and `waygear_grant` reloads it when a form grows.
  Fangclaw writes nothing extra (the window load already blanks tile 14),
  so the window art test and a Fangclaw room load are unchanged: an extra
  16-byte write on every load tipped `test_riftwild_mission`'s 33->27
  seam by a frame. Shared tile slots elsewhere were rejected: they are
  overwritten by context.
- **The pop drifts off the struck body**, 2 px a frame for 8 frames, across
  the line of the strike (up from a side hit, right from a vertical one).
  Placed on the body, as the shared impact is, OBJ priority drew the body
  and the blade over it and it was never seen (measured headless).
- **Same hits as the riders**: blade, flick, and MAX blades while the Claw
  Sword is worn (`claw_form_pop`). Travelling Fang lanes keep the impact.
- Pops are bank-1 FX, so they count toward `status_effect`'s three-mark cap
  for their 8 frames. No new RAM (stack reserve 475).

Test: `test_claw_forms.py` checks tile 14 against the source art for caps
1-4 and that a stab shows the form's pop (Fangclaw: the impact, no pop).

Still open: per-form blade and flick art (GPT Image is blocked).

## 11. Per-form balance check (2026-12-11, lane 5)

No art is needed. This is the issue's per-form balance-harness question.
`balance_arena.py --will-cap N` forces `WILL_LEVEL_CAP`, which also sets the
form. Sweep: stages 1-9, entry and boss rooms, average and nonexpert skill,
4 seeds, Normal, so 72 slices per row. Sauran is the control: the cap changes
the Will ladder too, but he has no claw form.

| Config | Entry rooms cleared | Boss fights cleared |
|---|---|---|
| Wolfkin cap 1 (Fangclaw) | 64/72 | 40/72 |
| Wolfkin cap 2 (Rendclaw) | 66/72 | **30/72** |
| Wolfkin cap 3 (Shardclaw) | 69/72 | 40/72 |
| Wolfkin cap 4 (Reapclaw) | 66/72 | 39/72 |
| Sauran cap 1 | 49/72 | 40/72 |
| Sauran cap 4 | 51/72 | 41/72 |

The cap alone changes nothing (Sauran is flat). Rendclaw was a **downgrade
against bosses**, worst on stages 5-9 (5 clears vs 15-19).

**Cause:** `status_try_player_shot` skipped its random on-hit proc for every
Rendclaw blade. On heavy bodies Rendclaw bleeds nothing, so a Rendclaw boss
or elite hit carried no status at all. Measured on an elite: 0 statuses in 40
stabs, against Fangclaw's 18.

**Call** (each a one-line change to reverse):
- Rendclaw owns the status only on the ordinary bodies it bleeds.
- On heavy bodies the proc runs as for every other form, but never as Bleed,
  so "Rendclaw never bleeds a heavy body" still holds.
- The change is `claw_rend_status` (`claw_knock.c`) and `status.c`.

Re-measured with the fix (same sweep): Rendclaw clears **37/72** boss fights
(was 30; the other forms clear 39-40) and 67/72 entry rooms. Stages 5-9 go
from 5 clears to 16.

Test: `test_claw_forms.py` `test_rendclaw_heavy_keeps_the_proc`. On an elite,
Rendclaw lands at least half of Fangclaw's procs in 40 stabs, and never
Bleed. It is red on the old ROM: 0/40 against 18/40.

Still open: per-form blade and flick art (GPT Image is blocked).
