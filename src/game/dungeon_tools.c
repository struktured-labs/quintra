#pragma bank 8

#include <gb/gb.h>
#include <gbdk/console.h>

#include "audio/sfx.h"
#include "core/types.h"
#include "game/riftwild_den.h"
#include "game/riftwild_secret.h"
#include "game/antidote.h"
#include "game/dungeon_tools.h"
#include "game/inventory.h"
#include "input/input.h"
#include "game/entity.h"
#include "game/player.h"
#include "game/pickup.h"
#include "game/projectile.h"
#include "game/puzzle.h"
#include "game/rime_room.h"
#include "game/tone_room.h"
#include "game/sun_lattice.h"
#include "game/room.h"
#include "game/bomb_wall.h"
#include "game/run_state.h"
#include "game/secret_merchant.h"
#include "game/status.h"
#include "render/text.h"
#include "render/tiles.h"
#include "render/enemy_shot_art.h"
#include "content.h"

#define TOOL_COUNT 4
#define TOOL_ANTIDOTE 3
// Rime chamber only (spec M1): a room-local charge and the room reset.
#define TOOL_PIPES 4
#define TOOL_RESET 5

static const u8 tool_ids[TOOL_COUNT] = {
    ITEM_ID_RIFT_BOMB, ITEM_ID_ECHO_CHIME, ITEM_ID_MIRROR_SHARD,
    ITEM_ID_ANTIDOTE
};
static const char *const tool_names[TOOL_COUNT] = {
    "BOMB", "CHIME", "MIRROR", "ANTIDOTE"
};
u8 selected_tool;  // global so headless tests can read Pack focus
// Queued across the Pack-screen bank transition. The room-resume path
// consumes it once after DISPLAY_ON; ordinary gameplay pays no polling call.
static u8 pending_tool = 0xFF;

// The Frost Ford (rime_live 5, #994), the Kite Kennel (6, #995) and the
// Tone Path (7, #1013) have no Pipes: their one extra row, TOOL_PIPES, is
// RESET ROOM.
#define NO_PIPES (rime_live >= 5)
#define PIPES_ROW(t) ((t) == TOOL_PIPES && !NO_PIPES)

static u8 tool_total(void) {
    return rime_live ? (NO_PIPES ? 5 : 6) : TOOL_COUNT;
}

static u8 tool_count(u8 id) {
    u8 i, n = 0;
    for (i = 0; i < INVENTORY_SLOTS; ++i)
        if (player.inventory[i] == id) n++;
    return n;
}

// ---- Relics on the same row, and dropping (#300) ---------------------------
// After the tools, LEFT/RIGHT steps through every relic in the Pack, so each
// slot's contents can be seen and dropped. Holding A drops the selected
// item; a tap still uses a tool.
#define DROP_HOLD_FRAMES 40
static u8 drop_hold;    // frames A has been down since a fresh press here
static u8 drop_armed;   // A was pressed on this screen, not carried into it

static u8 is_tool_id(u8 id) {
    u8 i;
    for (i = 0; i < TOOL_COUNT; ++i)
        if (tool_ids[i] == id) return 1;
    return 0;
}

// The nth distinct relic in Pack order, or 0xFF past the last.
static u8 gear_id(u8 n) {
    u8 i, j;
    for (i = 0; i < INVENTORY_SLOTS; ++i) {
        u8 id = player.inventory[i];
        if (id == 0xFF || is_tool_id(id)) continue;
        for (j = 0; j < i; ++j)
            if (player.inventory[j] == id) break;
        if (j < i) continue;
        if (!n) return id;
        n--;
    }
    return 0xFF;
}

static u8 pack_total(void) {
    u8 n = 0;
    while (gear_id(n) != 0xFF) n++;
    return (u8)(tool_total() + n);
}

// What the row points at: an item id that is really in the Pack, or 0xFF.
static u8 selected_id(void) {
    if (selected_tool >= tool_total())
        return gear_id((u8)(selected_tool - tool_total()));
    if (selected_tool < TOOL_COUNT && tool_count(tool_ids[selected_tool]))
        return tool_ids[selected_tool];
    return 0xFF;
}

// Opening the Pack while poisoned, burning or bleeding with an Antidote in
// hand points the TOOL row at it, so the cure is one A press away.
void dungeon_tools_pack_focus(void) BANKED {
    drop_hold = 0;
    drop_armed = 0;
    if (selected_tool >= pack_total()) selected_tool = 0;
    if (rime_live && rime_charge) selected_tool = TOOL_PIPES;
    if (STATUS_PLAYER_DOT()
        && tool_count(ITEM_ID_ANTIDOTE)) selected_tool = TOOL_ANTIDOTE;
}

void dungeon_tools_draw_pack(void) BANKED {
    static const u8 icons[TOOL_COUNT] = {
        SPR_ITEM_RIFT_BOMB, SPR_ITEM_ECHO_CHIME, SPR_ITEM_MIRROR_SHARD,
        SPR_ITEM_ANTIDOTE
    };
    gotoxy(3, 15); text_write("                ");
    gotoxy(3, 15);
    // Labelled as a TOOL (consumable, A uses it here) so it is not read as
    // the QUEST goal above it or the B-button kit chosen with SELECT.
    if (selected_tool >= pack_total()) selected_tool = 0;
    // Slots in use, where the difficulty used to repeat itself.
    {
        u8 i, used = 0;
        for (i = 0; i < INVENTORY_SLOTS; ++i)
            if (player.inventory[i] != 0xFF) used++;
        gotoxy(9, 13);
        text_write("PACK ");
        if (used < 10) text_write(" ");
        text_u16(used);
        text_write("/16");
    }
    gotoxy(3, 15);
    if (selected_tool >= tool_total()) {
        text_write("GEAR ");
        inventory_write_item_name(selected_id());
        move_sprite(8, 0, 0);
        return;
    }
    if (selected_tool >= TOOL_PIPES) {
        rime_pack_draw(PIPES_ROW(selected_tool));
        return;
    }
    text_write("TOOL ");
    text_write(tool_names[selected_tool]);
    text_write(" x");
    text_u16(tool_count(tool_ids[selected_tool]));
    set_sprite_tile(8, icons[selected_tool]);
    set_sprite_prop(8, selected_tool == TOOL_ANTIDOTE ? ANTIDOTE_ICON_PROP : 3);
    // The tool and Oath glyphs occupy consecutive PACK rows. Keep the tool
    // one scanline high so silhouettes such as Echo Chime (which use their
    // bottom tile row) do not touch the Oath flare's top row below.
    move_sprite(8, 16, 135);
}

// Spend one of the selected TOOL. 1 = refused, 2 = spent; the room resumes
// and applies it.
static u8 use_selected_tool(void) {
    u8 i;
    // An Antidote only spends itself on an actual Poison, Burn or Bleed.
    if (selected_tool == TOOL_ANTIDOTE && !STATUS_PLAYER_DOT()
        && !STATUS_PLAYER_TIRED()) {
        sfx_play(SFX_HURT);
        return 1;
    }
    for (i = 0; i < INVENTORY_SLOTS; ++i) {
        if (player.inventory[i] == tool_ids[selected_tool]) {
            pending_tool = selected_tool;
            player.inventory[i] = 0xFF;
            sfx_play(SFX_CLEAR);
            return 2;
        }
    }
    sfx_play(SFX_HURT);
    return 1;
}

u8 dungeon_tools_pack_input(u8 pressed) BANKED {
    u8 i, tap = 0;
    if (pressed & J_LEFT) {
        selected_tool = selected_tool ? (u8)(selected_tool - 1) : (u8)(pack_total() - 1);
        dungeon_tools_draw_pack();
        sfx_play(SFX_DOOR);
        return 1;
    }
    if (pressed & J_RIGHT) {
        selected_tool++;
        if (selected_tool >= pack_total()) selected_tool = 0;
        dungeon_tools_draw_pack();
        sfx_play(SFX_DOOR);
        return 1;
    }
    // A: a tap uses, a hold drops. Only a press made on this screen counts,
    // so A held while the Pack opened can never drop anything.
    if (pressed & J_A) { drop_armed = 1; drop_hold = 0; }
    if (!drop_armed) return 0;
    if (input_keys & J_A) {
        if (drop_hold < DROP_HOLD_FRAMES && ++drop_hold == DROP_HOLD_FRAMES) {
            if (pickup_pack_drop(selected_id())) {
                sfx_play(SFX_DOOR);
                if (selected_tool >= pack_total()) selected_tool = 0;
                return 3;       // the Pack redraws: vitals and slots changed
            }
            sfx_play(SFX_HURT);
            return 1;
        }
        return 0;
    }
    tap = (drop_hold < DROP_HOLD_FRAMES);
    drop_armed = 0;
    drop_hold = 0;
    if (!tap) return 0;
    if (selected_tool >= pack_total()) selected_tool = 0;
    if (selected_tool >= tool_total()) {
        sfx_play(SFX_TICK);     // a relic works by being carried
        return 1;
    }
    // Pack input never depends on the hero being able to move: RESET ROOM
    // works while boxed in or pinned (spec: no softlocks, ever).
    if (selected_tool >= TOOL_PIPES) {
        i = rime_pack_a(PIPES_ROW(selected_tool));
        if (i == 2) pending_tool = selected_tool;
        return i;
    }
    return use_selected_tool();
}

// The PACK SLOTS grid (#301) uses a tool by id: the same spend and the same
// queued effect as the TOOL row.
u8 dungeon_tools_use_id(u8 id) BANKED {
    u8 t;
    for (t = 0; t < TOOL_COUNT; ++t) {
        if (tool_ids[t] == id) {
            selected_tool = t;
            return use_selected_tool();
        }
    }
    sfx_play(SFX_TICK);
    return 1;
}

static void tool_bomb(void) {
    u8 d;
    u8 tx = (u8)((player.x + 8) >> 3);
    u8 ty = (u8)((player.y + 12) >> 3);
    u8 x0 = (tx > 3) ? (u8)(tx - 3) : 0;
    u8 y0 = (ty > 3) ? (u8)(ty - 3) : 0;
    u8 x1 = (u8)(tx + 3);
    u8 y1 = (u8)(ty + 3);
    u8 x, y;
    if (x1 >= ROOM_W) x1 = ROOM_W - 1;
    if (y1 >= ROOM_H) y1 = ROOM_H - 1;
    for (y = y0; y <= y1; ++y) {
        for (x = x0; x <= x1; ++x) {
            u8 t = room_tilemap[y][x];
            if (t == BGT_CRYSTAL) {
                if (room_puzzle_kind == PUZZLE_PRISM_TOGGLE) prism_strike(x, y);
                room_break_crystal(x, y);
            }
            else if (t == BGT_POT) room_break_pot(x, y);
            else if (t == BGT_WALL_CRACK) room_open_secret(x, y);
            else if (t == BGT_WALL_BOMB) bomb_wall_try_open(x, y);
            else if (t == BGT_WALL) {
                if (!bomb_wall_try_open(x, y)) puzzle_try_hidden_shot(x, y);
            }
            else if (t == BGT_PILLAR) sun_lattice_strike(x, y);
        }
    }
    riftwild_secret_burst(tx, ty);
    for (d = 0; d < 8; ++d) {
        u8 shot = projectile_spawn_player(dir8_dx[d], dir8_dy[d],
            (u8)((STATUS_PLAYER_ATK_MODIFIED()
                ? status_player_effective_stat(QSTATUS_STAT_ATK)
                : player.atk) + 4), PROJ_BOMB);
        if (shot != 0xFF) {
            entities[shot].state_timer = 20;
            entities[shot].hitbox = 0xAA;
            entities[shot].hp = 3;
            entities[shot].ai_data[3] |= PROJ_FLAG_CONVERGENCE;
        }
    }
    room_shake(2, 20);
    sfx_play(SFX_ROAR);
}

static void tool_chime(void) {
    u8 i, dir;
    // Silence the current bullet pattern without deleting bodies or loot.
    for (i = 0; i < MAX_ENTITIES; ++i) {
        if ((entities[i].flags & EF_ACTIVE)
            && entities[i].type == ENT_PROJECTILE
            && !(entities[i].flags & EF_PLAYER_PROJ))
            entity_kill(i);
    }
    if (!run_state.world_mode) {
        u8 here = run_state_dungeon_cell();
        for (dir = DIR_N; dir <= DIR_W; ++dir) {
            u8 next = run_state_dungeon_cell_neighbor(here, dir);
            if (next != 0xFF) run_state_reveal_dungeon_cell(next);
        }
        // In the Tone Path the chime plays the pocket's phrase (#1013).
        if (!tone_chime() && !secret_merchant_chime()) puzzle_chime_reveal();
        bomb_wall_chime();
    } else riftwild_secret_chime();
    room_shake(1, 12);
    sfx_play(SFX_PUZZLE);
}

static void tool_mirror(void) {
    u8 i;
    for (i = 0; i < MAX_ENTITIES; ++i) {
        entity_t *e = &entities[i];
        if (!(e->flags & EF_ACTIVE) || e->type != ENT_PROJECTILE
            || (e->flags & EF_PLAYER_PROJ)) continue;
        ESHOT_UNSHAPE(e);   // player shots animate bank-0 capsule tiles (#508)
        e->flags |= EF_PLAYER_PROJ;
        e->vx = (i8)-e->vx;
        e->vy = (i8)-e->vy;
        e->damage = (u8)((STATUS_PLAYER_ATK_MODIFIED()
            ? status_player_effective_stat(QSTATUS_STAT_ATK)
            : player.atk) + 3);
        e->hp = 2;
        e->palette = 6;
        e->ai_data[1] = 8; // shadow element
        e->ai_data[3] |= PROJ_FLAG_CONVERGENCE;
    }
    if (player.iframes < 24) player.iframes = 24;
    room_shake(1, 10);
    sfx_play(SFX_ROAR);
}

void dungeon_tools_apply_pending(void) BANKED {
    u8 tool = pending_tool;
    pickup_drop_apply_pending();
    if (tool == 0xFF) return;
    pending_tool = 0xFF;
    if (tool == 0) tool_bomb();
    else if (tool == 1) tool_chime();
    else if (tool == TOOL_ANTIDOTE) antidote_cure();
    else if (PIPES_ROW(tool)) rime_use_pipes();
    else if (tool >= TOOL_PIPES) rime_reset();
    else tool_mirror();
}
