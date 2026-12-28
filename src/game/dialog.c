#pragma bank 12
// Two-page conversations for village residents, merchants, and peaceful
// stage creatures. The room is resumed rather than regenerated on exit, so a
// conversation cannot reroll enemies, stock, secrets, or the dungeon graph.

#include "game/lore_text.h"
#include <gb/gb.h>
#include <gb/cgb.h>
#include <gbdk/console.h>
#include <gbdk/font.h>
#include <stdio.h>

#include "render/lcd_veil.h"
#include "render/obj_band.h"
#include "audio/sfx.h"
#include "core/types.h"
#include "game/stage_perk.h"
#include "game/dialog.h"
#include "game/companion.h"
#include "game/pickup.h"
#include "game/warp_plan.h"
#include "game/town_layout.h"
#include "game/player.h"
#include "game/run_state.h"
#include "game/riftwild_mission.h"
#include "game/waygear.h"
#include "game/room.h"
#include "game/shop_copy.h"
#include "render/palette.h"
#include "render/text.h"
#include "render/tiles.h"
#include "content.h"

BANKREF(dialog_enter)

u8 dialog_kind;
u8 dialog_topic;
u8 dialog_page;
static u8 dialog_is_reward;
static u8 dialog_is_stage;
static u16 dialog_stage_ticks;
// Lore A3 (lane 14): the Colossus card at its door, once per approach
// (room.c's boss_threshold_warned). No WRAM of its own: WRAM sits at the
// stack floor.
#define DIALOG_BOSS_CARD 2
#define DIALOG_BOSS_TICKS 150
#define DIALOG_BOSS_GUARD 24   // frames before A/B/START may skip it
static const u16 dialog_palette[4] = {
    BGR555(1, 2, 6), BGR555(7, 10, 17),
    BGR555(21, 22, 25), BGR555(31, 31, 31),
};

static const u16 dialog_accents[4][4] = {
    { BGR555(1, 2, 6), BGR555(7, 10, 17), BGR555(21, 22, 25), BGR555(31, 27, 12) },
    { BGR555(1, 2, 6), BGR555(7, 10, 17), BGR555(21, 22, 25), BGR555(15, 31, 18) },
    { BGR555(1, 2, 6), BGR555(7, 10, 17), BGR555(21, 22, 25), BGR555(15, 28, 31) },
    { BGR555(1, 2, 6), BGR555(7, 10, 17), BGR555(21, 22, 25), BGR555(31, 17, 13) },
};

// Inline ^0 resets; ^1 treasure, ^2 benefit, ^3 action, ^4 danger.
static void dialog_line(u8 row, const char *text) {
    u8 col = 1;
    u8 accent = 0;
    gotoxy(col, row);
    while (*text && col < 20) {
        if (*text == '^' && text[1] >= '0' && text[1] <= '4') {
            accent = (u8)(text[1] - '0');
            text += 2;
        } else {
            text_putc(*text++);
            VBK_REG = 1;
            set_tiles(col++, row, 1, 1, (u8 *)0x9800, &accent);
            VBK_REG = 0;
        }
    }
}

static void dialog_lines(const char *a, const char *b, const char *c) {
    dialog_line(5, a);
    dialog_line(7, b);
    dialog_line(9, c);
}

static void wayfarer_title(void) {
    switch (dialog_topic) {
        case 0: text_write("CRYSTAL CRAB"); break;
        case 1: text_write("MOSS COIL"); break;
        case 2: text_write("CINDER KITE"); break;
        case 3: text_write("FROST LANCER"); break;
        case 4: text_write("BOG TOAD"); break;
        case 5: text_write("BRAMBLE SPRITE"); break;
        case 6: text_write("SUNWHEEL"); break;
        case 7: text_write("DUSK MIDGE"); break;
        case 8: text_write("VOID HALO"); break;
        case 9: text_write("WAKING ARCH"); break;
        case 10: text_write("SLEEPING ARCH"); break;
        case 11: text_write("FARFOLD CAVE"); break;
        case 13: text_write("SEALED ARCH"); break;
        case 14: text_write("REED SINGER"); break;
        case 15: text_write("BELLWATER ECHO"); break;
        case 16: text_write("FERRY GUIDE"); break;
        default: text_write("MEMORY VAULT"); break;
    }
}

static void dialog_title(void) {
    if (dialog_is_stage == DIALOG_BOSS_CARD) {
        boss_card_draw(dialog_topic, 0);
        return;
    }
    if (dialog_is_stage) {
        text_write(dialog_topic < N_STAGES ? stage_names[dialog_topic]
            : "THE DEEP RIFT");
        return;
    }
    switch (dialog_kind) {
        case PICKUP_FARFOLD_RELIC:
            if (STAGE_PERK_IS_TOPIC(dialog_topic))
                stage_perk_write_name(dialog_topic);
            else text_write(dialog_topic < N_ITEMS
                ? items[dialog_topic].name : "FARFOLD RELIC");
            break;
        case PICKUP_RIFT_SIGIL: text_write("RIFT SIGIL"); break;
        case PICKUP_WAYGEAR:
            if (dialog_topic == 0) text_write("TITAN GLOVE");
            else if (dialog_topic == 1) text_write("TIDE RAFT");
            else if (dialog_topic == 2) text_write("RIFT HOOK");
            else text_write("WORLDGLASS");
            break;
        case PICKUP_COMPANION:
            if (dialog_topic == COMPANION_HEARTH) text_write("HEARTH ECHO");
            else if (dialog_topic == COMPANION_AETHER) text_write("AETHER ECHO");
            else text_write("WAY ECHO");
            break;
        case PICKUP_HOLLOW_RELIC:
            if (dialog_topic == ITEM_ID_BLAST_SEED) text_write("BLAST SEED");
            else if (dialog_topic == ITEM_ID_RIFT_LENS) text_write("RIFT LENS");
            else text_write("MIRROR SHARD");
            break;
        // #1533: every town resident's words live in bank 52.
        case PICKUP_VILLAGER: case PICKUP_MERCHANT: case PICKUP_SMITH:
        case PICKUP_APOTHECARY: case PICKUP_CARTOGRAPHER:
        case PICKUP_WAYKEEPER: case PICKUP_LOREKEEPER: case PICKUP_BELLKEEPER:
            town_dialog_title(dialog_kind, dialog_topic);
            break;
        default: wayfarer_title(); break;
    }
}

static u8 rift_here(void);

static void wayfarer_lore(void) {
    if (rift_here()) {
        dialog_lines("A ^1RIFT^0 SLEEPS HERE", "READ ^3YOUR MAP^0 WHERE", "THE ^3FLOOR TURNS");
        return;
    }
    switch (dialog_topic) {
        case 0: dialog_lines("HE GUARDED THE ROAD", "BEFORE STONE GREW", "OVER HIS EYES"); break;
        case 1: dialog_lines("ROOTS REMEMBER FIVE", "SPARKS BEFORE KINGS", "A CROWN WAITS SHUT"); break;
        case 2: dialog_lines("EMBER FED THE OATH", "WHEN THE SKY BROKE", "ASH STILL KNOWS IT"); break;
        case 3: dialog_lines("ICE HOLDS A NAME", "THE VOID CANNOT EAT", "SPEAK IT IN WINTER"); break;
        case 4: dialog_lines("MIRES DREAM OF RAIN", "BENEATH THE ROT", "OLD WATER ENDURES"); break;
        case 5: dialog_lines("SHADOW IS A DOOR", "NOT ITS MASTER", "FIVE WALKED THROUGH"); break;
        case 6: dialog_lines("THE SUNWHEEL TURNED", "BEFORE TIME DAWNED", "GOLD RECALLS FIRE"); break;
        case 7: dialog_lines("MOON MARKS THE DEBT", "THE FIVE STILL OWE", "NIGHT KEEPS TALLY"); break;
        case 8: dialog_lines("VOID FEARS MEMORY", "SPEAK NAMES ALOUD", "NOTHINGNESS LISTENS"); break;
        case 9: dialog_lines("THIS ARCH IS AWAKE", "STEP INTO BLUE FIRE", "A DUNGEON WAITS"); break;
        case 10: dialog_lines("THIS ARCH SLEEPS", "ANOTHER BURNS BLUE", "FOLLOW YOUR MAP"); break;
        case 11: dialog_lines("FARFOLD STAIRS BEND", "LINK DISTANT WOODS", "DESCEND TO CROSS"); break;
        case 13:
            riftwild_name_warden();
            if (run_state.world_screen == run_state_riftwild_gate_screen())
                dialog_lines("THIS ARCH IS ^4SEALED", "A ^4WARDEN^0 HOLDS IT", "ITS FALL WAKES FIRE");
            else dialog_lines("THIS ARCH SLEEPS", "YOUR ROAD GOES ON", "ANOTHER ARCH WAITS");
            break;
        case 14:
            if (run_state.riftwild_flags & 0x20)
                dialog_lines("YOU MET THE ECHO?", "THEN HE SAVED IT", "NOT JUST THE ROAD");
            else dialog_lines("THE WARDEN CLOSED", "THE BELL ROAD", "I STILL SING TO IT");
            break;
        case 15: dialog_lines("HE SEALED THE ROAD", "WHEN THE VOID CAME", "I WAS LEFT BEHIND"); break;
        case 16: dialog_lines("TAKE THE ^1LURE^0 ORB", "PRESS ^3START^0 THEN ^3A", "DROP IT ANYWHERE"); break;
        default: dialog_lines("ONE VAULT PER WILD", "MEMORY GUARDS GIFT", "CLAIM IT ONLY ONCE"); break;
    }
}

// Warp Zones (#1926): in a dungeon with a rift ahead, not yet gone through, its
// three witnesses say how it opens, and each knows one thing about its room.
static u8 rift_here(void) {
    return warp_zones_on && !run_state.world_mode
        && !RUN_ROOM_IS_TOWN(run_state.room_counter)
        && warp_zone.ahead != WARP_NONE
        && !(run_state.warp.solved & (run_state.bosses_beaten >= 4
            ? WARP_USED_SECOND : WARP_USED_FIRST));
}

static void rift_hint(void) {
    u8 k = run_state_dungeon_local();
    u16 f = warp_zone.facts;
    const char *a, *b;
    k = k < 6u ? 0 : k < 12u ? 1 : 2;
    switch (warp_zone.hint[k]) {
        case WARP_DOORS:
            a = "ITS ROOM HAS";
            k = (u8)f & WARP_F_DOORS;
            b = k == 1u ? "^3ONE DOOR" : k == 2u ? "^3TWO DOORS"
                : k == 3u ? "^3THREE DOORS" : "^3FOUR DOORS";
            break;
        case WARP_HEIGHT:
            a = "ON YOUR MAP IT IS";
            b = (f & WARP_F_MIDDLE) ? "^3HALFWAY DOWN" : (f & WARP_F_LOW) ? "^3FAR DOWN" : "^3HIGH UP";
            break;
        case WARP_SIDE:
            a = "ON YOUR MAP IT IS";
            b = (f & WARP_F_EAST) ? "IN THE ^3EAST HALF" : "IN THE ^3WEST HALF";
            break;
        case WARP_WARDEN:
            a = (f & WARP_F_WARDEN) ? "^3A WARDEN^0 WAITS" : "^3NO WARDEN^0 WAITS";
            b = "ONE DOOR FROM IT";
            break;
        case WARP_WITNESS:
            a = (f & WARP_F_WITNESS) ? "^3ONE OF US^0 LIVES" : "^3NONE OF US^0 LIVES";
            b = "ONE DOOR FROM IT";
            break;
        case WARP_EDGE:
            a = "ON YOUR MAP IT IS";
            b = (f & WARP_F_EDGE) ? "^3AT A SIDE EDGE" : "^3NOT AT A SIDE EDGE";
            break;
        case WARP_FAR:
            a = (f & WARP_F_FAR) ? "^3EIGHT ROOMS OR MORE" : "^3UNDER EIGHT ROOMS";
            b = "FROM THE ENTRANCE";
            break;
        case WARP_NORTH:
            a = "ITS ROOM HAS";
            b = (f & WARP_F_NORTH) ? "^3A DOOR NORTH" : "^3NO DOOR NORTH";
            break;
        default:
            a = "ITS ROOM HAS";
            b = (f & WARP_F_SOUTH) ? "^3A DOOR SOUTH" : "^3NO DOOR SOUTH";
            break;
    }
    dialog_lines("OF THE RIFT I KNOW", a, b);
}

// Told at every woken arch, in caves and vaults, and by the storyteller.
static u8 rift_rumor(void) {
    u8 r = warp_plan_rumor();
    if (!r) return 0;
    dialog_lines("IF A FLOOR TURNS", r == WARP_RUMOR_WITH ? "^3WITH THE CLOCK"
        : "^3AGAINST THE CLOCK", "IT LEADS ^2ONWARD");
    return 1;
}

static void wayfarer_advice(void) {
    if (rift_here()) { rift_hint(); return; }
    if (run_state.world_mode && (dialog_topic == 9 || dialog_topic == 11 || dialog_topic == 12)
        && rift_rumor()) return;
    switch (dialog_topic) {
        case 0: dialog_lines("^3SIDESTEP^0 HIS AIM", "^3SLIP^0 THROUGH RINGS", "STRIKE AS HE RESTS"); break;
        case 1: dialog_lines("THE BRIAR FEEDS", "^1PRUNE^0 ITS BUDS", "^3SNAG^0 THE ^4CROWN"); break;
        case 2: dialog_lines("CINDER MAWS HOLD", "^4THREE BURNING LANES", "CROSS ^3AFTER THE FAN"); break;
        case 3: dialog_lines("WATCH FOR THE ^1BLINK", "THEN ^3CROSS^0 THE WEB", "^4DO NOT WAIT CENTER"); break;
        case 4: dialog_lines("^3LEAVE^0 THE PULSE", "^4BEFORE^0 MIRE SWELLS", "RETURN ^3AFTER IMPACT"); break;
        case 5: dialog_lines("GOLD FLOOR ^4FALLS", "FALLS ^4END THE RUN", "^1RIFT HOOK^0 SAVES"); break;
        case 6: dialog_lines("GOLEM ^4SLAMS TWICE", "MOVE ^3AFTER THE RING", "^2CORNERS^0 BUY TIME"); break;
        case 7: dialog_lines("HYDRA HEADS WEAVE", "CUT THROUGH ^2THE GAP", "^4DO NOT CHASE EDGES"); break;
        case 8: dialog_lines("VOID ^4KNITS WOUNDS", "PRESS ^3EVERY OPENING", "^3FLEE^0 THE ^4COLLAPSE"); break;
        case 9: dialog_lines("OTHER ARCHES SLEEP", "WIN WAKES THE ROAD", "THE MAP KEEPS MARKS"); break;
        case 10: dialog_lines("SEEK THE BLUE ARCH", "RETURN AFTER WIN", "OLD GATES THEN WAKE"); break;
        case 11: dialog_lines("^1TOOLS^0 OPEN GROVES", "REMEMBER ^1OLD GATES", "^3RETURN WITH GEAR"); break;
        case 12: dialog_lines("TAKE THE ^1GIFTS", "^3BEFORE YOU LEAVE", "VAULTS ^4NEVER REFILL"); break;
        case 13:
            // Name the real direction (the Warden, or the woken gate once
            // it falls) and earn the Compass mark for it.
            riftwild_name_warden();
            if (run_state_riftwild_guard_down())
                dialog_lines("THE ^1NEXT ARCH^0 WAKES",
                    riftwild_seek_line(),
                    "^3SELECT^0 OPENS MAP");
            else dialog_lines(
                riftwild_seek_line(),
                "DEFEAT THE ^4WARDEN",
                run_state.world_screen == run_state_riftwild_gate_screen()
                    ? "RETURN TO THIS ARCH" : "^3SELECT^0 MARKS IT");
            break;
        case 14:
            dialog_lines("REST BY ^2MY SPRING", "SEE THE ^1LAKE SHRINE",
                player.class_id == 3 ? "YOU CAN ^3SWIM^0 THERE"
                : (player.waygear_owned & WAYGEAR_BIT(WAYGEAR_RAFT))
                ? "YOUR ^3RAFT^0 CAN CROSS" : "RETURN WITH A ^3RAFT");
            break;
        case 16: dialog_lines("THE ^1STONE ONE^0 WAKES", "^3FLIP^0 THE BELT WEST", "IT HOLDS THE ^2GATE"); break;
        case 15:
            dialog_lines((run_state.riftwild_flags & 0x20)
                ? "MY ^1SPARK^0 IS YOURS" : "TAKE THIS ^1SPARK",
                "AND KEEP A SONG", "FOR THE WAY HOME");
            break;
        default:
            riftwild_name_warden();
            dialog_lines("WILD WARDEN HOLDS", "FIND ITS RED MARK", "WIN WAKES THIS ARCH");
            break;
    }
}

static void resident_copy(void) {
    if (dialog_is_reward && dialog_kind == PICKUP_FARFOLD_RELIC) {
        if (STAGE_PERK_IS_TOPIC(dialog_topic)) {
            stage_perk_dialog(dialog_topic);
            return;
        }
        dialog_lines("^2TREASURE WON", "", "^3PACK^0 SHOWS STATS");
        switch (dialog_topic) {
            case 10: dialog_line(7, "^2MAX HP +2"); break;
            case 11: dialog_line(7, "^2SPD +1"); break;
            case 12: dialog_line(7, "^2ATK +1"); break;
            case 15: dialog_line(7, "^2MAX MP +2"); break;
            case 16: dialog_line(7, "^2DEF +1  LCK +1"); break;
            case 17: dialog_line(7, "^2SPD +1  ATK +1"); break;
            case 19:
                dialog_line(7, "^2ATK +1  MAX HP +1");
                dialog_line(9, "^2HEAL EVERY 5 KILLS"); break;
        }
        return;
    }
    if (dialog_is_reward && dialog_kind == PICKUP_RIFT_SIGIL) {
        dialog_lines("^1DUNGEON KEY^0 CLAIMED", "^2NEXT TRIAL^0 AWAKENS",
            "^3SELECT^0 SHOWS PATH");
        return;
    }
    if (dialog_is_reward && dialog_kind == PICKUP_WAYGEAR) {
        if (dialog_topic == 0)
            dialog_lines("A NEW WAY THROUGH", "PASS ^2RUNE BOULDERS",
                "^2ALWAYS ON^0 - WALK");
        else if (dialog_topic == 1)
            dialog_lines("A NEW WAY THROUGH", "CROSS ^2RIVERS/LAKES",
                "^2ALWAYS ON^0 - WALK");
        else if (dialog_topic == 2)
            dialog_lines("A NEW WAY THROUGH", "CROSS ^2HOLES/GAPS",
                "^2ALWAYS ON^0 - WALK");
        else
            dialog_lines("A NEW WAY THROUGH", "^2WAKING / HOLLOW",
                "RIFTWILD: ^3SEL+B");
        return;
    }
    if (dialog_is_reward && dialog_kind == PICKUP_COMPANION) {
        if (dialog_topic == COMPANION_HEARTH)
            dialog_lines("YOUR HEART SUMMONED", "I MEND ^2TWO HALF HP",
                "^3SELECT^0 MAP THEN ^3A");
        else if (dialog_topic == COMPANION_AETHER)
            dialog_lines("YOUR SPARK SUMMONED", "I RESTORE ^2TWO MAGIC",
                "^3SELECT^0 MAP THEN ^3A");
        else
            dialog_lines("THE ROAD CALLED ME", "I REVEAL ^2NEAR PATHS",
                "^3SELECT^0 MAP THEN ^3A");
        return;
    }
    if (dialog_is_reward && dialog_kind == PICKUP_HOLLOW_RELIC) {
        if (dialog_topic == ITEM_ID_BLAST_SEED)
            dialog_lines("HOLLOW RELIC FOUND", "IMPACTS NOW ^2EXPLODE",
                "^4ONLY IN HOLLOW");
        else if (dialog_topic == ITEM_ID_RIFT_LENS)
            dialog_lines("HOLLOW RELIC FOUND", "^3THIRD A:^2 FAT BEAM",
                "^4ONLY IN HOLLOW");
        else
            dialog_lines("HOLLOW RELIC FOUND", "^2REFLECTS^0 ALL SHOTS",
                "^4ONE USE^0 IN ^3PACK");
        return;
    }
    // #1533: the town residents' lines (and the streets' townsfolk) live
    // in bank 52; only the merchant's live stock is drawn here.
    if (dialog_kind == PICKUP_MERCHANT && dialog_page) shop_write_live_stock();
    else if (dialog_kind == PICKUP_LOREKEEPER && dialog_page && rift_rumor()) ;   // #1926
    else town_dialog_lines(dialog_kind, dialog_topic, dialog_page);
}

// Opening and page turns paint behind the black palette veil with the
// LCD on (#1040; an LCD-off screen is white on CGB). cls, set_tiles and the
// text writer all wait on STAT. A page turn raises the veil here; on open
// dialog_enter already has.
static void dialog_paint(void) {
    lcd_veil_up();
    cls();
    palette_bg_fill_attrs(0);
    if (dialog_is_reward) {
        dialog_line(1, dialog_kind == PICKUP_WAYGEAR ? "^2WAYGEAR ACQUIRED"
            : dialog_kind == PICKUP_COMPANION ? "^2COMPANION JOINED"
            : dialog_kind == PICKUP_RIFT_SIGIL ? "^2KEY CLAIMED"
            : "^2RELIC ACQUIRED");
    }
    gotoxy(1, dialog_is_reward ? 3 : 1); dialog_title();
    VBK_REG = 1;
    {
        u8 col;
        u8 accent = 1;
        for (col = 1; col < 19; ++col)
            set_tiles(col, dialog_is_reward ? 3 : 1, 1, 1,
                (u8 *)0x9800, &accent);
    }
    VBK_REG = 0;
    if (!dialog_is_reward) {
        gotoxy(1, 2); text_write("------------------");
    }
    if (dialog_is_stage == DIALOG_BOSS_CARD) {
        boss_card_draw(dialog_topic, 1);   // body + footer; bank 12 is full
        goto shown;
    }
    if (dialog_is_stage) {
        if (dialog_topic < 3)
            dialog_lines("THE WOUND DEEPENS", "STONE ROOT EMBER",
                "ANSWER THE OATH");
        else if (dialog_topic < 6)
            dialog_lines("THE FAR RIFT CALLS", "ICE MIRE AND SHADOW",
                "OLD ROADS REMEMBER");
        else
            dialog_lines("THE LAST SKY OPENS", "SUN MOON AND VOID",
                "CARRY THE FIVE HOME");
    } else if (dialog_kind == PICKUP_WAYFARER) {
        if (dialog_page) wayfarer_advice();
        else wayfarer_lore();
    } else resident_copy();
    if (dialog_is_reward && dialog_kind == PICKUP_WAYGEAR && dialog_topic < 3) {
        dialog_line(11, "^2WILL LIMIT RAISED");
    }
    gotoxy(1, 13);
    if (dialog_is_stage)
        text_write("A/B SKIP  AUTO 5S");
    else if (dialog_is_reward)
        text_write("THE RIFT REMEMBERS.");
    else if (dialog_kind == PICKUP_MERCHANT && dialog_page)
        text_write("TOUCH ICON TO BUY");
    else text_write(dialog_page ? "THE ROAD REMEMBERS." : "... ... ...");
    dialog_line(16, dialog_is_stage ? "^3A/B/START^0 ENTER"
        : dialog_is_reward ? "^3A/B^0 CONTINUE"
        : dialog_page ? "^3A/B^0 RETURN" : "^3A^0 NEXT   ^3B^0 RETURN");
shown:
    SHOW_BKG;
    lcd_veil_down();
    // The veil restores the room's sprite switch; a page keeps OBJs off
    // except the merchant's icon strip.
    if (dialog_kind == PICKUP_MERCHANT && dialog_page) SHOW_SPRITES;
    else OBJ_HIDE();
}

void dialog_prepare(u8 kind, u8 topic) BANKED {
    dialog_kind = kind;
    dialog_topic = topic < WAYFARER_TOPICS ? topic : 12;
    dialog_page = 0;
    dialog_is_reward = 0;
    dialog_is_stage = 0;
}

void dialog_prepare_reward(u8 kind, u8 topic) BANKED {
    dialog_kind = kind;
    dialog_topic = kind == PICKUP_FARFOLD_RELIC
        ? (topic < N_ITEMS || STAGE_PERK_IS_TOPIC(topic) ? topic : 12)
        : (topic < 13 ? topic : 12);
    dialog_page = 0;
    dialog_is_reward = 1;
    dialog_is_stage = 0;
}

// Lore A3: lore_text.c's boss_door() arms the Colossus card through here.
void dialog_arm_boss(u8 stage) BANKED {
    dialog_prepare_stage(stage);
    dialog_is_stage = DIALOG_BOSS_CARD;
    dialog_stage_ticks = DIALOG_BOSS_TICKS;
}

void dialog_prepare_stage(u8 stage) BANKED {
    dialog_kind = PICKUP_RIFT_SIGIL;
    dialog_topic = stage < N_STAGES ? stage : (u8)(stage % N_STAGES);
    dialog_page = 0;
    dialog_is_reward = 0;
    dialog_is_stage = 1;
    dialog_stage_ticks = 300;
}

void dialog_enter(void) {
    u8 i;
    lcd_veil_up();          // hides OBJs; palette loads go to the shadow
    VBK_REG = 0;
    HIDE_WIN;
    // The room renderer may have occupied every hardware sprite. Dialogue
    // pages own a clean four-icon strip; parking the rest prevents enemies,
    // sale tags, or residents from leaking through when that strip is shown.
    for (i = 0; i < 40; ++i) move_sprite(i, 0, 0);
    palette_bg_load(0, dialog_palette);
    palette_bg_load(7, dialog_palette);
    for (i = 0; i < 4; ++i) palette_bg_load((u8)(i + 1), dialog_accents[i]);
    lcd_veil_font_min();    // font_init + font_load(font_min), LCD kept on
    dialog_paint();
}

void dialog_exit(void) {
    u8 i;
    for (i = 0; i < 4; ++i) move_sprite(i, 0, 0);
    OBJ_HIDE();
}

screen_id_t dialog_tick(u8 keys, u8 pressed) {
    keys;
    if (dialog_is_stage) {
        if (dialog_stage_ticks) dialog_stage_ticks--;
        // A mashed attack must not skip a Colossus card unread.
        if (dialog_is_stage == DIALOG_BOSS_CARD && dialog_stage_ticks
                > DIALOG_BOSS_TICKS - DIALOG_BOSS_GUARD)
            pressed = 0;
        if (!dialog_stage_ticks || (pressed & (J_A | J_B | J_START))) {
            room_request_resume();
            return SCREEN_ROOM;
        }
        return SCREEN_SELF;
    }
    if (dialog_is_reward && (pressed & (J_A | J_B | J_START))) {
        room_request_resume();
        return SCREEN_ROOM;
    }
    if ((pressed & J_A) && !dialog_page) {
        dialog_page = 1;
        sfx_play(SFX_TICK);
        dialog_paint();
        return SCREEN_SELF;
    }
    if (pressed & (J_A | J_B | J_START)) {
        sfx_play_cue(SFX_CUE_CONFIRM);
        room_request_resume();
        return SCREEN_ROOM;
    }
    return SCREEN_SELF;
}

void dialog_draw(void) {}
