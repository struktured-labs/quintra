#pragma bank 49   /* pinned: banks 1-31 are full (CLAUDE.md) */
// Harkstone (#1445): the stage-1 Crystal Colossus as a 48x48 BG-tile stone.
// Spec: docs/superpowers/specs/2026-12-16-harkstone-overhaul.md
//
// The core entity keeps the original well-jump timing (enemy_boss_motion.c
// case 0: a jump every 96 ticks, the tick at 18, the 34-tick volley lockout
// after landing). This file draws the stone around it on bank-1 BG tiles
// (ids 40.., the huge Golem's: the three never share an arena), streams a
// jump one row a tick (the old well dissolves top-down while the new one
// grows up out of the floor), keeps the core shut except in its windows,
// and leaves a wreck on the kill (#1443).
//
// Like the Golem's torso, the stone goes straight to VRAM and never into
// room_tilemap: procgen parity and tile behaviour are untouched, and the
// hero is kept out by the statue box (golem_huge.h), which follows the well.
#include <stddef.h>
#include <gb/gb.h>
#include <gb/cgb.h>

#include "audio/sfx.h"
#include "input/input.h"
#include "core/rng.h"
#include "core/types.h"
#include "game/boss_touch.h"
#include "game/boss_doom.h"
#include "game/boss_floor.h"
#include "game/boss_phase.h"
#include "game/boss_projectile.h"
#include "game/bullet_kit.h"
#include "audio/boss_voice.h"
#include "audio/floor_sfx.h"
#include "game/magic.h"
#include "game/boss_flash.h"
#include "game/entity.h"
#include "game/enemy_ai.h"
#include "game/fight_relief.h"
#include "game/golem_huge.h"
#include "game/harkstone.h"
#include "game/harkstone_bar.h"
#include "game/player.h"
#include "game/room.h"
#include "game/run_state.h"
#include "game/status.h"
#include "game/boss_rush.h"
#include "render/hud.h"
#include "render/large_boss.h"
#include "render/palette.h"
#include "render/tiles.h"
#include "generated/enemies.h"
#include "generated/stages.h"

static const u8 anchor_x[HK_WELLS] = HK_ANCHOR_X;
static const u8 anchor_y[HK_WELLS] = HK_ANCHOR_Y;
// The body's top-left tile: 8 px up and left of the anchor, so the 48x48
// stone is centred on the old 32x32 body and the core sits at its chest.
static const u8 well_tx[HK_WELLS] = HK_WELL_TX;
static const u8 well_ty[HK_WELLS] = HK_WELL_TY;

u8 hk_well = 0xFF;
u8 hk_window;
u8 hk_dead;
static u8 hk_from;         // the well a jump leaves (0xFF none)
static u8 hk_rows;         // rows of the new body drawn (0..HK_H)
static u8 hk_clock;        // palette beat
static u8 hk_lit;          // palette state loaded: 0 shut, 1 open, 2 hit, 3 closing pulse
static u8 hk_loaded;       // the body's tiles are in VRAM
// Milestone 2 (spec §4): where the next jump lands, and the hearing.
static u8 hk_dest;         // the well the next jump lands in (0xFF unchosen)
static u8 hk_cracked;      // its floor shows the landing cracks
static u8 hk_answer;       // the next landing answers a full meter (Echo)
u8 hk_noise;               // 0..HK_NOISE_MAX
static u8 hk_clanks;       // clanks toward the next noise step
static u8 hk_quiet;        // ticks since the last noise, toward a decay
static u8 hk_ears;         // ear picture loaded: 0 rest, 1 tilt
static u8 hk_fire_dir;     // dir8 of the hero's last shot
static u8 hk_last_cd, hk_last_dash, hk_last_cast;
static u8 hk_half;         // Easy: a noise waiting for its pair
// Milestone 3 (spec §6): the acts.
static u8 hk_act;          // the act the stone has set up (boss_act)
static u8 hk_stagger;      // the core's stagger this tick: it is open
static u8 hk_rip_w;        // the Floor Ripple's well (0xFF none)
static u8 hk_rip_t;        // ticks since its landing
u8 hk_dark;                // Act IV: the room palettes are dimmed
extern u16 hk_bright[3][4];   // #1499: in boss_overlay (boss_overlay.h);// the room's own floor, wall and door colours
// Act III, the Choir: 0 off, 1 the stunner (in the act's stagger), 2 live.
u8 hk_choir;               // harkstone.h: boss_flash.c reads it (#2081)
static u8 hk_choir_t;      // stunner ticks
static u8 hk_choir_rows;   // rows of the three bodies drawn since a landing
static u8 hk_choir_fire;   // landings: odd ones the echoes fire on
static u8 hk_echo_wait;    // ticks to an echo's fan (0 none)
static u8 hk_echo_cool;    // ticks before an echo can be heard again
// Act II on: the tuning pylons and Harkstone's own Prism Lance.
// HK_PYLONS and PYLON_* are in harkstone.h (harkstone_bar.c reads them).
static const u8 pylon_tx[HK_PYLONS] = HK_PYLON_TX;
static const u8 pylon_ty[HK_PYLONS] = HK_PYLON_TY;
static void pylon_paint(u8 p);
u8 hk_pylon[HK_PYLONS];          // PYLON_* below (tests read it)
static u8 hk_pylons_up;          // the pylons have been raised this fight
u8 hk_lance_t;                   // ticks to the Lance (0 none)
static u8 hk_lance_dir;          // dir8 (0, 2, 4, 6)
#define BREATH_EVERY() (rush_active ? HK_BREATH_EVERY_RUSH \
                        : RUN_IS_EASY() ? HK_BREATH_EVERY_EASY : HK_BREATH_EVERY)
static u8 hk_lance_odd;          // landings until the next Lance
// Breath and guard landings (#1445 §10 playtest): one landing in
// HK_BREATH_EVERY opens the core; a guard landing keeps it shut, its cracks
// in the wall's grey instead of amber.
static u8 hk_guard;
u8 hk_beat;                // global: tests pin the next landing's kind
static u8 hk_refract;      // this stagger is a refracted Lance's: it opens
static u8 hk_act_lands;    // landings in this act (Prism Cataclysm's clock)
static u8 hk_dooms;        // Prism Cataclysms this act
u8 hk_doom_wait;           // ticks to the omen after its landing (tests pin it)
static u16 hk_sweep[2][4]; // the wall and crystal colours under the sweep
static void draw_cracks(u8 w, u8 on);
static void darkness(u8 on);
static void choir_row(u8 w, u8 r);
static u8 choir_role(u8 k, u8 w);

// ------------------------------------------------------------ palettes

// Colour 0 is the live floor's main shade, so the stone's open pixels read
// as floor (as the Golem's), in Act IV's darkness and under an omen too. The whole silhouette changes value and hue
// on opening, so the player can watch incoming attacks and still see it.
// Colour 1 by state (shut, open, blink, closing pulse): the armour in BG 5
// and the visor in BG 6. Open is gold armour with a bright visor, pulsing to
// lighter gold near the end to keep the warm cue for every damageable tick;
// the blink (ai_data[7]'s odd counts: the attack tells) turns the stone pale
// for a beat; shut is steel blue. A hit's white is boss_flash.c's (#1738).
static const u16 hk_armour[4] = { 0x51C9, 0x069F, 0x7FFF, 0x37BF };
static const u16 hk_visor[4]  = { 0x51C9, 0x17DF, 0x7FFF, 0x7FFF };
static void load_palettes(u8 lit) {
    u16 c[4];
    const u16 *pal = boss_stage_pal[HARK_SKIN];
    c[0] = palette_bg_shadow[BGPAL_FLOOR][2];
    c[1] = hk_armour[lit];
    c[2] = lit == 0 ? pal[1] : lit == 2 ? pal[2] : 0x2007;
    c[3] = lit ? 0x7FFF : 0x7F34;
    palette_bg_load(5, c);
    // #2081: in the Choir the echoes draw every cell in BG 6 (draw_row),
    // and so does the real stone's visor. BG 6 takes the armour's colours,
    // so the window's gold and the attack tells light all three alike and
    // colour never tells which stone is real; a hit's white (boss_flash.c)
    // goes to BG 5 alone, so only the stone that was struck goes pale
    // (Carmelo, beta261: "they all turn yellow sometimes").
    if (!hk_choir) c[1] = hk_visor[lit];
    palette_bg_load(6, c);
    hk_lit = lit;
}

// ------------------------------------------------------------ the stone

// The room's own colour for a tile the stone covered: room_render.c's
// render_attr for the tiles a Colossus arena holds (its bank is full). A
// boss arena has no puzzle, law-lock or door under a well.
static u8 floor_attr(u8 t) {
    switch (t) {
        case BGT_WALL: case BGT_PILLAR: case BGT_BLOCK: case BGT_BLOCK_TR:
        case BGT_BLOCK_BL: case BGT_BLOCK_BR:
            return BGPAL_WALL;
        case BGT_WALL_CRACK: case BGT_SPIKES:
            return BGPAL_CRACK;
        case BGT_CRYSTAL:
            return BGPAL_CRYSTAL;
        default:
            return BGPAL_FLOOR;
    }
}

// Put the room's own tiles back under row y of a well the stone left.
// Columns past the compact map are the wide arena's open floor there: its
// inlays sit on rows 1, 2, 14 and 15, and no well reaches them.
static void restore_row(u8 x0, u8 y) {
    u8 x, tile[HK_W], attr[HK_W];
    for (x = 0; x < HK_W; ++x) {
        u8 wx = (u8)(x0 + x);
        u8 t = wx < ROOM_W ? room_tilemap[y][wx] : BGT_FLOOR;
        tile[x] = t;
        attr[x] = floor_attr(t);
    }
    VBK_REG = 0; set_bkg_tiles(x0, y, HK_W, 1, tile);
    VBK_REG = 1; set_bkg_tiles(x0, y, HK_W, 1, attr);
    VBK_REG = 0;
}

static void upload_tiles(u8 wreck) {
    u8 t = wreck ? hk_wreck_count : hk_body_count;
    const u8 *src = wreck ? hk_wreck_tiles : hk_body_tiles;
    // Ids in order: 40..54, 9..20, 55..63 (gen_harkstone_art.py).
    VBK_REG = 1;
    set_bkg_data(40, t < 15 ? t : 15, src);
    if (t > 15) {
        src += 15 * 16;
        t -= 15;
        set_bkg_data(9, t < 12 ? t : 12, src);
        if (t > 12) set_bkg_data(55, (u8)(t - 12), src + 12 * 16);
    }
    VBK_REG = 0;
}

// Draw row r of the stone (DRAW_BODY), the wreck (DRAW_WRECK) or an Act III
// echo (DRAW_ECHO: the body with still ears) at well w. Open cells (id 0)
// keep the floor already there.
#define DRAW_BODY  0
#define DRAW_WRECK 1
#define DRAW_ECHO  2
// A spare pool id (the body uses 40..54 and 9) for the echoes' ear: the rest
// picture, never tilted, so only the real stone's ears move.
#define HK_EAR_STILL 10
static void draw_row(u8 w, u8 r, u8 mode) {
    u8 wreck = mode == DRAW_WRECK;
    const u8 *map = (wreck ? hk_wreck_map : hk_body_map) + r * HK_W;
    const u8 *attr = (wreck ? hk_wreck_attr : hk_body_attr) + r * HK_W;
    u8 x, tx = well_tx[w], ty = (u8)(well_ty[w] + r);
    u8 tile[HK_W], at[HK_W];
    // One row-wide write per VRAM bank (review: per-cell writes cost about
    // 36 calls a tick in the Choir). Open cells take the room's own tile.
    for (x = 0; x < HK_W; ++x) {
        u8 t = map[x], wx = (u8)(tx + x);
        if (!t) {
            t = wx < ROOM_W ? room_tilemap[ty][wx] : BGT_FLOOR;
            tile[x] = t;
            at[x] = floor_attr(t);
            continue;
        }
        if (mode == DRAW_ECHO && t == HK_EAR_ID) t = HK_EAR_STILL;
        tile[x] = t;
        at[x] = attr[x];
        // #2081: an echo draws every cell in BG 6, which sits out the hit
        // flash (load_palettes); the real stone keeps its art (BG 5 armour).
        if (mode == DRAW_ECHO) at[x] = (u8)((at[x] & 0xFC) | 2);
    }
    VBK_REG = 0; set_bkg_tiles(tx, ty, HK_W, 1, tile);
    VBK_REG = 1; set_bkg_tiles(tx, ty, HK_W, 1, at);
    VBK_REG = 0;
}

static void set_box(u8 w) {
    gh_box_x = well_tx[w];
    gh_box_y = well_ty[w];
    gh_box_w = HK_W;
    gh_box_h = HK_H;
}

void harkstone_spawn(entity_t *core) BANKED {
    // Harkstone casts its own Prism Lance (Acts II-IV, every other landing,
    // with the pylons): the generic signature's two casts are marked spent
    // (colossus_signature.c, bits 7 and 5).
    core->ai_data[3] |= 0xA0;
    // The design doc's HP cap, 255 for the authored 220 (Normal's 40%
    // share: 88 -> 102): the armour sets the pace (§5). Campaign only.
    // #1657: the wider windows land about twice the hits a minute, so the
    // campaign stone keeps HK_HP_NORMAL outright (spec §13).
    if (!run_state.bosses_beaten && !rush_active)
        core->hp = HK_HP_NORMAL;
    // Easy keeps HK_EASY_HP_PCT of that: at 102 HP an Easy average-tier win
    // took 2.4-8.3 minutes (PyBoy, 47/50), longer than a Normal win, and
    // the mGBA balance-bot contracts timed out on it.
    if (RUN_IS_EASY() && !rush_active)
        core->hp = (u8)((u16)core->hp * HK_EASY_HP_PCT / 100u);
    core->damage = HK_HIT;              // its volleys and body hit for 1
    CURTAIN_STOP();
    hk_well = 0xFF;
    hk_from = 0xFF;
    hk_rows = 0;
    hk_window = 0;
    hk_dead = 0;
    hk_clock = 0;
    hk_lit = 0;
    hk_loaded = 0;
    hk_dest = 0xFF;
    hk_cracked = 0;
    hk_answer = 0;
    hk_noise = 0;
    hk_clanks = 0;
    hk_quiet = 0;
    hk_ears = 0;
    hk_fire_dir = 0;
    hk_half = 0;
    hk_act = 0;
    hk_stagger = 0;
    hk_rip_w = 0xFF;
    hk_rip_t = 0;
    hk_dark = 0;
    hk_choir = 0;
    hk_echo_wait = 0;
    hk_echo_cool = 0;
    hk_pylons_up = 0;
    hk_lance_t = 0;
    hk_lance_odd = 0;
    hk_guard = 1;
    hk_beat = BREATH_EVERY() - 1;       // the first decided landing opens
    hk_refract = 0;
    hk_act_lands = 0;
    hk_dooms = 0;
    hk_doom_wait = 0;
    boss_doom_reset();
    boss_floor_reset();
    {
        u8 p;
        for (p = 0; p < HK_PYLONS; ++p) hk_pylon[p] = PYLON_DOWN;
    }
    hk_last_cd = hk_last_dash = 0;
    hk_last_cast = magic_casts;
}

// The live core, else 0: a room draw resets large_boss_index to its rescan
// marker, so the stamp finds the core itself (as golem_huge_find).
static entity_t *find_core(void) {
    u8 i;
    entity_t *e = entities;
    for (i = 0; i < MAX_ENTITIES; ++i, ++e)
        if (e->type == ENT_ENEMY && (e->flags & EF_ACTIVE)
            && e->ai_data[0] == ENEMY_STONE_SENTINEL && (e->ai_data[3] & 1)
            && e->ai_data[2] == HARK_SKIN)
            return e;
    return 0;
}

// golem_huge_stamp, at the end of every arena draw (room entry, a Pack
// close): the whole stone, or the wreck, at once.
void harkstone_stamp(void) BANKED {
    u8 r, w;
    entity_t *core;
    if (hk_dead) {
        if (hk_well >= HK_WELLS) return;
        // The wreck is in the floor palette (gen_harkstone_art.py): slots
        // 5 and 6 are the HUD's again.
        upload_tiles(1);
        for (r = 0; r < HK_H; ++r) draw_row(hk_well, r, 1);
        return;
    }
    if (!(core = find_core())) return;
    w = core->state;
    if (w >= HK_WELLS) w = 1;
    upload_tiles(0);
    hk_loaded |= 1;
    load_palettes(hk_window ? 1 : 0);
    // A redraw mid-jump finishes it: the old well is the room's again. A
    // landing harkstone_tick has not seen yet (the motion ran after it this
    // frame) goes where the cracks said and stays pending, so the tick still
    // opens the core and clears the cracks (review).
    if (hk_well < HK_WELLS && w != hk_well) {
        if (hk_dest < HK_WELLS && hk_dest != hk_well) {
            w = hk_dest;
            core->state = w;
        }
    } else {
        hk_well = w;
    }
    hk_from = 0xFF;
    hk_rows = HK_H;
    if (hk_choir == 2) {
        VBK_REG = 1;
        set_bkg_data(HK_EAR_STILL, 1, hk_ear_rest);
        VBK_REG = 0;
        for (r = 0; r < HK_H; ++r) choir_row(w, r);
    } else if (hk_choir != 1) {
        for (r = 0; r < HK_H; ++r) draw_row(w, r, DRAW_BODY);
    }
    set_box(w);
    if (hk_cracked && hk_dest < HK_WELLS && hk_dest != w) draw_cracks(hk_dest, 1);
    hk_ears = 0xFF;                     // reload the ear picture next tick
    hk_rip_w = 0xFF;                    // the redraw wiped the ripple
    {
        u8 p;
        for (p = 0; p < HK_PYLONS; ++p)
            if (hk_pylon[p] == PYLON_UP || hk_pylon[p] == PYLON_TUNED) pylon_paint(p);
    }
    if (hk_dark) darkness(1);           // and relit the room
    boss_floor_repaint();
    boss_doom_repaint();
}

// ------------------------------------------------------------ the hero

// Which Harkstone hit last hurt the hero (1 crush, 2 ripple, 3 Lance):
// read by the playtest probes, never by the game.
u8 hk_hurt_src;

static void hurt(u8 damage) {
    if (player.iframes || player.shield_timer) return;
    if (RUN_IS_EASY()) damage = 1;
    damage = fight_colossus_soak(damage);   // #661: Normal stages 1-3
    player.hp = player.hp > damage ? (u8)(player.hp - damage) : 0;
    player.iframes = 50;
    fight_hurt_feedback(damage, SFX_HURT);   // #1645: 0 is a block
}

// The stone landed on the hero: put them beside it, nearest side first, and
// deal a body hit. The statue box already blocks every spot inside.
static void crush(u8 w) {
    i16 bx = (i16)well_tx[w] * 8, by = (i16)well_ty[w] * 8;
    i16 px = player.x, py = player.y;
    i16 cand_x[4], cand_y[4];
    u8 order[4], i, k;
    i16 dl, dr, du, dd;
    u8 ring;
    // Exactly GOLEM_STATUE_BOX's test: anyone the box would hold is moved,
    // or they could not step at all until the next jump (review).
    if (px + 13 < bx || px + 2 >= bx + HK_BODY_PX
        || py + 15 < by || py + 8 >= by + HK_BODY_PX) return;
    cand_x[0] = bx - 17;              cand_y[0] = py;   // west
    cand_x[1] = bx + HK_BODY_PX + 1;  cand_y[1] = py;   // east
    cand_x[2] = px;  cand_y[2] = by - 17;               // north (y+15 < by)
    cand_x[3] = px;  cand_y[3] = by + HK_BODY_PX + 1;   // south
    dl = px - cand_x[0];
    dr = cand_x[1] - px;
    du = py - cand_y[2];
    dd = cand_y[3] - py;
    // Nearest first: a fixed order by distance (four values, no sort).
    order[0] = dl <= dr ? 0 : 1;
    order[1] = dl <= dr ? 1 : 0;
    order[2] = du <= dd ? 2 : 3;
    order[3] = du <= dd ? 3 : 2;
    if ((du <= dd ? du : dd) < (dl <= dr ? dl : dr)) {
        k = order[0]; order[0] = order[2]; order[2] = k;
        k = order[1]; order[1] = order[3]; order[3] = k;
    }
    // Nearest clear spot beside the stone, then one 16 px further out.
    for (ring = 0; ring < 2; ++ring) {
        i16 out = ring ? 16 : 0;
        for (i = 0; i < 4; ++i) {
            i16 x, y;
            k = order[i];
            x = cand_x[k] + (k == 0 ? -out : k == 1 ? out : 0);
            y = cand_y[k] + (k == 2 ? -out : k == 3 ? out : 0);
            if (room_player_position_clear(x, y)) {
                player.x = x;
                player.y = y;
                ring = 2;
                break;
            }
        }
    }
    // Half a heart, whatever the pad does (#1828): the cracks warned them, and
    // for nothing the best place in melee was under the stone. The opening jump
    // lands on the arena's door and moves whoever stands there for nothing.
    hk_hurt_src = 1;
    if (hk_loaded & 2) boss_touch_hurt(TOUCH_GRAZE);
    room_shake(2, 10);
}

// ------------------------------------------------------------ the landing

// The cracks: the floor cells the stone's bottom row will cover, as the
// room's own cracked-floor tile on the amber crack palette. The rising
// stone draws that row first, over them.
static void draw_cracks(u8 w, u8 on) {
    const u8 *map = hk_body_map + (HK_H - 1) * HK_W;
    u8 x, r = 0, tx = well_tx[w];
    u8 t = BGT_FLOOR2, a = hk_guard ? BGPAL_WALL : BGPAL_CRACK;
    // Both edges of the landing spot: with the bottom row alone, a hero just
    // above the bar stood in the middle of it and could not know.
    for (;;) {
        u8 ty = (u8)(well_ty[w] + r);
        if (!on) restore_row(tx, ty);
        else for (x = 0; x < HK_W; ++x) {
            if (!map[x]) continue;
            set_bkg_tiles((u8)(tx + x), ty, 1, 1, &t);
            VBK_REG = 1;
            set_bkg_tiles((u8)(tx + x), ty, 1, 1, &a);
            VBK_REG = 0;
        }
        if (r) return;
        r = HK_H - 1;
    }
}

// The well nearest the hero other than w (the answer hunts the sound).
static u8 nearest_well(u8 w) {
    u8 k, best = 0xFF;
    u16 d, best_d = 0xFFFF;
    for (k = 0; k < HK_WELLS; ++k) {
        i16 dx, dy;
        if (k == w) continue;
        dx = player.x - (i16)(anchor_x[k] + 16);
        dy = player.y - (i16)(anchor_y[k] + 16);
        if (dx < 0) dx = -dx;
        if (dy < 0) dy = -dy;
        d = (u16)(dx + dy);
        if (d < best_d) { best_d = d; best = k; }
    }
    return best;
}

// ------------------------------------------------------------ the hearing

static void ears(u8 tilt) {
    if (tilt == hk_ears) return;
    VBK_REG = 1;
    set_bkg_data(HK_EAR_ID, 1, tilt ? hk_ear_tilt : hk_ear_rest);
    VBK_REG = 0;
    hk_ears = tilt;
}

void harkstone_noise(void) BANKED {
    hk_quiet = 0;
    if (hk_noise >= HK_NOISE_MAX || hk_dead) return;
    // Easy hears at half rate: every other noise is a step (spec §9).
    if (RUN_IS_EASY() && !(hk_half ^= 1)) return;
    ++hk_noise;
    sfx_play(SFX_TICK);
}

// Three bolts at dir8 d from (cx, cy), the middle one at speed `mid`. The bullet kit's (#1766)
// cost a fraction of the old shots; a Normal Rush keeps its own (#1642).
static void fan3(i16 cx, i16 cy, u8 d, u8 mid) {
    u8 k, slot;
    if ((!rush_active || RUN_IS_EASY()) && kit_ready()) {
        kit_damage = HK_HIT;
        kit_ring((u8)cx, (u8)cy, (u8)(d << 2), 4, 3, KIT_BOLT);
        return;
    }
    boss_projectile_batch(1);
    for (k = 0; k < 3; ++k) {
        slot = boss_projectile_spawn(cx, cy, (u8)(((d + k + 7) & 7) << 2), RUN_IS_EASY() ? BOSS_SHOT_ARC : BOSS_SHOT_LANE, 0, HK_HIT);
        if (slot != 0xFF) entities[slot].state = k == 1 ? mid : 2;
    }
    boss_projectile_batch(0);
}

// The Echo: a fan back down the hero's last firing line.
static void echo(entity_t *core) {
    fan3(core->x + 12, core->y + 12, (u8)((hk_fire_dir + 4) & 7), 3);
    room_shake(1, 8);
}

// Noise from the hero this tick: a dash, a spell, and the firing line.
static void listen(void) {
    u8 cd = player.fire_cooldown, dash = room_dash_timer, cast = magic_casts;
    if (cd > hk_last_cd) {
        // A shot left: remember its line (facing S, E, N, W).
        static const u8 face_dir[4] = { 4, 2, 0, 6 };
        hk_fire_dir = face_dir[player.facing & 3];
    }
    if (dash > hk_last_dash) harkstone_noise();
    if (cast != hk_last_cast) harkstone_noise();
    hk_last_cd = cd;
    hk_last_dash = dash;
    hk_last_cast = cast;
    if (hk_noise && ++hk_quiet >= HK_NOISE_DECAY) {
        hk_quiet = 0;
        --hk_noise;
    }
    // Ears: rest when quiet, leaning in while it hears, ringing when full.
    ears(hk_noise >= HK_NOISE_MAX ? ((hk_clock >> 2) & 1) : hk_noise ? 1 : 0);
}

// ------------------------------------------------------------ the acts

// The Floor Ripple (Acts II and IV): a cross of crystal spikes runs out of
// the landing well, two tiles wide, one tile every 4 ticks for 5 tiles,
// after 12 ticks of cracks along its whole path. BG only: no OAM, no
// projectile slots. Cells off the floor or under a well are skipped.
#define RIP_REACH  5
#define RIP_WARN   12
#define RIP_STEP   4
#define RIP_END    (RIP_WARN + RIP_STEP * RIP_REACH)

// Cell k (0..7) of the ring at radius r around well w, or 0 if none.
static u8 rip_cell(u8 w, u8 r, u8 k, u8 *cx, u8 *cy) {
    u8 tx = well_tx[w], ty = well_ty[w], x, y, j, half = (u8)(k & 1);
    switch (k >> 1) {
        case 0:  x = (u8)(tx + 2 + half); y = (u8)(ty - r); break;              // N
        case 1:  x = (u8)(tx + 2 + half); y = (u8)(ty + HK_H - 1 + r); break;   // S
        case 2:  x = (u8)(tx - r); y = (u8)(ty + 2 + half); break;              // W
        default: x = (u8)(tx + HK_W - 1 + r); y = (u8)(ty + 2 + half); break;   // E
    }
    // Underflow wraps high, so one test covers both edges.
    if (x >= (u8)(room_world_width >> 3) || y < 1 || y > 15) return 0;
    if (x < ROOM_W) {
        if (!room_tile_walkable(room_tilemap[y][x])) return 0;
    } else if (y < 3 || y > 13 || x >= 27) return 0;   // inlays, east wall
    for (j = 0; j < HK_WELLS; ++j)
        if ((u8)(x - well_tx[j]) < HK_W && (u8)(y - well_ty[j]) < HK_H) return 0;
    // A standing pylon stops the ring's cells on it.
    for (j = 0; j < HK_PYLONS; ++j)
        if ((hk_pylon[j] == PYLON_UP || hk_pylon[j] == PYLON_TUNED)
            && (u8)(x - pylon_tx[j]) < 2 && (u8)(y - pylon_ty[j]) < 2) return 0;
    *cx = x;
    *cy = y;
    return 1;
}

// Paint the ring at radius r: 0 the room's floor, 1 cracks, 2 spikes.
static void rip_paint(u8 w, u8 r, u8 look) {
    u8 k, x, y, t, a;
    for (k = 0; k < 8; ++k) {
        if (!rip_cell(w, r, k, &x, &y)) continue;
        if (look == 2) { t = BGT_SPIKES; a = BGPAL_CRACK; }
        else if (look) { t = BGT_FLOOR2; a = BGPAL_CRACK; }
        else {
            t = x < ROOM_W ? room_tilemap[y][x] : BGT_FLOOR;
            a = floor_attr(t);
        }
        set_bkg_tiles(x, y, 1, 1, &t);
        VBK_REG = 1;
        set_bkg_tiles(x, y, 1, 1, &a);
        VBK_REG = 0;
    }
}

// The live spikes (radius r) against the hero's feet.
static void rip_touch(u8 w, u8 r) {
    u8 k, x, y;
    i16 px = player.x, py = player.y;
    for (k = 0; k < 8; ++k) {
        if (!rip_cell(w, r, k, &x, &y)) continue;
        if (px + 13 >= (i16)x * 8 && px + 2 < (i16)x * 8 + 8
            && py + 15 >= (i16)y * 8 && py + 8 < (i16)y * 8 + 8) {
            hk_hurt_src = 2; hurt(1);
            return;
        }
    }
}

static void ripple_tick(void) {
    u8 t, r;
    if (hk_rip_w >= HK_WELLS) return;
    t = ++hk_rip_t;
    if (t <= RIP_REACH) rip_paint(hk_rip_w, t, 1);          // the cracks
    if (t == RIP_WARN) sfx_floor_strike();
    if (t >= RIP_WARN) {
        r = (u8)((t - RIP_WARN) / RIP_STEP + 1);           // 1..RIP_REACH+1
        if ((u8)((t - RIP_WARN) % RIP_STEP) == 0) {
            if (r > 1) rip_paint(hk_rip_w, (u8)(r - 1), 0);
            if (r <= RIP_REACH) rip_paint(hk_rip_w, r, 2);
        }
        if (r <= RIP_REACH) rip_touch(hk_rip_w, r);
    }
    if (t >= RIP_END) hk_rip_w = 0xFF;
}

// Clear a ripple wherever it is (a redraw, the kill).
static void ripple_clear(void) {
    u8 r;
    if (hk_rip_w >= HK_WELLS) return;
    for (r = 1; r <= RIP_REACH; ++r) rip_paint(hk_rip_w, r, 0);
    hk_rip_w = 0xFF;
}

// Act IV's darkness: the floor, wall and door palettes fall to a quarter
// (Easy: a half). The crystal and crack palettes and the stone keep their
// light.
static u16 dim(u16 c) {
    u8 sh = RUN_IS_EASY() ? 1 : 2;
    u16 r = (u16)((c & 31) >> sh), g = (u16)(((c >> 5) & 31) >> sh),
        b = (u16)(((c >> 10) & 31) >> sh);
    return (u16)(r | (g << 5) | (b << 10));
}

static const u8 dark_slots[3] = { BGPAL_FLOOR, BGPAL_WALL, BGPAL_DOOR };

static void darkness(u8 on) {
    u8 i, k;
    u16 c[4];
    palette_bg_defer = 1;
    if (on) {
        for (i = 0; i < 3; ++i) {
            for (k = 0; k < 4; ++k) {
                hk_bright[i][k] = palette_bg_shadow[dark_slots[i]][k];
                c[k] = dim(hk_bright[i][k]);
            }
            palette_bg_load(dark_slots[i], c);
        }
    } else {
        // The room's own palettes: hk_bright may hold a Will wash (#1720).
        room_status_blind_visual(0);
    }
    palette_bg_defer = 0;
    hk_dark = on;
}

// One curtain a guard landing (#1766), HK_CURTAIN ticks after it. In the Choir
// the wells sing in turn, so it never tells which of the three is the stone.
void harkstone_curtain(entity_t *core) BANKED {
    static u8 beat, well;
    if (!kit_ready()) return;
    if (boss_act != 2) well = core->state;
    else if (++well >= HK_WELLS) well = 0;
    ct_x = (u8)(anchor_x[well] + 16);
    ct_y = (u8)(anchor_y[well] + 16);
    ct_a = kit_aim(ct_x, ct_y);
    // The ring opens to one side of the hero, by turns.
    if ((++beat & 3u) == 3u) ct_a += 8;
    kit_curtain((u8)(CURTAIN_HARK + (boss_act & 3u)), beat);
}

// Name Call (Act IV): a Shard Ring on every landing.
static void shard_ring(entity_t *core) {
    u8 d, slot;
    if ((!rush_active || RUN_IS_EASY()) && kit_ready()) {
        // Open toward the hero, whose curtain follows on the same beat.
        kit_damage = HK_HIT;
        kit_ring((u8)(core->x + 16), (u8)(core->y + 16),
                 kit_aim((u8)(core->x + 16), (u8)(core->y + 16)), 4, 8, KIT_SHARD);
        return;
    }
    boss_projectile_batch(1);
    for (d = 0; d < 8; ++d) {
        slot = boss_projectile_spawn(core->x + 12, core->y + 12, (u8)(d << 2), BOSS_SHOT_WAVE, 0, HK_HIT);
        if (slot != 0xFF) entities[slot].state = 2;
    }
    boss_projectile_batch(0);
}

// ---- Act III: the Choir. One real stone (the core's well) and an echo in
// each other well (Easy: one, in the next well in turn). Echoes are BG only.

// What well k shows while the real stone is at well w.
static u8 choir_role(u8 k, u8 w) {
    if (k == w) return DRAW_BODY;
    if (RUN_IS_EASY() && k != (u8)(w == HK_WELLS - 1 ? 0 : w + 1)) return 0xFF;
    return DRAW_ECHO;
}

// Row r of all three wells, as their roles say (0xFF: floor).
static void choir_row(u8 w, u8 r) {
    u8 k, role;
    for (k = 0; k < HK_WELLS; ++k) {
        role = choir_role(k, w);
        if (role == 0xFF) restore_row(well_tx[k], (u8)(well_ty[k] + r));
        else draw_row(k, r, role);
    }
}

// The echoes go back to floor (Act IV, the kill).
static void choir_clear(u8 w) {
    u8 k, r;
    for (k = 0; k < HK_WELLS; ++k) {
        if (k == w) continue;
        for (r = 0; r < HK_H; ++r) restore_row(well_tx[k], (u8)(well_ty[k] + r));
    }
    hk_choir = 0;
    hk_lit = 0xFF;                  // BG 6 is the visor's glow again (#2081)
}

// An echo's box, in tiles, against a shot (world px).
static u8 echo_hit(const entity_t *shot) {
    u8 k;
    i16 x0 = shot->x, y0 = shot->y;
    i16 x1 = x0 + (shot->hitbox >> 4), y1 = y0 + (shot->hitbox & 15);
    for (k = 0; k < HK_WELLS; ++k) {
        i16 bx = (i16)well_tx[k] * 8, by = (i16)well_ty[k] * 8;
        if (k == hk_well || choir_role(k, hk_well) == 0xFF) continue;
        if (x1 > bx + 2 && x0 < bx + HK_BODY_PX - 2 && y1 > by && y0 < by + HK_BODY_PX)
            return 1;
    }
    return 0;
}

// The prism sweep: the wall and crystal palettes roll through the spectrum.
static const u16 sweep_hues[6] = {
    0x001F, 0x03FF, 0x03E0, 0x7FE0, 0x7C00, 0x7C1F   // red..magenta
};

static void sweep(u8 step) {
    u16 c[4];
    u8 i;
    palette_bg_defer = 1;
    for (i = 0; i < 2; ++i) {
        c[0] = hk_sweep[i][0];
        c[1] = sweep_hues[(u8)(step + i) % 6];
        c[2] = sweep_hues[(u8)(step + i + 2) % 6];
        c[3] = 0x7FFF;
        palette_bg_load(i ? BGPAL_CRYSTAL : BGPAL_WALL, step == 0xFF ? hk_sweep[i] : c);
    }
    palette_bg_defer = 0;
}

// The stunner, tick by tick inside the act's 40-tick stagger: the stone
// shatters (rows dissolve with shards), the prism sweeps the arena, and
// three stones grow out of the three wells.
#define CHOIR_SHATTER 6
#define CHOIR_GROW    (40 - HK_H)
static void choir_stunner(entity_t *core, u8 w) {
    u8 t = hk_choir_t++;
    if (t < CHOIR_SHATTER) {
        if (!t) {
            u8 i;
            room_shake(3, 20);
            for (i = 0; i < 2; ++i) {
                u8 k;
                for (k = 0; k < 4; ++k)
                    hk_sweep[i][k] = palette_bg_shadow[i ? BGPAL_CRYSTAL : BGPAL_WALL][k];
            }
        }
        restore_row(well_tx[w], (u8)(well_ty[w] + t));
        fx_spawn(SPR_FX_IMPACT, 2, (i16)well_tx[w] * 8 + 8 + (t & 3) * 8,
                 (i16)(well_ty[w] + t) * 8, 10);
    } else if (t < CHOIR_GROW) {
        if (!(t & 3)) sweep((u8)(t >> 2));
    } else if (t < CHOIR_GROW + HK_H) {
        if (t == CHOIR_GROW) {
            sweep(0xFF);
            VBK_REG = 1;
            set_bkg_data(HK_EAR_STILL, 1, hk_ear_rest);
            VBK_REG = 0;
        }
        choir_row(w, (u8)(HK_H - 1 - (t - CHOIR_GROW)));
    } else {
        hk_choir = 2;
        hk_rows = HK_H;
        hk_choir_rows = HK_H;
    }
    (void)core;
}

// An echo's fan, from its own well at the hero (alternate landings).
static void echo_fan(entity_t *core) {
    u8 k = (u8)(hk_well == HK_WELLS - 1 ? 0 : hk_well + 1), d;
    i16 cx = (i16)anchor_x[k] + 12, cy = (i16)anchor_y[k] + 12;
    i8 sx, sy;
    if (choir_role(k, hk_well) == 0xFF) return;
    sx = player.x > cx ? 1 : player.x < cx ? -1 : 0;
    sy = player.y > cy ? 1 : player.y < cy ? -1 : 0;
    for (d = 0; d < 8; ++d)
        if (dir8_dx[d] == sx && dir8_dy[d] == sy) break;
    fan3(cx, cy, (u8)(d & 7), 2);
}

// ---- Act II on: the pylons. 2x2 crystals on the floor between the wells,
// BG only (the room's crystal tile; the room never sees them). One shot
// tunes a pylon (it glows), a second shatters it; a shattered one regrows
// two landings later. A pylon whose floor is not open stays down.

static u8 pylon_site_ok(u8 p) {
    u8 x, y;
    for (y = pylon_ty[p]; y < (u8)(pylon_ty[p] + 2); ++y)
        for (x = pylon_tx[p]; x < (u8)(pylon_tx[p] + 2); ++x)
            if (x < ROOM_W && !room_tile_walkable(room_tilemap[y][x])) return 0;
    return 1;
}

static void pylon_paint(u8 p) {
    u8 x, y, t, a;
    u8 st = hk_pylon[p];
    for (y = pylon_ty[p]; y < (u8)(pylon_ty[p] + 2); ++y)
        for (x = pylon_tx[p]; x < (u8)(pylon_tx[p] + 2); ++x) {
            if (st == PYLON_UP || st == PYLON_TUNED) {
                t = BGT_CRYSTAL;
                a = st == PYLON_TUNED ? BGPAL_CRACK : BGPAL_CRYSTAL;
            } else {
                t = x < ROOM_W ? room_tilemap[y][x] : BGT_FLOOR;
                a = floor_attr(t);
            }
            set_bkg_tiles(x, y, 1, 1, &t);
            VBK_REG = 1;
            set_bkg_tiles(x, y, 1, 1, &a);
            VBK_REG = 0;
        }
}

static void pylons_raise(void) {
    u8 p;
    for (p = 0; p < HK_PYLONS; ++p) {
        hk_pylon[p] = pylon_site_ok(p) ? PYLON_UP : PYLON_DOWN;
        if (hk_pylon[p]) pylon_paint(p);
    }
    hk_pylons_up = 1;
}

static void pylons_clear(void) {
    u8 p;
    for (p = 0; p < HK_PYLONS; ++p) {
        if (hk_pylon[p] == PYLON_UP || hk_pylon[p] == PYLON_TUNED) {
            hk_pylon[p] = PYLON_DOWN;
            pylon_paint(p);
        }
        hk_pylon[p] = PYLON_DOWN;
    }
    hk_pylons_up = 0;
}

// A landing: shattered pylons count down to regrowing.
static void pylons_landing(void) {
    u8 p;
    for (p = 0; p < HK_PYLONS; ++p)
        if (hk_pylon[p] >= PYLON_REGROW) {
            if (++hk_pylon[p] > PYLON_REGROW + 1) {
                hk_pylon[p] = PYLON_UP;
                pylon_paint(p);
            }
        }
}

static void pylon_shatter(u8 p) {
    hk_pylon[p] = PYLON_REGROW;
    pylon_paint(p);
    fx_spawn(SPR_FX_IMPACT, 2, (i16)pylon_tx[p] * 8 + 4, (i16)pylon_ty[p] * 8 + 4, 12);
    sfx_play(SFX_TICK);
}

// The next active hero shot from slot `e` on, or 0. The C walk over the 32
// slots cost 7,700 clocks a pass from Act II on, nearly all of it stepping.
// The table's end is told by its low byte alone: 28 k is a new one for every
// k under 64. sdcccall(1): e in DE, the answer in BC.
typedef char next_shot_layout[(MAX_ENTITIES == 32 && sizeof(entity_t) == 28
    && offsetof(entity_t, type) == 0 && offsetof(entity_t, flags) == 1
    && ENT_PROJECTILE == 1 && (EF_ACTIVE | EF_PLAYER_PROJ) == 0x11) ? 1 : -1];
static entity_t *next_shot(entity_t *e) __naked {
    (void)e;
    __asm
        ld  h, d
        ld  l, e
        ld  de, #28
    1$:
        ld  a, l
        cp  a, #<(_entities + 896)
        jr  z, 9$
        ld  a, (hl+)            ; type
        dec a                   ; ENT_PROJECTILE
        ld  a, (hl-)            ; flags
        jr  nz, 7$
        and a, #0x11
        cp  a, #0x11
        jr  z, 8$
    7$:
        add hl, de
        jr  1$
    8$:
        ld  b, h
        ld  c, l
        ret
    9$:
        ld  bc, #0
        ret
    __endasm;
}

// The hero's shots against the pylons: tune, then shatter; the shot is spent.
static void pylons_shots(void) {
    u8 p;
    entity_t *e;
    for (e = entities; (e = next_shot(e)) != 0; ++e) {
        // Each axis: -size < shot - pylon < 16, as one unsigned range test.
        u8 w = (u8)(e->hitbox >> 4), h = (u8)(e->hitbox & 15);
        for (p = 0; p < HK_PYLONS; ++p) {
            if (hk_pylon[p] != PYLON_UP && hk_pylon[p] != PYLON_TUNED) continue;
            if ((u16)(e->x - (u8)(pylon_tx[p] << 3) + w - 1) >= (u8)(w + 15)
                || (u16)(e->y - (u8)(pylon_ty[p] << 3) + h - 1) >= (u8)(h + 15)) continue;
            if (hk_pylon[p] == PYLON_UP) {
                hk_pylon[p] = PYLON_TUNED;
                pylon_paint(p);
                sfx_play(SFX_TICK);
            } else {
                pylon_shatter(p);
            }
            entity_kill((u8)(e - entities));
            break;
        }
    }
}

// ---- The Prism Lance (Acts II-IV, every other landing): 48 ticks of
// marker dots down a lane toward the hero, then a three-wide beam. A tuned
// pylon in the lane before the hero refracts it back into the stone: a
// tenth of its HP, a 90-tick stagger with the core open, and the pylon
// shatters.
#define LANCE_TELL   48
#define LANCE_HALF   13           // the lane's half-width (px)
// The doc's 90 ticks let a refraction alone carry a fight (playtest, #1445
// §10: Vespine's average-tier wins in 85 s); 48 still outlasts a window.
#define LANCE_STAGGER 48

static i16 iabs(i16 v) { return v < 0 ? -v : v; }

static void lance_arm(entity_t *core) {
    i16 dx = player.x + 8 - (core->x + 12), dy = player.y + 12 - (core->y + 12);
    if (iabs(dx) >= iabs(dy)) hk_lance_dir = dx >= 0 ? 2 : 6;
    else hk_lance_dir = dy >= 0 ? 4 : 0;
    hk_lance_t = LANCE_TELL;
    core->ai_data[7] = 20;
    room_shake(1, 12);
    sfx_floor_wind();
}

// How far along the lane, and how far off it, a point lies.
static void lane_of(entity_t *core, i16 x, i16 y, i16 *along, i16 *off) {
    i16 dx = x - (core->x + 12), dy = y - (core->y + 12);
    switch (hk_lance_dir) {
        case 0:  *along = -dy; *off = iabs(dx); break;
        case 2:  *along = dx;  *off = iabs(dy); break;
        case 4:  *along = dy;  *off = iabs(dx); break;
        default: *along = -dx; *off = iabs(dy); break;
    }
}

static void lance_fire(entity_t *core) {
    u8 p, k, best = 0xFF;
    i16 along, off, hero_along, hero_off, best_along = 0x7FFF;
    u8 damage = HK_HIT;
    static const i8 spread[3] = { -6, 0, 6 };
    if (!damage) damage = 1;
    lane_of(core, player.x + 8, player.y + 12, &hero_along, &hero_off);
    for (p = 0; p < HK_PYLONS; ++p) {
        if (hk_pylon[p] != PYLON_TUNED) continue;
        lane_of(core, (i16)pylon_tx[p] * 8 + 8, (i16)pylon_ty[p] * 8 + 8, &along, &off);
        if (along > 0 && off < LANCE_HALF + 8 && along < best_along) {
            best_along = along;
            best = p;
        }
    }
    room_shake(3, 28);
    if (best != 0xFF && (hero_off >= LANCE_HALF || hero_along <= 0 || best_along < hero_along)) {
        // Refracted: the stone takes its own light.
        u8 chunk = (u8)(core->ai_data[6] / 10);
        pylon_shatter(best);
        if (!chunk) chunk = 1;
        core->hp = core->hp > chunk ? (u8)(core->hp - chunk) : 1;
        core->x_pad = LANCE_STAGGER;
        hk_refract = 1;
        core->ai_data[7] = 16;
        fx_spawn(SPR_FX_IMPACT, 2, core->x + 12, core->y + 12, 16);
        boss_voice(HARK_SKIN, BOSS_VOICE_PHASE);
        return;
    }
    sfx_floor_strike();
    // The beam: three bolts down the lane, and the lane itself hurts.
    for (k = 0; k < 3; ++k) {
        i16 ox = (hk_lance_dir & 2) ? 0 : spread[k];
        i16 oy = (hk_lance_dir & 2) ? spread[k] : 0;
        boss_projectile_vector(core->x + 12 + ox, core->y + 12 + oy,
            (i8)(dir8_dx[hk_lance_dir] * 3), (i8)(dir8_dy[hk_lance_dir] * 3),
            damage, BOSS_SHOT_BOLT, 0);
    }
    if (hero_along > 0 && hero_off < LANCE_HALF) { hk_hurt_src = 3; hurt(HK_HIT); }
    boss_voice(HARK_SKIN, BOSS_VOICE_ATTACK);
}

static void lance_tick(entity_t *core) {
    u8 step;
    if (!hk_lance_t) return;
    if (--hk_lance_t == 0) { lance_fire(core); return; }
    if (hk_lance_t & 7) return;
    // A marker dot walks the lane, one further every 8 ticks.
    step = (u8)((LANCE_TELL - hk_lance_t) >> 3);
    fx_spawn(SPR_SHIELD_AURA, 2,
             core->x + 12 + dir8_dx[hk_lance_dir] * (i16)(16 + step * 16),
             core->y + 12 + dir8_dy[hk_lance_dir] * (i16)(16 + step * 16), 10);
    sfx_play(SFX_TICK);
}

// ------------------------------------------------------------ boss bar v2

// Prism Cataclysm's omen (harkstone_bar.c casts the shadows). The light
// takes the pylons' tuning; the stone's other voices fall silent.
static void cataclysm(entity_t *core) {
    u8 p, untuned;
    hk_lance_t = 0;
    hk_echo_wait = 0;
    CURTAIN_STOP();                // the omen is the only thing to read
    ripple_clear();
    boss_floor_clear_all();
    hk_bar_clear_adds();
    untuned = hk_bar_safe(hk_well);
    for (p = 0; p < HK_PYLONS; ++p)
        if (untuned & (1 << p)) pylon_paint(p);
    boss_doom_begin_len(HK_DOOM_OMEN);
    hk_dooms++;
    core->ai_data[7] = 24;
    boss_voice(HARK_SKIN, BOSS_VOICE_PHASE);
}

// The skill answer: every standing pylon tuned in the omen turns the light
// back into the stone, as a refracted Lance (lance_fire).
static void cataclysm_turned(entity_t *core) {
    u8 p, chunk = (u8)(core->ai_data[6] / 10);
    boss_doom_cancel();
    for (p = 0; p < HK_PYLONS; ++p)
        if (hk_pylon[p] == PYLON_TUNED) pylon_shatter(p);
    if (!chunk) chunk = 1;
    core->hp = core->hp > chunk ? (u8)(core->hp - chunk) : 1;
    core->x_pad = LANCE_STAGGER;
    hk_refract = 1;
    core->ai_data[7] = 16;
    room_shake(3, 24);
    boss_voice(HARK_SKIN, BOSS_VOICE_PAIN);
}

// A new act: Act III sings, Act IV goes dark (and its echoes fall silent).
static void act_begin(u8 act) {
    boss_doom_cancel();
    boss_floor_clear_all();
    CURTAIN_STOP();
    hk_act_lands = 0;
    hk_dooms = 0;
    hk_doom_wait = 0;
    if (act == 3 && hk_choir) hk_bar_shardlings(hk_well);
    hk_act = act;
    // #1468: a refracted Lance whose chunk crosses an act threshold hands
    // its stagger straight to the act's: that stunner stays shut (§10), so
    // the refraction's opening ends here, not 40 ticks later.
    hk_refract = 0;
    if (act >= 1 && !hk_pylons_up) pylons_raise();
    if (act == 2 && !hk_choir) {
        hk_choir = 1;
        hk_lit = 0xFF;              // the Choir's own palettes (#2081)
        hk_choir_t = 0;
        hk_choir_fire = 0;
        hk_echo_wait = 0;
        // The shatter takes the stone down; the hero is never crushed by
        // a stone rising where one already stands.
        hk_rows = 0;
        hk_from = 0xFF;
        ripple_clear();
        if (hk_cracked && hk_dest < HK_WELLS) draw_cracks(hk_dest, 0);
        hk_cracked = 0;
    }
    if (act == 3) {
        if (hk_choir) {
            if (hk_choir == 1) sweep(0xFF);
            choir_clear(hk_well);
            hk_rows = 0;                // the real stone rises again
            hk_from = 0xFF;
        }
        if (!hk_dark) darkness(1);
    }
}

// ------------------------------------------------------------ the fight

void harkstone_tick(entity_t *core, u8 busy) BANKED {
    u8 w = core->state, lit;
    if (!HK_LIVE()) return;             // a skin-0 giant outside its arena
    // Only a refracted Lance's stagger opens the core; an act change's is
    // its stunner and its shots cleared (#1445 §10 playtest).
    if (!busy) hk_refract = 0;
    hk_stagger = busy && hk_refract;
    if ((hk_window | hk_stagger) || hk_rows != HK_H) boss_open_at = sys_time;
    if (CURTAIN_LIVE()) kit_curtain_tick();
    if (boss_act != hk_act) act_begin(boss_act);
    if (w >= HK_WELLS) w = 1;
    // Hits, spells and bombs knock bodies back; the core goes straight back
    // to its well (the volley and the Lance start from it).
    core->x = anchor_x[w];
    core->y = anchor_y[w];
    // Shots strike the stone wherever it is in view: the sector refresh
    // judges the core alone, which can sit off screen beside visible art.
    // In the Choir any standing body counts: a shot into a visible echo
    // must reach harkstone_shot while the real stone is out of view.
    if (!(core->flags & EF_ON_SCREEN)) {
        u8 k;
        for (k = 0; k < HK_WELLS; ++k) {
            i16 bx;
            if (k != w && (hk_choir != 2 || choir_role(k, w) == 0xFF)) continue;
            bx = (i16)well_tx[k] * 8 - (i16)room_camera_x;
            if (bx + HK_BODY_PX > 0 && bx < 160) core->flags |= EF_ON_SCREEN;
        }
    }
    // Stage art lands after the room draw on a stage change (room.c), so
    // the tiles go up on the first tick.
    if (!hk_loaded) {
        upload_tiles(0);
        hk_loaded = 1;
    }
    if (hk_choir == 1) {
        // Act III's stunner owns the picture through the act's stagger.
        choir_stunner(core, w);
    } else if (hk_well == 0xFF) {
        // First tick: the stone rises at its first well.
        hk_from = 0xFF;
        hk_well = w;
        hk_rows = 0;
        set_box(w);
    } else if (w != hk_well) {
        // The core jumped (enemy_boss_motion.c, which steps the wells in
        // turn): it lands where the cracks said. Then stream the move and
        // open the core: the punish window, as long as the volley lockout,
        // or the long one when it heard nothing coming.
        if (hk_dest < HK_WELLS && hk_dest != hk_well && w != hk_dest) {
            w = hk_dest;
            core->state = w;
            core->x = anchor_x[w];
            core->y = anchor_y[w];
        }
        hk_dest = 0xFF;
        if (hk_cracked) sfx_floor_strike();
        hk_cracked = 0;
        hk_from = hk_well;
        hk_well = w;
        hk_rows = 0;
        set_box(w);
        hk_window = hk_guard ? 0 : hk_noise ? HK_PUNISH_TICKS : HK_QUIET_TICKS;
        if (hk_window) {
            // #1657: the stone stays in its well for the window, and it
            // cracks open loudly: the weak point's crystal ping and a burst
            // at the core, on top of the glow. Not in the Choir: there they
            // would mark the real stone among its echoes.
            core->vx = (i8)(core->vx + HK_BREATH_HOLD);
            if (!hk_choir) {
                sfx_play(SFX_WEAK);
                fx_spawn(SPR_FX_IMPACT, 3, (i16)anchor_x[w] + 12,
                         (i16)anchor_y[w] + 12, 16);
            }
            // Easy: half again as long, up to HK_EASY_WINDOW_MAX, which
            // ends inside the hold (96 + HK_BREATH_HOLD) so the next landing
            // never cuts it short and its closing blink always shows.
            if (RUN_IS_EASY()) {
                hk_window = (u8)(hk_window + (hk_window >> 1));
                if (hk_window > HK_EASY_WINDOW_MAX) hk_window = HK_EASY_WINDOW_MAX;
            }
        }
        // #1766: one curtain a guard landing (harkstone_curtain); a breath
        // landing is the punish beat.
        if (!hk_guard) core->ai_data[1] = 220;
        else if (rush_active && !RUN_IS_EASY())
            core->ai_data[1] = 24 + rng_range(20); // keep the eight-tick tell
        else core->ai_data[1] = HK_CURTAIN;
        if (hk_choir) {
            // The Choir reshuffles: every body sinks and rises in place
            // (one row of each a tick); the real one is wherever the core
            // landed, and only its ears move. Every other landing an echo
            // marks its chest, then fires.
            hk_from = 0xFF;
            hk_rows = HK_H;
            hk_choir_rows = 0;
            // Boss Rush only: the campaign's curtain already sings from every
            // well (harkstone_curtain), and both at once cost a hitch.
            if ((++hk_choir_fire & 1) && rush_active && !RUN_IS_EASY()) {
                u8 k = (u8)(w == HK_WELLS - 1 ? 0 : w + 1);
                hk_echo_wait = 8;
                fx_spawn(SPR_SHIELD_AURA, 2, (i16)anchor_x[k] + 12, (i16)anchor_y[k] + 12, 10);
                sfx_play(SFX_TICK);
            }
        }
        // A hero in the footprint (an echo's, in the Choir) is moved out.
        crush(w);
        hk_loaded = 2;                   // landed once
        if (hk_act == 1 || hk_act == 3) {
            ripple_clear();
            hk_rip_w = w;
            hk_rip_t = 0;
            sfx_floor_wind();
        }
        if (hk_act == 3 && hk_guard) shard_ring(core);
        if (hk_act >= 1 && hk_choir != 1) {
            u8 due = (u8)(HK_DOOM_LANDING * (hk_dooms + 1));
            ++hk_act_lands;
            if (hk_act_lands >= due && hk_dooms < (hk_act == 3 ? 2 : 1)
                && w == HK_DOOM_WELL && hk_choir != 2 && hk_bar_standing() >= 2) {
                hk_doom_wait = HK_DOOM_SETTLE;
            } else if (hk_act_lands & 1) {
                hk_bar_geode_rain();
            }
        }
        if (hk_act >= 1) {
            pylons_landing();
            // Every HK_LANCE_EVERY landings: not a multiple of the three
            // wells, so the Lance comes from each in turn.
            if (!hk_lance_odd--) {
                hk_lance_odd = HK_LANCE_EVERY - 1;
                if (!hk_doom_wait) lance_arm(core);
            }
        }
        if (hk_answer) {
            echo(core);
            hk_answer = 0;
            hk_noise = 0;
            hk_clanks = 0;
        }
    } else if (core->vx == HK_CRACK_TICKS && hk_dest == 0xFF) {
        // The next landing: the next well in turn, or, at a full meter,
        // the well nearest the hero. Its floor cracks now.
        hk_answer = hk_noise >= HK_NOISE_MAX;
        if (++hk_beat >= BREATH_EVERY()) hk_beat = 0;
        hk_guard = hk_beat;
        hk_dest = hk_answer ? nearest_well(w) : (u8)(w == HK_WELLS - 1 ? 0 : w + 1);
        // The Choir stands in every well: no cracks, nor a crush, to give
        // the real one away.
        if (!hk_choir) {
            draw_cracks(hk_dest, 1);
            sfx_floor_wind();
            hk_cracked = 1;
        }
    }
    // Prism Cataclysm: the omen holds the stone in its well (no cracks, no
    // jump, no volley) until the strike; the strike leaves it open.
    if (hk_doom_wait) {
        if (hk_doom_wait > 1) --hk_doom_wait;
        else if (!hk_bar_standing()) hk_doom_wait = 0;
        else if (!busy && hk_rows >= HK_H) { hk_doom_wait = 0; cataclysm(core); }
    }
    if (boss_doom_live()) {
        core->vx = HK_CRACK_TICKS + 24;
        core->ai_data[1] = 200;
        hk_window = 0;
        if (hk_bar_standing() && hk_bar_standing() == hk_bar_tuned()) cataclysm_turned(core);
    }
    {
        u8 d = boss_doom_tick();
        if (d == DOOM_STRUCK || d == DOOM_SPARED) {
            hk_window = HK_DOOM_OPEN;
            if (RUN_IS_EASY()) hk_window = (u8)(hk_window + (hk_window >> 1));
            boss_voice(HARK_SKIN, BOSS_VOICE_ATTACK);
        }
    }
    boss_floor_tick();
    listen();
    ripple_tick();
    if (hk_pylons_up) pylons_shots();
    if (!busy) lance_tick(core);
    if (hk_echo_wait && !--hk_echo_wait) echo_fan(core);
    if (hk_echo_cool) --hk_echo_cool;
    if (hk_choir == 2 && hk_choir_rows < HK_H) {
        choir_row(w, (u8)(HK_H - 1 - hk_choir_rows));
        ++hk_choir_rows;
    }
    // One row a tick each way: the old well dissolves top-down while the
    // new stone grows bottom-up.
    if (hk_rows < HK_H && hk_choir != 1) {
        if (hk_from < HK_WELLS)
            restore_row(well_tx[hk_from], (u8)(well_ty[hk_from] + hk_rows));
        draw_row(w, (u8)(HK_H - 1 - hk_rows), 0);
        if (++hk_rows == HK_H) hk_from = 0xFF;
    }
    if (hk_window) --hk_window;
    else if (!hk_stagger) {
        // Shut, the stone shrugs off what got in through the window: a
        // poison or a burn does not tick on under the armour (§5).
        u8 j = (u8)(core - entities);
        enemy_status_kind[j] = 0;
        enemy_status_ticks[j] = 0;
    }
    // Palettes: the hit flash on odd counts (the boss draw counts it down),
    // the glow while the core is open. Arena fades and the HUD's own MP and
    // Will colours (BG 5 and 6) write these slots, so they are re-asserted
    // every 8 ticks, as the Golem's.
    lit = (hk_window || hk_stagger) ? 1 : 0;
    // #1657: the window's last ticks blink: it is about to shut.
    if (hk_window && hk_window < HK_CLOSE_WARN && !hk_stagger && (hk_window & 4))
        lit = 3;
    if ((core->ai_data[7] & 1) && !boss_flash_t) lit = 2;
    if (lit != hk_lit || (!(++hk_clock & 7) && !boss_flash_t)) {
        load_palettes(lit);
        // A Will wash, a vortex or Blind's end reloads the room's bright
        // palettes (room_apply_pause_palettes): darken them again.
        if (hk_dark && !boss_doom_live()
            && palette_bg_shadow[BGPAL_FLOOR][3] != dim(hk_bright[0][3]))
            darkness(1);
    }
}

// ------------------------------------------------------------ combat

// The stone's box, in world px: only the rows drawn so far (a growing stone
// cannot be struck, or strike, above its top).
static u8 box_hit(i16 x0, i16 y0, i16 x1, i16 y1) {
    i16 bx, by;
    if (hk_well >= HK_WELLS || hk_dead) return 0;
    bx = (i16)well_tx[hk_well] * 8;
    by = (i16)well_ty[hk_well] * 8 + (i16)(HK_H - hk_rows) * 8;
    return x1 > bx + 2 && x0 < bx + HK_BODY_PX - 2
        && y1 > by && y0 < (i16)well_ty[hk_well] * 8 + HK_BODY_PX;
}

u8 harkstone_shot(const entity_t *shot) BANKED {
    if (!box_hit(shot->x, shot->y, shot->x + (shot->hitbox >> 4),
                 shot->y + (shot->hitbox & 15))) {
        // An echo rings hollow: the shot is spent and it hears a full step.
        // One step per 16 ticks: a sword's sweep is one sound, not five.
        if (hk_choir == 2 && echo_hit(shot)) {
            if (!hk_echo_cool) {
                harkstone_noise();
                hk_echo_cool = 16;
            }
            return HK_SHOT_ARMOUR;
        }
        return 0;
    }
    if (hk_window || hk_stagger) return 1;
    // One clank per 16 ticks: a sword held on the stone, or a piercing shot
    // flying through it, is tested every frame (review).
    if (!hk_echo_cool) {
        hk_echo_cool = 16;
        if (++hk_clanks >= HK_CLANKS_PER_NOISE) {
            hk_clanks = 0;
            harkstone_noise();
        }
    }
    return HK_SHOT_ARMOUR;
}

u8 harkstone_contact(void) BANKED {
    // A one-pixel overlap at the four movement stops. Keep the melee
    // opening safe and don't identify the real stone among Choir echoes.
    // Nor in the moment after it shuts or lands (#1828).
    // (harkstone_tick stamps those).
    if (!boss_touch_armed(hk_choir)) return 0;
    // The last well leaves only one walkable row underneath it. Allow
    // escape along that row, but pushing up into the armour still hurts.
    if (hk_well == HK_WELLS - 1 && !(input_keys & J_UP)
        && player.y >= HK_WELL_LAST_TY * 8 + HK_BODY_PX - 8) return 0;
    return box_hit((i16)player.x - 1, (i16)player.y + 7,
                   (i16)player.x + 17, (i16)player.y + 17);
}

extern u8 boss_bar_prop;  // boss_bar.c, reset by boss_bar_track each frame

u8 harkstone_draw(u8 oam) BANKED {
    entity_t *e = &entities[large_boss_index];
    large_boss_oam_base = 255;
    // The third well can be off camera. Mirror the open state on the
    // health bar in coin gold (OBJ 5, tile bank 1), even during a flash.
    if (hk_window || hk_stagger) boss_bar_prop = 0x0D;
    // The hit flash / volley tell counts down in the boss draw (enemy_ai.c
    // re-arms the tell only at 0); the stone shows it through its palette.
    if (e->ai_data[7]) --e->ai_data[7];
    return oam;
}

u8 harkstone_shut(u8 j) BANKED {
    entity_t *e = &entities[j];
    if (!HK_LIVE() || e->ai_data[0] != ENEMY_STONE_SENTINEL
        || !(e->ai_data[3] & 1) || e->ai_data[2] != HARK_SKIN) return 0;
    return !(hk_window || hk_stagger);
}

void harkstone_fall(void) BANKED {
    u8 r, w = hk_well;
    if (w >= HK_WELLS || !HK_LIVE()) return;
    boss_doom_cancel_now();
    boss_floor_clear_all();
    boss_floor_live = 0;
    if (hk_cracked && hk_dest < HK_WELLS) draw_cracks(hk_dest, 0);
    hk_cracked = 0;
    ripple_clear();
    if (hk_dark) darkness(0);
    if (hk_choir == 1) sweep(0xFF);
    if (hk_choir) choir_clear(w);       // only the real one leaves a wreck
    hk_echo_wait = 0;
    hk_lance_t = 0;
    pylons_clear();
    hk_dead = 1;
    hk_window = 0;
    hk_noise = 0;
    // Clear the living stone (and a half-done jump), then stand the wreck:
    // its tiles go over the same ids, so the old map must be gone first.
    for (r = 0; r < HK_H; ++r) {
        restore_row(well_tx[w], (u8)(well_ty[w] + r));
        if (hk_from < HK_WELLS)
            restore_row(well_tx[hk_from], (u8)(well_ty[hk_from] + r));
    }
    hk_from = 0xFF;
    upload_tiles(1);                    // floor palette: 5/6 are the HUD's
    for (r = 0; r < HK_H; ++r) draw_row(w, r, 1);
}
