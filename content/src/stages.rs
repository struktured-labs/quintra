//! The nine stage themes — palettes + names, ported verbatim from the
//! hand-authored C tables that used to live in room.c / inventory.c.
//! Order matters: stage id == position == run progression.

use quintra_content::{Registry, Rgb5, StageTheme};

const fn c(r: u8, g: u8, b: u8) -> Rgb5 { Rgb5(r, g, b) }

// Boss palettes are [transparent, rim, body shade, glow]. Every Colossus is
// fought on the shared slate arena floor (boss_arena_floor_palette in
// src/render/palette.c), so the body shade must stand clear of it: a
// near-black shade there reads as a hole in the sprite. The
// `colossus_body_shade_stands_off_the_arena_floor` test pins that.
pub const STAGES: [StageTheme; 9] = [
    // 0 — Crystal Caverns (cool blue)
    StageTheme {
        id: 0, name: "CRYSTAL CAVERNS",
        floor:   [c( 4, 3, 6), c(11,10,15), c(17,16,22), c(23,22,28)],
        wall:    [c( 1, 1, 3), c( 5, 5,11), c( 9,10,17), c(16,18,26)],
        crystal: [c( 2, 0, 5), c(16, 5,22), c(10,22,29), c(31,30,31)],
        door:    [c( 1, 1, 2), c(10, 7, 2), c(18,13, 3), c(28,21, 6)],
        // Cyan core and warm-white edge sit deliberately outside the muted
        // violet arena ramp. The vulnerable OBJ must read instantly against
        // both the floor and the screen-scale crystal projection.
        boss:    [c(0,0,0), c( 3,10,18), c( 4,25,31), c(31,31,20)],
        // The first Colossus is a pattern lesson, not a five-second burst
        // check. With the Sentinel's 50 base this lands at 220 HP: enough
        // time to see both signature crises, its ring, and body spacing.
        boss_hp_bonus: 170, boss_hp_cap: 220, endless_boss_hp_cap: 255,
        boss_dmg_bonus: 1, mb_variant: 0, room_archetype: 0,
        fold_depth: [1, 1],
        // Stage 1 now asks for movement immediately: Hornets close distance,
        // while a rare Facet Ram creates a directional armor problem and a
        // dangerous rear lane. Passive crawler/flutter weight pays for both,
        // leaving the table and procgen density at exactly 100. Keep this
        // opening pool identical to main: extra DIV from the specialist
        // atlas already shifts boot phase, and a Zag Dart roll here desyncs
        // the fixed-roster performance fixture by several loop frames.
        enemy_pool: &[(0, 18), (30, 6), (12, 22), (9, 18), (13, 14), (33, 12), (2, 10)],
    },
    // 1 — Verdant Hollow (mossy green)
    StageTheme {
        id: 1, name: "VERDANT HOLLOW",
        floor:   [c( 3, 6, 3), c( 8,14, 7), c(13,20,11), c(20,26,16)],
        wall:    [c( 1, 3, 1), c( 4, 9, 3), c( 7,14, 6), c(13,22,11)],
        crystal: [c( 1, 4, 0), c( 8,24, 4), c(18,31,10), c(30,31,22)],
        door:    [c( 2, 2, 1), c(11, 8, 2), c(20,14, 3), c(30,24, 8)],
        boss:    [c(0,0,0), c(10, 3,15), c(27, 8,24), c(31,31,14)],
        // The Serpent reaches 240 HP and a second crisis phase. Its purple,
        // magenta, and yellow body ramp keeps the extra pressure readable
        // against Verdant Hollow's green arena architecture.
        boss_hp_bonus: 190, boss_hp_cap: 240, endless_boss_hp_cap: 255,
        boss_dmg_bonus: 2, mb_variant: 1, room_archetype: 1,
        fold_depth: [1, 1],
        // Vine Coils replace part of the Flutterbat band with a slow,
        // readable opposite-pair lane prompt. The table remains exactly 100:
        // this makes Verdant Hollow more distinct without adding bodies,
        // inflating enemy HP, or perturbing the procgen RNG draw count.
        enemy_pool: &[(12, 11), (2, 15), (4, 17), (9, 15), (13, 20), (29, 8), (36, 8), (39, 6)],
    },
    // 2 — Ember Depths (molten red/orange)
    StageTheme {
        id: 2, name: "EMBER DEPTHS",
        floor:   [c( 7, 2, 2), c(16, 7, 5), c(23,12, 7), c(30,20,12)],
        wall:    [c( 3, 0, 0), c(11, 3, 2), c(17, 6, 3), c(26,12, 6)],
        crystal: [c( 5, 1, 0), c(28,10, 2), c(31,22, 4), c(31,31,20)],
        door:    [c( 2, 1, 0), c(12, 8, 2), c(22,15, 3), c(31,26, 8)],
        boss:    [c(0,0,0), c(22, 9, 4), c(11, 3, 2), c(31,27,10)],
        // Five Kilnback furnace segments occupy the top quarter of this
        // four-act fight; the rest belongs to the Kiln King (#1480), hurt
        // only through its open firebox door. Damage is accepted only
        // through clearly opened vents and doors, so 240 buys authored
        // cycles rather than a featureless sponge. Endless Ember keeps the
        // same readable contract.
        boss_hp_bonus: 190, boss_hp_cap: 240, endless_boss_hp_cap: 240,
        boss_dmg_bonus: 2, mb_variant: 2, room_archetype: 2,
        fold_depth: [2, 1],
        // Cinder Kites add a mobile, low-damage fan to the heavy Maw's
        // stationary three-way pressure.  Fold Stars and Rift Oozes give the
        // third dungeon visible timing and movement lessons: the former
        // blooms into invulnerable echoes then contracts, the latter splits,
        // scatters, and reforms.  They replace the old Skeleton slice rather
        // than adding bodies, HP, or a new procgen draw.
        // Lane 13: Cinder Hopper (45) takes four points each from the last two
        // bands, so every earlier CDF band keeps its rolls.
        enemy_pool: &[(11, 8), (6, 18), (4, 16), (14, 16), (25, 12), (15, 12), (40, 6), (39, 4), (41, 4), (45, 4)],
    },
    // 3 — Frost Vault (icy cyan/white)
    StageTheme {
        id: 3, name: "FROST VAULT",
        floor:   [c( 6, 9,12), c(14,19,23), c(20,26,29), c(27,31,31)],
        wall:    [c( 3, 5, 8), c( 8,13,18), c(13,20,25), c(20,27,31)],
        crystal: [c( 4, 8,12), c(12,26,31), c(22,31,31), c(31,31,31)],
        door:    [c( 2, 3, 4), c(10, 9, 4), c(20,16, 6), c(30,26,12)],
        boss:    [c(0,0,0), c(12,18,24), c( 5,12,22), c(31,31,31)],
        // Frost is a first-campaign movement lesson, but its former 130-HP
        // cap let the strongest base kit erase the new screen-scale Spider
        // in a 7.3-second uninterrupted lane. 150 preserves the blink/web
        // danger while guaranteeing enough time to read more than one cycle.
        // Its returning endless silhouette resumes the one-byte ceiling.
        boss_hp_bonus: 205, boss_hp_cap: 150, endless_boss_hp_cap: 255,
        boss_dmg_bonus: 2, mb_variant: 3, room_archetype: 3,
        fold_depth: [2, 1],
        // Frost is led by moving pressure; its 10% rotating Sentry is a
        // readable lane hazard, while Frost Lancers take the upper 8% of the
        // old Wisp band. The total stays 100: a new lane decision, not more
        // bodies or a changed procgen draw count.
        // Lane 13: Rim Glaive (46) takes half of the final Hex Walker band.
        enemy_pool: &[(5, 15), (28, 8), (3, 12), (6, 14), (10, 10), (16, 19), (32, 6), (35, 8), (36, 4), (46, 4)],
    },
    // 4 — Toxic Mire (sickly yellow-green)
    StageTheme {
        id: 4, name: "TOXIC MIRE",
        floor:   [c( 5, 6, 1), c(12,14, 3), c(18,20, 6), c(24,26,10)],
        wall:    [c( 2, 3, 0), c( 7, 8, 1), c(11,13, 3), c(17,19, 6)],
        crystal: [c( 3, 5, 0), c(16,26, 2), c(26,31, 6), c(31,31,18)],
        door:    [c( 2, 2, 0), c(11, 9, 2), c(20,16, 4), c(29,25, 9)],
        boss:    [c(0,0,0), c(16,20, 4), c( 6,11, 2), c(31,31,14)],
        boss_hp_bonus: 220, boss_hp_cap: 255, endless_boss_hp_cap: 255,
        boss_dmg_bonus: 3, mb_variant: 4, room_archetype: 4,
        fold_depth: [2, 1],
        // Bog Toad replaces a slice of the old passive pool: a telegraphed
        // pounce changes positional decisions without increasing density.
        // Preserve the original table's first 92 roll values exactly; only
        // the upper eight points of the former Spore band become Bog Toad.
        // That gives procgen a new encounter without perturbing established
        // deterministic controller routes or increasing room population.
        enemy_pool: &[(12, 15), (5, 15), (6, 14), (15, 17), (17, 11), (26, 8), (32, 6), (38, 8), (41, 6)],
    },
    // 5 — Shadow Keep (cold grey/violet)
    StageTheme {
        id: 5, name: "SHADOW KEEP",
        floor:   [c( 4, 4, 6), c(10,10,13), c(15,15,19), c(21,21,26)],
        wall:    [c( 2, 2, 3), c( 6, 6, 9), c(10,10,14), c(16,16,22)],
        crystal: [c( 3, 1, 5), c(14, 8,22), c(22,16,30), c(30,28,31)],
        door:    [c( 2, 2, 3), c(10, 8, 6), c(19,15, 8), c(28,24,14)],
        boss:    [c(0,0,0), c(13,11,20), c( 9, 4,15), c(28,22,31)],
        boss_hp_bonus: 230, boss_hp_cap: 255, endless_boss_hp_cap: 255,
        boss_dmg_bonus: 3, mb_variant: 2, room_archetype: 5,
        fold_depth: [3, 1],
        // Gloam Bramble replaces a small Prism Skitter slice with a slower
        // opposite-lane orbit. Shadow Keep stays a deliberate positioning
        // test without increasing generated body count. Keep Rift Cantor
        // (id 32) at weight 6 to satisfy the late-stage bounded-slice
        // contract. Specialist weight comes from ids 7 and 11, not from
        // Cantor or from Bramble's 5-point band; test_bramble_sprite uses a
        // Mixed-room seed that still rolls id 27 under this CDF.
        // Bubble (id 44) replaces the final Fuse Hurler slot so the pool
        // stays at 10 entries. Bramble's Mixed-room CDF (70-74) is unchanged.
        // Lane 13: Hollow Censer (47) is carved from the last three bands; the
        // Bramble band (70-74) and everything before it are unchanged.
        enemy_pool: &[(7, 15), (5, 18), (11, 12), (19, 15), (22, 10), (27, 5), (32, 6), (35, 6), (37, 5), (44, 3), (47, 5)],
    },
    // 6 — Golden Temple (warm gold/sand)
    StageTheme {
        id: 6, name: "GOLDEN TEMPLE",
        floor:   [c( 8, 6, 2), c(18,14, 6), c(25,20, 9), c(31,27,15)],
        wall:    [c( 4, 3, 1), c(12, 9, 3), c(18,14, 5), c(26,21, 9)],
        crystal: [c( 6, 4, 0), c(28,22, 4), c(31,29, 8), c(31,31,22)],
        door:    [c( 3, 2, 0), c(14,11, 2), c(24,19, 4), c(31,28,10)],
        boss:    [c(0,0,0), c(22,17, 5), c(12, 7, 2), c(31,30,18)],
        boss_hp_bonus: 240, boss_hp_cap: 230, endless_boss_hp_cap: 230,
        boss_dmg_bonus: 4, mb_variant: 3, room_archetype: 6,
        fold_depth: [3, 1],
        // The Sunwheel makes the Temple a positioning test: it maintains a
        // compact orbit and marks a changing opposite lane, while the rest
        // of the pool preserves room for melee and counter-play lessons.
        // Lane 13: Glass Knight (49) takes the last (Mirror Moth) band in
        // place, so the pool keeps ten entries and the roster walk is
        // unchanged (an 11th entry reshuffles seed rosters; see #542).
        enemy_pool: &[(4, 10), (7, 13), (18, 10), (20, 15), (21, 15), (24, 10), (32, 6), (36, 8), (42, 8), (49, 5)],
    },
    // 7 — Bloodmoon (crimson/black)
    StageTheme {
        id: 7, name: "BLOODMOON",
        floor:   [c( 6, 1, 2), c(13, 3, 5), c(19, 5, 8), c(26,10,12)],
        wall:    [c( 3, 0, 1), c( 8, 1, 2), c(13, 2, 4), c(20, 6, 8)],
        crystal: [c( 5, 0, 1), c(24, 2, 6), c(31, 6,10), c(31,22,20)],
        door:    [c( 3, 1, 1), c(13, 6, 3), c(23,12, 5), c(31,22,10)],
        boss:    [c(0,0,0), c(20, 4, 6), c(12, 2, 5), c(31,20,16)],
        // Hydra's five mixed-speed streams should create the late-game
        // spectacle, not compensate for a five-second health window. A
        // 150-HP cap gives the strongest base kit an 8.3-second ideal lane;
        // real weaving and the three-head animation extend it naturally.
        boss_hp_bonus: 248, boss_hp_cap: 150, endless_boss_hp_cap: 150,
        boss_dmg_bonus: 4, mb_variant: 0, room_archetype: 7,
        fold_depth: [3, 1],
        // Lane 13: the odd band (carved from the Hand and Brute bands) went
        // to the Cinder Hopper first; the Grave Mole (48) now holds it.
        enemy_pool: &[(7, 16), (11, 17), (8, 15), (20, 11), (21, 11), (23, 7), (32, 6), (35, 7), (37, 3), (38, 3), (48, 4)],
    },
    // 8 — Void Sanctum (deep purple/toxic green, final)
    StageTheme {
        id: 8, name: "VOID SANCTUM",
        floor:   [c( 4, 2, 7), c(10, 6,14), c(15,11,20), c(20,16,26)],
        wall:    [c( 2, 0, 4), c( 7, 2,10), c(11, 5,15), c(18,10,24)],
        crystal: [c( 0, 4, 2), c( 6,22, 8), c(14,31,12), c(28,31,24)],
        door:    [c( 2, 0, 3), c( 8, 4,10), c(16,10,20), c(26,18,30)],
        boss:    [c(0,0,0), c(13, 6,20), c( 7, 2,13), c(20,31,18)],
        boss_hp_bonus: 255, boss_hp_cap: 220, endless_boss_hp_cap: 220,
        boss_dmg_bonus: 5, mb_variant: 4, room_archetype: 8,
        fold_depth: [3, 1],
        // Void Halo replaces Void Sanctum's fast Dusk Midge band with a
        // wider, slower opposite-pair lane puzzle. Midge still owns its
        // Bloodmoon encounter; the final pool remains seven entries and 100
        // weight, so this changes neither body density nor procgen draw count.
        // Bubble (id 44) replaces the final Zag Dart slot so the pool
        // stays at 10 entries. Earlier Void CDF bands are unchanged.
        // Lane 13: the odd band is carved from the last two bands (the
        // Hollow Censer first; the Rune Weaver (50) now holds it).
        enemy_pool: &[(11, 13), (15, 14), (19, 9), (20, 17), (21, 13), (31, 8), (32, 6), (43, 8), (35, 4), (44, 4), (50, 4)],
    },
];

/// Cracked secret wall — warm amber, deliberately constant across stages
/// so the "shoot me" signal always reads the same.
pub const CRACK_PAL: [Rgb5; 4] = [
    c(6, 2, 1), c(22, 11, 3), c(30, 18, 4), c(31, 28, 12),
];

pub fn register(reg: &mut Registry) {
    for s in STAGES {
        reg.add_stage(s);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// CIELAB from a GBC 5-bit colour (sRGB primaries, D65).
    fn lab(c: Rgb5) -> [f64; 3] {
        let lin = |v: u8| {
            let u = v as f64 / 31.0;
            if u > 0.04045 { ((u + 0.055) / 1.055).powf(2.4) } else { u / 12.92 }
        };
        let (r, g, b) = (lin(c.0), lin(c.1), lin(c.2));
        let x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047;
        let y = 0.2126 * r + 0.7152 * g + 0.0722 * b;
        let z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883;
        let f = |t: f64| if t > 0.008856 { t.cbrt() } else { 7.787 * t + 16.0 / 116.0 };
        [116.0 * f(y) - 16.0, 500.0 * (f(x) - f(y)), 200.0 * (f(y) - f(z))]
    }

    fn delta_e(a: Rgb5, b: Rgb5) -> f64 {
        let (p, q) = (lab(a), lab(b));
        ((p[0] - q[0]).powi(2) + (p[1] - q[1]).powi(2) + (p[2] - q[2]).powi(2)).sqrt()
    }

    #[test]
    fn colossus_body_shade_stands_off_the_arena_floor() {
        // The arena floor's main tone (boss_arena_floor_palette[2]).
        let arena = Rgb5(6, 7, 10);
        for s in STAGES {
            for (i, &c) in s.boss.iter().enumerate().skip(1) {
                let d = delta_e(c, arena);
                assert!(d >= 25.0,
                    "{} boss colour {i} {:?} melts into the arena floor (dE {d:.1})",
                    s.name, (c.0, c.1, c.2));
            }
            // The body shade still sits darker than the rim and the glow.
            let l = |c: Rgb5| lab(c)[0];
            assert!(l(s.boss[2]) < l(s.boss[3]), "{} body shade outshines its glow", s.name);
        }
    }
}
