//! Five playable champion vessels and their starting kits.

use quintra_content::{BaseStats, Class, FormTheme, Registry};

use crate::ids::*;

pub const WOLFKIN: Class = Class {
    id:            CLASS_WOLFKIN,
    name:          "Wolfkin",
    form_theme:    FormTheme::Wolfkin,
    palette:       OBJ_PAL_WOLFKIN,
    starter_weapon: ITEM_CLAW_COMBO,
    signature_active: ITEM_HOWL,
    passive_perk:  PERK_MOVE_SPEED_PLUS_20,
    // The Longblade owns reach and two-body lane control, not a hidden ranged-
    // damage premium. The old four-ATK opener combined with its fire affinity
    // for nine damage and literally one-tapped several 8-HP early creatures.
    // Two ATK keeps the dedicated melee vessel durable and spatially strong
    // while asking for two or three committed contacts on an opening body.
    base_stats: BaseStats {
        hp_max: 8,   // 4 hearts (#207: grow toward the cap through the run)
        mp_max: 4,
        atk:    2,
        def:    1,
        spd:    5,
    },
};

pub const SAURAN: Class = Class {
    id:            CLASS_SAURAN,
    name:          "Sauran",
    form_theme:    FormTheme::Sauran,
    palette:       OBJ_PAL_SAURAN,
    starter_weapon: ITEM_TAIL_SPIKE,
    signature_active: ITEM_STONESKIN,
    passive_perk:  PERK_HP_PLUS_2_SLOW_REGEN,
    // Scaled Hide is pre-baked into the starting stats (#207: five hearts,
    // one more than the other vessels, so the tank still starts sturdiest).
    // A measured five-speed let the tank reset from a boss-body approach; four
    // speed left its long Tail Spike recovery unable to reclaim a safe lane
    // before the next contact cycle. Stoneskin and positioning remain the
    // answer to projectile patterns, not a global enemy-stat concession.
    base_stats: BaseStats { hp_max: 10, mp_max: 3, atk: 2, def: 2, spd: 4 },
};

pub const CORVIN: Class = Class {
    id:            CLASS_CORVIN,
    name:          "Corvin",
    form_theme:    FormTheme::Corvin,
    palette:       OBJ_PAL_CORVIN,
    starter_weapon: ITEM_FEATHER_SHURI,
    signature_active: ITEM_MURDER,
    // The HP reveal this perk was named for ended with #569 (regular
    // monsters never show a bar). Corvin's live trait is crossing holes
    // (stage_event_hazards.c); the card and manual say so (#676).
    passive_perk:  PERK_SEE_HP_REVEAL,
    // #214: Corvin is the glass cannon. Three hearts (Vespine's floor) pay
    // for the hardest-hitting long-range A shot (Featherbarb 3 + ATK 2).
    base_stats: BaseStats { hp_max: 6, mp_max: 8, atk: 2, def: 1, spd: 4 },
};

pub const PICSEAN: Class = Class {
    id:            CLASS_PICSEAN,
    name:          "Picsean",
    form_theme:    FormTheme::Picsean,
    palette:       OBJ_PAL_PICSEAN,
    starter_weapon: ITEM_BUBBLE_BOLT,
    signature_active: ITEM_TIDAL_WAVE,
    passive_perk:  PERK_MP_REGEN_SWIM,
    // Slow piercing shots require prolonged spacing and carry the roster's
    // lowest ATK. Seven hearts offset its long projectile commitment while
    // low ATK/DEF preserve the fragile control-mage identity.
    base_stats: BaseStats { hp_max: 8, mp_max: 10, atk: 1, def: 1, spd: 4 },
};

pub const VESPINE: Class = Class {
    id:            CLASS_VESPINE,
    name:          "Vespine",
    form_theme:    FormTheme::Vespine,
    palette:       OBJ_PAL_VESPINE,
    starter_weapon: ITEM_STINGER,
    signature_active: ITEM_SWARM,
    passive_perk:  PERK_POISON_SYNERGY,
    // The close-range Stinger exposes Vespine to contact damage despite her
    // speed. Her hearts stay at or below both durable melee vessels while
    // giving Swarm's committed finish window one real exchange instead of
    // asking the player to end an opening boss at one hit.
    // #214: SPD 7 (1.4 px/f) makes the ninja alone the fastest champion;
    // Wolfkin's 5 + FAST MOVEMENT = 6 (1.2) had tied her. Slowing Wolfkin
    // instead cost his Colossus clears (stage 1-3 24/27 -> 17/27, 7-9
    // 14/27 -> 7/27, average pilot). Revert: spd 6.
    // #710: four hearts (hp 8, was 6). With the half body share (#819) and
    // 75% shots (#838) she still died in 56% of stage-3 Normal rooms against
    // 21-35% for the rest (average pilot). Revert: hp_max 6.
    base_stats: BaseStats { hp_max: 8, mp_max: 5, atk: 4, def: 1, spd: 7 },
};

pub fn register(r: &mut Registry) {
    r.add_class(WOLFKIN.clone());
    r.add_class(SAURAN.clone());
    r.add_class(CORVIN.clone());
    r.add_class(PICSEAN.clone());
    r.add_class(VESPINE.clone());
}
