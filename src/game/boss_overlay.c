#pragma bank 52   // pinned (banks 1-31 are full); one byte of code, beside the Kiln
// Per-fight boss state overlay (#1499 part 3): boss_overlay.h has the layout
// and the rules. The block itself, and each owner's names as aliases into it.
#include <gb/gb.h>
#include "core/types.h"
#include "game/boss_overlay.h"
#include "game/entity.h"
#include "game/prism_toggle.h"
#include "game/sun_lattice.h"

u8 boss_overlay[BOV_SIZE];

// The lodgers fit the ranges the header gives them.
typedef char bov_prism_fits[PRISM_H * PRISM_W == BOV_LATTICE_H - BOV_PRISM_CLASS ? 1 : -1];
typedef char bov_lattice_fits[SL_BITS == BOV_LATTICE_V - BOV_LATTICE_H
                              && SL_BITS == BOV_BROOD_HP - BOV_LATTICE_V ? 1 : -1];
typedef char bov_brood_fits[MAX_ENTITIES == BOV_BROOD_HURT - BOV_BROOD_HP ? 1 : -1];

// Never called: it only carries the assembler aliases (SDCC has no
// file-scope asm). Each `name == _boss_overlay + offset` gives the name its
// address in the block and keeps it in the symbol map, so the fight code's
// externs and the PyBoy tests' symbol lookups are unchanged.
void boss_overlay_aliases(void) __naked {
__asm
    .globl _serpent_body_cells, _serpent_body_next, _serpent_body_changed
    .globl _serpent_body_live, _serpent_body_touch, _serpent_body_rose
    .globl _serpent_body_pollen, _serpent_tail_x, _serpent_tail_y
    .globl _mire_cell_tx, _mire_cell_ty, _mire_cell_kind, _mire_cell_step
    .globl _cinder_fire_tx, _cinder_fire_ty, _cinder_fire_size
    .globl _cinder_fire_delay, _cinder_fire_ttl, _cinder_fire_painted
    .globl _hk_bright
    .globl _bf_tx, _bf_ty, _bf_w, _bf_h, _bf_kind, _bf_warn, _bf_live, _bf_painted
    .globl _sun_state
    .globl _hy_fury_t, _hy_att, _hy_t, _hy_wants, _hy_reel, _hy_fury
    .globl _hy_answer, _hy_guard, _hy_took, _hy_streak, _hy_hp, _hy_hero
    .globl _hy_orb_i, _hy_orb_x, _hy_orb_y, _hy_orb_a, _hy_orb_t, _hy_ring_t
    .globl _hy_left, _hy_more, _hy_ang, _hy_again, _hy_wave, _hy_wave_a, _hy_next, _hy_rest
    .globl _web_x, _web_yk, _br_pal, _br_stay, _bog_web_px, _bog_web_py
    .globl _bog_flood_left, _bog_floor_run, _bog_roots_due, _bog_crack_pal
    .globl _bog_pulse, _bog_bl_t, _bog_sp_x, _bog_sp_y, _bog_sp_t, _bog_hurts
    .globl _prism_class, _sl_beam_h, _sl_beam_v
    .globl _brood_hp_seen, _brood_hurt_left
    .globl _duel_bub_x, _duel_bub_y, _duel_bub_t, _duel_bub_dx, _duel_bub_dy
_serpent_body_cells   == _boss_overlay + BOV_SERPENT_CELLS
_serpent_body_next    == _boss_overlay + BOV_SERPENT_NEXT
_serpent_body_changed == _boss_overlay + BOV_SERPENT_CHANGED
_serpent_body_live    == _boss_overlay + BOV_SERPENT_LIVE
_serpent_body_touch   == _boss_overlay + BOV_SERPENT_TOUCH
_serpent_body_rose    == _boss_overlay + BOV_SERPENT_ROSE
_serpent_body_pollen  == _boss_overlay + BOV_SERPENT_POLLEN
_serpent_tail_x       == _boss_overlay + BOV_SERPENT_TAIL_X
_serpent_tail_y       == _boss_overlay + BOV_SERPENT_TAIL_Y
_mire_cell_tx         == _boss_overlay + BOV_MIRE_TX
_mire_cell_ty         == _boss_overlay + BOV_MIRE_TY
_mire_cell_kind       == _boss_overlay + BOV_MIRE_KIND
_mire_cell_step       == _boss_overlay + BOV_MIRE_STEP
_cinder_fire_tx       == _boss_overlay + BOV_CINDER_TX
_cinder_fire_ty       == _boss_overlay + BOV_CINDER_TY
_cinder_fire_size     == _boss_overlay + BOV_CINDER_SIZE
_cinder_fire_delay    == _boss_overlay + BOV_CINDER_DELAY
_cinder_fire_ttl      == _boss_overlay + BOV_CINDER_TTL
_cinder_fire_painted  == _boss_overlay + BOV_CINDER_PAINTED
_hk_bright            == _boss_overlay + BOV_HARK_BRIGHT
_bf_tx                == _boss_overlay + BOV_FLOOR_TX
_bf_ty                == _boss_overlay + BOV_FLOOR_TY
_bf_w                 == _boss_overlay + BOV_FLOOR_W
_bf_h                 == _boss_overlay + BOV_FLOOR_H
_bf_kind              == _boss_overlay + BOV_FLOOR_KIND
_bf_warn              == _boss_overlay + BOV_FLOOR_WARN
_bf_live              == _boss_overlay + BOV_FLOOR_LIVE
_bf_painted           == _boss_overlay + BOV_FLOOR_PAINTED
_sun_state            == _boss_overlay + BOV_SUN
_web_x                 == _boss_overlay + BOV_ROOTS_X
_web_yk                == _boss_overlay + BOV_ROOTS_YK
_br_pal                == _boss_overlay + BOV_ROOTS_PAL
_br_stay               == _boss_overlay + BOV_ROOTS_STAY
_bog_web_px            == _boss_overlay + BOV_ROOTS_PX
_bog_web_py            == _boss_overlay + BOV_ROOTS_PY
_bog_flood_left        == _boss_overlay + BOV_ROOTS_FLOOD
_bog_floor_run         == _boss_overlay + BOV_ROOTS_RUN
_bog_roots_due         == _boss_overlay + BOV_ROOTS_DUE
_bog_crack_pal         == _boss_overlay + BOV_ROOTS_CRACK
_bog_pulse             == _boss_overlay + BOV_ROOTS_PULSE
_bog_bl_t              == _boss_overlay + BOV_ROOTS_BLT
_bog_sp_x              == _boss_overlay + BOV_ROOTS_SPX
_bog_sp_y              == _boss_overlay + BOV_ROOTS_SPY
_bog_sp_t              == _boss_overlay + BOV_ROOTS_SPT
_bog_hurts             == _boss_overlay + BOV_ROOTS_HURTS
_hy_fury_t             == _boss_overlay + BOV_HY_FURY_T
_hy_att                == _boss_overlay + BOV_HY_ATT
_hy_t                  == _boss_overlay + BOV_HY_T
_hy_wants              == _boss_overlay + BOV_HY_WANTS
_hy_reel               == _boss_overlay + BOV_HY_REEL
_hy_fury               == _boss_overlay + BOV_HY_FURY
_hy_answer             == _boss_overlay + BOV_HY_ANSWER
_hy_guard              == _boss_overlay + BOV_HY_GUARD
_hy_took               == _boss_overlay + BOV_HY_TOOK
_hy_streak             == _boss_overlay + BOV_HY_STREAK
_hy_hp                 == _boss_overlay + BOV_HY_HP
_hy_hero               == _boss_overlay + BOV_HY_HERO
_hy_orb_i              == _boss_overlay + BOV_HY_ORB_I
_hy_orb_x              == _boss_overlay + BOV_HY_ORB_X
_hy_orb_y              == _boss_overlay + BOV_HY_ORB_Y
_hy_orb_a              == _boss_overlay + BOV_HY_ORB_A
_hy_orb_t              == _boss_overlay + BOV_HY_ORB_T
_hy_ring_t             == _boss_overlay + BOV_HY_RING_T
_hy_left               == _boss_overlay + BOV_HY_LEFT
_hy_more               == _boss_overlay + BOV_HY_MORE
_hy_ang                == _boss_overlay + BOV_HY_ANG
_hy_again              == _boss_overlay + BOV_HY_AGAIN
_hy_wave               == _boss_overlay + BOV_HY_WAVE
_hy_wave_a             == _boss_overlay + BOV_HY_WAVE_A
_hy_next               == _boss_overlay + BOV_HY_NEXT
_hy_rest               == _boss_overlay + BOV_HY_REST
_prism_class          == _boss_overlay + BOV_PRISM_CLASS
_sl_beam_h            == _boss_overlay + BOV_LATTICE_H
_sl_beam_v            == _boss_overlay + BOV_LATTICE_V
_brood_hp_seen        == _boss_overlay + BOV_BROOD_HP
_brood_hurt_left      == _boss_overlay + BOV_BROOD_HURT
_duel_bub_x           == _boss_overlay + BOV_DUEL_BUB_X
_duel_bub_y           == _boss_overlay + BOV_DUEL_BUB_Y
_duel_bub_t           == _boss_overlay + BOV_DUEL_BUB_T
_duel_bub_dx          == _boss_overlay + BOV_DUEL_BUB_DX
_duel_bub_dy          == _boss_overlay + BOV_DUEL_BUB_DY
    ret
__endasm;
}
