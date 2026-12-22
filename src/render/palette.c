#include <gb/gb.h>
#include <gb/cgb.h>

#include "render/palette.h"

const u16 boss_arena_floor_palette[4] = {
    BGR555(1,1,3), BGR555(3,4,7), BGR555(6,7,10), BGR555(12,13,16)
};

// 4 colours x 2 bytes, low first, on an auto-incrementing index.
static void load_to_pal(u8 slot, const u16 *colors) {
    const u8 *src = (const u8 *)colors;
    u8 n = 8;
    rBCPS = 0x80 | (u8)(slot << 3);
    do { rBCPD = *src++; } while (--n);
}

// The same, each byte written once STAT leaves mode 2/3: a CGB drops a byte
// written while the LCD draws a line, and nothing rewrites these slots
// (#1713). One wait per slot was not enough, as eight bytes can outrun an
// HBlank. Interrupts are held from the check to the write, and are on
// afterwards. The LCDC check keeps an LCD-off load from waiting on STAT.
static void load_to_pal_safe(u8 obj, u8 slot, const u16 *colors) {
    const u8 *src = (const u8 *)colors;
    u8 n = 8;
    slot = (u8)(0x80 | (slot << 3));
    if (obj) rOCPS = slot; else rBCPS = slot;
    do {
        u8 b = *src++;
        __critical {
            while ((LCDC_REG & LCDCF_ON) && (STAT_REG & STATF_BUSY))
                ;
            if (obj) rOCPD = b; else rBCPD = b;
        }
    } while (--n);
}

// Every BG palette write is mirrored here. A write made while the LCD is on
// can land in STAT mode 3, where the CGB (and the MiSTer Gameboy core)
// ignores BCPD; the room then keeps a half-written mix of old and new
// colours (a dimmed green pops "brown") until a menu reloads it. Mid-room
// writes therefore also arm a short VBlank re-commit of that slot, so the
// palette heals within a frame. LCD-off writes are reliable and disarm it.
u16 palette_bg_shadow[8][4];
volatile u8 palette_bg_dirty;
volatile u8 palette_bg_pending_commit;
// lcd_veil.c (#1029): nonzero while the BG palettes are held black over an
// LCD-on rebuild. BG loads then only update the shadow, and lcd_veil_down
// commits it; palette_obj_veil_dirty marks OBJ slots to write again.
u8 palette_veil;
u8 palette_bg_defer;
u8 palette_obj_veil_dirty;
u8 palette_bg_lock;

static void palette_copy8(u8 *dst, const u16 *colors) {
    const u8 *src = (const u8 *)colors;
    u8 n = 8;
    do { *dst++ = *src++; } while (--n);
}

void palette_bg_load(u8 slot, const u16 *colors) {
    u8 bit = (u8)(1u << slot);
    // #1300 step 4: a slot the Hexa sanctum owns ignores everyone else.
    if (palette_bg_lock & bit) return;
    // The shadow holds every slot's last requested colours, so the veil can
    // restore all eight. Only room slots 0..4 are healed: HUD lanes 5..7
    // are rewritten by their owners on every change and must not steal the
    // top of VBlank from tile streaming. LCD-off loads (menus) are reliable
    // and disarm the heal.
    palette_copy8((u8 *)palette_bg_shadow[slot], colors);
    if (palette_veil) return;
    // palette_bg_defer: leave a lit room slot to the heal alone (#1188).
    if (!(palette_bg_defer && slot < PALETTE_BG_HEAL_SLOTS
          && (LCDC_REG & LCDCF_ON))) {
        if (slot >= PALETTE_BG_HEAL_SLOTS) {
            load_to_pal_safe(0, slot, colors);
            return;
        }
        load_to_pal(slot, colors);
    }
    if (LCDC_REG & LCDCF_ON) {
        palette_bg_dirty |= bit;
        palette_bg_pending_commit = PALETTE_BG_COMMIT_PASSES;
    } else {
        palette_bg_dirty &= (u8)~bit;
    }
}

// WRAM copy of every OBJ slot's last colours. Code that needs the hero's
// back (the stage vignette fades the champion from them) reads
// palette_obj1_shadow, never OCPD: WasmBoy, the itch web player, does not
// return palette RAM on OCPD reads, so a read-back gave four identical
// colours, a flat silhouette (#424).
u16 palette_obj_shadow[8][4];

void palette_obj_load(u8 slot, const u16 *colors) {
    palette_copy8((u8 *)palette_obj_shadow[slot], colors);
    // Sprites are off under the veil, so the write goes through as usual;
    // lcd_veil_down writes the slot again in case this one raced HBlank.
    if (palette_veil) palette_obj_veil_dirty |= (u8)(1u << slot);
    load_to_pal_safe(1, slot, colors);
}
